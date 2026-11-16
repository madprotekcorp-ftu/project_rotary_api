from django.db import transaction
from django.utils import timezone
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.permissions import SA_A, SA_A_C, IsContestant
from api.exceptions import ApiError, validation_error
from api.storage import signed_url
from api.utils import now
from audit.services import record
from events.models import Session
from registrations.models import FileKind, RegStatus, Registration
from tickets.models import Ticket, TicketStatus

from .models import Attendance


class AttendanceView(APIView):
    """PUT /admin/sessions/{id}/attendance: replaces the set of present contestants."""

    permission_classes = [SA_A]

    def put(self, request, id):
        ids = request.data.get('present_registration_ids')
        if not isinstance(ids, list):
            raise validation_error({'present_registration_ids': 'Must be a list'})
        ids = {str(i) for i in ids}
        with transaction.atomic():
            session = Session.objects.select_for_update().filter(pk=id).first()
            if session is None:
                raise ApiError('not_found')
            valid = {str(pk) for pk in Registration.objects.filter(pk__in=ids, status=RegStatus.SHORTLISTED)
                     .values_list('pk', flat=True)}
            invalid = ids - valid
            if invalid:
                raise validation_error({'present_registration_ids': 'Only shortlisted contestants can be marked'})
            for row in Attendance.objects.select_for_update().filter(session=session):
                present = str(row.registration_id) in ids
                if row.present != present:
                    row.present, row.marked_by = present, request.user
                    row.save(update_fields=['present', 'marked_by', 'updated_at'])
                ids.discard(str(row.registration_id))
            for rid in ids:
                Attendance.objects.create(session=session, registration_id=rid, present=True, marked_by=request.user)
            count = Attendance.objects.filter(session=session, present=True).count()
            record(request, 'session.attendance', 'session', session.id,
                   f'Marked attendance for session {session.number}: {count} present', after={'present_count': count})
        return Response({'present_count': count})


class MySessionsView(APIView):
    """GET /me/sessions: published sessions; joining links only for shortlisted contestants (assumption A-21)."""

    permission_classes = [IsContestant]

    def get(self, request):
        reg = Registration.objects.filter(contestant=request.user).first()
        attended = set()
        shortlisted = bool(reg and reg.status == RegStatus.SHORTLISTED)
        if reg:
            attended = set(Attendance.objects.filter(registration=reg, present=True).values_list('session_id', flat=True))
        out = []
        for s in Session.objects.filter(is_published=True).order_by('number'):
            out.append({'id': str(s.id), 'number': s.number, 'title': s.title, 'starts_at': s.starts_at,
                        'ends_at': s.ends_at, 'mode': s.mode, 'venue': s.venue,
                        'meeting_link': s.meeting_link if shortlisted else None, 'mentor': s.mentor,
                        'attended': s.id in attended})
        return Response(out)


class CheckinScanView(APIView):
    permission_classes = [SA_A_C]

    def post(self, request):
        token = str(request.data.get('qr_token', '')).strip()
        if not token:
            raise validation_error({'qr_token': 'Scan or enter a code'})
        with transaction.atomic():
            reg = Registration.objects.select_for_update().filter(qr_token=token).first()
            if reg is not None:
                if reg.status != RegStatus.SHORTLISTED:
                    raise ApiError('not_eligible', 'This contestant is not a finalist')
                already = reg.checked_in_at is not None
                if not already:
                    reg.checked_in_at, reg.checked_in_by = now(), request.user
                    reg.save(update_fields=['checked_in_at', 'checked_in_by', 'updated_at'])
                    record(request, 'checkin.contestant', 'registration', reg.id, f'Checked in {reg.reg_no}')
                photo = reg.files.filter(kind=FileKind.PHOTO).order_by('created_at').first()
                return Response({
                    'kind': 'contestant',
                    'registration': {'id': str(reg.id), 'reg_no': reg.reg_no, 'full_name': reg.full_name,
                                     'photo_url': signed_url(photo.storage_key, mime=photo.mime) if photo else None,
                                     'status': reg.status},
                    'checked_in_at': reg.checked_in_at,
                    'already_checked_in': already,
                })
            ticket = Ticket.objects.select_for_update().select_related('order', 'category').filter(code=token).first()
            if ticket is None:
                raise ApiError('not_found', 'This code is not recognised')
            if ticket.status == TicketStatus.CANCELLED or ticket.order.status != 'paid':
                raise ApiError('ticket_cancelled')
            if ticket.status == TicketStatus.USED:
                when = timezone.localtime(ticket.checked_in_at).strftime('%I:%M %p') if ticket.checked_in_at else ''
                raise ApiError('ticket_used', f'This pass was already used at {when}'.strip())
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
    permission_classes = [SA_A_C]

    def get(self, request):
        finalists = Registration.objects.filter(status=RegStatus.SHORTLISTED)
        return Response({'expected': finalists.count(), 'checked_in': finalists.filter(checked_in_at__isnull=False).count()})
