from django.conf import settings


def google_login(request):
    """Expose whether Google sign-in is configured so templates can hide the button."""
    return {
        'google_login_enabled': bool(
            getattr(settings, 'GOOGLE_CLIENT_ID', '')
            and getattr(settings, 'GOOGLE_CLIENT_SECRET', '')
        ),
    }
