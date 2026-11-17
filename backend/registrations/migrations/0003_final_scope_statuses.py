"""Final scope (17 Nov 2026, spec section 12): the selection workflow and offline payment were removed.

* Registration statuses payment_verified / under_review / shortlisted / needs_changes / not_selected
  become "submitted"; the old value is recorded in status_history.
* Payment status offline_pending becomes pending.
Non-destructive: no columns or rows are deleted. Reversing leaves the data as it is.
"""

import uuid

from django.db import migrations
from django.utils import timezone

OLD_STATUSES = ['payment_verified', 'under_review', 'shortlisted', 'needs_changes', 'not_selected']


def forwards(apps, schema_editor):
    Registration = apps.get_model('registrations', 'Registration')
    StatusHistory = apps.get_model('registrations', 'StatusHistory')
    now = timezone.now()
    for reg in Registration.objects.filter(status__in=OLD_STATUSES):
        StatusHistory.objects.create(id=uuid.uuid4(), created_at=now, updated_at=now, registration=reg,
                                     from_status=reg.status, to_status='submitted',
                                     note='Migrated: selection workflow removed (17 Nov 2026)')
    Registration.objects.filter(status__in=OLD_STATUSES).update(status='submitted', updated_at=now)
    Registration.objects.filter(payment_status='offline_pending').update(payment_status='pending', updated_at=now)


class Migration(migrations.Migration):

    dependencies = [
        ('registrations', '0002_registration_pass_delivery_queued_at_and_more'),
    ]

    operations = [
        migrations.RunPython(forwards, migrations.RunPython.noop),
    ]
