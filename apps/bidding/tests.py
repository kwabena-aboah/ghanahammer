from decimal import Decimal
from datetime import timedelta
from unittest.mock import patch

from django.test import TestCase
from django.utils import timezone

from apps.bidding.models import Bid
from apps.bidding.services import BiddingService
from apps.gh_accounts.models import PlatformIntegrationSettings, User
from apps.gh_auctions.models import Auction, Category


class HighValueKycBidTests(TestCase):
    def setUp(self):
        now = timezone.now()
        self.seller = User.objects.create_user(
            username='kyc-seller',
            email='kyc-seller@example.com',
            password='test-password',
            is_staff=True,
        )
        self.bidder = User.objects.create_user(
            username='kyc-bidder',
            email='kyc-bidder@example.com',
            password='test-password',
        )
        category = Category.objects.create(name='KYC Test', slug='kyc-test')
        self.auction = Auction.objects.create(
            lot_number='GH-KYC-1',
            title='High value test item',
            slug='high-value-test-item',
            description='Test auction',
            seller=self.seller,
            category=category,
            starting_price=Decimal('100.00'),
            current_price=Decimal('100.00'),
            bid_increment=Decimal('10.00'),
            start_time=now - timedelta(minutes=5),
            end_time=now + timedelta(hours=2),
            status=Auction.STATUS_ACTIVE,
        )
        self.settings = PlatformIntegrationSettings.get_solo()
        self.settings.kyc_required_for_high_value = True
        self.settings.kyc_high_value_threshold_ghs = Decimal('1000.00')
        self.settings.save()
        PlatformIntegrationSettings.invalidate_runtime_configuration()

    @patch('apps.notifications.services.NotificationService.notify_new_bid')
    def test_unverified_bidder_is_blocked_at_configured_threshold(self, notify_new_bid):
        result = BiddingService().place_bid(
            self.auction.id, self.bidder, Decimal('1000.00')
        )

        self.assertFalse(result['success'])
        self.assertIn('Complete KYC verification', result['message'])
        self.assertFalse(Bid.objects.filter(auction=self.auction).exists())
        notify_new_bid.assert_not_called()

    @patch('apps.notifications.services.NotificationService.notify_new_bid')
    def test_disabling_high_value_kyc_allows_pending_bidder(self, notify_new_bid):
        self.settings.kyc_required_for_high_value = False
        self.settings.save(update_fields=['kyc_required_for_high_value'])
        PlatformIntegrationSettings.invalidate_runtime_configuration()

        result = BiddingService().place_bid(
            self.auction.id, self.bidder, Decimal('1000.00')
        )

        self.assertTrue(result['success'], result.get('message'))
        self.assertEqual(Bid.objects.filter(auction=self.auction).count(), 1)
        notify_new_bid.assert_called_once()

    def test_auto_bid_and_buy_now_obey_high_value_kyc_requirement(self):
        service = BiddingService()

        auto_bid_result = service.set_auto_bid(
            self.auction.id, self.bidder, Decimal('1000.00')
        )
        self.auction.buy_now_price = Decimal('1000.00')
        self.auction.save(update_fields=['buy_now_price'])
        buy_now_result = service.process_buy_now(self.auction.id, self.bidder)

        self.assertFalse(auto_bid_result['success'])
        self.assertFalse(buy_now_result['success'])
        self.assertFalse(Bid.objects.filter(auction=self.auction).exists())

    def test_anonymous_manual_bid_is_rejected(self):
        result = BiddingService().place_bid(
            self.auction.id, None, Decimal('110.00')
        )

        self.assertFalse(result['success'])
        self.assertIn('Sign in', result['message'])
        self.assertFalse(Bid.objects.filter(auction=self.auction).exists())

    def test_anonymous_bid_api_requires_login(self):
        response = self.client.post(
            '/api/v1/bidding/place/',
            data='{}',
            content_type='application/json',
        )

        self.assertEqual(response.status_code, 401)
        self.assertIn('Sign in', response.json()['message'])