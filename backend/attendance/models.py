from django.conf import settings
from django.db import models

from api.models import BaseModel


class Attendance(BaseModel):
    session = models.ForeignKey('events.Session', on_delete=models.PROTECT, related_name='attendance')
    registration = models.ForeignKey('registrations.Registration', on_delete=models.PROTECT, related_name='attendance')
    present = models.BooleanField(default=False)
    marked_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
                                  related_name='+')

    class Meta:
        db_table = 'attendance'
        constraints = [
            models.UniqueConstraint(fields=['session', 'registration'], name='attendance_session_registration_uniq'),
        ]
