"""
94arr Accounts Models
User profiles, subscriptions, verification badges
"""
from django.db import models
from django.contrib.auth.models import AbstractUser
from django.conf import settings
from django.core.cache import cache
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db.utils import OperationalError, ProgrammingError
from django.utils import timezone
from cryptography.fernet import Fernet, InvalidToken
import base64
import hashlib
import json
from decimal import Decimal
try:
    from simple_history.models import HistoricalRecords
    _history_available = True
except ImportError:
    _history_available = False
    # Stub so models don't break if simple_history not installed
    class HistoricalRecords:
        def __init__(self, *a, **kw): pass
        def contribute_to_class(self, *a, **kw): pass
        def __set_name__(self, *a, **kw): pass

import uuid


class User(AbstractUser):
    """Extended user model for 94arr"""
    
    ROLE_BUYER = 'buyer'
    ROLE_SELLER = 'seller'
    ROLE_BOTH = 'both'
    ROLE_AUCTIONEER = 'auctioneer'
    ROLE_CHOICES = [
        (ROLE_BUYER, 'Buyer'),
        (ROLE_SELLER, 'Seller'),
        (ROLE_BOTH, 'Buyer & Seller'),
        (ROLE_AUCTIONEER, 'Professional Auctioneer'),
    ]

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    email = models.EmailField(unique=True)
    phone = models.CharField(max_length=20, blank=True)
    role = models.CharField(max_length=20, choices=ROLE_CHOICES, default=ROLE_BOTH)
    
    # Profile
    avatar = models.ImageField(upload_to='avatars/', null=True, blank=True)
    bio = models.TextField(blank=True)
    company_name = models.CharField(max_length=200, blank=True)
    location = models.CharField(max_length=200, blank=True)
    region = models.CharField(max_length=100, blank=True)
    website = models.URLField(blank=True)
    
    # Verification
    is_verified_seller = models.BooleanField(default=False)
    kyc_status = models.CharField(
        max_length=20,
        choices=[('pending', 'Pending'), ('submitted', 'Submitted'), ('verified', 'Verified'), ('rejected', 'Rejected')],
        default='pending'
    )
    
    # 2FA
    two_factor_enabled = models.BooleanField(default=False)
    totp_secret = models.CharField(max_length=32, blank=True)
    
    # Stats
    total_bids = models.PositiveIntegerField(default=0)
    total_wins = models.PositiveIntegerField(default=0)
    total_listings = models.PositiveIntegerField(default=0)
    seller_rating = models.DecimalField(max_digits=3, decimal_places=2, default=5.00)
    
    # Preferences
    whatsapp_notifications = models.BooleanField(default=True)
    email_notifications = models.BooleanField(default=True)
    sms_notifications = models.BooleanField(default=False)
    
    # Momo / Payment Info
    momo_number = models.CharField(max_length=15, blank=True)
    momo_network = models.CharField(
        max_length=20,
        choices=[('mtn', 'MTN MoMo'), ('telecel', 'Telecel Cash'), ('airteltigo', 'AirtelTigo Money')],
        blank=True
    )
    
    history = HistoricalRecords()
    
    USERNAME_FIELD = 'email'
    REQUIRED_FIELDS = ['username', 'first_name', 'last_name']

    class Meta:
        db_table = 'gh_users'
        verbose_name = 'User'
        verbose_name_plural = 'Users'

    def __str__(self):
        return f"{self.get_full_name()} ({self.email})"

    @property
    def full_name(self):
        return self.get_full_name() or self.username

    @property
    def is_plan_active(self):
        return True

    @property
    def can_early_access(self):
        return True

    @property
    def has_analytics(self):
        return self.is_staff

    def get_seller_badge(self):
        if self.is_verified_seller:
            return 'verified'
        elif self.seller_rating >= 4.5:
            return 'trusted'
        return None


class SavedSearch(models.Model):
    """Saved search queries for smart alerts"""
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='saved_searches')
    name = models.CharField(max_length=100)
    query = models.CharField(max_length=500, blank=True)
    category = models.CharField(max_length=100, blank=True)
    min_price = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    max_price = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    location = models.CharField(max_length=200, blank=True)
    condition = models.CharField(max_length=50, blank=True)
    alert_new_items = models.BooleanField(default=True)
    alert_price_drops = models.BooleanField(default=True)
    alert_ending_soon = models.BooleanField(default=True)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    last_alerted = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = 'gh_saved_searches'

    def __str__(self):
        return f"{self.user.email} - {self.name}"



