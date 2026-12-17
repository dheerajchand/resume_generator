"""django-allauth adapters for a closed, single-user site.

Sign-up is disabled everywhere. A Google identity may only log in if its
*verified* email matches a *verified* allauth ``EmailAddress`` row that belongs
to an active user. That lets one user own several login emails (for example a
primary address used for password-reset mail plus a Google account address)
without storing any address in source control.
"""

from allauth.account.adapter import DefaultAccountAdapter
from allauth.account.models import EmailAddress
from allauth.socialaccount.adapter import DefaultSocialAccountAdapter


class ClosedAccountAdapter(DefaultAccountAdapter):
    """Never allow self-service account creation."""

    def is_open_for_signup(self, request):
        return False


class LinkedEmailSocialAccountAdapter(DefaultSocialAccountAdapter):
    """Link a Google login to an existing user via a verified EmailAddress."""

    def is_open_for_signup(self, request, sociallogin):
        return False

    def pre_social_login(self, request, sociallogin):
        if sociallogin.is_existing:
            return
        if sociallogin.account.provider != 'google':
            return
        for candidate in sociallogin.email_addresses:
            if not candidate.verified:
                continue
            match = (
                EmailAddress.objects.filter(
                    email__iexact=candidate.email,
                    verified=True,
                    user__is_active=True,
                )
                .select_related('user')
                .first()
            )
            if match is not None:
                sociallogin.connect(request, match.user)
                return
        # No match: fall through. With sign-up closed, allauth shows the
        # "sign up closed" page and nothing is created.
