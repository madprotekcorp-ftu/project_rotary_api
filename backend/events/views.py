import re
from decimal import Decimal, InvalidOperation

from django.db import transaction
from django.utils import timezone
from django.utils.dateparse import parse_datetime
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.permissions import SA_A, SA_ONLY
from api.exceptions import ApiError, validation_error
from api.validators import is_https_url
from audit.services import record
from messaging.services import registration_recipient, send
from registrations.models import RegStatus, Registration

from .models import Coupon, EventSettings, Session, SessionMode

PREFIX_RE = re.compile(r'^[A-Z0-9]{2,10}$')
COUPON_RE = re.compile(r'^[A-Z0-9]{3,20}$')


# ---------------------------------------------------------------- settings (super admin)

def coupon_out(c):
    return {'code': c.code, 'discount_percent': float(c.discount_percent) if c.discount_percent is not None else None,
            'discount_paise': c.discount_paise, 'max_uses': c.max_uses, 'used': c.used, 'valid_until': c.valid_until}


def settings_out(s):
    return {
        'fee_paise': s.fee_paise, 'gst_percent': float(s.gst_percent),
        'registration_deadline': s.registration_deadline, 'seat_limit': s.seat_limit,
        'waitlist_enabled': s.waitlist_enabled, 'reg_no_prefix': s.reg_no_prefix,
        'coupons': [coupon_out(c) for c in Coupon.objects.filter(is_active=True).order_by('code')],
    }


def _dt(value, name, errors):
    if value in (None, ''):
        return None
    parsed = parse_datetime(str(value))
    if parsed is None or parsed.tzinfo is None:
        errors[name] = 'Enter a date and time with a time zone offset'
    return parsed


class AdminSettingsView(APIView):
    permission_classes = [SA_ONLY]

    def get(self, request):
        return Response(settings_out(EventSettings.load()))

    def put(self, request):
        d = request.data
        errors = {}
        try:
            fee = int(d.get('fee_paise'))
            if fee <= 0:
                raise ValueError
        except (TypeError, ValueError):
            errors['fee_paise'] = 'Enter a fee greater than 0'
            fee = None
        try:
            gst = Decimal(str(d.get('gst_percent')))
            if not Decimal('0') <= gst <= Decimal('28'):
                raise InvalidOperation
        except (InvalidOperation, ValueError):
            errors['gst_percent'] = 'Enter GST between 0 and 28'
            gst = None
        try:
            seats = int(d.get('seat_limit'))
            if seats < 1:
                raise ValueError
        except (TypeError, ValueError):
            errors['seat_limit'] = 'Enter at least 1 seat'
            seats = None
        deadline = _dt(d.get('registration_deadline'), 'registration_deadline', errors)
        waitlist = d.get('waitlist_enabled')
        if not isinstance(waitlist, bool):
            errors['waitlist_enabled'] = 'Must be true or false'
        prefix = str(d.get('reg_no_prefix', ''))
        if not PREFIX_RE.match(prefix):
            errors['reg_no_prefix'] = 'Use 2-10 capital letters or digits'
        coupons = d.get('coupons') or []
        clean_coupons = []
        if not isinstance(coupons, list):
            errors['coupons'] = 'Must be a list'
            coupons = []
        seen = set()
        for i, c in enumerate(coupons):
            code = str(c.get('code', '')).strip().upper()
            percent, paise = c.get('discount_percent'), c.get('discount_paise')
            if not COUPON_RE.match(code) or code in seen:
                errors[f'coupons.{i}.code'] = 'Use 3-20 capital letters or digits (unique)'
            seen.add(code)
            if (percent is None) == (paise is None):
                errors[f'coupons.{i}.discount_percent'] = 'Give either a percentage or an amount'
            elif percent is not None and not (0 < float(percent) <= 100):
                errors[f'coupons.{i}.discount_percent'] = 'Enter 1 to 100'
            elif paise is not None and not (isinstance(paise, int) and paise > 0):
                errors[f'coupons.{i}.discount_paise'] = 'Enter an amount in paise'
            try:
                max_uses = int(c.get('max_uses'))
                if max_uses < 1:
                    raise ValueError
            except (TypeError, ValueError):
                errors[f'coupons.{i}.max_uses'] = 'Enter at least 1'
                max_uses = 1
            valid_until = _dt(c.get('valid_until'), f'coupons.{i}.valid_until', errors)
            clean_coupons.append((code, percent, paise, max_uses, valid_until))
        if errors:
            raise validation_error(errors)
        with transaction.atomic():
            s = EventSettings.load(lock=True)
            before = settings_out(s)
            s.fee_paise, s.gst_percent, s.seat_limit = fee, gst, seats
            s.registration_deadline, s.waitlist_enabled, s.reg_no_prefix = deadline, waitlist, prefix
            s.save()
            keep = set()
            for code, percent, paise, max_uses, valid_until in clean_coupons:
                keep.add(code)
                # `used` is never taken from the request.
                Coupon.objects.update_or_create(code=code, defaults={
                    'discount_percent': Decimal(str(percent)) if percent is not None else None,
                    'discount_paise': paise, 'max_uses': max_uses, 'valid_until': valid_until, 'is_active': True})
            removed = Coupon.objects.exclude(code__in=keep).filter(is_active=True)
            removed.filter(used=0).delete()
            removed.update(is_active=False)
            after = settings_out(s)
            record(request, 'settings.update', 'settings', s.id, 'Updated event settings', before=before, after=after)
        return Response(after)


