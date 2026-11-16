from datetime import timedelta

from django.core.cache import cache
from django.db import transaction
from django.db.models import Prefetch, Q, Sum
from django.http import HttpResponse
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.permissions import SA_A, SA_A_V, IsContestant
from api.exceptions import ApiError, validation_error
from api.pagination import paginate
from api.pdf import build_pdf
from api.storage import read_private, signed_url
from api.utils import IST, ist_date, today_ist
from audit.services import record
from content.services import event_data
from payments.models import PayStatus, Payment, Purpose
from payments.views import payment_out
from tickets.views import export_file

from . import services
from .models import AdminNote, FileKind, PaymentStatus, RegStatus, Registration, RegistrationFile
from .serializers import (admin_file_out, file_out, history_out, note_out, registration_out, summary_out)


def _my_registration(request):
    return services.get_or_create_draft(request.user)


# ---------------------------------------------------------------- contestant

class MyRegistrationView(APIView):
    permission_classes = [IsContestant]

    def get(self, request):
        return Response(registration_out(_my_registration(request)))

    def patch(self, request):
        reg = services.update_draft(_my_registration(request), request.data)
        return Response(registration_out(reg))


class MyFilesView(APIView):
    permission_classes = [IsContestant]

    def post(self, request):
        row = services.add_file(_my_registration(request), request.data.get('kind'), request.FILES.get('file'))
        return Response(file_out(row), status=201)


class MyFileDetailView(APIView):
    permission_classes = [IsContestant]

    def delete(self, request, file_id):
        services.delete_file(_my_registration(request), file_id)
        return Response(status=204)


class SubmitView(APIView):
    permission_classes = [IsContestant]

    def post(self, request):
        reg = services.submit(_my_registration(request), request.data.get('payment_mode'), request)
        return Response(registration_out(Registration.objects.get(pk=reg.pk)))


class EpassView(APIView):
    permission_classes = [IsContestant]

    def get(self, request):
        reg = Registration.objects.filter(contestant=request.user).first()
        if reg is None or reg.status != RegStatus.SHORTLISTED or not reg.qr_token:
            raise ApiError('forbidden', 'The e-pass is available to shortlisted contestants only')
        event = event_data()
        photo = reg.files.filter(kind=FileKind.PHOTO).order_by('created_at').first()
        photo_bytes = None
        if photo:
            try:
                photo_bytes = read_private(photo.storage_key)
            except OSError:
                photo_bytes = None
        venue = event.get('venue') or {}
        data = build_pdf(
            'Contestant e-pass',
            [('Name', reg.full_name), ('Registration number', reg.reg_no),
             ('Finale', event.get('finale_at') or 'To be announced'),
             ('Venue', venue.get('name') or 'To be announced')],
            photo=photo_bytes, qr_data=reg.qr_token,
            footer='Personal pass. Show it at the entrance with your ID proof.',
        )
        response = HttpResponse(data, content_type='application/pdf')
        response['Content-Disposition'] = f'attachment; filename="e-pass-{reg.reg_no}.pdf"'
        return response


# ---------------------------------------------------------------- admin

SORTS = {'-submitted_at', 'submitted_at', 'full_name', '-full_name', 'reg_no', '-reg_no'}


def filtered_registrations(params):
    qs = Registration.objects.all()
    for name in ('status', 'payment_status'):
        if params.get(name):
            qs = qs.filter(**{name: params[name]})
    if params.get('payment_mode'):
        qs = qs.filter(payment_mode=params['payment_mode'])
    if params.get('city'):
        qs = qs.filter(city__icontains=params['city'].strip())
    for name, op in (('age_min', 'gte'), ('age_max', 'lte')):
        if params.get(name):
            try:
                qs = qs.filter(**{f'age__{op}': int(params[name])})
            except ValueError:
                raise validation_error({name: 'Must be a number'})
    q = (params.get('q') or '').strip()
    if q:
        qs = qs.filter(Q(full_name__icontains=q) | Q(mobile__icontains=q) | Q(reg_no__icontains=q)
                       | Q(email__icontains=q))
    sort = params.get('sort') or '-submitted_at'
    if sort not in SORTS:
        sort = '-submitted_at'
    return qs.order_by(sort, '-created_at')


def _with_photos(qs):
    return qs.prefetch_related(Prefetch('files', queryset=RegistrationFile.objects.filter(kind=FileKind.PHOTO)
                                        .order_by('created_at'), to_attr='photo_files'))


class AdminRegistrationsView(APIView):
    permission_classes = [SA_A_V]

    def get(self, request):
        qs = _with_photos(filtered_registrations(request.query_params))
        return paginate(request, qs, lambda r: summary_out(r, r.photo_files[0] if r.photo_files else None))


EXPORT_FIELDS = ['reg_no', 'status', 'full_name', 'dob', 'age', 'marital_status', 'occupation', 'city', 'address',
                 'mobile', 'whatsapp', 'email', 'education', 'profession', 'hobbies', 'talents', 'pageant_before',
                 'awards', 'instagram', 'intro', 'id_proof_type', 'payment_mode', 'payment_status', 'submitted_at']


