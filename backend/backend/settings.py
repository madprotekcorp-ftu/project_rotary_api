"""
Django settings for the Mrs. Hosur 2027 backend (Rotary Event Ticketing System).

All environment-specific values come from the repository-root .env file.
"""

import os
from pathlib import Path

from django.core.exceptions import ImproperlyConfigured
from dotenv import load_dotenv

# Build paths inside the project like this: BASE_DIR / 'subdir'.
BASE_DIR = Path(__file__).resolve().parent.parent
REPO_DIR = BASE_DIR.parent

# Load environment variables from the repository-root .env file (if present).
load_dotenv(REPO_DIR / '.env')


def env(name, default=None):
    return os.getenv(name, default)


def env_bool(name, default=False):
    return str(os.getenv(name, str(default))).lower() in ('true', '1', 'yes')


def env_int(name, default):
    return int(os.getenv(name, default))


def env_list(name, default=''):
    return [item.strip() for item in os.getenv(name, default).split(',') if item.strip()]


def require_env(name):
    value = os.getenv(name)
    if not value:
        raise ImproperlyConfigured(f'Missing required environment variable: {name}')
    return value


DJANGO_ENV = env('DJANGO_ENV', 'development')

# SECURITY WARNING: keep the secret key used in production secret!
SECRET_KEY = require_env('SECRET_KEY')

# SECURITY WARNING: don't run with debug turned on in production!
DEBUG = env_bool('DEBUG', False)

ALLOWED_HOSTS = env_list('ALLOWED_HOSTS', 'localhost,127.0.0.1')


# Application definition

INSTALLED_APPS = [
    'django.contrib.admin',
    'django.contrib.auth',
    'django.contrib.contenttypes',
    'django.contrib.sessions',
    'django.contrib.messages',
    'django.contrib.staticfiles',
    # Third-party apps
    'rest_framework',
    'corsheaders',
    'drf_spectacular',
    # Local apps
    'api',
    'audit',
    'accounts',
    'events',
    'content',
    'messaging',
    'registrations',
    'payments',
    'tickets',
    'attendance',
]

MIDDLEWARE = [
    # CorsMiddleware must be placed before CommonMiddleware.
    'corsheaders.middleware.CorsMiddleware',
    'django.middleware.security.SecurityMiddleware',
    'django.contrib.sessions.middleware.SessionMiddleware',
    'django.middleware.common.CommonMiddleware',
    'django.middleware.csrf.CsrfViewMiddleware',
    'django.contrib.auth.middleware.AuthenticationMiddleware',
    'django.contrib.messages.middleware.MessageMiddleware',
    'django.middleware.clickjacking.XFrameOptionsMiddleware',
]

ROOT_URLCONF = 'backend.urls'

# The contract uses paths without trailing slashes; never redirect.
APPEND_SLASH = False

TEMPLATES = [
    {
        'BACKEND': 'django.template.backends.django.DjangoTemplates',
        'DIRS': [],
        'APP_DIRS': True,
        'OPTIONS': {
            'context_processors': [
                'django.template.context_processors.request',
                'django.contrib.auth.context_processors.auth',
                'django.contrib.messages.context_processors.messages',
            ],
        },
    },
]

WSGI_APPLICATION = 'backend.wsgi.application'


# Database (MySQL only)

DATABASES = {
    'default': {
        'ENGINE': 'django.db.backends.mysql',
        'NAME': require_env('DB_NAME'),
        'USER': require_env('DB_USER'),
        'PASSWORD': require_env('DB_PASSWORD'),
        'HOST': env('DB_HOST', '127.0.0.1'),
        'PORT': env('DB_PORT', '3306'),
        'CONN_MAX_AGE': 60,
        'CONN_HEALTH_CHECKS': True,
        'OPTIONS': {
            'charset': 'utf8mb4',
            'isolation_level': 'read committed',
            'init_command': "SET sql_mode='STRICT_TRANS_TABLES', default_storage_engine=INNODB",
        },
        'TEST': {
            'NAME': 'test_rotary_db',
            'CHARSET': 'utf8mb4',
            'COLLATION': 'utf8mb4_0900_ai_ci',
        },
    }
}

DEFAULT_AUTO_FIELD = 'django.db.models.BigAutoField'

AUTH_USER_MODEL = 'accounts.AdminUser'

PASSWORD_HASHERS = [
    'django.contrib.auth.hashers.Argon2PasswordHasher',
    'django.contrib.auth.hashers.PBKDF2PasswordHasher',
]

