"""
94arr Notifications Service
Channels: Email, WhatsApp (Meta Business API), In-App, SMS
"""
import logging
import requests
from django.conf import settings
from django.core.mail import send_mail
from django.template.loader import render_to_string
from django.utils import timezone

logger = logging.getLogger(__name__)


class NotificationService:
    """Central notification dispatcher"""

    # ─── In-App Notification Model ────────────────────────────────

    @staticmethod
    def create_in_app(user, title, message, notification_type='info', auction=None, url=''):
        from apps.notifications.models import Notification
        notif = Notification.objects.create(
            user=user,
            title=title,
            message=message,
            notification_type=notification_type,
            auction=auction,
            action_url=url,
        )
        # Push via WebSocket
        NotificationService._push_ws(user, notif)
        return notif

    @staticmethod
    def _push_ws(user, notification):
        """Push real-time notification via Django Channels"""
        try:
            from channels.layers import get_channel_layer
            from asgiref.sync import async_to_sync
            channel_layer = get_channel_layer()
            group_name = f'notifications_{user.id}'
            async_to_sync(channel_layer.group_send)(group_name, {
                'type': 'notification',
                'data': {
                    'id': str(notification.id),
                    'title': notification.title,
                    'message': notification.message,
                    'type': notification.notification_type,
                    'url': notification.action_url,
                    'created_at': notification.created_at.isoformat(),
                }
            })
        except Exception as e:
            logger.debug(f'WS push skipped (likely InMemory layer in dev): {e}')

    # ─── Bid Events ───────────────────────────────────────────────

    @staticmethod
    def notify_outbid(user, auction, new_amount):
        title = f'You\'ve been outbid on {auction.lot_number}'
        message = f'Someone bid GHS {new_amount:,.2f} on "{auction.title}". Bid now to stay in!'
        url = auction.get_absolute_url()
        NotificationService.create_in_app(user, title, message, 'warning', auction, url)
        if user.email_notifications:
            NotificationService._send_email(
                user, f'Outbid Alert — {auction.lot_number}',
                'notifications/email/outbid.html',
                {'user': user, 'auction': auction, 'new_amount': new_amount}
            )
        if user.whatsapp_notifications and user.phone:
            NotificationService._send_whatsapp(
                user.phone,
                f'🔔 *94arr Alert*\nYou\'ve been outbid on *{auction.title}* (Lot {auction.lot_number}).\n'
                f'Current price: GHS {new_amount:,.2f}\nBid now: https://94arr.com{url}'
            )

    @staticmethod
    def notify_auction_won(user, auction, amount):
        from apps.gh_accounts.models import PlatformIntegrationSettings

        deadline_days = PlatformIntegrationSettings.get_runtime_value(
            'winner_pickup_deadline_days'
        ) or 7
        title = f'You won {auction.lot_number}'
        message = (
            f'You won "{auction.title}" for GHS {amount:,.2f}. '
            f'Please arrange pickup within {deadline_days} days or your account may be suspended.'
        )
        NotificationService.create_in_app(
            user, title, message, 'success', auction, auction.get_absolute_url()
        )
        NotificationService._send_text_email(
            user,
            f'You Won! — {auction.lot_number}',
            f'{message}\n\n'
            f'Complete payment: https://94arr.com/payments/checkout/{auction.id}/\n'
            f'View the auction: https://94arr.com{auction.get_absolute_url()}',
        )
        if user.whatsapp_notifications and user.phone:
            NotificationService._send_whatsapp(
                user.phone,
                f'🏆 *Congratulations {user.first_name}!*\n\nYou won *{auction.title}* for GHS {amount:,.2f}!\n'
                f'Please complete payment and arrange pickup within {deadline_days} days to avoid account suspension.\n\n'
                f'Pay now: https://94arr.com/payments/checkout/{auction.id}/'
            )

    @staticmethod
    def notify_admin_auction_won(auction, winner, amount):
        from django.contrib.auth import get_user_model

        User = get_user_model()
        title = f'Auction winner — {auction.lot_number}'
        message = (
            f'{winner.get_full_name() or winner.username} won "{auction.title}" '
            f'for GHS {amount:,.2f}.'
        )
        for admin in User.objects.filter(is_staff=True, is_active=True):
            NotificationService.create_in_app(
                admin, title, message, 'success', auction, auction.get_absolute_url()
            )
            NotificationService._deliver_email(
                admin,
                title,
                f'{message}\n\nView the auction: https://94arr.com{auction.get_absolute_url()}',
            )

    @staticmethod
    def notify_winner_suspended(user, auction, deadline_days):
        title = 'Account suspended after missed item pickup'
        message = (
            f'Your account was suspended because you did not confirm pickup of '
            f'"{auction.title}" within {deadline_days} days.'
        )
        NotificationService.create_in_app(user, title, message, 'warning', auction)
        NotificationService._send_text_email(
            user,
            title,
            f'{message}\n\nContact support if you believe this is an error.',
        )

    @staticmethod
    def notify_seller_sale(user, auction, amount):
        title = f'Your item sold! {auction.lot_number}'
        message = f'"{auction.title}" sold for GHS {amount:,.2f}. Payment is in escrow.'
        NotificationService.create_in_app(user, title, message, 'success', auction)
        if user.email_notifications:
            NotificationService._send_email(
                user, f'Item Sold — {auction.lot_number}',
                'notifications/email/sold.html',
                {'user': user, 'auction': auction, 'amount': amount}
            )
        if user.whatsapp_notifications and user.phone:
            NotificationService._send_whatsapp(
                user.phone,
                f'💰 *Sale Alert!*\n\nYour item *{auction.title}* sold for GHS {amount:,.2f}.\n'
                f'Funds will be released from escrow once the buyer confirms receipt.'
            )

    @staticmethod
    def notify_payment_success(user, payment):
        title = 'Payment Successful'
        message = f'GHS {payment.amount_ghs:,.2f} payment confirmed. Funds are in secure escrow.'
        NotificationService.create_in_app(user, title, message, 'success')

    @staticmethod
    def notify_auto_bid_placed(user, auction, amount):
        title = f'Auto-bid placed — {auction.lot_number}'
        message = f'Your auto-bid of GHS {amount:,.2f} was placed on "{auction.title}".'
        NotificationService.create_in_app(user, title, message, 'info', auction)

    @staticmethod
    def notify_auto_bid_exhausted(user, auction, max_amount):
        title = f'Auto-bid limit reached — {auction.lot_number}'
        message = f'Your max auto-bid of GHS {max_amount:,.2f} has been exceeded. Bid manually to stay in!'
        NotificationService.create_in_app(user, title, message, 'warning', auction)
        if user.whatsapp_notifications and user.phone:
            NotificationService._send_whatsapp(
                user.phone,
                f'⚠️ *Auto-bid exhausted!*\nYour max limit of GHS {max_amount:,.2f} was exceeded on '
                f'*{auction.title}*.\nBid now: https://94arr.com{auction.get_absolute_url()}'
            )

    # ─── Auction Ending Reminders ─────────────────────────────────

    @staticmethod
    def notify_ending_soon(user, auction):
        title = f'Ending soon — {auction.lot_number}'
        remaining = auction.time_remaining
        mins = int(remaining.total_seconds() // 60) if remaining else 0
        message = f'"{auction.title}" ends in ~{mins} minutes. Current price: GHS {auction.current_price:,.2f}'
        NotificationService.create_in_app(user, title, message, 'warning', auction)

    # ─── New Listing Alert ────────────────────────────────────────

    @staticmethod
    def notify_new_matching_item(user, auction, saved_search):
        title = f'New item matching "{saved_search.name}"'
        message = f'New listing: "{auction.title}" starting at GHS {auction.starting_price:,.2f}'
        NotificationService.create_in_app(
            user, title, message, 'info', auction, auction.get_absolute_url()
        )
        if user.email_notifications:
            NotificationService._send_text_email(
                user,
                title,
                f'{message}\n\nView the listing: https://94arr.com{auction.get_absolute_url()}',
            )

    @staticmethod
    def notify_auction_active(user, auction):
        title = f'Auction is live — {auction.lot_number}'
        message = f'Bidding is now open for "{auction.title}".'
        NotificationService.create_in_app(
            user, title, message, 'info', auction, auction.get_absolute_url()
        )
        if user.email_notifications:
            NotificationService._send_text_email(
                user,
                f'Auction is live — {auction.lot_number}',
                f'Bidding is now open for "{auction.title}".\n\n'
                f'View the auction: https://94arr.com{auction.get_absolute_url()}',
            )

    @staticmethod
    def notify_auction_activated(auction):
        from apps.gh_auctions.models import Watchlist

        recipients = {auction.seller_id: auction.seller}
        watchers = Watchlist.objects.filter(auction=auction).select_related('user')
        for watch in watchers:
            recipients[watch.user_id] = watch.user
        for user in recipients.values():
            NotificationService.notify_auction_active(user, auction)

    @staticmethod
    def notify_new_bid(user, auction, amount, bidder_name):
        title = f'New bid on {auction.lot_number}'
        message = f'{bidder_name} placed a bid of GHS {amount:,.2f} on "{auction.title}".'
        NotificationService.create_in_app(
            user, title, message, 'bid', auction, auction.get_absolute_url()
        )
        if user.email_notifications:
            NotificationService._send_text_email(
                user,
                title,
                f'{message}\n\nView the auction: https://94arr.com{auction.get_absolute_url()}',
            )

    @staticmethod
    def _send_text_email(user, subject, message):
        NotificationService._deliver_email(user, subject, message)

    @staticmethod
    def _deliver_email(user, subject, message, html_message=''):
        try:
            from apps.gh_accounts.models import PlatformIntegrationSettings

            integration = PlatformIntegrationSettings.get_solo()
            credentials = integration.get_credentials()
            api_key = credentials.get('email_api_key', '')
            from_email = integration.email_from_email or settings.DEFAULT_FROM_EMAIL
            if integration.email_provider == 'sendgrid' and api_key:
                content = [{'type': 'text/plain', 'value': message}]
                if html_message:
                    content.append({'type': 'text/html', 'value': html_message})
                response = requests.post(
                    'https://api.sendgrid.com/v3/mail/send',
                    headers={
                        'Authorization': f'Bearer {api_key}',
                        'Content-Type': 'application/json',
                    },
                    json={
                        'personalizations': [{'to': [{'email': user.email}]}],
                        'from': {'email': from_email},
                        'subject': f'[94arr] {subject}',
                        'content': content,
                    },
                    timeout=15,
                )
                if response.status_code != 202:
                    logger.warning('SendGrid delivery failed with status %s', response.status_code)
                return

            send_mail(
                subject=f'[94arr] {subject}',
                message=message,
                from_email=from_email,
                recipient_list=[user.email],
                html_message=html_message or None,
                fail_silently=True,
            )
        except Exception as e:
            logger.exception(f'Email send error: {e}')

    # ─── Email Sender ─────────────────────────────────────────────

    @staticmethod
    def _send_email(user, subject, template, context):
        try:
            html = render_to_string(template, context)
            NotificationService._deliver_email(user, subject, '', html)
        except Exception as e:
            logger.exception(f'Email send error: {e}')

    # ─── WhatsApp Sender ──────────────────────────────────────────

    @staticmethod
    def _send_whatsapp(phone, text):
        """Send WhatsApp message via Meta Business API"""
        from apps.gh_accounts.models import PlatformIntegrationSettings

        platform_config = PlatformIntegrationSettings.get_runtime_configuration()
        api_token = platform_config['whatsapp_api_token']
        phone_number_id = platform_config['whatsapp_phone_number_id']
        if not api_token or not phone_number_id:
            logger.debug('WhatsApp not configured, skipping.')
            return

        # Normalize phone number (Ghana: +233xxxxxxxxx)
        phone = phone.strip().replace(' ', '').replace('-', '')
        if phone.startswith('0'):
            phone = '+233' + phone[1:]
        elif not phone.startswith('+'):
            phone = '+233' + phone

        url = f'https://graph.facebook.com/v18.0/{phone_number_id}/messages'
        payload = {
            'messaging_product': 'whatsapp',
            'to': phone,
            'type': 'text',
            'text': {'preview_url': False, 'body': text},
        }
        headers = {
            'Authorization': f'Bearer {api_token}',
            'Content-Type': 'application/json',
        }
        try:
            resp = requests.post(url, json=payload, headers=headers, timeout=15)
            if resp.status_code not in (200, 201):
                logger.warning(f'WhatsApp error {resp.status_code}: {resp.text[:200]}')
        except requests.RequestException as e:
            logger.exception(f'WhatsApp send error: {e}')
