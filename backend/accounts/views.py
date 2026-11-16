from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import transaction
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from api.exceptions import ApiError, validation_error
from api.throttles import OTP_SEND_THROTTLES, AdminLoginIp, OtpVerifyIp
from api.validators import is_email, is_mobile
from audit.services import record

from . import services, tokens
from .models import AdminRole, AdminUser, SubjectType
from .permissions import SA_ONLY, IsAnyAdmin


def _mobile(data, field='mobile'):
    value = str(data.get(field, '')).strip()
    if not is_mobile(value):
        raise validation_error({field: 'Enter a valid 10-digit mobile number'})
    return value


# ---------------------------------------------------------------- contestant auth

class OtpSendView(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []
    throttle_classes = OTP_SEND_THROTTLES

    def post(self, request):
        mobile = _mobile(request.data)
        wait = services.send_otp(mobile, request)
        return Response({'sent': True, 'resend_after_seconds': wait})


class OtpVerifyView(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []
    throttle_classes = [OtpVerifyIp]

    def post(self, request):
        mobile = _mobile(request.data)
        otp = str(request.data.get('otp', '')).strip()
        if not (len(otp) == 6 and otp.isdigit()):
            raise validation_error({'otp': 'Enter the 6-digit OTP'})
        return Response(services.verify_otp(mobile, otp, request))


class ContestantRefreshView(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []

    def post(self, request):
        return Response(services.refresh(str(request.data.get('refresh_token', '')), SubjectType.CONTESTANT, request))


class ContestantLogoutView(APIView):
    # The refresh token in the body is the credential; an expired access token must not block logout.
    permission_classes = [AllowAny]
    authentication_classes = []

    def post(self, request):
        tokens.revoke(str(request.data.get('refresh_token', '')), SubjectType.CONTESTANT)
        return Response(status=204)


# ---------------------------------------------------------------- admin auth

class AdminLoginView(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []
    throttle_classes = [AdminLoginIp]

    def post(self, request):
        email = str(request.data.get('email', '')).strip()
        password = str(request.data.get('password', ''))
        fields = {}
        if not is_email(email):
            fields['email'] = 'Enter a valid email'
        if not password:
            fields['password'] = 'Enter your password'
        if fields:
            raise validation_error(fields)
        return Response(services.admin_login(email, password, request))


class AdminRefreshView(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []

    def post(self, request):
        return Response(services.refresh(str(request.data.get('refresh_token', '')), SubjectType.ADMIN, request))


class AdminLogoutView(APIView):
    """P1: revoke the admin refresh token. No access token needed (called after local tokens are cleared)."""

    permission_classes = [AllowAny]
    authentication_classes = []

    def post(self, request):
        tokens.revoke(str(request.data.get('refresh_token', '')), SubjectType.ADMIN)
        return Response(status=204)


def serialize_admin(admin):
    return {
        'id': str(admin.id),
        'name': admin.name,
        'email': admin.email,
        'role': admin.role,
        'is_active': admin.is_active,
        'last_login_at': admin.last_login,
    }


class AdminMeView(APIView):
    permission_classes = [IsAnyAdmin]

    def get(self, request):
        return Response(serialize_admin(request.user))


class AdminChangePasswordView(APIView):
    permission_classes = [IsAnyAdmin]

    def post(self, request):
        admin = request.user
        current = str(request.data.get('current_password', ''))
        new = str(request.data.get('new_password', ''))
        if not admin.check_password(current):
            raise validation_error({'current_password': 'Your current password is incorrect'})
        try:
            validate_password(new, admin)
        except DjangoValidationError as exc:
            raise validation_error({'new_password': exc.messages[0]})
        with transaction.atomic():
            admin.set_password(new)
            admin.must_change_password = False
            admin.save(update_fields=['password', 'must_change_password', 'updated_at'])
            # Other sessions end; this one continues until its access token expires.
            tokens.revoke_all(SubjectType.ADMIN, admin.id)
            record(request, 'user.password_change', 'admin', admin.id, f'{admin.name} changed their password')
        return Response(status=204)


# ---------------------------------------------------------------- admin users (super admin)

ROLES = [r.value for r in AdminRole]


class AdminUsersView(APIView):
    permission_classes = [SA_ONLY]

    def get(self, request):
        return Response([serialize_admin(a) for a in AdminUser.objects.order_by('name')])

    def post(self, request):
        data = request.data
        name = str(data.get('name', '')).strip()
        email = str(data.get('email', '')).strip().lower()
        role = str(data.get('role', ''))
        password = str(data.get('password', ''))
        fields = {}
        if not (2 <= len(name) <= 120):
            fields['name'] = 'Enter a name (2-120 characters)'
        if not is_email(email):
            fields['email'] = 'Enter a valid email'
        elif AdminUser.objects.filter(email=email).exists():
            fields['email'] = 'An admin with this email already exists'
        if role not in ROLES:
            fields['role'] = 'Choose a valid role'
        if not fields:
            try:
                validate_password(password)
            except DjangoValidationError as exc:
                fields['password'] = exc.messages[0]
        if fields:
            raise validation_error(fields)
        with transaction.atomic():
            admin = AdminUser.objects.create_user(email=email, name=name, role=role, password=password,
                                                  must_change_password=True)
            record(request, 'user.create', 'admin', admin.id, f'Added {name} as {role}',
                   after={'name': name, 'email': email, 'role': role})
        return Response(serialize_admin(admin), status=201)


class AdminUserDetailView(APIView):
    permission_classes = [SA_ONLY]

    def patch(self, request, id):
        admin = AdminUser.objects.filter(pk=id).first()
        if admin is None:
            raise ApiError('not_found')
        if admin.pk == request.user.pk:
            raise ApiError('conflict', 'You cannot change your own role or status')
        before = {'role': admin.role, 'is_active': admin.is_active}
        changed = []
        if 'role' in request.data:
            role = str(request.data['role'])
            if role not in ROLES:
                raise validation_error({'role': 'Choose a valid role'})
            admin.role = role
            changed.append('role')
        if 'is_active' in request.data:
            value = request.data['is_active']
            if not isinstance(value, bool):
                raise validation_error({'is_active': 'Must be true or false'})
            admin.is_active = value
            changed.append('is_active')
        if not changed:
            raise validation_error({'role': 'Send role or is_active'})
        with transaction.atomic():
            admin.save(update_fields=changed + ['updated_at'])
            if not admin.is_active or 'role' in changed:
                tokens.revoke_all(SubjectType.ADMIN, admin.id)
            record(request, 'user.update', 'admin', admin.id, f'Updated {admin.name}',
                   before=before, after={'role': admin.role, 'is_active': admin.is_active})
        return Response(serialize_admin(admin))
