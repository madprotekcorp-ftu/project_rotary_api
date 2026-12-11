"""Transactional messages (spec section 6): WhatsApp, email and SMS.

* One MessageLog row per channel per send ("MessageDelivery").
* Automatic sends carry an idempotency key "{source_type}:{source_id}:{template}:{channel}"; a second
  attempt to create the same row hits the unique key and is skipped, so a repeated bank callback never
  sends twice.
* Channels are independent: a WhatsApp failure never blocks the email and vice versa.
* Temporary errors are retried with back-off (1, 5, 15, 60 minutes; at most 5 attempts) by
  `retry_due()` in `run_jobs`. Permanent errors are marked failed with the provider's reason.
* PDFs (contestant e-pass, audience passes) are rebuilt on every attempt from the stored source.
"""

import logging
import re
from datetime import timedelta

from django.db import IntegrityError, transaction

from api.utils import now

from .models import DeliveryStatus, MessageLog, MessageTemplate
from .providers import PermanentError, get_provider

logger = logging.getLogger('mrs_hosur')

_VAR = re.compile(r'\{\{\s*(\w+)\s*\}\}')
RETRY_MINUTES = [1, 5, 15, 60]          # after attempts 1..4; the 5th failure is final
MAX_ATTEMPTS = 5
CHANNELS = ('whatsapp', 'email', 'sms')

DEFAULT_TEMPLATES = [
    ('otp', 'sms', 'Login code', 'Your Mrs. Hosur 2027 login code is {{code}}. It expires in 5 minutes.', ['code']),
    ('finale_pass', 'whatsapp', 'Your Mrs. Hosur 2027 e-pass',
     'Hi {{name}}, your payment is confirmed. Your Mrs. Hosur 2027 e-pass ({{reg_no}}) is attached. '
     'Grand Finale: {{date}} at {{venue}}. Please show the QR code at the entrance.',
     ['name', 'reg_no', 'date', 'venue']),
    ('ticket_confirmed', 'whatsapp', 'Your Mrs. Hosur 2027 passes',
     'Hi {{name}}, your {{quantity}} x {{category}} pass(es) are confirmed (order {{order_no}}). '
     'The passes are attached; each QR code admits one person once.',
     ['name', 'quantity', 'category', 'order_no']),
    ('registration_received', 'whatsapp', 'Registration received',
     'Hi {{name}}, we have received your Mrs. Hosur 2027 registration. Your registration number is {{reg_no}}.',
     ['name', 'reg_no']),
    ('payment_success', 'whatsapp', 'Payment received',
     'Hi {{name}}, your payment of {{amount}} for registration {{reg_no}} is confirmed. Thank you!',
     ['name', 'reg_no', 'amount']),
    ('payment_reminder', 'whatsapp', 'Payment reminder',
     'Hi {{name}}, your Mrs. Hosur 2027 registration is waiting for payment. Complete it here: {{link}}',
     ['name', 'link']),
    ('ticket_reminder', 'whatsapp', 'Finale reminder',
     'Hi {{name}}, see you tomorrow at the Mrs. Hosur 2027 finale! Order {{order_no}}.', ['name', 'order_no']),
]


def seed_templates():
    for key, channel, name, body, variables in DEFAULT_TEMPLATES:
        MessageTemplate.objects.get_or_create(
            key=key, defaults={'channel': channel, 'name': name, 'body': body, 'variables': variables}
        )


def render(body: str, variables: dict) -> str:
    return _VAR.sub(lambda m: str(variables.get(m.group(1), '')), body)


def _address(channel, recipient):
    if channel == 'whatsapp':
        return recipient.get('whatsapp') or recipient.get('mobile') or ''
    if channel == 'sms':
        return recipient.get('mobile') or ''
    return recipient.get('email') or ''


# ---------------------------------------------------------------- queueing

