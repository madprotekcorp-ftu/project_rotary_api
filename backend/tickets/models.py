from django.conf import settings
from django.db import models

from api.models import BaseModel

CATEGORY_NAMES = ['VIP', 'Platinum', 'Gold', 'Bronze']


class TicketCategory(BaseModel):
    """Exactly four categories (VIP, Platinum, Gold, Bronze). Admins edit them; no add/delete."""

    name = models.CharField(max_length=16, unique=True)
    description = models.TextField(blank=True)
    price_paise = models.PositiveIntegerField(default=0)
    capacity = models.PositiveIntegerField(default=0)
    max_per_order = models.PositiveSmallIntegerField(default=1)
    sale_starts_at = models.DateTimeField(null=True, blank=True)
    sale_ends_at = models.DateTimeField(null=True, blank=True)
    sort_order = models.PositiveSmallIntegerField(default=0)
    is_active = models.BooleanField(default=False)

    class Meta:
        db_table = 'ticket_categories'
        ordering = ['sort_order']


class OrderStatus(models.TextChoices):
    PENDING = 'pending', 'Pending'
    PAID = 'paid', 'Paid'
    FAILED = 'failed', 'Failed'
    EXPIRED = 'expired', 'Expired'
    REFUNDED = 'refunded', 'Refunded'
    CANCELLED = 'cancelled', 'Cancelled'


class TicketOrder(BaseModel):
    order_no = models.CharField(max_length=20, unique=True)
    contestant = models.ForeignKey('accounts.Contestant', null=True, blank=True, on_delete=models.PROTECT,
                                   related_name='ticket_orders')
    category = models.ForeignKey(TicketCategory, on_delete=models.PROTECT, related_name='orders')
    quantity = models.PositiveSmallIntegerField()
    unit_price_paise = models.PositiveIntegerField()
    amount_paise = models.PositiveIntegerField()
    buyer_name = models.CharField(max_length=120)
    buyer_mobile = models.CharField(max_length=10)
    buyer_email = models.CharField(max_length=254, blank=True)
    status = models.CharField(max_length=10, choices=OrderStatus.choices, default=OrderStatus.PENDING)
    coupon = models.ForeignKey('events.Coupon', null=True, blank=True, on_delete=models.SET_NULL, related_name='+')
    coupon_code = models.CharField(max_length=32, blank=True)
    is_complimentary = models.BooleanField(default=False)   # historical rows only (complimentary passes removed)
    issued_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
                                  related_name='+')
    note = models.TextField(null=True, blank=True)
    expires_at = models.DateTimeField(null=True, blank=True)
    paid_at = models.DateTimeField(null=True, blank=True)
    pass_delivery_queued_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = 'ticket_orders'
        indexes = [
            models.Index(fields=['category', 'status', 'expires_at'], name='order_capacity_idx'),
            models.Index(fields=['contestant', 'created_at'], name='order_buyer_idx'),
        ]


class TicketStatus(models.TextChoices):
    VALID = 'valid', 'Valid'
    USED = 'used', 'Used'
    CANCELLED = 'cancelled', 'Cancelled'


class Ticket(BaseModel):
    order = models.ForeignKey(TicketOrder, on_delete=models.PROTECT, related_name='tickets')
    category = models.ForeignKey(TicketCategory, on_delete=models.PROTECT, related_name='tickets')
    code = models.CharField(max_length=64, unique=True)
    status = models.CharField(max_length=10, choices=TicketStatus.choices, default=TicketStatus.VALID)
    checked_in_at = models.DateTimeField(null=True, blank=True)
    checked_in_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
                                      related_name='+')
    cancel_reason = models.TextField(blank=True)

    class Meta:
        db_table = 'tickets'
        indexes = [models.Index(fields=['category', 'status'], name='ticket_cat_status_idx')]
