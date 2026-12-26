"""
94arr Auction Platform - Base Settings
Ghana's Premier Online Auction Marketplace
"""
import os
import sys
from pathlib import Path
from decouple import config, Csv
import dj_database_url

BASE_DIR = Path(__file__).resolve().parent.parent.parent
IS_VERCEL = os.environ.get("VERCEL") == "1"

SECRET_KEY = config('SECRET_KEY', default='1234567890-MOPINUYBHVGTRFCDEXSWQAZqazxswedcvfrtgbnhyujmkiolp[]+_)(*&ˆ%$#@!±§][}{/?>')

DEBUG = config('DEBUG', default=True, cast=bool)

ALLOWED_HOSTS = str(config(
    "ALLOWED_HOSTS",
    default="localhost,127.0.0.1,.vercel.app"
)).split(",")

ALLOWED_HOSTS = [
    host.strip()
    for host in ALLOWED_HOSTS
    if host.strip()
]

CSRF_TRUSTED_ORIGINS = config(
    'CSRF_TRUSTED_ORIGINS',
    default='',
    cast=Csv(),
)

DJANGO_APPS = [
    'django.contrib.admin',
    'django.contrib.auth',
    'django.contrib.contenttypes',
    'django.contrib.sessions',
    'django.contrib.messages',
    'django.contrib.staticfiles',
    'django.contrib.sites',
    'django.contrib.humanize',
]

THIRD_PARTY_APPS = [
    'rest_framework',
    'rest_framework.authtoken',
    'channels',
    'corsheaders',
    'django_filters',
    'allauth',
    'allauth.account',
    # 'allauth.socialaccount',
    'crispy_forms',
    'crispy_bootstrap5',
    # 'simple_history',  # pip install django-simple-history (optional)
    'django_celery_beat',
    'django_celery_results',
    'axes',
]

LOCAL_APPS = [
    'apps.gh_accounts.apps.GhAccountsConfig',
    'apps.gh_auctions.apps.GhAuctionsConfig',
    'apps.bidding.apps.BiddingConfig',
    'apps.payments.apps.PaymentsConfig',
    'apps.messaging.apps.MessagingConfig',
    'apps.analytics.apps.AnalyticsConfig',
    'apps.kyc.apps.KycConfig',
    'apps.notifications.apps.NotificationsConfig',
    'apps.ai_engine.apps.AiEngineConfig',
]

INSTALLED_APPS = DJANGO_APPS + THIRD_PARTY_APPS + LOCAL_APPS

SITE_ID = 1

MIDDLEWARE = [
    'django.middleware.security.SecurityMiddleware',
    'whitenoise.middleware.WhiteNoiseMiddleware',
    'django.contrib.sessions.middleware.SessionMiddleware',
    'corsheaders.middleware.CorsMiddleware',
    'django.middleware.common.CommonMiddleware',
    'django.middleware.csrf.CsrfViewMiddleware',
    'django.contrib.auth.middleware.AuthenticationMiddleware',
    'django.contrib.messages.middleware.MessageMiddleware',
    'django.middleware.clickjacking.XFrameOptionsMiddleware',
    'allauth.account.middleware.AccountMiddleware',
    'apps.gh_accounts.middleware.DynamicAxesSettingsMiddleware',
    'axes.middleware.AxesMiddleware',
    # 'simple_history.middleware.HistoryRequestMiddleware',  # requires django-simple-history
]

ROOT_URLCONF = 'auction_platform.urls'

TEMPLATES = [
    {
        'BACKEND': 'django.template.backends.django.DjangoTemplates',
        'DIRS': [BASE_DIR / 'templates'],
        'APP_DIRS': True,
        'OPTIONS': {
            'context_processors': [
                'django.template.context_processors.debug',
                'django.template.context_processors.request',
                'django.contrib.auth.context_processors.auth',
                'django.contrib.messages.context_processors.messages',
                'apps.gh_auctions.context_processors.auction_context',
            ],
        },
    },
]

WSGI_APPLICATION = 'auction_platform.wsgi.application'
ASGI_APPLICATION = 'auction_platform.asgi.application'

