import uuid

from django.contrib.auth.base_user import AbstractBaseUser, BaseUserManager
from django.contrib.auth.models import PermissionsMixin
from django.db import models

from api.models import BaseModel


class AdminRole(models.TextChoices):
    SUPER_ADMIN = 'super_admin', 'Super admin'
    ADMIN = 'admin', 'Admin'
    VIEWER = 'viewer', 'Viewer'
    CHECKIN = 'checkin', 'Check-in'


class AdminUserManager(BaseUserManager):
    use_in_migrations = True

    def create_user(self, email, name, role=AdminRole.ADMIN, password=None, **extra):
        if not email:
            raise ValueError('Email is required')
        user = self.model(email=self.normalize_email(email).lower(), name=name, role=role, **extra)
        user.set_password(password)
        user.save(using=self._db)
        return user

    def create_superuser(self, email, name, password=None, **extra):
        extra.setdefault('is_superuser', True)
        return self.create_user(email, name, role=AdminRole.SUPER_ADMIN, password=password, **extra)


class AdminUser(AbstractBaseUser, PermissionsMixin):
    """Dashboard user (table `admins`). Logs in with email + password."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    email = models.EmailField(max_length=254, unique=True)
    name = models.CharField(max_length=120)
    role = models.CharField(max_length=16, choices=AdminRole.choices, default=AdminRole.ADMIN)
    is_active = models.BooleanField(default=True)
    failed_login_count = models.PositiveSmallIntegerField(default=0)
    locked_until = models.DateTimeField(null=True, blank=True)
    must_change_password = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    objects = AdminUserManager()

    USERNAME_FIELD = 'email'
    EMAIL_FIELD = 'email'
    REQUIRED_FIELDS = ['name']

    class Meta:
        db_table = 'admins'
        constraints = [
            models.CheckConstraint(
                condition=models.Q(role__in=[r.value for r in AdminRole]), name='admins_role_valid'
            ),
        ]

    @property
    def is_staff(self):
        # Only super admins may use the Django admin site (/django-admin/).
        return self.is_active and self.role == AdminRole.SUPER_ADMIN

    def __str__(self):
        return f'{self.name} <{self.email}>'


class Contestant(BaseModel):
    """OTP account (one per mobile). Used by contestants and audience-pass buyers."""

    mobile = models.CharField(max_length=10, unique=True)
    last_login_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = 'contestants'

    # Lets DRF treat a contestant as an authenticated request.user.
    is_authenticated = True
    is_anonymous = False

    def __str__(self):
        return self.mobile


class OtpCode(BaseModel):
    mobile = models.CharField(max_length=10)
    code_hash = models.CharField(max_length=64)
    expires_at = models.DateTimeField()
    attempts = models.PositiveSmallIntegerField(default=0)
    consumed_at = models.DateTimeField(null=True, blank=True)
    ip = models.CharField(max_length=45, blank=True)

    class Meta:
        db_table = 'otp_codes'
        indexes = [models.Index(fields=['mobile', 'created_at'], name='otp_mobile_created_idx')]


class SubjectType(models.TextChoices):
    CONTESTANT = 'contestant', 'Contestant'
    ADMIN = 'admin', 'Admin'


class RefreshToken(BaseModel):
    """Opaque refresh token, stored only as a SHA-256 hash. Rotated on every refresh."""

    subject_type = models.CharField(max_length=12, choices=SubjectType.choices)
    subject_id = models.UUIDField()
    token_hash = models.CharField(max_length=64, unique=True)
    family_id = models.UUIDField(default=uuid.uuid4)
    replaced_by = models.ForeignKey('self', null=True, blank=True, on_delete=models.SET_NULL, related_name='+')
    expires_at = models.DateTimeField()
    revoked_at = models.DateTimeField(null=True, blank=True)
    last_used_ip = models.CharField(max_length=45, blank=True)
    user_agent = models.CharField(max_length=255, blank=True)

    class Meta:
        db_table = 'refresh_tokens'
        indexes = [
            models.Index(fields=['subject_type', 'subject_id'], name='rt_subject_idx'),
            models.Index(fields=['family_id'], name='rt_family_idx'),
        ]
