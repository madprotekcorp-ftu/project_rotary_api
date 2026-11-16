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


class MessageLog(BaseModel):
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
    status = models.CharField(max_length=12, default='queued')
    provider_id = models.CharField(max_length=128, blank=True)
    error = models.TextField(blank=True)
    sent_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = 'message_log'
        indexes = [
            models.Index(fields=['registration', 'created_at'], name='msglog_reg_idx'),
            models.Index(fields=['provider_id'], name='msglog_provider_idx'),
        ]