# Database
_DEFAULT_DB_URL = f"sqlite:///{BASE_DIR / 'db.sqlite3'}"
DATABASE_URL = str(config('DATABASE_URL', default=_DEFAULT_DB_URL) or _DEFAULT_DB_URL)
if DATABASE_URL.startswith('mysql://'):
    import pymysql

    pymysql.install_as_MySQLdb()

DATABASES = {
    'default': dj_database_url.config(
        default=DATABASE_URL,
        conn_max_age=0 if IS_VERCEL else 600,
    )
}
DATABASES['default']['CONN_HEALTH_CHECKS'] = True



# Channel layers (Redis for WebSocket)
CHANNEL_LAYERS = {
    'default': {
        'BACKEND': 'channels_redis.core.RedisChannelLayer',
        'CONFIG': {
            'hosts': [config('REDIS_URL', default='redis://localhost:6379')],
        },
    },
}

# Auth
AUTH_USER_MODEL = 'gh_accounts.User'

AUTH_PASSWORD_VALIDATORS = [
    {'NAME': 'django.contrib.auth.password_validation.UserAttributeSimilarityValidator'},
    {'NAME': 'django.contrib.auth.password_validation.MinimumLengthValidator', 'OPTIONS': {'min_length': 8}},
    {'NAME': 'django.contrib.auth.password_validation.CommonPasswordValidator'},
    {'NAME': 'django.contrib.auth.password_validation.NumericPasswordValidator'},
]

AUTHENTICATION_BACKENDS = [
    'axes.backends.AxesStandaloneBackend',
    'django.contrib.auth.backends.ModelBackend',
    'allauth.account.auth_backends.AuthenticationBackend',
]

LANGUAGE_CODE = 'en-us'
TIME_ZONE = 'Africa/Accra'
USE_I18N = True
USE_TZ = True

# Static & Media
# FORCE_SCRIPT_NAME = '/94arr'

# Tell the template engine where to route asset requests
STATIC_URL = "/static/"
STATIC_ROOT = BASE_DIR / "staticfiles"

STATICFILES_DIRS = [
    BASE_DIR / "static",
]
STORAGES = {
    'default': {
        'BACKEND': 'django.core.files.storage.FileSystemStorage',
    },
    'staticfiles': {
        'BACKEND': 'whitenoise.storage.CompressedManifestStaticFilesStorage',
    },
}
WHITENOISE_MANIFEST_STRICT = False

MEDIA_URL = '/media/'
MEDIA_ROOT = BASE_DIR / 'media'

DEFAULT_AUTO_FIELD = 'django.db.models.BigAutoField'

# Crispy Forms
CRISPY_ALLOWED_TEMPLATE_PACKS = 'bootstrap5'
CRISPY_TEMPLATE_PACK = 'bootstrap5'

# Django Allauth
ACCOUNT_LOGIN_METHODS = {'email'}
ACCOUNT_EMAIL_REQUIRED = True
ACCOUNT_USERNAME_REQUIRED = True
# Only administrator accounts may authenticate; public signup is disabled.
ACCOUNT_EMAIL_VERIFICATION = 'none'
ACCOUNT_AUTHENTICATION_METHOD = 'email'
LOGIN_REDIRECT_URL = '/dashboard/'
LOGOUT_REDIRECT_URL = '/'
# LOGIN_URL='/accounts/login/'
ACCOUNT_FORMS = {
    'login': 'apps.gh_accounts.forms.CustomLoginForm',
    'signup': 'apps.gh_accounts.forms.CustomSignupForm',
    'reset_password': 'apps.gh_accounts.forms.CustomResetPasswordForm'
}

