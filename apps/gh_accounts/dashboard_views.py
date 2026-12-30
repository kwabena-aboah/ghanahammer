"""apps/accounts/dashboard_views.py — Seller/Buyer Dashboard"""
from django.shortcuts import render, redirect
from django.contrib.auth.decorators import login_required, user_passes_test
from django.http import HttpResponseForbidden
from django.core.exceptions import ValidationError


staff_member_required = user_passes_test(lambda user: user.is_staff)
from django.contrib import messages
from django.core.paginator import Paginator
from django.db.models import Sum, Count, Q
from django.db.utils import OperationalError, ProgrammingError
from django.conf import settings
from django.utils import timezone


PLATFORM_SETTING_GROUPS = (
    ('Auction Settings', (
        ('auction_sniper_extension_minutes', 'Sniper extension (minutes)', 'number', 1, 1440, 1),
        ('auction_sniper_threshold_minutes', 'Sniper threshold (minutes)', 'number', 1, 1440, 1),
        ('auction_max_images_per_listing', 'Maximum images per listing', 'number', 1, 50, 1),
        ('auction_featured_listing_price_ghs', 'Featured listing price (GHS)', 'number', 0, 1000000, '0.01'),
        ('winner_pickup_deadline_days', 'Days to pick up won items before suspension', 'number', 1, 365, 1),
    )),
    ('Escrow and KYC', (
        ('escrow_release_days', 'Escrow release period (days)', 'number', 1, 365, 1),
        ('kyc_required_for_high_value', 'Require KYC for high-value bids', 'boolean', None, None, None),
        ('kyc_high_value_threshold_ghs', 'High-value KYC threshold (GHS)', 'number', 0, 1000000000, '0.01'),
    )),
    ('Brute-force Protection', (
        ('axes_failure_limit', 'Failed attempts before lockout', 'number', 1, 100, 1),
        ('axes_cooloff_time_hours', 'Lockout duration (hours)', 'number', 1, 720, 1),
    )),
    ('Celery', (
        ('celery_timezone', 'Scheduler timezone', 'text', None, None, None),
        ('celery_close_expired_interval_seconds', 'Close expired auctions (seconds)', 'number', 5, 604800, 1),
        ('celery_activate_scheduled_interval_seconds', 'Activate scheduled auctions (seconds)', 'number', 5, 604800, 1),
        ('celery_activate_vip_previews_interval_seconds', 'Activate previews (seconds)', 'number', 5, 604800, 1),
        ('celery_process_auto_bids_interval_seconds', 'Process auto-bids (seconds)', 'number', 5, 604800, 1),
        ('celery_ending_soon_interval_seconds', 'Ending-soon alerts (seconds)', 'number', 5, 604800, 1),
        ('celery_refresh_analytics_interval_seconds', 'Refresh analytics (seconds)', 'number', 5, 604800, 1),
        ('celery_release_escrow_interval_seconds', 'Release escrow (seconds)', 'number', 5, 604800, 1),
    )),
)

PLATFORM_SECRET_GROUPS = (
    ('Paystack API', (
        ('paystack_public_key', 'Public key', 'Remove saved public key'),
        ('paystack_secret_key', 'Secret key', 'Remove saved secret key'),
    )),
    ('WhatsApp Business API', (
        ('whatsapp_api_token', 'API token', 'Remove saved token'),
        ('whatsapp_phone_number_id', 'Phone number ID', 'Remove saved ID'),
        ('whatsapp_business_account_id', 'Business account ID', 'Remove saved ID'),
    )),
    ('Celery Connection', (
        ('celery_broker_url', 'Broker URL', 'Remove saved broker URL'),
        ('celery_result_backend', 'Result backend URL', 'Remove saved result backend'),
    )),
)


