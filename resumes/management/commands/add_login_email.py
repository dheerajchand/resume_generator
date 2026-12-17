"""Attach an extra verified login email to an existing user (idempotent).

    python manage.py add_login_email <username> <email>

Also makes sure the user's own ``email`` field has a verified, primary
allauth ``EmailAddress`` row. Addresses are passed as arguments so no personal
address lives in the repository.
"""

from allauth.account.models import EmailAddress
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
from django.core.validators import validate_email
from django.db import transaction


class Command(BaseCommand):
    help = "Attach an additional verified login email to an existing user."

    def add_arguments(self, parser):
        parser.add_argument('username')
        parser.add_argument('email')

    @transaction.atomic
    def handle(self, *args, **options):
        User = get_user_model()
        try:
            user = User.objects.get(**{User.USERNAME_FIELD: options['username']})
        except User.DoesNotExist:
            raise CommandError(f"No such user: {options['username']}")

        email = options['email'].strip()
        validate_email(email)

        if user.email:
            primary, created = EmailAddress.objects.get_or_create(
                user=user,
                email__iexact=user.email,
                defaults={'email': user.email, 'primary': True, 'verified': True},
            )
            if not created and not (primary.verified and primary.primary):
                primary.verified = True
                primary.primary = True
                primary.save()

        existing = EmailAddress.objects.filter(email__iexact=email).first()
        if existing and existing.user_id != user.pk:
            raise CommandError("That email is already attached to a different user.")
        if existing:
            if not existing.verified:
                existing.verified = True
                existing.save()
            self.stdout.write("Login email already attached; nothing to do.")
            return

        EmailAddress.objects.create(user=user, email=email, verified=True, primary=False)
        self.stdout.write(f"Attached login email to user {user.get_username()}.")