# DRF
REST_FRAMEWORK = {
    'DEFAULT_AUTHENTICATION_CLASSES': [
        'rest_framework.authentication.SessionAuthentication',
        'rest_framework.authentication.TokenAuthentication',
    ],
    'DEFAULT_PERMISSION_CLASSES': [
        'rest_framework.permissions.IsAuthenticated',
    ],
    'DEFAULT_FILTER_BACKENDS': [
        'django_filters.rest_framework.DjangoFilterBackend',
    ],
    'DEFAULT_PAGINATION_CLASS': 'rest_framework.pagination.PageNumberPagination',
    'PAGE_SIZE': 20,
    'DEFAULT_THROTTLE_CLASSES': [
        'rest_framework.throttling.AnonRateThrottle',
        'rest_framework.throttling.UserRateThrottle',
    ],
    'DEFAULT_THROTTLE_RATES': {
        'anon': '100/hour',
        'user': '1000/hour',
        'bid': '60/minute',
    },
}

# Celery
CELERY_BROKER_URL = config('REDIS_URL', default='redis://localhost:6379')
CELERY_RESULT_BACKEND = 'django-db'
CELERY_BEAT_SCHEDULER = 'django_celery_beat.schedulers:DatabaseScheduler'
CELERY_TIMEZONE = 'Africa/Accra'
CELERY_TASK_SERIALIZER = 'json'
CELERY_RESULT_SERIALIZER = 'json'

# Email
# Email Configuration

EMAIL_BACKEND = config(
    'EMAIL_BACKEND',
    default='django.core.mail.backends.smtp.EmailBackend'
)

EMAIL_HOST = config(
    'EMAIL_HOST',
    default='smtp.gmail.com'
)

EMAIL_PORT = config(
    'EMAIL_PORT',
    default='587'
)

# Prevent empty EMAIL_PORT from crashing the application
EMAIL_PORT = int(EMAIL_PORT or 587)

EMAIL_HOST_USER = config(
    'EMAIL_HOST_USER',
    default=''
)

EMAIL_HOST_PASSWORD = config(
    'EMAIL_HOST_PASSWORD',
    default=''
)

EMAIL_USE_TLS = config(
    'EMAIL_USE_TLS',
    default=True,
    cast=bool
)

EMAIL_USE_SSL = config(
    'EMAIL_USE_SSL',
    default=False,
    cast=bool
)

DEFAULT_FROM_EMAIL = config(
    'DEFAULT_FROM_EMAIL',
    default=EMAIL_HOST_USER
)
CONTACT_EMAIL = config('CONTACT_EMAIL', default='info@94arr.com')

SERVER_EMAIL = config(
    'SERVER_EMAIL',
    default=DEFAULT_FROM_EMAIL
)

# Paystack
PAYSTACK_PUBLIC_KEY = config('PAYSTACK_PUBLIC_KEY', default='pk_test_xxxx')
PAYSTACK_SECRET_KEY = config('PAYSTACK_SECRET_KEY', default='sk_test_xxxx')
CRON_SECRET = config('CRON_SECRET', default='')
VERCEL_CRON_ENABLED = config('VERCEL_CRON_ENABLED', default=True, cast=bool)
PAYSTACK_BASE_URL = 'https://api.paystack.co'

# Meta WhatsApp Business API
WHATSAPP_API_TOKEN = config('WHATSAPP_API_TOKEN', default='')
WHATSAPP_PHONE_NUMBER_ID = config('WHATSAPP_PHONE_NUMBER_ID', default='')
WHATSAPP_BUSINESS_ACCOUNT_ID = config('WHATSAPP_BUSINESS_ACCOUNT_ID', default='')

# Cloudflare API and R2 (S3-compatible media storage)
CLOUDFLARE_API_TOKEN = config('CLOUDFLARE_API_TOKEN', default='')
CLOUDFLARE_ACCOUNT_ID = config('CLOUDFLARE_ACCOUNT_ID', default='')
CLOUDFLARE_ZONE_ID = config('CLOUDFLARE_ZONE_ID', default='')
CLOUDFLARE_R2_ACCESS_KEY_ID = config('CLOUDFLARE_R2_ACCESS_KEY_ID', default='')
CLOUDFLARE_R2_SECRET_ACCESS_KEY = config('CLOUDFLARE_R2_SECRET_ACCESS_KEY', default='')
CLOUDFLARE_R2_BUCKET_NAME = config('CLOUDFLARE_R2_BUCKET_NAME', default='')
CLOUDFLARE_R2_PUBLIC_DOMAIN = config('CLOUDFLARE_R2_PUBLIC_DOMAIN', default='')