AUTH_PASSWORD_VALIDATORS = [
    {'NAME': 'django.contrib.auth.password_validation.UserAttributeSimilarityValidator'},
    {
        'NAME': 'django.contrib.auth.password_validation.MinimumLengthValidator',
        'OPTIONS': {'min_length': 10},
    },
    {'NAME': 'django.contrib.auth.password_validation.CommonPasswordValidator'},
    {'NAME': 'django.contrib.auth.password_validation.NumericPasswordValidator'},
]


# Internationalization: store UTC, render IST (+05:30).

LANGUAGE_CODE = 'en-us'
TIME_ZONE = 'Asia/Kolkata'
USE_I18N = True
USE_TZ = True


# Static and uploaded files

STATIC_URL = 'static/'
STATIC_ROOT = REPO_DIR / 'var' / 'static'

# Public files (site images, sponsor logos) are served under MEDIA_URL.
MEDIA_URL = '/media/'
MEDIA_ROOT = Path(env('MEDIA_ROOT', str(REPO_DIR / 'var' / 'media')))

# Private files (photos, ID proofs, payment acknowledgements, PDFs) are never
# served directly; only through short-lived signed URLs.
PRIVATE_MEDIA_ROOT = Path(env('PRIVATE_MEDIA_ROOT', str(REPO_DIR / 'var' / 'private')))
SIGNED_URL_SECONDS = 600                    # documents (ID proofs, admin file viewer)
THUMBNAIL_URL_SECONDS = 24 * 3600           # contestant photo thumbnails (spec 14 D7)
EXPORT_SIGNED_URL_SECONDS = 24 * 3600

MAX_UPLOAD_BYTES = 10 * 1024 * 1024
DATA_UPLOAD_MAX_MEMORY_SIZE = 12 * 1024 * 1024
FILE_UPLOAD_MAX_MEMORY_SIZE = 12 * 1024 * 1024


# CORS (React frontend)

CORS_ALLOWED_ORIGINS = env_list('CORS_ORIGINS', 'http://localhost:5173,http://127.0.0.1:5173')
CSRF_TRUSTED_ORIGINS = CORS_ALLOWED_ORIGINS


# Caches (Redis when REDIS_URL is set, otherwise in-process for development)

if env('REDIS_URL'):
    CACHES = {
        'default': {
            'BACKEND': 'django.core.cache.backends.redis.RedisCache',
            'LOCATION': env('REDIS_URL'),
        }
    }
else:
    CACHES = {
        'default': {
            'BACKEND': 'django.core.cache.backends.locmem.LocMemCache',
            'LOCATION': 'mrs-hosur-dev',
        }
    }


# Django REST Framework

REST_FRAMEWORK = {
    'DEFAULT_AUTHENTICATION_CLASSES': ['accounts.authentication.JWTAuthentication'],
    'DEFAULT_PERMISSION_CLASSES': ['rest_framework.permissions.IsAuthenticated'],
    'DEFAULT_RENDERER_CLASSES': ['rest_framework.renderers.JSONRenderer'],
    'DEFAULT_PARSER_CLASSES': [
        'rest_framework.parsers.JSONParser',
        'rest_framework.parsers.MultiPartParser',
        'rest_framework.parsers.FormParser',
    ],
    'EXCEPTION_HANDLER': 'api.exceptions.contract_exception_handler',
    'DEFAULT_SCHEMA_CLASS': 'api.schema.ContractAutoSchema',
    'DATETIME_FORMAT': '%Y-%m-%dT%H:%M:%S%:z',
    'DATE_FORMAT': '%Y-%m-%d',
    'UNAUTHENTICATED_USER': 'django.contrib.auth.models.AnonymousUser',
    # The contract uses ?format=csv|xlsx for exports; DRF must not treat it as a renderer switch.
    'URL_FORMAT_OVERRIDE': None,
    'DEFAULT_THROTTLE_RATES': {
        'otp_send_mobile_burst': '1/30s',
        'otp_send_mobile_hour': '5/hour',
        'otp_send_ip_burst': '1/30s',
        'otp_send_ip_hour': '5/hour',
        'otp_verify_ip': '30/min',
        'admin_login_ip': '10/min',
        'public_post_ip': '20/min',
    },
}

THROTTLING_ENABLED = env_bool('THROTTLING_ENABLED', True)


# drf-spectacular (OpenAPI / Swagger)

SPECTACULAR_SETTINGS = {
    'TITLE': 'Mrs. Hosur 2027 API',
    'DESCRIPTION': 'Backend API for the Mrs. Hosur 2027 event platform (shared contract v1).',
    'VERSION': '1.0.0',
    'SERVE_INCLUDE_SCHEMA': False,
    'SCHEMA_PATH_PREFIX': '/api/v1',
}


# Authentication tokens

