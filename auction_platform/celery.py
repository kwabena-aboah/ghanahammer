"""Celery configuration for 94arr"""
import logging
import os
from celery import Celery
from celery.signals import beat_init, celeryd_init

logger = logging.getLogger(__name__)

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'auction_platform.settings.production')

app = Celery('machneauction')
app.config_from_object('django.conf:settings', namespace='CELERY')
app.autodiscover_tasks()

app.conf.beat_schedule = {
    'close-expired-auctions': {
        'task': 'close_expired_auctions',
        'schedule': 60.0,
    },
    'activate-scheduled-auctions': {
        'task': 'activate_scheduled_auctions',
        'schedule': 60.0,
    },
    'activate-vip-previews': {
        'task': 'activate_vip_previews',
        'schedule': 60.0,
    },
    'process-auto-bids': {
        'task': 'process_auto_bids',
        'schedule': 30.0,
    },
    'send-ending-soon-alerts': {
        'task': 'send_ending_soon_alerts',
        'schedule': 600.0,
    },
    'refresh-analytics': {
        'task': 'refresh_market_analytics',
        'schedule': 86400.0,
    },
    'release-escrow': {
        'task': 'release_mature_escrow',
        'schedule': 3600.0,
    },
    'suspend-non-pickup-winners': {
        'task': 'suspend_non_pickup_winners',
        'schedule': 3600.0,
    },
}


def _apply_platform_celery_configuration(sender=None, conf=None, instance=None, **kwargs):
    try:
        from apps.gh_accounts.models import PlatformIntegrationSettings

        configuration = PlatformIntegrationSettings.get_runtime_configuration()
        beat_schedule = {
            'close-expired-auctions': {
                'task': 'close_expired_auctions',
                'schedule': configuration['celery_close_expired_interval_seconds'],
            },
            'activate-scheduled-auctions': {
                'task': 'activate_scheduled_auctions',
                'schedule': configuration['celery_activate_scheduled_interval_seconds'],
            },
            'activate-vip-previews': {
                'task': 'activate_vip_previews',
                'schedule': configuration['celery_activate_vip_previews_interval_seconds'],
            },
            'process-auto-bids': {
                'task': 'process_auto_bids',
                'schedule': configuration['celery_process_auto_bids_interval_seconds'],
            },
            'send-ending-soon-alerts': {
                'task': 'send_ending_soon_alerts',
                'schedule': configuration['celery_ending_soon_interval_seconds'],
            },
            'refresh-analytics': {
                'task': 'refresh_market_analytics',
                'schedule': configuration['celery_refresh_analytics_interval_seconds'],
            },
            'release-escrow': {
                'task': 'release_mature_escrow',
                'schedule': configuration['celery_release_escrow_interval_seconds'],
            },
            'suspend-non-pickup-winners': {
                'task': 'suspend_non_pickup_winners',
                'schedule': 3600.0,
            },
        }
        settings_to_apply = {
            'timezone': configuration['celery_timezone'],
            'beat_schedule': beat_schedule,
        }
        if configuration['celery_broker_url']:
            settings_to_apply['broker_url'] = configuration['celery_broker_url']
        if configuration['celery_result_backend']:
            settings_to_apply['result_backend'] = configuration['celery_result_backend']

        target_config = conf if conf is not None else getattr(
            getattr(sender, 'app', None), 'conf', None
        )
        if target_config is not None:
            target_config.update(settings_to_apply)
        if instance is not None:
            instance.app.conf.update(settings_to_apply)
    except Exception:
        logger.exception('Could not load administrator Celery settings; using process defaults.')


celeryd_init.connect(_apply_platform_celery_configuration, weak=False)
beat_init.connect(_apply_platform_celery_configuration, weak=False)
