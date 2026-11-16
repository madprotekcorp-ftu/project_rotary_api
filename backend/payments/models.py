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
    OFFLINE = 'offline', 'Offline'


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
