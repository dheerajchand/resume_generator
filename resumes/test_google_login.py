"""Tests for Google sign-in: closed sign-up, verified-EmailAddress linking."""

from io import StringIO

from allauth.account.models import EmailAddress
from allauth.socialaccount.models import SocialAccount, SocialLogin
from django.contrib.auth import get_user_model
from django.contrib.messages.storage.fallback import FallbackStorage
from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import RequestFactory, TestCase, override_settings

from resumes.auth_adapters import (
    ClosedAccountAdapter,
    LinkedEmailSocialAccountAdapter,
)

User = get_user_model()

PRIMARY = 'owner@example.test'
GOOGLE = 'owner.google@example.test'

GOOGLE_ON = {
    'GOOGLE_CLIENT_ID': 'test-client-id',
    'GOOGLE_CLIENT_SECRET': 'test-client-secret',
    'SOCIALACCOUNT_PROVIDERS': {
        'google': {
            'APP': {
                'client_id': 'test-client-id',
                'secret': 'test-client-secret',
                'key': '',
            },
            'SCOPE': ['profile', 'email'],
        },
    },
}


def _request():
    request = RequestFactory().get('/')
    request.session = {}
    request._messages = FallbackStorage(request)
    request.user = None
    return request


def _google_login(email, verified=True):
    return SocialLogin(
        user=User(),
        account=SocialAccount(provider='google', uid='google-uid-1'),
        email_addresses=[EmailAddress(email=email, verified=verified, primary=True)],
    )


class LinkedEmailAdapterTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user('owner', email=PRIMARY, password='pw-12345-xyz')
        EmailAddress.objects.create(user=self.user, email=PRIMARY, primary=True, verified=True)
        EmailAddress.objects.create(user=self.user, email=GOOGLE, primary=False, verified=True)
        self.adapter = LinkedEmailSocialAccountAdapter()

    def test_verified_google_email_links_to_existing_user(self):
        login = _google_login(GOOGLE)
        self.adapter.pre_social_login(_request(), login)
        self.assertTrue(login.is_existing)
        self.assertEqual(login.user.pk, self.user.pk)
        self.assertTrue(SocialAccount.objects.filter(user=self.user, provider='google').exists())

    def test_match_is_case_insensitive(self):
        login = _google_login(GOOGLE.upper())
        self.adapter.pre_social_login(_request(), login)
        self.assertEqual(login.user.pk, self.user.pk)

    def test_unknown_email_is_not_linked(self):
        login = _google_login('stranger@example.test')
        self.adapter.pre_social_login(_request(), login)
        self.assertFalse(login.is_existing)
        self.assertFalse(SocialAccount.objects.exists())
        self.assertFalse(self.adapter.is_open_for_signup(_request(), login))

    def test_unverified_google_email_is_not_linked(self):
        login = _google_login(GOOGLE, verified=False)
        self.adapter.pre_social_login(_request(), login)
        self.assertFalse(login.is_existing)
        self.assertFalse(SocialAccount.objects.exists())

    def test_unverified_local_email_record_is_not_linked(self):
        EmailAddress.objects.filter(email=GOOGLE).update(verified=False)
        login = _google_login(GOOGLE)
        self.adapter.pre_social_login(_request(), login)
        self.assertFalse(login.is_existing)

    def test_inactive_user_is_not_linked(self):
        self.user.is_active = False
        self.user.save()
        login = _google_login(GOOGLE)
        self.adapter.pre_social_login(_request(), login)
        self.assertFalse(login.is_existing)

    def test_signup_closed_for_both_adapters(self):
        self.assertFalse(ClosedAccountAdapter().is_open_for_signup(_request()))
        self.assertFalse(
            self.adapter.is_open_for_signup(_request(), _google_login(GOOGLE))
        )


class LoginFlowTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user('owner', email=PRIMARY, password='pw-12345-xyz')

    def test_password_login_still_works(self):
        self.assertTrue(self.client.login(username='owner', password='pw-12345-xyz'))

    def test_password_reset_page_still_served_by_django_auth(self):
        response = self.client.get('/accounts/password_reset/')
        self.assertEqual(response.status_code, 200)

    def test_allauth_signup_is_closed(self):
        response = self.client.get('/accounts/signup/')
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'closed', status_code=200, msg_prefix='signup page')

    @override_settings(GOOGLE_CLIENT_ID='', GOOGLE_CLIENT_SECRET='')
    def test_admin_login_hides_google_button_when_unconfigured(self):
        response = self.client.get('/admin/login/')
        self.assertEqual(response.status_code, 200)
        self.assertNotContains(response, 'Sign in with Google')

    @override_settings(**GOOGLE_ON)
    def test_admin_login_shows_google_button_when_configured(self):
        response = self.client.get('/admin/login/')
        self.assertContains(response, 'Sign in with Google')

    @override_settings(**GOOGLE_ON)
    def test_google_login_post_redirects_to_google(self):
        response = self.client.post('/accounts/google/login/')
        self.assertEqual(response.status_code, 302)
        self.assertTrue(response['Location'].startswith('https://accounts.google.com/'))


class AddLoginEmailCommandTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user('owner', email=PRIMARY, password='pw-12345-xyz')

    def _run(self, *args):
        out = StringIO()
        call_command('add_login_email', *args, stdout=out)
        return out.getvalue()

    def test_attaches_verified_email_and_primary_record(self):
        self._run('owner', GOOGLE)
        extra = EmailAddress.objects.get(email=GOOGLE)
        self.assertTrue(extra.verified)
        self.assertFalse(extra.primary)
        primary = EmailAddress.objects.get(email=PRIMARY)
        self.assertTrue(primary.verified and primary.primary)
        self.assertEqual(extra.user_id, self.user.pk)

    def test_is_idempotent(self):
        self._run('owner', GOOGLE)
        self._run('owner', GOOGLE)
        self.assertEqual(EmailAddress.objects.filter(user=self.user).count(), 2)

    def test_refuses_email_owned_by_another_user(self):
        other = User.objects.create_user('other', email='other@example.test', password='pw-12345-xyz')
        EmailAddress.objects.create(user=other, email=GOOGLE, verified=True)
        with self.assertRaises(CommandError):
            self._run('owner', GOOGLE)

    def test_unknown_user_errors(self):
        with self.assertRaises(CommandError):
            self._run('nobody', GOOGLE)

    def test_user_email_field_is_unchanged(self):
        self._run('owner', GOOGLE)
        self.user.refresh_from_db()
        self.assertEqual(self.user.email, PRIMARY)
