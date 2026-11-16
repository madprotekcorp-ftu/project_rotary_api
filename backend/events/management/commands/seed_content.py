"""python manage.py seed_content  (idempotent)

Creates the settings row (fee 999900, prefix RCA27), the four ticket categories
(inactive, capacity 0) and the message templates. Content sections are left
empty for the club to publish from the admin screens.
"""

from django.core.management.base import BaseCommand

from events.models import EventSettings
from messaging.services import seed_templates
from tickets.services import seed_categories


class Command(BaseCommand):
    help = 'Seed the settings row, ticket categories and message templates (safe to re-run).'

    def handle(self, *args, **options):
        EventSettings.load()
        seed_categories()
        seed_templates()
        self.stdout.write(self.style.SUCCESS('Seeded settings, ticket categories and message templates.'))
