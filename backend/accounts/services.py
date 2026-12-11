"""Contestant OTP login and admin password login."""

import hashlib
import hmac
import secrets
from datetime import timedelta

from django.conf import settings
from django.db import transaction

from api.exceptions import ApiError
from api.utils import client_ip, now
from messaging.providers import get_provider
from messaging.services import render

from . import tokens
from .models import AdminUser, Contestant, OtpCode, SubjectType


def _otp_hash(mobile: str, code: str) -> str:
    return hmac.new(settings.OTP_PEPPER.encode(), f'{mobile}:{code}'.encode(), hashlib.sha256).hexdigest()


def send_otp(mobile: str, request) -> int:
    """Create a fresh 6-digit code (earlier unused codes stop working) and send it by SMS."""
    code = f'{secrets.randbelow(10 ** 6):06d}'
    if settings.DEBUG and settings.DEV_FIXED_OTP:
        code = settings.DEV_FIXED_OTP           # development only: lets the frontend's browser tests log in
    with transaction.atomic():
        OtpCode.objects.filter(mobile=mobile, consumed_at__isnull=True, expires_at__gt=now()).update(expires_at=now())
        OtpCode.objects.create(
            mobile=mobile,
            code_hash=_otp_hash(mobile, code),
            expires_at=now() + timedelta(seconds=settings.OTP_TTL_SECONDS),
            ip=client_ip(request),
        )
    body = render('Your Mrs. Hosur 2027 login code is {{code}}. It expires in 5 minutes.', {'code': code})
    get_provider('sms').send(mobile, 'otp', body)
    return settings.OTP_RESEND_SECONDS


# TEMPORARY (client demo, Dec 2026): every mobile number logs in with this code, because no real SMS
# provider is connected yet. Remove DEMO_OTP and the demo block in verify_otp, and uncomment the
# ORIGINAL OTP CHECK, before going live.
DEMO_OTP = '123456'


def verify_otp(mobile: str, otp: str, request) -> dict:
    # ------------------------------------------------------------------ ORIGINAL OTP CHECK
    # Kept for later: restore this block (and delete the TEMPORARY DEMO block below) once a real SMS
    # provider sends the codes.
    #
    # # Errors are raised only after the transaction commits, so the attempt counter is kept.
    # error = None
    # contestant = None
    # with transaction.atomic():
    #     row = (
    #         OtpCode.objects.select_for_update()
    #         .filter(mobile=mobile, consumed_at__isnull=True)
    #         .order_by('-created_at')
    #         .first()
    #     )
    #     if row is None:
    #         error = ApiError('otp_invalid', 'Please request a new OTP')
    #     elif row.expires_at <= now():
    #         error = ApiError('otp_expired')
    #     elif row.attempts >= settings.OTP_MAX_ATTEMPTS:
    #         error = ApiError('otp_invalid', 'Too many wrong attempts. Please request a new OTP')
    #     elif not hmac.compare_digest(row.code_hash, _otp_hash(mobile, otp)):
    #         row.attempts += 1
    #         row.save(update_fields=['attempts', 'updated_at'])
    #         left = settings.OTP_MAX_ATTEMPTS - row.attempts
    #         message = 'The OTP is incorrect' if left > 0 else 'Too many wrong attempts. Please request a new OTP'
    #         error = ApiError('otp_invalid', message)
    #     else:
    #         row.consumed_at = now()
    #         row.save(update_fields=['consumed_at', 'updated_at'])
    #         contestant, _ = Contestant.objects.get_or_create(mobile=mobile)
    #         contestant.last_login_at = now()
    #         contestant.save(update_fields=['last_login_at', 'updated_at'])
    # if error:
    #     raise error
    # pair = tokens.issue_pair(SubjectType.CONTESTANT, contestant.id, request=request)
    # return {**pair, 'contestant': {'id': str(contestant.id), 'mobile': contestant.mobile}}
    # ------------------------------------------------------------------ end of ORIGINAL OTP CHECK

    # ------------------------------------------------------------------ TEMPORARY DEMO: only 123456
    if str(otp or '').strip() != DEMO_OTP:
        raise ApiError('otp_invalid', 'The OTP is incorrect')
    with transaction.atomic():
        # Codes sent earlier for this number stop working, as with a normal login.
        OtpCode.objects.filter(mobile=mobile, consumed_at__isnull=True).update(consumed_at=now())
        contestant, _ = Contestant.objects.get_or_create(mobile=mobile)
        contestant.last_login_at = now()
        contestant.save(update_fields=['last_login_at', 'updated_at'])
    pair = tokens.issue_pair(SubjectType.CONTESTANT, contestant.id, request=request)
    return {**pair, 'contestant': {'id': str(contestant.id), 'mobile': contestant.mobile}}
    # ------------------------------------------------------------------ end of TEMPORARY DEMO


def refresh(raw: str, subject_type: str, request) -> dict:
    row, new_raw = tokens.rotate(raw, subject_type, request)
    role = None
    if subject_type == SubjectType.ADMIN:
        admin = AdminUser.objects.filter(pk=row.subject_id, is_active=True).first()
        if admin is None:
            tokens.revoke(new_raw)
            raise ApiError('unauthorized')
        role = admin.role
    elif not Contestant.objects.filter(pk=row.subject_id).exists():
        raise ApiError('unauthorized')
    return {'access_token': tokens.issue_access(subject_type, row.subject_id, role), 'refresh_token': new_raw}


def admin_payload(admin: AdminUser) -> dict:
    return {'id': str(admin.id), 'name': admin.name, 'email': admin.email, 'role': admin.role}


def admin_login(email: str, password: str, request) -> dict:
    bad = ApiError('unauthorized', 'Incorrect email or password')
    error = None
    # Errors are raised only after the transaction commits, so the failure counter is kept.
    with transaction.atomic():
        admin = AdminUser.objects.select_for_update().filter(email=email.strip().lower()).first()
        if admin is None:
            error = bad
        elif admin.locked_until and admin.locked_until > now():
            minutes = max(1, int((admin.locked_until - now()).total_seconds() // 60) + 1)
            error = ApiError('rate_limited', f'Too many failed attempts. Try again in {minutes} minutes')
        elif not admin.check_password(password):
            admin.failed_login_count += 1
            if admin.failed_login_count >= settings.ADMIN_MAX_FAILED_LOGINS:
                admin.failed_login_count = 0
                admin.locked_until = now() + timedelta(minutes=settings.ADMIN_LOCK_MINUTES)
            admin.save(update_fields=['failed_login_count', 'locked_until', 'updated_at'])
            error = bad
        elif not admin.is_active:
            error = bad
        else:
            admin.failed_login_count = 0
            admin.locked_until = None
            admin.last_login = now()
            admin.save(update_fields=['failed_login_count', 'locked_until', 'last_login', 'updated_at'])
    if error:
        raise error
    pair = tokens.issue_pair(SubjectType.ADMIN, admin.id, role=admin.role, request=request)
    return {**pair, 'admin': admin_payload(admin)}
