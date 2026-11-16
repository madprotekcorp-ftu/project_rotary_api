"""python manage.py create_admin --name "..." --email ... --role super_admin

Prints a one-time password once. The admin is asked to change it (must_change_password).
"""

import secrets

from django.core.management.base import BaseCommand, CommandError

from accounts.models import AdminRole, AdminUser


class Command(BaseCommand):
    help = 'Create an admin user and print a one-time password.'

    def add_arguments(self, parser):
        parser.add_argument('--name', required=True)
        parser.add_argument('--email', required=True)
        parser.add_argument('--role', default=AdminRole.SUPER_ADMIN, choices=[r.value for r in AdminRole])

    def handle(self, *args, name, email, role, **options):
        email = email.strip().lower()
        if AdminUser.objects.filter(email=email).exists():
            raise CommandError(f'An admin with email {email} already exists')
        password = secrets.token_urlsafe(12)
        AdminUser.objects.create_user(email=email, name=name, role=role, password=password,
                                      must_change_password=True, is_superuser=(role == AdminRole.SUPER_ADMIN))
        self.stdout.write(self.style.SUCCESS(f'Created {role} {email}'))
        self.stdout.write(f'One-time password (shown once): {password}')
