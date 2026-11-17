"""Payments: amounts from server settings only; success only after a verified
callback AND a matching status check; idempotent locked state changes."""

import logging
import uuid
from datetime import timedelta

from django.conf import settings
from django.db import transaction

from api.exceptions import ApiError, validation_error
from api.utils import now, percent_of
from messaging.services import registration_recipient, send_after_commit
from registrations.models import PaymentStatus, RegStatus, Registration

from .gateways import get_gateway, link_expired
from .models import FINAL_STATES, PayMode, PayStatus, Payment, Purpose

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

def create_offline_payment(reg, settings_row):
    amount, gst = registration_amount(settings_row)
    return Payment.objects.create(purpose=Purpose.REGISTRATION, registration=reg, mode=PayMode.OFFLINE,
                                  amount_paise=amount, gst_paise=gst, status=PayStatus.PENDING)


def settle_expired_links(payments):
    """Before opening a new order, ask the gateway about open orders whose payment link has expired,
    so a payment made just before expiry is never followed by a second charge."""
    for payment in payments.filter(mode=PayMode.ONLINE, status__in=[PayStatus.CREATED, PayStatus.PENDING]):
        if link_expired(payment):
            apply_result(payment.pk, None, get_gateway(payment.gateway).fetch_status(payment))


def create_registration_order(contestant):
    """POST /payments/orders. Returns the open order if one exists (no duplicate charges)."""
    from events.models import EventSettings

    settle_expired_links(Payment.objects.filter(registration__contestant=contestant))
    with transaction.atomic():
        reg = Registration.objects.select_for_update().filter(contestant=contestant).first()
        if reg is None or reg.submitted_at is None:
            raise ApiError('conflict', 'Submit your registration before paying')
        if reg.status == RegStatus.WAITLISTED:
            raise ApiError('conflict', 'Waitlisted registrations do not pay yet')
        if reg.payment_mode != PayMode.ONLINE:
            raise ApiError('conflict', 'This registration is set to offline payment')
        if reg.payment_status in (PaymentStatus.SUCCESS, PaymentStatus.REFUNDED):
            raise ApiError('conflict', 'This registration is already paid')
        open_payment = (Payment.objects.select_for_update()
                        .filter(registration=reg, mode=PayMode.ONLINE, status__in=[PayStatus.CREATED, PayStatus.PENDING])
                        .order_by('-created_at').first())
        if open_payment and open_payment.gateway_data.get('init'):
            if not link_expired(open_payment):
                return open_payment
            # Expired link, but the bank has not settled it yet (e.g. "waiting for bank").
            raise ApiError('payment_failed', 'Your previous payment is still being confirmed by the bank. '
                                             'Please check again in a few minutes.')
        amount, gst = registration_amount(EventSettings.load())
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

def handle_callback(gateway_name, body: bytes, headers: dict):
    gateway = get_gateway(gateway_name)
    result = gateway.verify_callback(body, headers)                 # signature check, no DB lock
    payment = Payment.objects.filter(order_id=result.order_id).first()
    if payment is None:
        raise ApiError('not_found')
    confirmed = gateway.fetch_status(payment)                      # server-to-server check, no DB lock
    return apply_result(payment.pk, result.raw, confirmed)


def handle_browser_return(gateway_name, body: bytes, headers: dict) -> str:
    """The bank POSTs the customer's browser back to us. Record what we can (same checks as the
    webhook), then send the browser to the frontend return page, which polls the order status."""
    try:
        payment = handle_callback(gateway_name, body, headers)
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
        reg.save(update_fields=['payment_status', 'updated_at'])
        send_after_commit('payment_success', ['whatsapp', 'email'], registration_recipient(reg),
                          {'reg_no': reg.reg_no, 'amount': rupees(payment.amount_paise)}, registration=reg)
    else:
        from tickets.services import on_payment_success
        on_payment_success(payment)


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


# ---------------------------------------------------------------- admin actions

def verify_offline(payment_id, approved, note, admin, request):
    from audit.services import record

    if not isinstance(approved, bool):
        raise validation_error({'approved': 'Must be true or false'})
    note = (note or '').strip()
    if not approved and not note:
        raise validation_error({'note': 'Give a reason for rejecting'})
    with transaction.atomic():
        payment = Payment.objects.select_for_update().filter(pk=payment_id, purpose=Purpose.REGISTRATION).first()
        if payment is None:
            raise ApiError('not_found')
        if payment.mode != PayMode.OFFLINE or payment.status != PayStatus.PENDING:
            raise ApiError('conflict', 'Only offline payments waiting for verification can be verified')
        reg = Registration.objects.select_for_update().get(pk=payment.registration_id)
        payment.verified_by = admin
        payment.note = note
        if approved:
            payment.status = PayStatus.SUCCESS
            payment.paid_at = now()
            reg.payment_status = PaymentStatus.SUCCESS
            send_after_commit('payment_success', ['whatsapp', 'email'], registration_recipient(reg),
                              {'reg_no': reg.reg_no, 'amount': rupees(payment.amount_paise)}, registration=reg)
        else:
            payment.status = PayStatus.FAILED
            reg.payment_status = PaymentStatus.FAILED
        payment.save()
        reg.save(update_fields=['payment_status', 'updated_at'])
        record(request, 'payment.verify', 'payment', payment.id,
               f"{'Approved' if approved else 'Rejected'} offline payment for {reg.reg_no}",
               after={'approved': approved, 'note': note})
    return payment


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
            raise ApiError('conflict', 'Only successful payments can be refunded')
        remaining = payment.amount_paise - payment.refunded_paise
        if not isinstance(amount_paise, int) or not 1 <= amount_paise <= remaining:
            raise validation_error({'amount_paise': f'Enter an amount between 1 and {remaining} paise'})
        if payment.mode == PayMode.ONLINE:
            refund_ref = get_gateway(payment.gateway).refund(payment, amount_paise, reason)
        else:
            refund_ref = 'offline'
        payment.refunded_paise += amount_paise
        refunds = list(payment.gateway_data.get('refunds', []))
        refunds.append({'amount_paise': amount_paise, 'reason': reason, 'ref': refund_ref, 'at': now().isoformat()})
        payment.gateway_data = {**payment.gateway_data, 'refunds': refunds}
        fully = payment.refunded_paise >= payment.amount_paise
        if fully:
            payment.status = PayStatus.REFUNDED
        payment.save()
        if fully and payment.registration_id:
            Registration.objects.filter(pk=payment.registration_id).update(payment_status=PaymentStatus.REFUNDED)
        record(request, 'payment.refund', 'payment', payment.id,
               f'Refunded {rupees(amount_paise)} ({reason})', after={'amount_paise': amount_paise, 'reason': reason})
    return payment
