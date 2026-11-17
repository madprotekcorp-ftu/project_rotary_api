"""python manage.py run_jobs [--loop]

Runs the scheduled jobs from the backend spec (section 11):
  * expire ticket holds (every minute)
  * retry WhatsApp / email deliveries whose back-off has passed (every minute)
  * re-check pending online payments (every 10 minutes, for 24 hours)
  * check requested refunds with the bank (every 10 minutes)

Run it every minute (Windows Task Scheduler, cron, or `--loop` in its own window). A Celery worker can
replace it later without changing the job functions.
"""

import time

from django.core.management.base import BaseCommand

from messaging.services import retry_due
from payments.services import check_refunds, recheck_pending
from tickets.services import expire_holds


class Command(BaseCommand):
    help = 'Run scheduled background jobs once (or keep running with --loop).'

    def add_arguments(self, parser):
        parser.add_argument('--loop', action='store_true', help='Repeat every 60 seconds')

    def handle(self, *args, loop=False, **options):
        tick = 0
        while True:
            expired = expire_holds()
            retried = retry_due()
            checked = recheck_pending() if tick % 10 == 0 else 0
            refunds = check_refunds() if tick % 10 == 0 else 0
            self.stdout.write(f'expired holds: {expired}, deliveries retried: {retried}, '
                              f'payments re-checked: {checked}, refunds completed: {refunds}')
            if not loop:
                break
            tick += 1
            time.sleep(60)
