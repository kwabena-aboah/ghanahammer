from django.conf import settings

from apps.gh_accounts.models import PlatformIntegrationSettings


class DynamicAxesSettingsMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        configuration = PlatformIntegrationSettings.get_runtime_configuration()
        settings.AXES_FAILURE_LIMIT = configuration['axes_failure_limit']
        settings.AXES_COOLOFF_TIME = configuration['axes_cooloff_time_hours']
        return self.get_response(request)