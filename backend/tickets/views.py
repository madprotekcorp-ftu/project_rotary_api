import csv
import io

from django.db import transaction
from django.db.models import Q
from django.http import HttpResponse
from django.utils import timezone
from openpyxl import Workbook
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.permissions import SA_A, SA_A_V, SA_ONLY, IsContestant
from api.exceptions import ApiError, validation_error
from api.pagination import paginate
from api.utils import apply_date_range, ist_date
from audit.services import record
from messaging.models import MessageLog
from messaging.services import delivery_out, send
from payments.services import order_response

from . import services
from .models import OrderStatus, Ticket, TicketCategory, TicketOrder, TicketStatus
from .passes import pass_pdf


# ---------------------------------------------------------------- shapes

def ticket_out(t):
    return {'id': str(t.id), 'code': t.code, 'status': t.status, 'checked_in_at': t.checked_in_at}


def order_out(o):
    """Spec 7.6 A22."""
    return {
        'id': str(o.id),
        'order_id': str(o.id),
        'order_no': o.order_no,
        'category': o.category.name,
        'category_id': str(o.category_id),
        'quantity': o.quantity,
        'status': o.status,
        'amount_paise': o.amount_paise,
        'created_at': o.created_at,
        'expires_at': o.expires_at,
        'tickets': [ticket_out(t) for t in o.tickets.all()],
    }


def admin_order_summary(o):
    return {
        'id': str(o.id), 'order_no': o.order_no, 'category': {'id': str(o.category_id), 'name': o.category.name},
        'quantity': o.quantity, 'status': o.status, 'amount_paise': o.amount_paise, 'buyer_name': o.buyer_name,
        'buyer_mobile': o.buyer_mobile, 'buyer_email': o.buyer_email or None,
        'is_complimentary': o.is_complimentary, 'coupon_code': o.coupon_code or None, 'created_at': o.created_at,
    }


def admin_order_detail(o):
    """Spec 7.12 A71: summary + passes, deliveries (newest first) and the payment."""
    payment = o.payments.order_by('-created_at').first()
    out = admin_order_summary(o)
    out.update({
        'unit_price_paise': o.unit_price_paise,
        'expires_at': o.expires_at,
        'note': o.note,
        'issued_by': o.issued_by.name if o.issued_by_id else None,
        'tickets': [{**ticket_out(t), 'checked_in_by': t.checked_in_by.name if t.checked_in_by_id else None}
                    for t in o.tickets.all()],
        'deliveries': [delivery_out(m) for m in MessageLog.objects.filter(ticket_order=o)
                       .exclude(channel='sms').order_by('-created_at')],
        'payment': ({'order_id': payment.order_id, 'status': payment.status,
                     'amount_paise': payment.amount_paise, 'bank_txn_id': payment.bank_txn_id,
                     'paid_at': payment.paid_at, 'refunded_paise': payment.refunded_paise} if payment else None),
    })
    return out


def category_admin_out(c):
    state = services.category_state(c)
    return {
        'id': str(c.id), 'name': c.name, 'description': c.description, 'price_paise': c.price_paise,
        'capacity': c.capacity, 'max_per_order': c.max_per_order, 'sale_starts_at': c.sale_starts_at,
        'sale_ends_at': c.sale_ends_at, 'is_active': c.is_active, 'sold': state['sold'],
        'remaining': state['remaining'], 'held': state['held'], 'status': state['status'],
    }


# ---------------------------------------------------------------- public / buyer

