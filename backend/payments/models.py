from django.conf import settings
from django.db import models

from api.models import BaseModel


class Purpose(models.TextChoices):
    REGISTRATION = 'registration', 'Registration'
    TICKET_ORDER = 'ticket_order', 'Ticket order'


class PayStatus(models.TextChoices):
    CREATED = 'created', 'Created'      # row exists, nothing sent to the bank yet
    PENDING = 'pending', 'Pending'      # sent to the bank / awaiting offline verification
    SUCCESS = 'success', 'Success'
    FAILED = 'failed', 'Failed'
    REFUNDED = 'refunded', 'Refunded'   # fully refunded


class PayMode(models.TextChoices):
    ONLINE = 'online', 'Online'
    OFFLINE = 'offline', 'Offline'      # legacy rows only (offline payment removed 17 Nov 2026)


FINAL_STATES = {PayStatus.SUCCESS, PayStatus.FAILED, PayStatus.REFUNDED}


class Payment(BaseModel):
    """One gateway integration for registrations and ticket orders.

    A payment belongs to exactly one of a registration or a ticket order,
    matching `purpose` (design rule DC-03, enforced by a CHECK constraint).
    """

    purpose = models.CharField(max_length=16, choices=Purpose.choices)
    registration = models.ForeignKey('registrations.Registration', null=True, blank=True,
                                     on_delete=models.PROTECT, related_name='payments')
    ticket_order = models.ForeignKey('tickets.TicketOrder', null=True, blank=True,
                                     on_delete=models.PROTECT, related_name='payments')
    order_id = models.CharField(max_length=64, unique=True, null=True, blank=True)
    gateway = models.CharField(max_length=32, blank=True)
    mode = models.CharField(max_length=8, choices=PayMode.choices, default=PayMode.ONLINE)
    amount_paise = models.PositiveIntegerField()
    gst_paise = models.PositiveIntegerField(default=0)
    status = models.CharField(max_length=10, choices=PayStatus.choices, default=PayStatus.CREATED)
    bank_txn_id = models.CharField(max_length=100, unique=True, null=True, blank=True)
    raw_callback = models.JSONField(null=True, blank=True)
    gateway_data = models.JSONField(default=dict, blank=True)
    paid_at = models.DateTimeField(null=True, blank=True)
    refunded_paise = models.PositiveIntegerField(default=0)
    verified_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
                                    related_name='+')
    note = models.TextField(blank=True)

    class Meta:
        db_table = 'payments'
        indexes = [models.Index(fields=['status', 'created_at'], name='payment_status_idx')]
        constraints = [
            models.CheckConstraint(
                condition=(
                    models.Q(purpose='registration', registration__isnull=False, ticket_order__isnull=True)
                    | models.Q(purpose='ticket_order', registration__isnull=True, ticket_order__isnull=False)
                ),
                name='payment_exactly_one_owner',
            ),
            models.CheckConstraint(condition=models.Q(refunded_paise__lte=models.F('amount_paise')),
                                   name='payment_refund_not_above_amount'),
        ]


class RefundStatus(models.TextChoices):
    REQUESTED = 'requested', 'Requested'     # accepted by the bank, money not yet returned
    COMPLETED = 'completed', 'Completed'
    FAILED = 'failed', 'Failed'


class Refund(BaseModel):
    """A refund request. Only completed refunds count in Payment.refunded_paise and in revenue."""

    payment = models.ForeignKey(Payment, on_delete=models.PROTECT, related_name='refunds')
    amount_paise = models.PositiveIntegerField()
    reason = models.TextField()
    admin = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
                              related_name='+')
    merchant_refund_id = models.CharField(max_length=40, unique=True)
    gateway_refund_id = models.CharField(max_length=100, blank=True)
    status = models.CharField(max_length=10, choices=RefundStatus.choices, default=RefundStatus.REQUESTED)
    completed_at = models.DateTimeField(null=True, blank=True)
    error = models.TextField(blank=True)

    class Meta:
        db_table = 'refunds'
        indexes = [models.Index(fields=['status', 'created_at'], name='refund_status_idx')]


class GatewayCallback(BaseModel):
    """Every bank callback / browser return, stored for idempotency checks and debugging."""

    gateway = models.CharField(max_length=32)
    kind = models.CharField(max_length=10)                 # 'callback' (server to server) or 'return' (browser)
    payment = models.ForeignKey(Payment, null=True, blank=True, on_delete=models.SET_NULL, related_name='callbacks')
    order_id = models.CharField(max_length=64, blank=True)
    raw_body = models.TextField(blank=True)
    headers = models.JSONField(default=dict, blank=True)
    signature_valid = models.BooleanField(default=False)
    processed_at = models.DateTimeField(null=True, blank=True)
    error = models.CharField(max_length=200, blank=True)

    class Meta:
        db_table = 'gateway_callbacks'
        indexes = [models.Index(fields=['order_id', 'created_at'], name='callback_order_idx')]