@login_required
def dashboard_home(request):
    """Main dashboard overview"""
    user = request.user
    from apps.gh_auctions.models import Auction, Watchlist
    from apps.bidding.models import Bid, AutoBid
    from apps.payments.models import EscrowAccount, Payment
    from apps.notifications.models import Notification

    # Buyer stats
    active_bids = Bid.objects.filter(
        bidder=user, status=Bid.STATUS_WINNING,
        auction__status__in=['active', 'extended', 'closing']
    ).select_related('auction').count()

    won_auctions = Bid.objects.filter(bidder=user, status=Bid.STATUS_WON).count()
    watchlist_count = Watchlist.objects.filter(user=user).count()

    # Seller stats
    active_listings = Auction.objects.filter(
        seller=user, status__in=['active', 'extended', 'preview', 'scheduled']
    ).count()

    total_revenue = Auction.objects.filter(
        seller=user, status='sold'
    ).aggregate(total=Sum('winning_bid_amount'))['total'] or 0

    # Pending payments (won but not paid)
    pending_payments = Auction.objects.filter(
        winner=user,
        status='sold',
    ).exclude(
        payments__status='success'
    ).count()

    # Escrow items needing attention
    escrow_pending = EscrowAccount.objects.filter(
        buyer=user,
        status=EscrowAccount.STATUS_HOLDING,
        buyer_confirmed=False,
    ).count()

    # Recent notifications
    notifications = Notification.objects.filter(
        user=user, is_read=False
    ).order_by('-created_at')[:5]

    # Ending soon - auctions user is winning
    ending_soon_bids = Bid.objects.filter(
        bidder=user,
        status=Bid.STATUS_WINNING,
        auction__status__in=['active', 'extended'],
        auction__end_time__lte=timezone.now() + timezone.timedelta(hours=6),
    ).select_related('auction').order_by('auction__end_time')[:5]

    # Recent activity feed
    recent_bids = Bid.objects.filter(
        bidder=user
    ).select_related('auction').order_by('-placed_at')[:5]

    # Marketplace active listings count
    marketplace_active_listings = Auction.objects.filter(
        status__in=['active', 'extended']
    ).count()

    return render(request, 'dashboard/home.html', {
        'active_bids': active_bids,
        'won_auctions': won_auctions,
        'watchlist_count': watchlist_count,
        'active_listings': active_listings,
        'marketplace_active_listings': marketplace_active_listings,
        'total_revenue': total_revenue,
        'pending_payments': pending_payments,
        'escrow_pending': escrow_pending,
        'notifications': notifications,
        'ending_soon_bids': ending_soon_bids,
        'recent_bids': recent_bids,
    })


@login_required
def my_bids(request):
    """All bids placed by the user"""
    from apps.bidding.models import Bid, AutoBid

    status_filter = request.GET.get('status', '')
    bids = Bid.objects.filter(bidder=request.user).select_related(
        'auction', 'auction__category', 'auction__seller'
    ).prefetch_related('auction__images').order_by('-placed_at')

    if status_filter:
        bids = bids.filter(status=status_filter)

    # Auto-bids
    auto_bids = AutoBid.objects.filter(
        bidder=request.user,
        status=AutoBid.STATUS_ACTIVE,
    ).select_related('auction').order_by('-created_at')

    paginator = Paginator(bids, 20)
    page = paginator.get_page(request.GET.get('page', 1))

    return render(request, 'dashboard/my_bids.html', {
        'page': page,
        'bids': page.object_list,
        'auto_bids': auto_bids,
        'status_filter': status_filter,
        'bid_statuses': Bid.STATUS_CHOICES,
        'total_count': paginator.count,
    })


@login_required
def active_bids(request):
    """Show current winning bids. If staff, show all for pickup follow-up. If regular user, show user's active bids."""
    from apps.bidding.models import Bid

    if request.user.is_staff:
        bids = Bid.objects.filter(
            status=Bid.STATUS_WINNING,
            auction__status__in=['active', 'extended', 'closing'],
        ).select_related(
            'auction', 'auction__seller', 'bidder'
        ).prefetch_related('auction__images').order_by('auction__end_time', '-amount')
    else:
        bids = Bid.objects.filter(
            bidder=request.user,
            auction__status__in=['active', 'extended', 'closing'],
        ).select_related(
            'auction', 'auction__seller'
        ).prefetch_related('auction__images').order_by('auction__end_time', '-amount')

    return render(request, 'dashboard/active_bids.html', {
        'bids': bids,
        'total_count': bids.count(),
        'is_staff_view': request.user.is_staff,
    })


@staff_member_required
def my_auctions(request):
    """Seller's own auction listings (administrators only)"""
    from apps.gh_auctions.models import Auction, BulkImportBatch

    status_filter = request.GET.get('status', '')
    auctions = Auction.objects.filter(seller=request.user).select_related(
        'category'
    ).prefetch_related('images').order_by('-created_at')

    if status_filter:
        auctions = auctions.filter(status=status_filter)

    # Stats
    stats = auctions.aggregate(
        total=Count('id'),
        active=Count('id', filter=Q(status__in=['active', 'extended'])),
        sold=Count('id', filter=Q(status='sold')),
        draft=Count('id', filter=Q(status='draft')),
        revenue=Sum('winning_bid_amount', filter=Q(status='sold')),
    )

    # Recent bulk imports
    bulk_batches = BulkImportBatch.objects.filter(
        seller=request.user
    ).order_by('-created_at')[:5]

    paginator = Paginator(auctions, 20)
    page = paginator.get_page(request.GET.get('page', 1))

    return render(request, 'dashboard/my_auctions.html', {
        'page': page,
        'auctions': page.object_list,
        'stats': stats,
        'status_filter': status_filter,
        'status_choices': Auction.STATUS_CHOICES,
        'bulk_batches': bulk_batches,
        'total_count': paginator.count,
    })


