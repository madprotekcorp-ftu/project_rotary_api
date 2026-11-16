from django.conf import settings
from django.db import models

from api.models import BaseModel


class AuditLog(BaseModel):
    """Append-only record of every admin write."""

    actor_type = models.CharField(max_length=12, default='admin')
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name='+')
    actor_name = models.CharField(max_length=120, blank=True)
    actor_role = models.CharField(max_length=16, blank=True)
    action = models.CharField(max_length=64)
    entity = models.CharField(max_length=64)
    entity_id = models.CharField(max_length=64, blank=True)
    summary = models.CharField(max_length=255, blank=True)
    before = models.JSONField(null=True, blank=True)
    after = models.JSONField(null=True, blank=True)
    ip = models.CharField(max_length=45, blank=True)

    class Meta:
        db_table = 'audit_log'
        indexes = [
            models.Index(fields=['entity', 'entity_id'], name='audit_entity_idx'),
            models.Index(fields=['actor', 'created_at'], name='audit_actor_idx'),
            models.Index(fields=['action', 'created_at'], name='audit_action_idx'),
        ]