class AdminRegistrationsExportView(APIView):
    permission_classes = [SA_A_V]

    def get(self, request):
        fmt = request.query_params.get('format', 'csv')
        if fmt not in ('csv', 'xlsx'):
            raise validation_error({'format': 'Choose csv or xlsx'})
        from django.conf import settings
        header = EXPORT_FIELDS + ['amount_paid_rs', 'bank_txn_id', 'photo_links', 'id_proof_link']
        rows = []
        qs = filtered_registrations(request.query_params).prefetch_related('files', 'payments')
        for r in qs:
            paid = [p for p in r.payments.all() if p.status in (PayStatus.SUCCESS, PayStatus.REFUNDED)]
            files = list(r.files.all())
            seconds = settings.EXPORT_SIGNED_URL_SECONDS
            row = []
            for f in EXPORT_FIELDS:
                value = getattr(r, f)
                if f == 'submitted_at' and value:
                    value = value.astimezone(IST).strftime('%Y-%m-%d %H:%M')
                row.append('' if value is None else str(value))
            row += [
                sum(p.amount_paise - p.refunded_paise for p in paid) / 100,
                ', '.join(p.bank_txn_id for p in paid if p.bank_txn_id),
                ' '.join(signed_url(f.storage_key, seconds, f.mime) for f in files if f.kind == FileKind.PHOTO),
                ' '.join(signed_url(f.storage_key, seconds, f.mime) for f in files if f.kind == FileKind.ID_PROOF),
            ]
            rows.append(row)
        return export_file(header, rows, fmt, f'contestants-{today_ist().isoformat()}')


def detail_out(reg):
    files = list(reg.files.all())
    out = registration_out(reg, files)
    out['files'] = [admin_file_out(f) for f in files]
    payments = reg.payments.select_related('verified_by').order_by('-created_at')
    out['payments'] = [payment_out(p) for p in payments]
    out['notes'] = [note_out(n) for n in reg.notes.select_related('admin').order_by('-created_at')]
    out['history'] = [history_out(h) for h in reg.history.select_related('actor_admin').order_by('-created_at')]
    out['checked_in_at'] = reg.checked_in_at
    return out


def _get_reg(id):
    reg = Registration.objects.filter(pk=id).first()
    if reg is None:
        raise ApiError('not_found', "This registration doesn't exist")
    return reg


class AdminRegistrationDetailView(APIView):
    permission_classes = [SA_A_V]

    def get(self, request, id):
        return Response(detail_out(_get_reg(id)))


class AdminStatusView(APIView):
    permission_classes = [SA_A]

    def post(self, request, id):
        reg = services.change_status(id, request.data.get('status'), str(request.data.get('note') or ''),
                                     request.user, request)
        return Response(registration_out(reg))


class AdminBulkStatusView(APIView):
    permission_classes = [SA_A]

    def post(self, request):
        ids = request.data.get('ids')
        status = request.data.get('status')
        note = str(request.data.get('note') or '')
        if not isinstance(ids, list) or not ids:
            raise validation_error({'ids': 'Select at least one contestant'})
        if status == RegStatus.NEEDS_CHANGES and not note.strip():
            raise validation_error({'note': 'Tell the contestants what to change'})
        updated = 0
        for rid in ids:
            try:
                services.change_status(rid, status, note, request.user, request)
                updated += 1
            except ApiError as exc:
                if exc.code == 'validation_error':
                    raise
        return Response({'updated': updated})


class AdminNotesView(APIView):
    permission_classes = [SA_A]

    def post(self, request, id):
        text = str(request.data.get('text', '')).strip()
        if not text:
            raise validation_error({'text': 'Write a note'})
        reg = _get_reg(id)
        with transaction.atomic():
            note = AdminNote.objects.create(registration=reg, admin=request.user, text=text)
            record(request, 'registration.note', 'registration', reg.id, f'Added a note to {reg.reg_no or reg.full_name}')
        return Response(note_out(note), status=201)


class AdminFileView(APIView):
    permission_classes = [SA_A_V]

    def get(self, request, file_id):
        row = RegistrationFile.objects.filter(pk=file_id).first()
        if row is None:
            raise ApiError('not_found')
        return Response({'url': signed_url(row.storage_key, mime=row.mime)})


class AdminStatsView(APIView):
    permission_classes = [SA_A_V]

    def get(self, request):
        cached = cache.get('admin_stats')
        if cached:
            return Response(cached)
        from events.models import EventSettings
        from django.utils.dateparse import parse_datetime

        regs = Registration.objects.all()
        settings_row = EventSettings.load()
        revenue = Payment.objects.filter(purpose=Purpose.REGISTRATION,
                                         status__in=[PayStatus.SUCCESS, PayStatus.REFUNDED]).aggregate(
            total=Sum('amount_paise'), refunded=Sum('refunded_paise'))
        finale = parse_datetime(str(event_data().get('finale_at') or ''))
        days = max(0, (ist_date(finale) - today_ist()).days) if finale else None
        submitted_dates = [ist_date(d) for d in regs.filter(submitted_at__isnull=False)
                           .values_list('submitted_at', flat=True)]
        per_day = []
        if submitted_dates:
            counts = {}
            for d in submitted_dates:
                counts[d] = counts.get(d, 0) + 1
            day, end = min(submitted_dates), max(max(submitted_dates), today_ist())
            while day <= end:
                per_day.append({'date': day.isoformat(), 'count': counts.get(day, 0)})
                day += timedelta(days=1)
        data = {
            'total': regs.count(),
            'submitted': regs.filter(submitted_at__isnull=False).count(),
            'paid': regs.filter(payment_status=PaymentStatus.SUCCESS).count(),
            'payment_pending': regs.filter(submitted_at__isnull=False, payment_status__in=[
                PaymentStatus.UNPAID, PaymentStatus.PENDING, PaymentStatus.OFFLINE_PENDING]).count(),
            'shortlisted': regs.filter(status=RegStatus.SHORTLISTED).count(),
            'revenue_paise': (revenue['total'] or 0) - (revenue['refunded'] or 0),
            'seats_left': max(0, settings_row.seat_limit - services.seats_used()),
            'days_to_finale': days,
            'per_day': per_day,
        }
        cache.set('admin_stats', data, 60)
        return Response(data)
