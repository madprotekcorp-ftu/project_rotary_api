import uuid
from decimal import Decimal

from django.conf import settings
from django.db import models

from api.models import BaseModel

SETTINGS_ID = uuid.UUID('00000000-0000-0000-0000-000000000001')


class EventSettings(BaseModel):
    """Single row (table `settings`) edited by the super admin."""

    fee_paise = models.PositiveIntegerField(default=999900)
    gst_percent = models.DecimalField(max_digits=5, decimal_places=2, default=Decimal('0'))
    registration_deadline = models.DateTimeField(null=True, blank=True)
    seat_limit = models.PositiveIntegerField(default=100)
    waitlist_enabled = models.BooleanField(default=False)
    reg_no_prefix = models.CharField(max_length=16, default='RCA27')
    next_reg_seq = models.PositiveIntegerField(default=1)
    ticket_order_prefix = models.CharField(max_length=16, default='TKT27')
    next_ticket_order_seq = models.PositiveIntegerField(default=1)

    class Meta:
        db_table = 'settings'
        constraints = [models.CheckConstraint(condition=models.Q(id=SETTINGS_ID), name='settings_single_row')]

    @classmethod
    def load(cls, lock=False):
        qs = cls.objects.select_for_update() if lock else cls.objects
        obj = qs.filter(pk=SETTINGS_ID).first()
        if obj is None:
            obj, _ = cls.objects.get_or_create(pk=SETTINGS_ID)
            if lock:
                obj = cls.objects.select_for_update().get(pk=SETTINGS_ID)
        return obj


class Coupon(models.Model):
    code = models.CharField(max_length=32, primary_key=True)
    discount_paise = models.PositiveIntegerField(null=True, blank=True)
    discount_percent = models.DecimalField(max_digits=5, decimal_places=2, null=True, blank=True)
    max_uses = models.PositiveIntegerField(default=1)
    used = models.PositiveIntegerField(default=0)
    valid_until = models.DateTimeField(null=True, blank=True)
    # Internal: a coupon removed from settings after being used is deactivated, not deleted.
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'coupons'
        constraints = [
            models.CheckConstraint(
                condition=(
                    models.Q(discount_paise__isnull=False, discount_percent__isnull=True)
                    | models.Q(discount_paise__isnull=True, discount_percent__isnull=False)
                ),
                name='coupons_one_discount_kind',
            ),
        ]


class SessionMode(models.TextChoices):
    IN_PERSON = 'in_person', 'In person'
    ONLINE = 'online', 'Online'


class Session(BaseModel):
    """Grooming session. Numbers are assigned by the server (1, 2, 3 ...) and closed up on delete."""

    number = models.PositiveSmallIntegerField(unique=True)
    title = models.CharField(max_length=160)
    mode = models.CharField(max_length=10, choices=SessionMode.choices, default=SessionMode.IN_PERSON)
    starts_at = models.DateTimeField(null=True, blank=True)
    ends_at = models.DateTimeField(null=True, blank=True)
    venue = models.CharField(max_length=255, null=True, blank=True)
    meeting_link = models.CharField(max_length=500, null=True, blank=True)
    mentor = models.CharField(max_length=200, null=True, blank=True)
    is_published = models.BooleanField(default=False)
    updated_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
                                   related_name='+')

    class Meta:
        db_table = 'sessions'
        constraints = [
            models.CheckConstraint(condition=models.Q(number__gte=1), name='sessions_number_positive'),
        ]
        indexes = [models.Index(fields=['is_published', 'starts_at'], name='sessions_pub_idx')]