def queue(template_key, channels, recipient, variables=None, registration=None, ticket_order=None,
          attachment='', key=None):
    """Create one delivery row per channel. Returns the new rows (rows that already exist are skipped)."""
    template = MessageTemplate.objects.filter(key=template_key).first()
    if template is None:
        logger.error('Message template %s is missing (run seed_content)', template_key)
        return []
    body = render(template.body, {'name': recipient.get('name', ''), **(variables or {})})
    rows = []
    for channel in channels:
        to = _address(channel, recipient)
        if channel not in CHANNELS or not to:
            continue
        try:
            with transaction.atomic():
                rows.append(MessageLog.objects.create(
                    registration=registration, ticket_order=ticket_order,
                    recipient_name=recipient.get('name', ''), channel=channel, template_key=template_key, to=to,
                    subject=template.name, body=body, attachment=attachment,
                    idempotency_key=f'{key}:{channel}' if key else None,
                ))
        except IntegrityError:
            logger.info('Delivery %s:%s already exists - skipped', key, channel)
    return rows


def send(*args, **kwargs):
    """Queue and send immediately (each channel on its own). Returns the number of rows created."""
    rows = queue(*args, **kwargs)
    for row in rows:
        deliver(row.pk)
    return len(rows)


def send_after_commit(*args, **kwargs):
    """Queue and send only if the surrounding transaction commits."""
    transaction.on_commit(lambda: send(*args, **kwargs))


# ---------------------------------------------------------------- sending

def _attachments(row):
    if row.attachment == 'epass' and row.registration_id:
        from registrations.epass import epass_pdf
        return [(f'e-pass-{row.registration.reg_no}.pdf', epass_pdf(row.registration), 'application/pdf')]
    if row.attachment == 'passes' and row.ticket_order_id:
        from tickets.passes import order_passes_pdf
        return [(f'passes-{row.ticket_order.order_no}.pdf', order_passes_pdf(row.ticket_order), 'application/pdf')]
    return []


def deliver(row_id):
    """One attempt for one channel. Never raises: delivery problems must not break business actions."""
    with transaction.atomic():
        # of=('self',): lock only this delivery row. PostgreSQL cannot lock the optional (nullable) joined rows.
        row = (MessageLog.objects.select_for_update(skip_locked=True, of=('self',))
               .select_related('registration', 'ticket_order').filter(pk=row_id, status=DeliveryStatus.QUEUED)
               .first())
        if row is None:
            return None
        row.attempts += 1
        try:
            result = get_provider(row.channel).send(row.to, row.template_key, row.body,
                                                    attachments=_attachments(row), subject=row.subject)
            row.status, row.provider_id, row.error = DeliveryStatus.SENT, result.provider_id, ''
            row.sent_at, row.next_retry_at = now(), None
        except PermanentError as exc:
            row.status, row.error, row.next_retry_at = DeliveryStatus.FAILED, str(exc)[:1000], None
        except Exception as exc:  # noqa: BLE001 - timeouts, 5xx, 429 and anything unexpected are retried
            row.error = str(exc)[:1000] or exc.__class__.__name__
            if row.attempts >= MAX_ATTEMPTS:
                row.status, row.next_retry_at = DeliveryStatus.FAILED, None
            else:
                row.next_retry_at = now() + timedelta(minutes=RETRY_MINUTES[row.attempts - 1])
            logger.warning('Delivery %s (%s) attempt %s failed: %s', row.pk, row.channel, row.attempts, row.error)
        row.save()
    return row


def retry_due():
    """Worker job (every minute): retry queued deliveries whose back-off has passed."""
    due = MessageLog.objects.filter(status=DeliveryStatus.QUEUED, next_retry_at__lte=now()).values_list('pk', flat=True)
    count = 0
    for pk in list(due[:200]):
        deliver(pk)
        count += 1
    return count


def registration_recipient(registration):
    return {
        'name': registration.full_name or 'there',
        'mobile': registration.mobile,
        'whatsapp': registration.whatsapp or registration.mobile,
        'email': registration.email,
    }


def delivery_out(row):
    return {'channel': row.channel, 'to': row.to, 'status': row.status, 'error': row.error or None,
            'sent_at': row.sent_at}
