from decimal import Decimal
from unittest.mock import patch

from django.conf import settings
from django.db.utils import ProgrammingError
from django.test import TestCase, override_settings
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
        self.assertContains(response, 'Paystack API')
        self.assertContains(response, 'WhatsApp Business API')
        self.assertContains(response, 'Failed attempts before lockout')
        self.assertContains(response, 'High-value KYC threshold (GHS)')
        self.assertContains(response, 'Activate scheduled auctions (seconds)')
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

    def test_staff_can_configure_runtime_and_integration_settings(self):
        self.client.force_login(self.staff)

        response = self.client.post(reverse('dashboard_settings'), {
            'action': 'integrations',
            'commission_percent': '6.25',
            'auction_sniper_extension_minutes': '8',
            'auction_sniper_threshold_minutes': '4',
            'auction_max_images_per_listing': '12',
            'auction_featured_listing_price_ghs': '75.00',
            'escrow_release_days': '10',
            'kyc_required_for_high_value': 'False',
            'kyc_high_value_threshold_ghs': '7500.00',
            'axes_failure_limit': '9',
            'axes_cooloff_time_hours': '2',
            'celery_timezone': 'UTC',
            'celery_close_expired_interval_seconds': '90',
            'celery_activate_scheduled_interval_seconds': '90',
            'celery_activate_vip_previews_interval_seconds': '90',
            'celery_process_auto_bids_interval_seconds': '45',
            'celery_ending_soon_interval_seconds': '300',
            'celery_refresh_analytics_interval_seconds': '7200',
            'celery_release_escrow_interval_seconds': '1800',
            'paystack_public_key': 'pk-live-dashboard',
            'paystack_secret_key': 'sk-live-dashboard-secret',
            'whatsapp_api_token': 'wa-dashboard-secret',
            'whatsapp_phone_number_id': 'wa-phone-id',
            'whatsapp_business_account_id': 'wa-account-id',
        })

        self.assertRedirects(response, reverse('dashboard_settings'))
        integration = PlatformIntegrationSettings.objects.get(pk=1)
        self.assertEqual(
            integration.commission_percent,
            Decimal('6.25'),
            msg=f'Admin feedback: {[str(message) for message in response.wsgi_request._messages]}',
        )
        self.assertEqual(integration.escrow_release_days, 10)
        self.assertEqual(integration.axes_failure_limit, 9)
        self.assertFalse(integration.kyc_required_for_high_value)
        self.assertEqual(integration.celery_timezone, 'UTC')
        runtime = PlatformIntegrationSettings.get_runtime_configuration()
        self.assertEqual(runtime['auction_max_images_per_listing'], 12)
        self.assertEqual(runtime['celery_process_auto_bids_interval_seconds'], 45)
        self.assertEqual(runtime['paystack_public_key'], 'pk-live-dashboard')
        self.assertEqual(runtime['whatsapp_phone_number_id'], 'wa-phone-id')
        self.assertNotIn('sk-live-dashboard-secret', integration.encrypted_credentials)
        self.assertNotIn('wa-dashboard-secret', integration.encrypted_credentials)

    def test_invalid_runtime_setting_does_not_change_saved_configuration(self):
        self.client.force_login(self.staff)
        integration = PlatformIntegrationSettings.get_solo()
        original_limit = integration.axes_failure_limit

        response = self.client.post(reverse('dashboard_settings'), {
            'action': 'integrations',
            'axes_failure_limit': '0',
        })

        self.assertRedirects(response, reverse('dashboard_settings'))
        integration.refresh_from_db()
        self.assertEqual(integration.axes_failure_limit, original_limit)

    def test_celery_startup_applies_saved_timezone_and_intervals(self):
        from auction_platform.celery import _apply_platform_celery_configuration

        integration = PlatformIntegrationSettings.get_solo()
        integration.celery_timezone = 'UTC'
        integration.celery_activate_scheduled_interval_seconds = 95
        integration.celery_process_auto_bids_interval_seconds = 40
        integration.save()
        PlatformIntegrationSettings.invalidate_runtime_configuration()
        celery_configuration = {}

        _apply_platform_celery_configuration(conf=celery_configuration)

        self.assertEqual(celery_configuration['timezone'], 'UTC')
        self.assertEqual(
            celery_configuration['beat_schedule']['activate-scheduled-auctions']['schedule'],
            95,
        )
        self.assertEqual(
            celery_configuration['beat_schedule']['process-auto-bids']['schedule'],
            40,
        )

    @override_settings(AXES_FAILURE_LIMIT=5, AXES_COOLOFF_TIME=1)
    def test_axes_middleware_applies_saved_brute_force_limits(self):
        from apps.gh_accounts.middleware import DynamicAxesSettingsMiddleware

        integration = PlatformIntegrationSettings.get_solo()
        integration.axes_failure_limit = 11
        integration.axes_cooloff_time_hours = 3
        integration.save()
        PlatformIntegrationSettings.invalidate_runtime_configuration()
        middleware = DynamicAxesSettingsMiddleware(lambda request: 'ok')

        self.assertEqual(middleware(object()), 'ok')

        self.assertEqual(settings.AXES_FAILURE_LIMIT, 11)
        self.assertEqual(settings.AXES_COOLOFF_TIME, 3)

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