JWT_SECRET = require_env('JWT_SECRET')
JWT_ALGORITHM = 'HS256'
JWT_ISSUER = 'mrs-hosur-api'
ACCESS_TOKEN_MINUTES = env_int('ACCESS_TOKEN_MINUTES', 60)
REFRESH_TOKEN_DAYS = env_int('REFRESH_TOKEN_DAYS', 30)
OTP_PEPPER = require_env('OTP_PEPPER')
OTP_TTL_SECONDS = 300
OTP_MAX_ATTEMPTS = 5
OTP_RESEND_SECONDS = 30
ADMIN_MAX_FAILED_LOGINS = 5
ADMIN_LOCK_MINUTES = 15


# URLs used in links and payment return addresses

SITE_URL = env('SITE_URL', 'http://localhost:5173').rstrip('/')
API_PUBLIC_URL = env('API_PUBLIC_URL', 'http://127.0.0.1:8000').rstrip('/')


# External integrations (development defaults are mocks/console providers)

PAYMENT_GATEWAY = env('PAYMENT_GATEWAY', 'mock')
MOCK_GATEWAY_SECRET = env('MOCK_GATEWAY_SECRET', '')

# Omniware (Federal Bank) - used when PAYMENT_GATEWAY=omniware
OMNIWARE_BASE_URL = env('OMNIWARE_BASE_URL', 'https://pgbiz.omniware.in')
OMNIWARE_API_KEY = env('OMNIWARE_API_KEY', '')
OMNIWARE_SALT = env('OMNIWARE_SALT', '')
OMNIWARE_MODE = env('OMNIWARE_MODE', 'TEST').upper()            # TEST or LIVE
OMNIWARE_LINK_MINUTES = env_int('OMNIWARE_LINK_MINUTES', 15)    # payment link lifetime (minimum 15)
OMNIWARE_DEFAULT_CITY = env('OMNIWARE_DEFAULT_CITY', 'Hosur')   # Omniware requires city and zip code
OMNIWARE_DEFAULT_ZIP = env('OMNIWARE_DEFAULT_ZIP', '635109')    # (pending bank confirmation)
if PAYMENT_GATEWAY == 'omniware' and not (OMNIWARE_API_KEY and OMNIWARE_SALT):
    raise ImproperlyConfigured('OMNIWARE_API_KEY and OMNIWARE_SALT are required when PAYMENT_GATEWAY=omniware')
if OMNIWARE_MODE not in ('TEST', 'LIVE'):
    raise ImproperlyConfigured('OMNIWARE_MODE must be TEST or LIVE')
SMS_PROVIDER = env('SMS_PROVIDER', 'console')
# Development only: every OTP becomes this code (the frontend's browser tests use 123456). Empty = off.
DEV_FIXED_OTP = env('DEV_FIXED_OTP', '')
if DEV_FIXED_OTP and not (len(DEV_FIXED_OTP) == 6 and DEV_FIXED_OTP.isdigit()):
    raise ImproperlyConfigured('DEV_FIXED_OTP must be 6 digits')
WHATSAPP_PROVIDER = env('WHATSAPP_PROVIDER', 'mock')
EMAIL_PROVIDER = env('EMAIL_PROVIDER', 'console')
EMAIL_FROM = env('EMAIL_FROM', 'Mrs. Hosur 2027 <noreply@example.invalid>')
MAILERS = {
    'default': {'BACKEND': 'django.core.mail.backends.console.EmailBackend'},
}

if DJANGO_ENV == 'production':
    if DEBUG:
        raise ImproperlyConfigured('DEBUG must be False in production')
    if PAYMENT_GATEWAY == 'mock':
        raise ImproperlyConfigured('The mock payment gateway cannot be used in production')
    if DEV_FIXED_OTP:
        raise ImproperlyConfigured('DEV_FIXED_OTP must not be set in production')
    if PAYMENT_GATEWAY == 'omniware' and OMNIWARE_MODE != 'LIVE':
        raise ImproperlyConfigured('OMNIWARE_MODE must be LIVE in production')
    if 'console' in (SMS_PROVIDER, EMAIL_PROVIDER) or WHATSAPP_PROVIDER == 'mock':
        raise ImproperlyConfigured('Console/mock messaging providers cannot be used in production')
    SECURE_PROXY_SSL_HEADER = ('HTTP_X_FORWARDED_PROTO', 'https')
    SECURE_SSL_REDIRECT = True
    SECURE_HSTS_SECONDS = 31536000
    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True


LOGGING = {
    'version': 1,
    'disable_existing_loggers': False,
    'handlers': {'console': {'class': 'logging.StreamHandler'}},
    'loggers': {
        'mrs_hosur': {'handlers': ['console'], 'level': 'INFO'},
    },
}
