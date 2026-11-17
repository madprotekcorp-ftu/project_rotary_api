"""Payments (online only): amounts from server settings only; success only after a verified
callback AND a matching status check; idempotent locked state changes; refunds are requested at the
bank and counted only once completed."""

import logging
import secrets
import uuid
from datetime import timedelta

from django.conf import settings
from django.db import transaction

from api.exceptions import ApiError, validation_error
from api.utils import now, percent_of
from messaging.services import registration_recipient, send_after_commit
from registrations.models import PaymentStatus, RegStatus, Registration

from .gateways import get_gateway, link_expired
from .models import FINAL_STATES, GatewayCallback, PayMode, PayStatus, Payment, Purpose, Refund, RefundStatus

logger = logging.getLogger('mrs_hosur')


def registration_amount(settings_row):
    fee = settings_row.fee_paise
    gst = percent_of(fee, settings_row.gst_percent)   # assumption A-02: GST is added on top of the fee
    return fee + gst, gst


def new_order_id(prefix='MH'):
    return f'{prefix}{uuid.uuid4().hex[:20].upper()}'


def rupees(paise):
    return f'Rs. {paise / 100:,.2f}'


# ---------------------------------------------------------------- registration payments

def settle_expired_links(payments):
    """Before opening a new order, ask the gateway about open orders whose payment link has expired,
    so a payment made just before expiry is never followed by a second charge."""
    for payment in payments.filter(mode=PayMode.ONLINE, status__in=[PayStatus.CREATED, PayStatus.PENDING]):
        if link_expired(payment):
            apply_result(payment.pk, None, get_gateway(payment.gateway).fetch_status(payment))


def create_registration_order(contestant):
    """POST /payments/orders. Returns the open order if one exists (no duplicate charges)."""
    from events.models import EventSettings

    from registrations.services import seats_used

    settle_expired_links(Payment.objects.filter(registration__contestant=contestant))
    with transaction.atomic():
        reg = Registration.objects.select_for_update().filter(contestant=contestant).first()
        if reg is None or reg.status == RegStatus.DRAFT:
            raise ApiError('payment_failed', 'Please submit your registration first')
        if reg.status == RegStatus.WAITLISTED:
            raise ApiError('payment_failed', 'Waitlisted registrations cannot pay yet')
        if reg.payment_status in (PaymentStatus.SUCCESS, PaymentStatus.REFUNDED):
            raise ApiError('payment_failed', 'Already paid')
        open_payment = (Payment.objects.select_for_update()
                        .filter(registration=reg, mode=PayMode.ONLINE, status__in=[PayStatus.CREATED, PayStatus.PENDING])
                        .order_by('-created_at').first())
        if open_payment and open_payment.gateway_data.get('init'):
            if not link_expired(open_payment):
                return open_payment
            # Expired link, but the bank has not settled it yet (e.g. "waiting for bank").
            raise ApiError('payment_failed', 'Your previous payment is still being confirmed by the bank. '
                                             'Please check again in a few minutes.')
        settings_row = EventSettings.load()
        if seats_used() >= settings_row.seat_limit:            # spec 5.1.6: re-check to avoid overselling
            raise ApiError('seats_full')
        amount, gst = registration_amount(settings_row)
        payment = Payment.objects.create(purpose=Purpose.REGISTRATION, registration=reg, mode=PayMode.ONLINE,
                                         order_id=new_order_id(), gateway=settings.PAYMENT_GATEWAY,
                                         amount_paise=amount, gst_paise=gst, status=PayStatus.CREATED)
    return start_gateway_order(payment, {**registration_recipient(reg), 'city': reg.city},
                               f'{settings.SITE_URL}/payment/return?order_id={payment.order_id}')


def start_gateway_order(payment, customer, return_url):
    """Call the gateway outside any database lock, then record the result."""
    gateway = get_gateway(payment.gateway)
    try:
        init = gateway.create_order(payment, customer, return_url)
    except ApiError:
        raise
    except Exception:  # noqa: BLE001
        logger.exception('Gateway create_order failed')
        Payment.objects.filter(pk=payment.pk).update(status=PayStatus.FAILED)
        raise ApiError('payment_failed')
    with transaction.atomic():
        row = Payment.objects.select_for_update().get(pk=payment.pk)
        row.gateway_data = {**payment.gateway_data, 'init': init.as_dict()}
        row.status = PayStatus.PENDING
        row.save(update_fields=['gateway_data', 'status', 'updated_at'])
        if row.registration_id:
            Registration.objects.filter(pk=row.registration_id).exclude(
                payment_status=PaymentStatus.SUCCESS).update(payment_status=PaymentStatus.PENDING)
    return row


def order_response(payment):
    return {'order_id': payment.order_id, 'amount_paise': payment.amount_paise, **payment.gateway_data['init']}


def public_status(payment):
    return {PayStatus.REFUNDED: 'success'}.get(payment.status, payment.status)


# ---------------------------------------------------------------- callbacks and verification

STORED_HEADERS = ('content-type', 'user-agent', 'x-forwarded-for')


