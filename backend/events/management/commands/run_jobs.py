"""python manage.py run_jobs [--loop]

Runs the scheduled jobs from the backend spec:
  * expire ticket holds (every minute)
  * re-check pending online payments (every 10 minutes, for 24 hours)

In production these run under Celery Beat (Redis pending); in development
this command can be run by hand or with --loop.
"""

import time

from django.core.management.base import BaseCommand

from payments.services import recheck_pending
from tickets.services import expire_holds


class Command(BaseCommand):
    help = 'Run scheduled background jobs once (or keep running with --loop).'

    def add_arguments(self, parser):
        parser.add_argument('--loop', action='store_true', help='Repeat every 60 seconds')

    def handle(self, *args, loop=False, **options):
        tick = 0
        while True:
            expired = expire_holds()
            checked = recheck_pending() if tick % 10 == 0 else 0
            self.stdout.write(f'expired holds: {expired}, payments re-checked: {checked}')
            if not loop:
                break
            tick += 1
            time.sleep(60)
