from django.db import models

from api.models import BaseModel


class Channel(models.TextChoices):
    WHATSAPP = 'whatsapp', 'WhatsApp'
    EMAIL = 'email', 'Email'
    SMS = 'sms', 'SMS'


class MessageTemplate(models.Model):
    key = models.CharField(max_length=64, primary_key=True)
    channel = models.CharField(max_length=10, choices=Channel.choices, default=Channel.WHATSAPP)
    name = models.CharField(max_length=120)
    body = models.TextField()
    whatsapp_template_name = models.CharField(max_length=100, blank=True)
    variables = models.JSONField(default=list, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'message_templates'


class DeliveryStatus(models.TextChoices):
    QUEUED = 'queued', 'Queued'          # waiting to be sent (or waiting for a retry)
    SENT = 'sent', 'Sent'
    DELIVERED = 'delivered', 'Delivered'
    READ = 'read', 'Read'
    FAILED = 'failed', 'Failed'


class MessageLog(BaseModel):
    """One row per channel per send (spec "MessageDelivery")."""

    registration = models.ForeignKey(
        'registrations.Registration', null=True, blank=True, on_delete=models.SET_NULL, related_name='messages'
    )
    ticket_order = models.ForeignKey(
        'tickets.TicketOrder', null=True, blank=True, on_delete=models.SET_NULL, related_name='messages'
    )
    recipient_name = models.CharField(max_length=120, blank=True)
    channel = models.CharField(max_length=10, choices=Channel.choices)
    template_key = models.CharField(max_length=64)
    to = models.CharField(max_length=254)
    status = models.CharField(max_length=12, default=DeliveryStatus.QUEUED)
    provider_id = models.CharField(max_length=128, blank=True)
    error = models.TextField(blank=True)
    sent_at = models.DateTimeField(null=True, blank=True)
    # Automatic sends: "{source_type}:{source_id}:{template}:{channel}"; resends add a counter.
    idempotency_key = models.CharField(max_length=200, unique=True, null=True, blank=True)
    subject = models.CharField(max_length=200, blank=True)
    body = models.TextField(blank=True)
    attachment = models.CharField(max_length=20, blank=True)      # '', 'epass' or 'passes' (rebuilt on each try)
    attempts = models.PositiveSmallIntegerField(default=0)
    next_retry_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = 'message_log'
        indexes = [
            models.Index(fields=['registration', 'created_at'], name='msglog_reg_idx'),
            models.Index(fields=['provider_id'], name='msglog_provider_idx'),
            models.Index(fields=['status', 'next_retry_at'], name='msglog_retry_idx'),
        ]