# ---------------------------------------------------------------- sessions

def session_out(s, present_ids=None):
    out = {'id': str(s.id), 'number': s.number, 'title': s.title, 'starts_at': s.starts_at, 'ends_at': s.ends_at,
           'mode': s.mode, 'venue': s.venue, 'meeting_link': s.meeting_link, 'mentor': s.mentor,
           'is_published': s.is_published}
    if present_ids is not None:
        out['present_registration_ids'] = present_ids
    return out


def _present_ids(session):
    return [str(rid) for rid in session.attendance.filter(present=True).values_list('registration_id', flat=True)]


def _session_fields(d):
    errors = {}
    title = str(d.get('title', '')).strip()
    if not title or len(title) > 160:
        errors['title'] = 'Enter a title (up to 160 characters)'
    mode = d.get('mode')
    if mode not in SessionMode.values:
        errors['mode'] = 'Choose in person or online'
    starts, ends = _dt(d.get('starts_at'), 'starts_at', errors), _dt(d.get('ends_at'), 'ends_at', errors)
    if starts and ends and ends <= starts:
        errors['ends_at'] = 'The end time must be after the start time'
    venue = (str(d.get('venue') or '').strip() or None)
    link = (str(d.get('meeting_link') or '').strip() or None)
    if mode == SessionMode.ONLINE:
        venue = None
        if link and not is_https_url(link):
            errors['meeting_link'] = 'Joining links must start with https://'
    else:
        link = None
    is_published = d.get('is_published', False)
    if not isinstance(is_published, bool):
        errors['is_published'] = 'Must be true or false'
    if errors:
        raise validation_error(errors)
    return {'title': title, 'mode': mode, 'starts_at': starts, 'ends_at': ends, 'venue': venue,
            'meeting_link': link, 'mentor': (str(d.get('mentor') or '').strip() or None),
            'is_published': is_published}


class AdminSessionsView(APIView):
    permission_classes = [SA_A]

    def get(self, request):
        return Response([session_out(s, _present_ids(s)) for s in Session.objects.order_by('number')])

    def post(self, request):
        fields = _session_fields(request.data)
        with transaction.atomic():
            EventSettings.load(lock=True)       # serialises session numbering
            used = set(Session.objects.values_list('number', flat=True))
            free = [n for n in (1, 2, 3, 4) if n not in used]
            if not free:
                raise ApiError('conflict', 'There can be at most four sessions')
            session = Session.objects.create(number=free[0], updated_by=request.user, **fields)
            record(request, 'session.create', 'session', session.id, f'Created session {session.number}',
                   after=session_out(session))
        return Response(session_out(session, []), status=201)


class AdminSessionDetailView(APIView):
    permission_classes = [SA_A]

    def _get(self, id):
        session = Session.objects.filter(pk=id).first()
        if session is None:
            raise ApiError('not_found')
        return session

    def put(self, request, id):
        session = self._get(id)
        before = session_out(session)
        for key, value in _session_fields(request.data).items():
            setattr(session, key, value)
        session.updated_by = request.user
        session.save()
        record(request, 'session.update', 'session', session.id, f'Updated session {session.number}',
               before=before, after=session_out(session))
        return Response(session_out(session, _present_ids(session)))

    def delete(self, request, id):
        session = self._get(id)
        if session.attendance.exists():
            raise ApiError('conflict', 'This session has attendance records and cannot be deleted')
        record(request, 'session.delete', 'session', session.id, f'Deleted session {session.number}',
               before=session_out(session))
        session.delete()
        return Response(status=204)


class AdminSessionNotifyView(APIView):
    permission_classes = [SA_A]

    def post(self, request, id):
        session = Session.objects.filter(pk=id).first()
        if session is None:
            raise ApiError('not_found')
        channels = [c for c in (request.data.get('channels') or []) if c in ('whatsapp', 'email', 'sms')]
        if not channels:
            raise validation_error({'channels': 'Choose at least one channel'})
        when = (timezone.localtime(session.starts_at).strftime('%d %b %Y, %I:%M %p')
                if session.starts_at else 'a date to be announced')
        where = session.venue or ('Online' if session.mode == SessionMode.ONLINE else '')
        queued = 0
        # Audience: shortlisted contestants (assumption A-26).
        for reg in Registration.objects.filter(status=RegStatus.SHORTLISTED):
            queued += send('session_update', channels, registration_recipient(reg),
                           {'session': session.title, 'when': when, 'where': where}, registration=reg)
        record(request, 'session.notify', 'session', session.id, f'Notified about session {session.number}',
               after={'channels': channels, 'queued': queued})
        return Response({'queued': queued})
