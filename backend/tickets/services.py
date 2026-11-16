"""Audience passes: category capacity, 10-minute holds, orders, passes, refunds.

Concurrency: an order locks the settings row (order-number sequence) and then
the category row (capacity) so two buyers can never take the last pass.
"""

import secrets
from datetime import timedelta
from decimal import Decimal

from django.conf import settings
from django.db import transaction
from django.db.models import F, Sum

from api.exceptions import ApiError, validation_error
from api.utils import now, percent_of
from events.models import Coupon, EventSettings
from messaging.services import send_after_commit
from payments.models import PayMode, PayStatus, Payment, Purpose

from .models import CATEGORY_NAMES, OrderStatus, Ticket, TicketCategory, TicketOrder, TicketStatus

HOLD_MINUTES = 10


def seed_categories():
    for index, name in enumerate(CATEGORY_NAMES):
        TicketCategory.objects.get_or_create(name=name, defaults={'sort_order': index, 'capacity': 0,
                                                                  'is_active': False})


# ---------------------------------------------------------------- availability

def counts(category):
    sold = Ticket.objects.filter(category=category, order__status=OrderStatus.PAID).exclude(
        status=TicketStatus.CANCELLED).count()
    held = TicketOrder.objects.filter(category=category, status=OrderStatus.PENDING,
                                      expires_at__gt=now()).aggregate(n=Sum('quantity'))['n'] or 0
    return sold, held


def in_sale_window(category):
    current = now()
    if category.sale_starts_at and current < category.sale_starts_at:
        return False
    if category.sale_ends_at and current >= category.sale_ends_at:
        return False
    return True


def category_state(category):
    sold, held = counts(category)
    available = max(0, category.capacity - sold - held)
    if not category.is_active or not in_sale_window(category):
        status = 'closed'
    elif available <= 0:
        status = 'sold_out'
    else:
        status = 'on_sale'
    return {'sold': sold, 'held': held, 'available': available, 'remaining': max(0, category.capacity - sold),
            'status': status}


# ---------------------------------------------------------------- orders

def _next_order_no(settings_row):
    number = f'{settings_row.ticket_order_prefix}-{settings_row.next_ticket_order_seq:06d}'
    settings_row.next_ticket_order_seq += 1
    settings_row.save(update_fields=['next_ticket_order_seq', 'updated_at'])
    return number


def _coupon_discount(code, subtotal):
    """Validate a coupon (passes only, assumption A-14). Usage is counted when the order is paid."""
    coupon = Coupon.objects.filter(code=code, is_active=True).first()
    if coupon is None:
        raise validation_error({'coupon_code': 'This coupon code is not valid'})
    if coupon.valid_until and now() >= coupon.valid_until:
        raise validation_error({'coupon_code': 'This coupon has expired'})
    if coupon.used >= coupon.max_uses:
        raise validation_error({'coupon_code': 'This coupon has been fully used'})
    if coupon.discount_paise is not None:
        discount = coupon.discount_paise
    else:
        discount = percent_of(subtotal, coupon.discount_percent or Decimal('0'))
    return coupon, min(discount, subtotal)


