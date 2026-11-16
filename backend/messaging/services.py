"""Template-based messaging (WhatsApp, email, SMS). Every attempt is logged."""

import re

from django.db import transaction

from api.utils import now

from .models import MessageLog, MessageTemplate
from .providers import get_provider

_VAR = re.compile(r'\{\{\s*(\w+)\s*\}\}')

DEFAULT_TEMPLATES = [
    ('otp', 'sms', 'Login code', 'Your Mrs. Hosur 2027 login code is {{code}}. It expires in 5 minutes.', ['code']),
    ('registration_received', 'whatsapp', 'Registration received',
     'Hi {{name}}, we have received your Mrs. Hosur 2027 registration. Your registration number is {{reg_no}}.',
     ['name', 'reg_no']),
    ('payment_success', 'whatsapp', 'Payment received',
     'Hi {{name}}, your payment of {{amount}} for registration {{reg_no}} is confirmed. Thank you!',
     ['name', 'reg_no', 'amount']),
    ('payment_reminder', 'whatsapp', 'Payment reminder',
     'Hi {{name}}, your Mrs. Hosur 2027 registration is waiting for payment. Complete it here: {{link}}',
     ['name', 'link']),
    ('needs_changes', 'whatsapp', 'Changes requested',
     'Hi {{name}}, the organisers asked for changes to your registration {{reg_no}}: {{note}}',
     ['name', 'reg_no', 'note']),
    ('shortlisted', 'whatsapp', 'Shortlisted',
     'Congratulations {{name}}! You have been shortlisted for Mrs. Hosur 2027 ({{reg_no}}).', ['name', 'reg_no']),
    ('not_selected', 'whatsapp', 'Not selected',
     'Hi {{name}}, thank you for registering for Mrs. Hosur 2027. Unfortunately you were not selected this time.',
     ['name']),
    ('session_update', 'whatsapp', 'Session update',
     'Hi {{name}}, session update: {{session}} on {{when}}. {{where}}', ['name', 'session', 'when', 'where']),
    ('session_reminder', 'whatsapp', 'Session reminder',
     'Hi {{name}}, reminder: {{session}} starts {{when}}.', ['name', 'session', 'when']),
    ('finale_pass', 'whatsapp', 'E-pass ready',
     'Hi {{name}}, your Mrs. Hosur 2027 finale e-pass ({{reg_no}}) is ready in your account.', ['name', 'reg_no']),
    ('ticket_confirmed', 'whatsapp', 'Passes confirmed',
     'Hi {{name}}, your {{quantity}} x {{category}} pass(es) are confirmed. Order {{order_no}}.',
     ['name', 'quantity', 'category', 'order_no']),
    ('ticket_reminder', 'whatsapp', 'Finale reminder',
     'Hi {{name}}, see you tomorrow at the Mrs. Hosur 2027 finale! Order {{order_no}}.', ['name', 'order_no']),
    ('general', 'whatsapp', 'General announcement', 'Hi {{name}}, {{message}}', ['name', 'message']),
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


def send(template_key, channels, recipient, variables=None, registration=None, ticket_order=None, attachments=None):
    """Send one template to one recipient on each channel. Returns the number of messages logged.

    In development the providers are mocks; delivery is synchronous. In production
    this runs in a Celery worker with retries (External Integration Pending).
    """
    template = MessageTemplate.objects.filter(key=template_key).first()
    if template is None:
        return 0
    data = {'name': recipient.get('name', ''), **(variables or {})}
    body = render(template.body, data)
    count = 0
    for channel in channels:
        to = _address(channel, recipient)
        if not to:
            continue
        log = MessageLog.objects.create(
            registration=registration, ticket_order=ticket_order, recipient_name=recipient.get('name', ''),
            channel=channel, template_key=template_key, to=to,
        )
        try:
            provider = get_provider(channel)
            if channel == 'email':
                result = provider.send(to, template_key, body, attachments=attachments, subject=template.name)
            else:
                result = provider.send(to, template_key, body)
            log.status = 'sent' if result.ok else 'failed'
            log.provider_id = result.provider_id
            log.error = result.error
            log.sent_at = now() if result.ok else None
        except Exception as exc:  # noqa: BLE001 - a delivery failure must never break the business action
            log.status = 'failed'
            log.error = str(exc)[:1000]
        log.save()
        count += 1
    return count


def send_after_commit(*args, **kwargs):
    """Queue a message to be sent only if the surrounding transaction commits."""
    transaction.on_commit(lambda: send(*args, **kwargs))


def registration_recipient(registration):
    return {
        'name': registration.full_name or 'there',
        'mobile': registration.mobile,
        'whatsapp': registration.whatsapp or registration.mobile,
        'email': registration.email,
    }
