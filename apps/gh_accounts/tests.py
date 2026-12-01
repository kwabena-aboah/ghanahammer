from decimal import Decimal
from unittest.mock import patch

from django.db.utils import ProgrammingError
from django.test import TestCase
from django.urls import reverse

from apps.gh_accounts.models import PlatformIntegrationSettings, User


class PlatformIntegrationSettingsTests(TestCase):
    def setUp(self):
        self.staff = User.objects.create_user(
            username='integration-admin',
            email='integration-admin@example.com',
            password='test-password-123',
            is_staff=True,
        )

    def test_staff_settings_page_renders_integration_controls(self):
        self.client.force_login(self.staff)

        response = self.client.get(reverse('dashboard_settings'))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Commission rate (%)')
        self.assertContains(response, 'Cloudflare')
        self.assertContains(response, 'SendGrid API Key')

    @patch(
        'apps.gh_accounts.models.PlatformIntegrationSettings.get_solo',
        side_effect=ProgrammingError('relation does not exist'),
    )
    def test_staff_settings_page_handles_missing_integration_table(self, get_settings):
        self.client.force_login(self.staff)

        response = self.client.get(reverse('dashboard_settings'))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Apply the pending database migrations')
        self.assertNotContains(response, 'name="commission_percent"')

    def test_staff_can_store_encrypted_integration_credentials(self):
        self.client.force_login(self.staff)

        response = self.client.post(reverse('dashboard_settings'), {
            'action': 'integrations',
            'email_provider': 'sendgrid',
            'email_from_email': 'alerts@example.com',
            'commission_percent': '7.50',
            'email_api_key': 'SG-test-secret-value',
            'cloudflare_api_token': 'cf-test-secret-value',
        })

        self.assertRedirects(response, reverse('dashboard_settings'))
        integration = PlatformIntegrationSettings.objects.get(pk=1)
        self.assertEqual(integration.email_provider, 'sendgrid')
        self.assertEqual(integration.commission_percent, Decimal('7.50'))
        self.assertNotIn('SG-test-secret-value', integration.encrypted_credentials)
        self.assertNotIn('cf-test-secret-value', integration.encrypted_credentials)
        self.assertEqual(integration.get_credentials()['email_api_key'], 'SG-test-secret-value')

    def test_non_staff_cannot_update_platform_integrations(self):
        member = User.objects.create_user(
            username='integration-member',
            email='integration-member@example.com',
            password='test-password-123',
        )
        self.client.force_login(member)

        response = self.client.post(reverse('dashboard_settings'), {
            'action': 'integrations',
            'email_api_key': 'should-not-be-saved',
        })

        self.assertEqual(response.status_code, 403)
        self.assertFalse(PlatformIntegrationSettings.objects.exists())

    def test_staff_cannot_save_commission_above_one_hundred_percent(self):
        self.client.force_login(self.staff)
        integration_settings = PlatformIntegrationSettings.get_solo()
        original_rate = integration_settings.commission_percent

        response = self.client.post(reverse('dashboard_settings'), {
            'action': 'integrations',
            'commission_percent': '100.01',
        })

        self.assertRedirects(response, reverse('dashboard_settings'))
        integration_settings.refresh_from_db()
        self.assertEqual(integration_settings.commission_percent, original_rate)