def create_order(contestant, data):
    try:
        quantity = int(data.get('quantity'))
    except (TypeError, ValueError):
        raise validation_error({'quantity': 'Enter the number of passes'})
    buyer = data.get('buyer') or {}
    name = str(buyer.get('name', '')).strip()
    email = str(buyer.get('email', '')).strip().lower()
    from api.validators import is_email
    fields = {}
    if not 2 <= len(name) <= 120:
        fields['buyer.name'] = 'Enter the name on the passes (2-120 characters)'
    if not is_email(email):
        fields['buyer.email'] = 'Enter a valid email'
    if fields:
        raise validation_error(fields)
    code = str(data.get('coupon_code') or '').strip().upper()

    with transaction.atomic():
        settings_row = EventSettings.load(lock=True)
        category = TicketCategory.objects.select_for_update().filter(pk=data.get('category_id')).first()
        if category is None:
            raise validation_error({'category_id': 'Choose a pass category'})
        if not category.is_active or not in_sale_window(category):
            raise ApiError('sale_closed')
        if quantity < 1 or quantity > category.max_per_order:
            raise ApiError('exceeds_max_per_order',
                           f'You can book 1 to {category.max_per_order} passes in one order')
        # A buyer starting a new order releases their own earlier unpaid holds in this category.
        TicketOrder.objects.filter(contestant=contestant, category=category, status=OrderStatus.PENDING).update(
            status=OrderStatus.EXPIRED, expires_at=now())
        sold, held = counts(category)
        if category.capacity - sold - held < quantity:
            raise ApiError('sold_out')
        subtotal = category.price_paise * quantity
        coupon, discount = (None, 0)
        if code:
            coupon, discount = _coupon_discount(code, subtotal)
        amount = subtotal - discount
        order = TicketOrder.objects.create(
            order_no=_next_order_no(settings_row), contestant=contestant, category=category, quantity=quantity,
            unit_price_paise=category.price_paise, amount_paise=amount, buyer_name=name,
            buyer_mobile=contestant.mobile, buyer_email=email, coupon=coupon, coupon_code=code,
            expires_at=now() + timedelta(minutes=HOLD_MINUTES),
        )
        if amount == 0:
            _mark_paid(order)
            return order, None
        payment = Payment.objects.create(purpose=Purpose.TICKET_ORDER, ticket_order=order, mode=PayMode.ONLINE,
                                         order_id=_payment_order_id(), gateway=settings.PAYMENT_GATEWAY,
                                         amount_paise=amount, status=PayStatus.CREATED)
    from payments.services import start_gateway_order
    payment = start_gateway_order(payment, {'name': name, 'mobile': contestant.mobile, 'email': email},
                                  f'{settings.SITE_URL}/tickets/return?order_id={order.id}')
    return order, payment


def _payment_order_id():
    from payments.services import new_order_id
    return new_order_id('TK')


def _issue_tickets(order):
    for _ in range(order.quantity):
        Ticket.objects.create(order=order, category_id=order.category_id, code=secrets.token_urlsafe(32))


def _mark_paid(order):
    order.status = OrderStatus.PAID
    order.paid_at = now()
    order.save(update_fields=['status', 'paid_at', 'updated_at'])
    if order.coupon_id:
        Coupon.objects.filter(pk=order.coupon_id).update(used=F('used') + 1)
    _issue_tickets(order)
    send_after_commit('ticket_confirmed', ['whatsapp', 'email'], buyer_recipient(order),
                      {'quantity': order.quantity, 'category': order.category.name, 'order_no': order.order_no},
                      ticket_order=order)


def buyer_recipient(order):
    return {'name': order.buyer_name, 'mobile': order.buyer_mobile, 'whatsapp': order.buyer_mobile,
            'email': order.buyer_email}


def on_payment_success(payment):
    """Called inside the locked payment transaction once a ticket payment is verified."""
    order = TicketOrder.objects.select_for_update().get(pk=payment.ticket_order_id)
    if order.status == OrderStatus.PENDING:
        _mark_paid(order)
        return
    if order.status in (OrderStatus.EXPIRED, OrderStatus.FAILED):
        # Late success: honour it if capacity remains, otherwise auto-refund and flag (backend spec).
        category = TicketCategory.objects.select_for_update().get(pk=order.category_id)
        sold, held = counts(category)
        if category.capacity - sold - held >= order.quantity:
            _mark_paid(order)
        else:
            from payments.gateways import get_gateway
            get_gateway(payment.gateway).refund(payment, payment.amount_paise, 'No capacity after hold expired')
            payment.refunded_paise = payment.amount_paise
            payment.status = PayStatus.REFUNDED
            payment.note = 'Auto-refunded: late payment after hold expired and no capacity left'
            payment.save()
            order.status = OrderStatus.REFUNDED
            order.note = (order.note or '') + ' Auto-refunded (late payment, sold out).'
            order.save(update_fields=['status', 'note', 'updated_at'])


def on_payment_failure(payment):
    TicketOrder.objects.filter(pk=payment.ticket_order_id, status=OrderStatus.PENDING).update(
        status=OrderStatus.FAILED)


def expire_holds():
    """Worker job (every minute): pending orders past expires_at become expired."""
    expired = 0
    for order in TicketOrder.objects.filter(status=OrderStatus.PENDING, expires_at__lte=now()):
        with transaction.atomic():
            row = TicketOrder.objects.select_for_update(skip_locked=True).filter(
                pk=order.pk, status=OrderStatus.PENDING).first()
            if row:
                row.status = OrderStatus.EXPIRED
                row.save(update_fields=['status', 'updated_at'])
                expired += 1
    return expired


# ---------------------------------------------------------------- admin actions