def handle_callback(gateway_name, body: bytes, headers: dict, kind='callback'):
    record = GatewayCallback.objects.create(
        gateway=gateway_name[:32], kind=kind, raw_body=body.decode('utf-8', 'replace')[:20000],
        headers={k: v for k, v in headers.items() if k.lower() in STORED_HEADERS})
    try:
        gateway = get_gateway(gateway_name)
        result = gateway.verify_callback(body, headers)             # signature check, no DB lock
        record.signature_valid, record.order_id = True, result.order_id[:64]
        payment = Payment.objects.filter(order_id=result.order_id).first()
        if payment is None:
            raise ApiError('not_found')
        record.payment = payment
        confirmed = gateway.fetch_status(payment)                  # server-to-server check, no DB lock
        payment = apply_result(payment.pk, result.raw, confirmed)
        record.processed_at = now()
        return payment
    except ApiError as exc:
        record.error = exc.code
        raise
    finally:
        record.save()


def handle_browser_return(gateway_name, body: bytes, headers: dict) -> str:
    """The bank POSTs the customer's browser back to us. Record what we can (same checks as the
    webhook), then send the browser to the frontend return page, which polls the order status."""
    try:
        payment = handle_callback(gateway_name, body, headers, kind='return')
    except ApiError as exc:
        logger.warning('Payment return rejected (%s): %s', gateway_name, exc.code)
        payment = _payment_named_in(body)          # nothing recorded; only used to pick the page to show
    except Exception:  # noqa: BLE001 - never leave the customer on an error page after paying
        logger.exception('Payment return failed (%s)', gateway_name)
        payment = _payment_named_in(body)
    if payment is not None and payment.gateway_data.get('return_url'):
        return payment.gateway_data['return_url']
    return settings.SITE_URL


def _payment_named_in(body: bytes):
    from urllib.parse import parse_qs

    try:
        order_id = (parse_qs(body.decode('utf-8')).get('order_id') or [''])[0]
    except UnicodeDecodeError:
        return None
    return Payment.objects.filter(order_id=order_id).first() if order_id else None


def apply_result(payment_pk, raw, confirmed):
    """Locked, idempotent transition. Repeated callbacks have no further effect."""
    with transaction.atomic():
        payment = Payment.objects.select_for_update().get(pk=payment_pk)
        if payment.status in FINAL_STATES:
            return payment
        if raw is not None:
            payment.raw_callback = raw
        if confirmed.status == 'success':
            if confirmed.amount_paise != payment.amount_paise or confirmed.order_id != payment.order_id:
                payment.note = 'Amount or order mismatch - flagged for review'
                payment.save(update_fields=['raw_callback', 'note', 'updated_at'])
                logger.error('Payment %s mismatch', payment.order_id)
                return payment
            payment.status = PayStatus.SUCCESS
            payment.bank_txn_id = confirmed.bank_txn_id or None
            payment.paid_at = now()
            payment.save()
            _after_success(payment)
        elif confirmed.status == 'failed':
            payment.status = PayStatus.FAILED
            payment.save()
            _after_failure(payment)
        else:
            payment.save(update_fields=['raw_callback', 'updated_at'])
    return payment


def _after_success(payment):
    if payment.purpose == Purpose.REGISTRATION:
        reg = Registration.objects.select_for_update().get(pk=payment.registration_id)
        reg.payment_status = PaymentStatus.SUCCESS
        reg.qr_token = reg.qr_token or secrets.token_urlsafe(32)     # e-pass issued on payment (spec 5.3)
        reg.pass_delivery_queued_at = now()
        reg.save(update_fields=['payment_status', 'qr_token', 'pass_delivery_queued_at', 'updated_at'])
        send_epass(reg)
    else:
        from tickets.services import on_payment_success
        on_payment_success(payment)


def send_epass(reg):
    """Spec 6.1: the e-pass PDF goes out on WhatsApp and email once, after the transaction commits."""
    from registrations.epass import finale_text, venue_text
    from content.services import event_data

    event = event_data()
    send_after_commit('finale_pass', ['whatsapp', 'email'], registration_recipient(reg),
                      {'reg_no': reg.reg_no, 'date': finale_text(event), 'venue': venue_text(event)},
                      registration=reg, attachment='epass', key=f'registration:{reg.id}:finale_pass')


def _after_failure(payment):
    if payment.purpose == Purpose.REGISTRATION:
        Registration.objects.filter(pk=payment.registration_id).exclude(
            payment_status=PaymentStatus.SUCCESS).update(payment_status=PaymentStatus.FAILED)
    else:
        from tickets.services import on_payment_failure
        on_payment_failure(payment)


def recheck_pending():
    """Worker job (every 10 minutes): re-check pending online payments for 24 hours."""
    cutoff_new = now() - timedelta(minutes=10)
    cutoff_old = now() - timedelta(hours=24)
    checked = 0
    for payment in Payment.objects.filter(mode=PayMode.ONLINE, status=PayStatus.PENDING, created_at__lte=cutoff_new):
        if payment.created_at < cutoff_old:
            from .gateways import CallbackResult
            apply_result(payment.pk, None, CallbackResult(payment.order_id, 'failed', payment.amount_paise))
        else:
            apply_result(payment.pk, None, get_gateway(payment.gateway).fetch_status(payment))
        checked += 1
    return checked


