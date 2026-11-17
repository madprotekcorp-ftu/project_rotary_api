import json

from django.conf import settings
from django.db.models import Q
from django.http import HttpResponse, HttpResponseRedirect
from django.utils import timezone
from django.utils.html import escape
from django.views.decorators.csrf import csrf_exempt
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.permissions import SA_A, SA_A_V, SA_ONLY, IsContestant
from api.exceptions import ApiError
from api.pagination import paginate
from api.pdf import build_pdf
from api.utils import apply_date_range, now
from registrations.models import FileKind, PaymentStatus

from . import services
from .gateways import mock_signature
from .models import PayStatus, Payment, Purpose


def pdf_response(data: bytes, filename: str):
    response = HttpResponse(data, content_type='application/pdf')
    response['Content-Disposition'] = f'attachment; filename="{filename}"'
    return response


# ---------------------------------------------------------------- contestant

class CreateOrderView(APIView):
    permission_classes = [IsContestant]

    def post(self, request):
        payment = services.create_registration_order(request.user)
        return Response(services.order_response(payment))


class OrderStatusView(APIView):
    permission_classes = [IsContestant]

    def get(self, request, order_id):
        payment = (Payment.objects.select_related('registration', 'ticket_order')
                   .filter(order_id=order_id)
                   .filter(Q(registration__contestant=request.user) | Q(ticket_order__contestant=request.user))
                   .first())
        if payment is None:
            raise ApiError('not_found')
        reg_no = payment.registration.reg_no if payment.registration_id else None
        return Response({'status': services.public_status(payment), 'reg_no': reg_no})


class ReceiptView(APIView):
    permission_classes = [IsContestant]

    def get(self, request):
        reg = getattr(request.user, 'registration', None)
        if reg is None or reg.payment_status != PaymentStatus.SUCCESS:
            raise ApiError('not_found', 'A receipt is available once the payment is complete')
        payment = reg.payments.filter(status=PayStatus.SUCCESS).order_by('-paid_at').first()
        if payment is None:
            raise ApiError('not_found')
        fee = payment.amount_paise - payment.gst_paise
        number = payment.order_id or f'OFF-{str(payment.id)[:8].upper()}'
        data = build_pdf(
            'Payment receipt',
            [
                ('Receipt number', number),
                ('Name', reg.full_name),
                ('Registration number', reg.reg_no),
                ('Registration fee', services.rupees(fee)),
                ('GST', services.rupees(payment.gst_paise)),
                ('Total paid', services.rupees(payment.amount_paise)),
                ('Payment mode', payment.mode.title()),
                ('Bank transaction ID', payment.bank_txn_id or '-'),
                ('Date', timezone.localtime(payment.paid_at or now()).strftime('%d %b %Y, %I:%M %p IST')),
            ],
            footer='This is a computer-generated receipt.',
        )
        return pdf_response(data, f'receipt-{reg.reg_no}.pdf')


# ---------------------------------------------------------------- gateway callback (server to server)

@csrf_exempt
def callback_view(request, gateway):
    if request.method != 'POST':
        return HttpResponse(status=405)
    try:
        services.handle_callback(gateway, request.body, dict(request.headers))
    except ApiError as exc:
        return HttpResponse(json.dumps({'error': {'code': exc.code, 'message': exc.message, 'fields': {}}}),
                            status=exc.status_code, content_type='application/json')
    return HttpResponse(json.dumps({'ok': True}), content_type='application/json')


@csrf_exempt
def return_view(request, gateway):
    """The bank sends the customer's browser here (form POST) after paying. We verify and record the
    result, then redirect (303, so the browser uses GET) to the frontend return page."""
    if request.method not in ('POST', 'GET'):
        return HttpResponse(status=405)
    target = services.handle_browser_return(gateway, request.body, dict(request.headers))
    response = HttpResponseRedirect(target)
    response.status_code = 303
    return response


# ---------------------------------------------------------------- mock bank page (development only)