@login_required
def watchlist(request):
    """User's watchlist"""
    from apps.gh_auctions.models import Watchlist as WatchlistModel

    watches = WatchlistModel.objects.filter(
        user=request.user
    ).select_related(
        'auction', 'auction__category', 'auction__seller'
    ).prefetch_related('auction__images').order_by('-added_at')

    paginator = Paginator(watches, 20)
    page = paginator.get_page(request.GET.get('page', 1))

    return render(request, 'dashboard/watchlist.html', {
        'page': page,
        'watches': page.object_list,
        'total_count': paginator.count,
    })


@login_required
def purchases(request):
    """Won auctions and their payment/escrow status"""
    from apps.gh_auctions.models import Auction
    from apps.payments.models import Payment, EscrowAccount

    won_auctions = Auction.objects.filter(
        winner=request.user
    ).select_related('seller').prefetch_related('images', 'payments').order_by('-updated_at')

    # Enrich with payment and escrow data
    purchase_list = []
    for auction in won_auctions:
        payment = auction.payments.filter(
            payment_type__in=[Payment.TYPE_BID_WIN, Payment.TYPE_BUY_NOW]
        ).first()
        escrow = None
        if payment and hasattr(payment, 'escrow'):
            escrow = payment.escrow

        purchase_list.append({
            'auction': auction,
            'payment': payment,
            'escrow': escrow,
            'needs_payment': not payment or payment.status != Payment.STATUS_SUCCESS,
        })

    return render(request, 'dashboard/purchases.html', {
        'purchases': purchase_list,
    })


@staff_member_required
def analytics_redirect(request):
    """Redirect to seller analytics (administrators only)"""
    return redirect('seller_analytics')


@login_required
def saved_searches(request):
    """Manage saved searches / smart alerts"""
    from apps.gh_accounts.models import SavedSearch
    from apps.gh_auctions.models import Category

    if request.method == 'POST':
        action = request.POST.get('action')
        if action == 'create':
            SavedSearch.objects.create(
                user=request.user,
                name=request.POST.get('name', 'My Search'),
                query=request.POST.get('query', ''),
                category=request.POST.get('category', ''),
                min_price=request.POST.get('min_price') or None,
                max_price=request.POST.get('max_price') or None,
                location=request.POST.get('location', ''),
                condition=request.POST.get('condition', ''),
                alert_new_items=bool(request.POST.get('alert_new_items')),
                alert_price_drops=bool(request.POST.get('alert_price_drops')),
                alert_ending_soon=bool(request.POST.get('alert_ending_soon')),
            )
            messages.success(request, 'Saved search created. You will receive alerts when matching items are listed.')
            return redirect('dashboard_saved_searches')

        elif action == 'delete':
            search_id = request.POST.get('search_id')
            SavedSearch.objects.filter(id=search_id, user=request.user).delete()
            messages.success(request, 'Saved search removed.')
            return redirect('dashboard_saved_searches')

        elif action == 'toggle':
            search_id = request.POST.get('search_id')
            search = SavedSearch.objects.filter(id=search_id, user=request.user).first()
            if search:
                search.is_active = not search.is_active
                search.save(update_fields=['is_active'])

    searches = SavedSearch.objects.filter(user=request.user).order_by('-created_at')
    categories = Category.objects.filter(is_active=True).values('slug', 'name')

    return render(request, 'dashboard/saved_searches.html', {
        'searches': searches,
        'categories': categories,
    })


@login_required
def messages_inbox(request):
    """In-app messaging inbox"""
    from apps.messaging.models import MessageThread

    threads = MessageThread.objects.filter(
        participants=request.user
    ).select_related('auction').prefetch_related('participants').order_by('-updated_at')
    for thread in threads:
        thread.other_participant = next(
            (participant for participant in thread.participants.all() if participant.pk != request.user.pk),
            None,
        )

    return render(request, 'dashboard/messages.html', {
        'threads': threads,
    })