# ---------------------------------------------------------------- refunds (spec 5.2.7, 5.4.7)

def pending_refund_paise(payment):
    return sum(r.amount_paise for r in payment.refunds.filter(status=RefundStatus.REQUESTED))


def request_refund(payment, amount_paise, reason, admin=None):
    """Ask the bank for a refund. Call inside a transaction holding the payment row lock.
    Returns the Refund row; it is completed at once by gateways that refund instantly (mock)."""
    number = payment.refunds.count() + 1
    merchant_refund_id = f'{payment.order_id[:26]}R{number}'
    gateway = get_gateway(payment.gateway)
    ref = gateway.refund(payment, amount_paise, reason, merchant_refund_id)
    refund = Refund.objects.create(payment=payment, amount_paise=amount_paise, reason=reason, admin=admin,
                                   merchant_refund_id=merchant_refund_id, gateway_refund_id=str(ref)[:100])
    if gateway.name == 'mock':
        complete_refund(refund.pk)
    return refund


def refund(payment_id, amount_paise, reason, admin, request, purpose=Purpose.REGISTRATION):
    from audit.services import record

    reason = (reason or '').strip()
    if not reason:
        raise validation_error({'reason': 'Give a reason for the refund'})
    with transaction.atomic():
        payment = Payment.objects.select_for_update().filter(pk=payment_id, purpose=purpose).first()
        if payment is None:
            raise ApiError('not_found')
        if payment.status != PayStatus.SUCCESS:
            raise ApiError('conflict', 'Nothing to refund on this payment')
        remaining = payment.amount_paise - payment.refunded_paise - pending_refund_paise(payment)
        if remaining <= 0:
            raise ApiError('conflict', 'Nothing left to refund on this payment')
        if not isinstance(amount_paise, int) or isinstance(amount_paise, bool) or not 1 <= amount_paise <= remaining:
            raise validation_error({'amount_paise': f'Enter an amount between 1 and {remaining} paise'})
        row = request_refund(payment, amount_paise, reason, admin)
        record(request, 'payment.refund', 'payment', payment.id,
               f'Refund of {rupees(amount_paise)} requested ({reason})',
               after={'amount_paise': amount_paise, 'reason': reason, 'refund_id': str(row.id)})
    check_refunds(payment_id)        # some banks confirm at once; otherwise the refund job completes it
    payment.refresh_from_db()
    return payment


def complete_refund(refund_pk):
    """The bank has returned the money: count it, and apply the effects of a full refund."""
    with transaction.atomic():
        refund_row = Refund.objects.select_for_update().get(pk=refund_pk)
        if refund_row.status != RefundStatus.REQUESTED:
            return refund_row
        payment = Payment.objects.select_for_update().get(pk=refund_row.payment_id)
        refund_row.status, refund_row.completed_at = RefundStatus.COMPLETED, now()
        refund_row.save(update_fields=['status', 'completed_at', 'updated_at'])
        payment.refunded_paise = min(payment.amount_paise, payment.refunded_paise + refund_row.amount_paise)
        fully = payment.refunded_paise >= payment.amount_paise
        if fully:
            payment.status = PayStatus.REFUNDED
        payment.save(update_fields=['refunded_paise', 'status', 'updated_at'])
        if fully and payment.registration_id:
            # Spec 5.2.7: a full refund invalidates the e-pass (check-in and download need "success").
            Registration.objects.filter(pk=payment.registration_id).update(payment_status=PaymentStatus.REFUNDED)
            from registrations.services import promote_from_waitlist
            transaction.on_commit(promote_from_waitlist)
        if fully and payment.ticket_order_id:
            from tickets.services import on_full_refund
            on_full_refund(payment)
    return refund_row


def check_refunds(payment_id=None):
    """Worker job: ask the bank about requested refunds and complete or fail them."""
    qs = Refund.objects.filter(status=RefundStatus.REQUESTED).select_related('payment')
    if payment_id:
        qs = qs.filter(payment_id=payment_id)
    done = 0
    for row in qs:
        gateway = get_gateway(row.payment.gateway)
        if not hasattr(gateway, 'refund_status'):
            continue
        try:
            details = gateway.refund_status(row.payment)
        except Exception:  # noqa: BLE001 - try again on the next run
            logger.exception('Refund status check failed for %s', row.merchant_refund_id)
            continue
        for item in details:
            if str(item.get('merchant_refund_id') or '') != row.merchant_refund_id:
                continue
            status = str(item.get('refund_status') or '').lower()
            if 'refunded' in status or 'success' in status or 'completed' in status:
                complete_refund(row.pk)
                done += 1
            elif 'fail' in status or 'reject' in status:
                Refund.objects.filter(pk=row.pk).update(status=RefundStatus.FAILED, error=status[:200])
    return done