@csrf_exempt
def mock_bank_page(request, order_id):
    """Stands in for the bank's hosted payment page. Never routed when DEBUG is off."""
    if not settings.DEBUG or settings.PAYMENT_GATEWAY != 'mock':
        return HttpResponse(status=404)
    payment = Payment.objects.filter(order_id=order_id).first()
    if payment is None:
        return HttpResponse('Unknown order', status=404)
    if request.method == 'POST':
        outcome = request.POST.get('outcome')
        if outcome not in ('success', 'failed', 'pending'):
            return HttpResponse('Bad outcome', status=400)
        txn = f'MOCKTXN{payment.order_id[-10:]}' if outcome == 'success' else None
        Payment.objects.filter(pk=payment.pk).update(
            gateway_data={**payment.gateway_data, 'mock_status': outcome, 'bank_txn_id': txn})
        if outcome != 'pending':
            payload = {'order_id': payment.order_id, 'status': outcome,
                       'amount_paise': payment.amount_paise, 'bank_txn_id': txn}
            payload['signature'] = mock_signature(payload)
            try:
                services.handle_callback('mock', json.dumps(payload).encode(), {})
            except ApiError:
                pass
        return HttpResponseRedirect(payment.gateway_data.get('return_url') or settings.SITE_URL)
    amount = services.rupees(payment.amount_paise)
    html = f"""<!doctype html><html><head><meta charset="utf-8"><title>Mock bank</title>
<meta name="viewport" content="width=device-width, initial-scale=1"></head>
<body style="font-family:sans-serif;max-width:420px;margin:40px auto;padding:0 16px">
<h2>Mock bank (development)</h2><p>Order <b>{escape(payment.order_id)}</b><br>Amount <b>{escape(amount)}</b></p>
<form method="post"><button name="outcome" value="success" style="padding:10px 16px">Pay successfully</button>
<button name="outcome" value="failed" style="padding:10px 16px">Fail</button>
<button name="outcome" value="pending" style="padding:10px 16px">Leave pending</button></form>
<p style="color:#666;font-size:13px">No real money moves. This page exists only while DEBUG is on.</p></body></html>"""
    return HttpResponse(html)


# ---------------------------------------------------------------- admin

def payment_out(p):
    reg = p.registration
    return {
        'id': str(p.id),
        'order_id': p.order_id,
        'registration': {'id': str(reg.id), 'reg_no': reg.reg_no, 'full_name': reg.full_name} if reg else None,
        'mode': p.mode,
        'status': p.status,
        'amount_paise': p.amount_paise,
        'gst_paise': p.gst_paise,
        'refunded_paise': p.refunded_paise,
        'bank_txn_id': p.bank_txn_id,
        'created_at': p.created_at,
        'paid_at': p.paid_at,
        'verified_by': p.verified_by.name if p.verified_by_id else None,
        'note': p.note or None,
        'ack_files': [
            {'id': str(f.id), 'original_name': f.original_name, 'mime': f.mime}
            for f in (reg.files.all() if reg else []) if f.kind == FileKind.PAYMENT_ACK
        ] if p.mode == 'offline' else [],
    }


class AdminPaymentsView(APIView):
    permission_classes = [SA_A_V]

    def get(self, request):
        qs = (Payment.objects.filter(purpose=Purpose.REGISTRATION)
              .select_related('registration', 'verified_by').prefetch_related('registration__files')
              .order_by('-created_at'))
        status = request.query_params.get('status')
        mode = request.query_params.get('mode')
        if status:
            qs = qs.filter(status=status)
        if mode:
            qs = qs.filter(mode=mode)
        qs = apply_date_range(qs, 'created_at', request)
        return paginate(request, qs, payment_out)


class AdminVerifyView(APIView):
    permission_classes = [SA_A]

    def post(self, request, id):
        payment = services.verify_offline(id, request.data.get('approved'), request.data.get('note', ''),
                                          request.user, request)
        return Response(payment_out(Payment.objects.select_related('registration', 'verified_by').get(pk=payment.pk)))


class AdminRefundView(APIView):
    permission_classes = [SA_ONLY]

    def post(self, request, id):
        payment = services.refund(id, request.data.get('amount_paise'), request.data.get('reason', ''),
                                  request.user, request)
        return Response(payment_out(Payment.objects.select_related('registration', 'verified_by').get(pk=payment.pk)))