class PublicCategoriesView(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []

    def get(self, request):
        items = []
        for c in TicketCategory.objects.order_by('sort_order'):
            state = services.category_state(c)
            items.append({'id': str(c.id), 'name': c.name, 'description': c.description,
                          'price_paise': c.price_paise, 'available': state['available'],
                          'max_per_order': c.max_per_order, 'status': state['status']})
        on_sale = any(i['status'] == 'on_sale' for i in items)
        return Response({'tickets_on_sale': on_sale, 'items': items})


class CreateTicketOrderView(APIView):
    permission_classes = [IsContestant]

    def post(self, request):
        order, payment = services.create_order(request.user, request.data)
        body = {'order_id': str(order.id), 'order_no': order.order_no, 'amount_paise': order.amount_paise,
                'expires_at': order.expires_at, 'status': order.status}
        if payment is not None:
            init = order_response(payment)
            init.pop('order_id', None)
            init.pop('amount_paise', None)
            body.update(init)
        return Response(body, status=201)


def _own_order(request, order_id):
    order = (TicketOrder.objects.select_related('category').prefetch_related('tickets')
             .filter(pk=order_id, contestant=request.user).first())
    if order is None:
        raise ApiError('not_found')
    return order


class TicketOrderStatusView(APIView):
    permission_classes = [IsContestant]

    def get(self, request, order_id):
        return Response(order_out(_own_order(request, order_id)))


class MyTicketsView(APIView):
    permission_classes = [IsContestant]

    def get(self, request):
        orders = (TicketOrder.objects.select_related('category').prefetch_related('tickets')
                  .filter(contestant=request.user)
                  .exclude(status=OrderStatus.PENDING)
                  .order_by('-created_at'))
        return Response([order_out(o) for o in orders])


class TicketPdfView(APIView):
    permission_classes = [IsContestant]

    def get(self, request, ticket_id):
        ticket = (Ticket.objects.select_related('order', 'category')
                  .filter(pk=ticket_id, order__contestant=request.user).first())
        if ticket is None:
            raise ApiError('not_found')
        if ticket.status != TicketStatus.VALID or ticket.order.status != OrderStatus.PAID:
            raise ApiError('conflict', 'This pass is not valid')
        response = HttpResponse(pass_pdf(ticket), content_type='application/pdf')
        response['Content-Disposition'] = f'attachment; filename="pass-{ticket.order.order_no}.pdf"'
        return response


# ---------------------------------------------------------------- admin

class AdminTicketStatsView(APIView):
    permission_classes = [SA_A_V]

    def get(self, request):
        from registrations.views import zero_filled_per_day

        # Spec 7.12 A66: passes sold per IST day (paid orders, by paid_at), zero-filled.
        days = [ist_date(t.order.paid_at or t.created_at)
                for t in Ticket.objects.filter(order__status=OrderStatus.PAID).select_related('order')]
        return Response({'per_category': services.ticket_stats(), 'per_day': zero_filled_per_day(days),
                         'audience_revenue_paise': services.ticket_revenue()})


class AdminCategoriesView(APIView):
    permission_classes = [SA_A_V]

    def get(self, request):
        return Response([category_admin_out(c) for c in TicketCategory.objects.order_by('sort_order')])


class AdminCategoryDetailView(APIView):
    permission_classes = [SA_A]

    def put(self, request, id):
        data = request.data
        from django.utils.dateparse import parse_datetime

        fields = {}

        def as_int(name, minimum=0):
            try:
                value = int(data.get(name))
                if value < minimum:
                    raise ValueError
                return value
            except (TypeError, ValueError):
                fields[name] = f'Enter a whole number of at least {minimum}'
                return None

        def as_dt(name):
            value = data.get(name)
            if value in (None, ''):
                return None
            parsed = parse_datetime(str(value))
            if parsed is None or parsed.tzinfo is None:
                fields[name] = 'Enter a date and time with a time zone offset'
            return parsed

        price = as_int('price_paise')
        capacity = as_int('capacity')
        max_per_order = as_int('max_per_order', 1)
        starts, ends = as_dt('sale_starts_at'), as_dt('sale_ends_at')
        if starts and ends and ends <= starts:
            fields['sale_ends_at'] = 'The sale must end after it starts'
        is_active = data.get('is_active')
        if not isinstance(is_active, bool):
            fields['is_active'] = 'Must be true or false'
        if fields:
            raise validation_error(fields)
        with transaction.atomic():
            category = TicketCategory.objects.select_for_update().filter(pk=id).first()
            if category is None:
                raise ApiError('not_found')
            sold, held = services.counts(category)
            if capacity < sold + held:
                raise ApiError('conflict', f'Capacity cannot be lower than {sold + held} (sold and held passes)',
                               fields={'capacity': f'At least {sold + held}'})
            before = category_admin_out(category)
            category.description = str(data.get('description') or '')
            category.price_paise, category.capacity, category.max_per_order = price, capacity, max_per_order
            category.sale_starts_at, category.sale_ends_at, category.is_active = starts, ends, is_active
            category.save()
            record(request, 'ticket_category.update', 'ticket_category', category.id, f'Updated {category.name}',
                   before=before, after=category_admin_out(category))
        return Response(category_admin_out(category))


def _filtered_orders(request):
    qs = TicketOrder.objects.select_related('category').order_by('-created_at')
    params = request.query_params
    if params.get('status'):
        qs = qs.filter(status=params['status'])
    if params.get('category_id'):
        qs = qs.filter(category_id=params['category_id'])
    q = params.get('q', '').strip()
    if q:
        qs = qs.filter(Q(order_no__icontains=q) | Q(buyer_name__icontains=q) | Q(buyer_mobile__icontains=q))
    return apply_date_range(qs, 'created_at', request)


class AdminOrdersView(APIView):
    permission_classes = [SA_A_V]

    def get(self, request):
        return paginate(request, _filtered_orders(request), admin_order_summary)


class AdminOrdersExportView(APIView):
    permission_classes = [SA_A_V]

    def get(self, request):
        fmt = request.query_params.get('format', 'csv')
        if fmt not in ('csv', 'xlsx'):
            raise validation_error({'format': 'Choose csv or xlsx'})
        # Spec 7.12 A70: one row per pass.
        header = ['Order no', 'Buyer', 'Mobile', 'Email', 'Category', 'Pass code', 'Pass status',
                  'Checked in at', 'Amount (Rs)', 'Order status', 'Created']
        rows = []
        for order in _filtered_orders(request).prefetch_related('tickets'):
            for t in order.tickets.all() or [None]:
                rows.append([order.order_no, order.buyer_name, order.buyer_mobile, order.buyer_email,
                             order.category.name, t.code if t else '', t.status if t else '',
                             timezone.localtime(t.checked_in_at).strftime('%Y-%m-%d %H:%M') if t and t.checked_in_at else '',
                             order.amount_paise / 100, order.status,
                             timezone.localtime(order.created_at).strftime('%Y-%m-%d %H:%M')])
        return export_file(header, rows, fmt, 'audience-passes')


def export_file(header, rows, fmt, name):
    if fmt == 'xlsx':
        wb = Workbook()
        ws = wb.active
        ws.append(header)
        for row in rows:
            ws.append(row)
        out = io.BytesIO()
        wb.save(out)
        response = HttpResponse(out.getvalue(),
                                content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')
    else:
        buf = io.StringIO()
        writer = csv.writer(buf)
        writer.writerow(header)
        writer.writerows(rows)
        response = HttpResponse('﻿' + buf.getvalue(), content_type='text/csv; charset=utf-8')
    response['Content-Disposition'] = f'attachment; filename="{name}.{fmt}"'
    return response


def _order_detail(id):
    order = (TicketOrder.objects.select_related('category', 'issued_by')
             .prefetch_related('tickets__checked_in_by', 'payments').filter(pk=id).first())
    if order is None:
        raise ApiError('not_found')
    return order


class AdminOrderDetailView(APIView):
    permission_classes = [SA_A_V]

    def get(self, request, id):
        return Response(admin_order_detail(_order_detail(id)))


class AdminOrderResendView(APIView):
    permission_classes = [SA_A]

    def post(self, request, id):
        order = _order_detail(id)
        raw = request.data.get('channels')
        if not isinstance(raw, list) or not raw or any(c not in ('whatsapp', 'email') for c in raw):
            raise validation_error({'channels': 'Choose WhatsApp and/or email'})
        if order.status != OrderStatus.PAID:
            raise ApiError('conflict', 'Only paid orders can be resent')
        channels = list(dict.fromkeys(raw))
        number = MessageLog.objects.filter(ticket_order=order, idempotency_key__contains=':resend').count() + 1
        # Spec 5.4.9: new delivery rows with a counter in the key.
        queued = send('ticket_confirmed', channels, services.buyer_recipient(order), services.order_variables(order),
                      ticket_order=order, attachment='passes',
                      key=f'ticket_order:{order.id}:ticket_confirmed:resend{number}')
        record(request, 'ticket.resend', 'ticket_order', order.id, f'Resent passes for {order.order_no}',
               after={'channels': channels})
        return Response({'queued': queued})


class AdminOrderRefundView(APIView):
    permission_classes = [SA_ONLY]

    def post(self, request, id):
        services.refund_order(id, request.data.get('amount_paise'), request.data.get('reason', ''),
                              request.user, request)
        return Response(admin_order_detail(_order_detail(id)))


class AdminTicketCancelView(APIView):
    permission_classes = [SA_A]

    def post(self, request, ticket_id):
        ticket = services.cancel_ticket(ticket_id, request.data.get('reason', ''), request)
        return Response({'id': str(ticket.id), 'code': ticket.code, 'status': ticket.status,
                         'checked_in_at': ticket.checked_in_at})