@login_required
def account_settings(request):
    """Account settings - notifications, security, payment preferences"""
    user = request.user
    integration_settings = None
    integration_status = {}
    integration_schema_ready = False
    runtime_setting_groups = []
    credential_groups = []
    if request.method == 'POST':
        action = request.POST.get('action')

        if action == 'notifications':
            user.whatsapp_notifications = bool(request.POST.get('whatsapp_notifications'))
            user.email_notifications = bool(request.POST.get('email_notifications'))
            user.sms_notifications = bool(request.POST.get('sms_notifications'))
            user.save(update_fields=['whatsapp_notifications', 'email_notifications', 'sms_notifications'])
            messages.success(request, 'Notification preferences saved.')

        elif action == 'payment':
            user.momo_number = request.POST.get('momo_number', '').strip()
            user.momo_network = request.POST.get('momo_network', '')
            user.save(update_fields=['momo_number', 'momo_network'])
            messages.success(request, 'Payment preferences saved.')

        elif action == 'integrations':
            if not user.is_staff:
                return HttpResponseForbidden()
            from apps.gh_accounts.models import PlatformIntegrationSettings
            from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

            try:
                integration_settings = PlatformIntegrationSettings.get_solo()
            except (OperationalError, ProgrammingError):
                messages.error(
                    request,
                    'Platform settings are unavailable because the database migrations have not been applied.',
                )
                return redirect('dashboard_settings')
            for field in PlatformIntegrationSettings.RUNTIME_SETTING_FIELDS:
                if field not in request.POST:
                    continue
                try:
                    value = integration_settings._meta.get_field(field).clean(
                        request.POST[field], integration_settings
                    )
                except ValidationError as error:
                    messages.error(request, f'Invalid {field.replace("_", " ")}: {error.messages[0]}')
                    return redirect('dashboard_settings')
                setattr(integration_settings, field, value)

            try:
                ZoneInfo(integration_settings.celery_timezone)
            except (ZoneInfoNotFoundError, ValueError):
                messages.error(request, 'Enter a valid IANA timezone for Celery.')
                return redirect('dashboard_settings')

            integration_settings.email_provider = request.POST.get('email_provider', 'smtp')
            if integration_settings.email_provider not in {'smtp', 'sendgrid'}:
                integration_settings.email_provider = 'smtp'
            integration_settings.email_from_email = request.POST.get('email_from_email', '').strip()
            credentials = integration_settings.get_credentials()
            credential_fields = (
                'cloudflare_api_token',
                'cloudflare_account_id',
                'cloudflare_zone_id',
                'cloudflare_r2_access_key_id',
                'cloudflare_r2_secret_access_key',
                'cloudflare_r2_bucket_name',
                'cloudflare_r2_public_domain',
                'email_api_key',
                'paystack_public_key',
                'paystack_secret_key',
                'whatsapp_api_token',
                'whatsapp_phone_number_id',
                'whatsapp_business_account_id',
                'celery_broker_url',
                'celery_result_backend',
            )
            for field in credential_fields:
                if request.POST.get(f'clear_{field}'):
                    credentials.pop(field, None)
                elif request.POST.get(field, '').strip():
                    credentials[field] = request.POST[field].strip()
            integration_settings.set_credentials(credentials)
            integration_settings.save()
            PlatformIntegrationSettings.invalidate_runtime_configuration()
            messages.success(
                request,
                'Platform settings saved. Celery broker, schedule, and timezone changes require a worker/beat restart.',
            )
            return redirect('dashboard_settings')

        return redirect('dashboard_settings')

    if user.is_staff:
        from apps.gh_accounts.models import PlatformIntegrationSettings

        try:
            integration_settings = PlatformIntegrationSettings.get_solo()
        except (OperationalError, ProgrammingError):
            messages.error(
                request,
                'Platform settings are unavailable because the database migrations have not been applied.',
            )
        else:
            integration_schema_ready = True
            saved_credentials = integration_settings.get_credentials()
            integration_status = {
                key: bool(saved_credentials.get(key))
                for key in (
                    'cloudflare_api_token',
                    'cloudflare_account_id',
                    'cloudflare_zone_id',
                    'cloudflare_r2_access_key_id',
                    'cloudflare_r2_secret_access_key',
                    'cloudflare_r2_bucket_name',
                    'cloudflare_r2_public_domain',
                    'email_api_key',
                    'paystack_public_key',
                    'paystack_secret_key',
                    'whatsapp_api_token',
                    'whatsapp_phone_number_id',
                    'whatsapp_business_account_id',
                    'celery_broker_url',
                    'celery_result_backend',
                )
            }
            for title, fields in PLATFORM_SETTING_GROUPS:
                runtime_setting_groups.append({
                    'title': title,
                    'fields': [
                        {
                            'name': name,
                            'label': label,
                            'type': field_type,
                            'min': minimum,
                            'max': maximum,
                            'step': step,
                            'has_min': minimum is not None,
                            'has_max': maximum is not None,
                            'has_step': step is not None,
                            'value': getattr(integration_settings, name),
                        }
                        for name, label, field_type, minimum, maximum, step in fields
                    ],
                })
            for title, fields in PLATFORM_SECRET_GROUPS:
                credential_groups.append({
                    'title': title,
                    'fields': [
                        {
                            'name': name,
                            'label': label,
                            'clear_label': clear_label,
                            'configured': integration_status.get(name, False),
                        }
                        for name, label, clear_label in fields
                    ],
                })

    return render(request, 'dashboard/settings.html', {
        'user': user,
        'integration_settings': integration_settings,
        'integration_status': integration_status,
        'integration_schema_ready': integration_schema_ready,
        'runtime_setting_groups': runtime_setting_groups,
        'credential_groups': credential_groups,
    })