def complimentary(data, admin, request):
    from accounts.models import Contestant
    from api.validators import is_email, is_mobile
    from audit.services import record

    try:
        quantity = int(data.get('quantity'))
    except (TypeError, ValueError):
        quantity = 0
    name = str(data.get('name', '')).strip()
    mobile = str(data.get('mobile', '')).strip()
    email = str(data.get('email') or '').strip().lower()
    fields = {}
    if quantity < 1:
        fields['quantity'] = 'Enter at least 1 pass'
    if not 2 <= len(name) <= 120:
        fields['name'] = 'Enter the guest name'
    if not is_mobile(mobile):
        fields['mobile'] = 'Enter a valid 10-digit mobile number'
    if email and not is_email(email):
        fields['email'] = 'Enter a valid email'
    if fields:
        raise validation_error(fields)
    with transaction.atomic():
        settings_row = EventSettings.load(lock=True)
        category = TicketCategory.objects.select_for_update().filter(pk=data.get('category_id')).first()
        if category is None:
            raise validation_error({'category_id': 'Choose a pass category'})
        sold, held = counts(category)
        if category.capacity - sold - held < quantity:
            raise ApiError('sold_out')
        # Linked to the OTP account of that mobile so the guest sees the passes after logging in (assumption A-15).
        contestant, _ = Contestant.objects.get_or_create(mobile=mobile)
        order = TicketOrder.objects.create(
            order_no=_next_order_no(settings_row), contestant=contestant, category=category, quantity=quantity,
            unit_price_paise=0, amount_paise=0, buyer_name=name, buyer_mobile=mobile, buyer_email=email,
            is_complimentary=True, issued_by=admin, note=(data.get('note') or None),
        )
        _mark_paid(order)
        record(request, 'ticket.complimentary', 'ticket_order', order.id,
               f'Issued {quantity} complimentary {category.name} pass(es) to {name}',
               after={'quantity': quantity, 'category': category.name, 'mobile': mobile})
    return order


def cancel_ticket(ticket_id, reason, request):
    from audit.services import record

    reason = (reason or '').strip()
    if not reason:
        raise validation_error({'reason': 'Give a reason'})
    with transaction.atomic():
        ticket = Ticket.objects.select_for_update().filter(pk=ticket_id).first()
        if ticket is None:
            raise ApiError('not_found')
        if ticket.status != TicketStatus.VALID:
            raise ApiError('conflict', f'This pass is already {ticket.status}')
        ticket.status = TicketStatus.CANCELLED
        ticket.cancel_reason = reason
        ticket.save(update_fields=['status', 'cancel_reason', 'updated_at'])
        record(request, 'ticket.cancel', 'ticket', ticket.id, f'Cancelled pass {ticket.code[:8]}... ({reason})')
    return ticket


def refund_order(order_id, amount_paise, reason, admin, request):
    from payments.services import refund

    order = TicketOrder.objects.filter(pk=order_id).first()
    if order is None:
        raise ApiError('not_found')
    payment = order.payments.filter(status=PayStatus.SUCCESS).order_by('-paid_at').first()
    if payment is None:
        raise ApiError('conflict', 'This order has no successful payment to refund')
    payment = refund(payment.id, amount_paise, reason, admin, request, purpose=Purpose.TICKET_ORDER)
    if payment.status == PayStatus.REFUNDED:
        with transaction.atomic():
            TicketOrder.objects.filter(pk=order.pk).update(status=OrderStatus.REFUNDED)
            Ticket.objects.filter(order=order, status=TicketStatus.VALID).update(
                status=TicketStatus.CANCELLED, cancel_reason='Order refunded')
    order.refresh_from_db()
    return order


def ticket_stats():
    rows = []
    for category in TicketCategory.objects.order_by('sort_order'):
        state = category_state(category)
        revenue = (Payment.objects.filter(purpose=Purpose.TICKET_ORDER, ticket_order__category=category,
                                          status__in=[PayStatus.SUCCESS, PayStatus.REFUNDED])
                   .aggregate(total=Sum('amount_paise'), refunded=Sum('refunded_paise')))
        checked = Ticket.objects.filter(category=category, status=TicketStatus.USED).count()
        rows.append({'id': str(category.id), 'name': category.name, 'capacity': category.capacity,
                     'sold': state['sold'], 'remaining': state['remaining'],
                     'revenue_paise': (revenue['total'] or 0) - (revenue['refunded'] or 0), 'checked_in': checked})
    return rows
