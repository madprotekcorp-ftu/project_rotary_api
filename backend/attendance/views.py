"""Contestant schedule (A18) and gate check-in (A49, A50). Session attendance was removed (17 Nov 2026);
the attendance table is kept read-only for historical rows."""

from django.db import transaction
from django.db.models import Q
from django.utils import timezone
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.permissions import SA_A_C, IsContestant
from api.exceptions import ApiError, validation_error
from api.utils import now
from audit.services import record
from events.models import Session
from registrations.models import FileKind, PaymentStatus, RegStatus, Registration
from registrations.serializers import file_url
from tickets.models import OrderStatus, Ticket, TicketStatus


class MySessionsView(APIView):
    """GET /me/sessions: published sessions; joining links for contestants with a non-draft
    registration (spec 5.9, 14 D5)."""

    permission_classes = [IsContestant]

    def get(self, request):
        reg = Registration.objects.filter(contestant=request.user).first()
        show_link = bool(reg and reg.status != RegStatus.DRAFT)
        return Response([
            {'id': str(s.id), 'number': s.number, 'title': s.title, 'starts_at': s.starts_at, 'ends_at': s.ends_at,
             'mode': s.mode, 'venue': s.venue, 'meeting_link': s.meeting_link if show_link else None,
             'mentor': s.mentor}
            for s in Session.objects.filter(is_published=True).order_by('number')
        ])


class CheckinScanView(APIView):
    """POST /admin/checkin/scan (spec 5.5): contestant e-pass (QR token or typed reg no), then audience pass."""

    permission_classes = [SA_A_C]

    def post(self, request):
        token = str(request.data.get('qr_token', '')).strip()
        if not token:
            raise validation_error({'qr_token': 'Scan or enter a code'})
        with transaction.atomic():
            reg = (Registration.objects.select_for_update()
                   .filter(Q(qr_token=token) | Q(reg_no__iexact=token)).first())
            if reg is not None:
                return self._contestant(request, reg)
            ticket = Ticket.objects.select_for_update().select_related('order', 'category').filter(code=token).first()
            if ticket is None:
                raise ApiError('not_found', 'Unknown pass - no contestant or audience pass has this code')
            return self._ticket(request, ticket)

    def _contestant(self, request, reg):
        if reg.payment_status != PaymentStatus.SUCCESS:
            raise ApiError('not_eligible',
                           f'{reg.full_name or reg.reg_no} has no valid e-pass (payment not confirmed)')
        already = reg.checked_in_at is not None
        if not already:
            reg.checked_in_at, reg.checked_in_by = now(), request.user
            reg.save(update_fields=['checked_in_at', 'checked_in_by', 'updated_at'])
            record(request, 'checkin.contestant', 'registration', reg.id, f'Checked in {reg.reg_no}')
        photo = reg.files.filter(kind=FileKind.PHOTO).order_by('created_at').first()
        return Response({
            'kind': 'contestant',
            'registration': {'id': str(reg.id), 'reg_no': reg.reg_no, 'full_name': reg.full_name,
                             'photo_url': file_url(photo) if photo else None, 'status': reg.status},
            'checked_in_at': reg.checked_in_at,
            'already_checked_in': already,
        })

    def _ticket(self, request, ticket):
        if ticket.status == TicketStatus.CANCELLED:
            raise ApiError('ticket_cancelled', 'This pass has been cancelled')
        if ticket.order.status != OrderStatus.PAID:
            raise ApiError('ticket_cancelled', 'This pass is not paid')
        if ticket.status == TicketStatus.USED:
            when = (timezone.localtime(ticket.checked_in_at).strftime('%d %b, %I:%M %p')
                    if ticket.checked_in_at else 'earlier')
            raise ApiError('ticket_used', f'This pass was already used at {when}')
        ticket.status, ticket.checked_in_at, ticket.checked_in_by = TicketStatus.USED, now(), request.user
        ticket.save(update_fields=['status', 'checked_in_at', 'checked_in_by', 'updated_at'])
        record(request, 'checkin.ticket', 'ticket', ticket.id, f'Admitted {ticket.order.order_no}')
        return Response({
            'kind': 'ticket',
            'ticket': {'code': ticket.code, 'category': ticket.category.name,
                       'buyer_name': ticket.order.buyer_name, 'order_no': ticket.order.order_no},
            'checked_in_at': ticket.checked_in_at,
            'already_checked_in': False,
        })


class CheckinStatsView(APIView):
    """GET /admin/checkin/stats: paid contestants expected, and how many of them are in."""

    permission_classes = [SA_A_C]

    def get(self, request):
        paid = Registration.objects.filter(status=RegStatus.SUBMITTED, payment_status=PaymentStatus.SUCCESS)
        return Response({'expected': paid.count(), 'checked_in': paid.filter(checked_in_at__isnull=False).count()})