# Auction Platform Settings
AUCTION_SNIPER_EXTENSION_MINUTES = 5       # Extend auction by 5 mins if bid near end
AUCTION_SNIPER_THRESHOLD_MINUTES = 5       # Trigger if bid placed within last 5 mins
AUCTION_MAX_IMAGES_PER_LISTING = 20
AUCTION_FEATURED_LISTING_PRICE_GHS = 50    # GHS per featured listing

# Escrow & Commission
PLATFORM_COMMISSION_PERCENT = 5           # 5% platform fee
ESCROW_RELEASE_DAYS = 7                   # Days before escrow auto-releases

# KYC
KYC_REQUIRED_FOR_HIGH_VALUE = True
KYC_HIGH_VALUE_THRESHOLD_GHS = 5000

# Axes (brute force protection)
AXES_FAILURE_LIMIT = 5
AXES_COOLOFF_TIME = 1  # hours

# CORS
CORS_ALLOWED_ORIGINS = config('CORS_ALLOWED_ORIGINS', default='', cast=Csv())
CORS_ALLOW_CREDENTIALS = True

# Security
SECURE_BROWSER_XSS_FILTER = True
X_FRAME_OPTIONS = 'SAMEORIGIN'

# Cache
CACHES = {
    "default": {
        "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
        "LOCATION": "94arr-cache",
    }
}
# Error logging
# LOG_DIR = os.path.join(BASE_DIR, "logs")
# os.makedirs(LOG_DIR, exist_ok=True)

# LOGGING = {
#     "version": 1,
#     "disable_existing_loggers": False,
#     "formatters": {
#         "verbose": {
#             "format": "{levelname} {asctime} {module} {process:d} {thread:d} {message}",
#             "style": "{",
#         },
#     },
#     "handlers": {
#         "django_file": {
#             "level": "ERROR",
#             "class": "logging.FileHandler",
#             "filename": os.path.join(LOG_DIR, "django_errors.log"),
#             "formatter": "verbose",
#         },
#     },
#     "loggers": {
#         "django": {
#             "handlers": ["django_file"],
#             "level": "ERROR",
#             "propagate": False,
#         },
#     },
# }

# Detect Vercel/serverless environment
if IS_VERCEL:

    LOGGING = {
        "version": 1,
        "disable_existing_loggers": False,

        "formatters": {
            "verbose": {
                "format": "{levelname} {asctime} {module} {process:d} {thread:d} {message}",
                "style": "{",
            },
            "simple": {
                "format": "{levelname}: {message}",
                "style": "{",
            },
        },

        "handlers": {
            "console": {
                "class": "logging.StreamHandler",
                "formatter": "verbose",
            },
        },

        "root": {
            "handlers": ["console"],
            "level": "INFO",
        },

        "loggers": {
            "django": {
                "handlers": ["console"],
                "level": "INFO",
                "propagate": False,
            },

            "django.request": {
                "handlers": ["console"],
                "level": "ERROR",
                "propagate": False,
            },

            "auction_platform": {
                "handlers": ["console"],
                "level": "INFO",
                "propagate": False,
            },
        },
    }

else:

    LOG_DIR = BASE_DIR / "logs"
    os.makedirs(LOG_DIR, exist_ok=True)

    LOGGING = {
        "version": 1,
        "disable_existing_loggers": False,

        "formatters": {
            "verbose": {
                "format": "{levelname} {asctime} {module} {process:d} {thread:d} {message}",
                "style": "{",
            },
        },

        "handlers": {
            "file": {
                "level": "INFO",
                "class": "logging.FileHandler",
                "filename": LOG_DIR / "django.log",
                "formatter": "verbose",
            },

            "console": {
                "class": "logging.StreamHandler",
                "formatter": "verbose",
            },
        },

        "root": {
            "handlers": ["console", "file"],
            "level": "INFO",
        },
    }