class SellerReview(models.Model):
    """Reviews for sellers"""
    reviewer = models.ForeignKey(User, on_delete=models.CASCADE, related_name='given_reviews')
    seller = models.ForeignKey(User, on_delete=models.CASCADE, related_name='received_reviews')
    auction = models.ForeignKey('gh_auctions.Auction', on_delete=models.SET_NULL, null=True, blank=True)
    rating = models.PositiveSmallIntegerField(choices=[(i, i) for i in range(1, 6)])
    comment = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'gh_seller_reviews'
        unique_together = ['reviewer', 'seller', 'auction']

    def save(self, *args, **kwargs):
        super().save(*args, **kwargs)
        # Update seller's average rating
        avg = SellerReview.objects.filter(seller=self.seller).aggregate(
            avg=models.Avg('rating')
        )['avg']
        if avg:
            self.seller.seller_rating = round(avg, 2)
            self.seller.save(update_fields=['seller_rating'])


class PlatformIntegrationSettings(models.Model):
    EMAIL_PROVIDER_CHOICES = [
        ('smtp', 'Django email backend (SMTP)'),
        ('sendgrid', 'SendGrid API'),
    ]

    id = models.PositiveSmallIntegerField(primary_key=True, default=1, editable=False)
    email_provider = models.CharField(max_length=20, choices=EMAIL_PROVIDER_CHOICES, default='smtp')
    email_from_email = models.EmailField(blank=True)
    commission_percent = models.DecimalField(
        max_digits=5,
        decimal_places=2,
        default=Decimal('5.00'),
        validators=[MinValueValidator(Decimal('0')), MaxValueValidator(Decimal('100'))],
    )
    auction_sniper_extension_minutes = models.PositiveSmallIntegerField(
        default=5, validators=[MinValueValidator(1), MaxValueValidator(1440)]
    )
    auction_sniper_threshold_minutes = models.PositiveSmallIntegerField(
        default=5, validators=[MinValueValidator(1), MaxValueValidator(1440)]
    )
    auction_max_images_per_listing = models.PositiveSmallIntegerField(
        default=20, validators=[MinValueValidator(1), MaxValueValidator(50)]
    )
    auction_featured_listing_price_ghs = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        default=Decimal('50.00'),
        validators=[MinValueValidator(Decimal('0')), MaxValueValidator(Decimal('1000000'))],
    )
    escrow_release_days = models.PositiveSmallIntegerField(
        default=7, validators=[MinValueValidator(1), MaxValueValidator(365)]
    )
    winner_pickup_deadline_days = models.PositiveSmallIntegerField(
        default=7, validators=[MinValueValidator(1), MaxValueValidator(365)]
    )
    kyc_required_for_high_value = models.BooleanField(default=True)
    kyc_high_value_threshold_ghs = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        default=Decimal('5000.00'),
        validators=[MinValueValidator(Decimal('0')), MaxValueValidator(Decimal('1000000000'))],
    )
    axes_failure_limit = models.PositiveSmallIntegerField(
        default=5, validators=[MinValueValidator(1), MaxValueValidator(100)]
    )
    axes_cooloff_time_hours = models.PositiveSmallIntegerField(
        default=1, validators=[MinValueValidator(1), MaxValueValidator(720)]
    )
    celery_timezone = models.CharField(max_length=64, default='Africa/Accra')
    celery_close_expired_interval_seconds = models.PositiveIntegerField(
        default=60, validators=[MinValueValidator(5), MaxValueValidator(604800)]
    )
    celery_activate_scheduled_interval_seconds = models.PositiveIntegerField(
        default=60, validators=[MinValueValidator(5), MaxValueValidator(604800)]
    )
    celery_activate_vip_previews_interval_seconds = models.PositiveIntegerField(
        default=60, validators=[MinValueValidator(5), MaxValueValidator(604800)]
    )
    celery_process_auto_bids_interval_seconds = models.PositiveIntegerField(
        default=30, validators=[MinValueValidator(5), MaxValueValidator(604800)]
    )
    celery_ending_soon_interval_seconds = models.PositiveIntegerField(
        default=600, validators=[MinValueValidator(5), MaxValueValidator(604800)]
    )
    celery_refresh_analytics_interval_seconds = models.PositiveIntegerField(
        default=86400, validators=[MinValueValidator(5), MaxValueValidator(604800)]
    )
    celery_release_escrow_interval_seconds = models.PositiveIntegerField(
        default=3600, validators=[MinValueValidator(5), MaxValueValidator(604800)]
    )
    encrypted_credentials = models.TextField(blank=True)

    RUNTIME_SETTING_FIELDS = (
        'commission_percent',
        'auction_sniper_extension_minutes',
        'auction_sniper_threshold_minutes',
        'auction_max_images_per_listing',
        'auction_featured_listing_price_ghs',
        'escrow_release_days',
        'winner_pickup_deadline_days',
        'kyc_required_for_high_value',
        'kyc_high_value_threshold_ghs',
        'axes_failure_limit',
        'axes_cooloff_time_hours',
        'celery_timezone',
        'celery_close_expired_interval_seconds',
        'celery_activate_scheduled_interval_seconds',
        'celery_activate_vip_previews_interval_seconds',
        'celery_process_auto_bids_interval_seconds',
        'celery_ending_soon_interval_seconds',
        'celery_refresh_analytics_interval_seconds',
        'celery_release_escrow_interval_seconds',
    )
    SECRET_SETTING_FIELDS = {
        'paystack_public_key': 'PAYSTACK_PUBLIC_KEY',
        'paystack_secret_key': 'PAYSTACK_SECRET_KEY',
        'whatsapp_api_token': 'WHATSAPP_API_TOKEN',
        'whatsapp_phone_number_id': 'WHATSAPP_PHONE_NUMBER_ID',
        'whatsapp_business_account_id': 'WHATSAPP_BUSINESS_ACCOUNT_ID',
        'celery_broker_url': 'CELERY_BROKER_URL',
        'celery_result_backend': 'CELERY_RESULT_BACKEND',
    }

    class Meta:
        verbose_name = 'Platform integration settings'
        verbose_name_plural = 'Platform integration settings'

    def __str__(self):
        return 'Platform integration settings'

    @classmethod
    def get_solo(cls):
        return cls.objects.get_or_create(pk=1)[0]

    @staticmethod
    def _cipher():
        key = base64.urlsafe_b64encode(hashlib.sha256(settings.SECRET_KEY.encode()).digest())
        return Fernet(key)

    def get_credentials(self):
        if not self.encrypted_credentials:
            return {}
        try:
            decrypted = self._cipher().decrypt(self.encrypted_credentials.encode())
        except InvalidToken:
            return {}
        return json.loads(decrypted.decode())

    def set_credentials(self, credentials):
        encrypted = self._cipher().encrypt(json.dumps(credentials).encode())
        self.encrypted_credentials = encrypted.decode()

    @classmethod
    def get_runtime_configuration(cls):
        cache_key = '94arr-platform-runtime-configuration'
        cached_configuration = cache.get(cache_key)
        if cached_configuration is not None:
            return dict(cached_configuration)

        configuration = {
            'commission_percent': Decimal(str(settings.PLATFORM_COMMISSION_PERCENT)),
            'auction_sniper_extension_minutes': settings.AUCTION_SNIPER_EXTENSION_MINUTES,
            'auction_sniper_threshold_minutes': settings.AUCTION_SNIPER_THRESHOLD_MINUTES,
            'auction_max_images_per_listing': settings.AUCTION_MAX_IMAGES_PER_LISTING,
            'auction_featured_listing_price_ghs': Decimal(str(settings.AUCTION_FEATURED_LISTING_PRICE_GHS)),
            'escrow_release_days': settings.ESCROW_RELEASE_DAYS,
            'winner_pickup_deadline_days': 7,
            'kyc_required_for_high_value': settings.KYC_REQUIRED_FOR_HIGH_VALUE,
            'kyc_high_value_threshold_ghs': Decimal(str(settings.KYC_HIGH_VALUE_THRESHOLD_GHS)),
            'axes_failure_limit': settings.AXES_FAILURE_LIMIT,
            'axes_cooloff_time_hours': settings.AXES_COOLOFF_TIME,
            'celery_timezone': settings.CELERY_TIMEZONE,
            'celery_close_expired_interval_seconds': 60,
            'celery_activate_scheduled_interval_seconds': 60,
            'celery_activate_vip_previews_interval_seconds': 60,
            'celery_process_auto_bids_interval_seconds': 30,
            'celery_ending_soon_interval_seconds': 600,
            'celery_refresh_analytics_interval_seconds': 86400,
            'celery_release_escrow_interval_seconds': 3600,
        }
        credentials = {}
        try:
            instance = cls.objects.filter(pk=1).first()
        except (OperationalError, ProgrammingError):
            instance = None
        if instance:
            configuration.update({
                field: getattr(instance, field)
                for field in cls.RUNTIME_SETTING_FIELDS
            })
            credentials = instance.get_credentials()

        for field, setting_name in cls.SECRET_SETTING_FIELDS.items():
            configuration[field] = credentials.get(field) or getattr(settings, setting_name)

        cache.set(cache_key, configuration, timeout=15)
        return dict(configuration)

    @classmethod
    def get_runtime_value(cls, field):
        return cls.get_runtime_configuration().get(field)

    @classmethod
    def invalidate_runtime_configuration(cls):
        cache.delete('94arr-platform-runtime-configuration')
