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
from api.storage import signed_url
from api.utils import IST, ist_date, today_ist
from audit.services import record
from payments.models import PayStatus, Payment, Purpose
from payments.views import payment_out
from tickets.views import export_file

from . import services
from .epass import epass_pdf
from .models import AdminNote, FileKind, PaymentStatus, RegStatus, Registration, RegistrationFile
from .serializers import admin_file_out, file_out, note_out, registration_out, summary_out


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
        reg = services.submit(_my_registration(request), request)
        return Response(registration_out(Registration.objects.get(pk=reg.pk)))


class EpassView(APIView):
    """GET /me/epass.pdf (spec 5.3): available once the registration payment has succeeded."""

    permission_classes = [IsContestant]

    def get(self, request):
        reg = Registration.objects.filter(contestant=request.user).first()
        if reg is None or reg.payment_status != PaymentStatus.SUCCESS or not reg.qr_token:
            raise ApiError('forbidden', 'The e-pass is available once your payment is confirmed')
        response = HttpResponse(epass_pdf(reg), content_type='application/pdf')
        response['Content-Disposition'] = f'attachment; filename="e-pass-{reg.reg_no}.pdf"'
        return response


# ---------------------------------------------------------------- admin

SORTS = {'-submitted_at', 'submitted_at', 'full_name', '-full_name', 'reg_no', '-reg_no'}


def filtered_registrations(params):
    qs = Registration.objects.all()
    for name in ('status', 'payment_status'):
        if params.get(name):
            qs = qs.filter(**{name: params[name]})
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
                 'awards', 'instagram', 'intro', 'id_proof_type', 'payment_status', 'submitted_at']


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
    out['payments'] = [payment_out(p) for p in reg.payments.order_by('-created_at')]
    out['notes'] = [note_out(n) for n in reg.notes.select_related('admin').order_by('-created_at')]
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
    """GET /admin/stats (spec 7.8 A29): exactly total, submitted, contestant_revenue_paise, per_day."""

    permission_classes = [SA_A_V]

    def get(self, request):
        cached = cache.get('admin_stats')
        if cached:
            return Response(cached)
        regs = Registration.objects.all()
        # Spec 5.6: payments that succeeded (incl. later refunded) minus completed refunds.
        revenue = Payment.objects.filter(purpose=Purpose.REGISTRATION,
                                         status__in=[PayStatus.SUCCESS, PayStatus.REFUNDED]).aggregate(
            total=Sum('amount_paise'), refunded=Sum('refunded_paise'))
        submitted_dates = [ist_date(d) for d in regs.filter(submitted_at__isnull=False)
                           .values_list('submitted_at', flat=True)]
        data = {
            'total': regs.count(),
            'submitted': regs.exclude(status=RegStatus.DRAFT).count(),
            'contestant_revenue_paise': (revenue['total'] or 0) - (revenue['refunded'] or 0),
            'per_day': zero_filled_per_day(submitted_dates),
        }
        cache.set('admin_stats', data, 60)
        return Response(data)


def zero_filled_per_day(dates):
    """[{date, count}] from the first date to today (IST), including days with zero."""
    if not dates:
        return []
    counts = {}
    for d in dates:
        counts[d] = counts.get(d, 0) + 1
    out, day, end = [], min(dates), max(max(dates), today_ist())
    while day <= end:
        out.append({'date': day.isoformat(), 'count': counts.get(day, 0)})
        day += timedelta(days=1)
    return out
