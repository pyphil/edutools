"""
Django settings for edutools_site project.

"""

from pathlib import Path
import os
import sqlite3
import environ
from django.core.exceptions import ImproperlyConfigured

# Build paths inside the project like this: BASE_DIR / 'subdir'.
BASE_DIR = Path(__file__).resolve().parent.parent

env = environ.Env()

env.read_env(BASE_DIR / '.env')

SECRET_KEY = env('SECRET_KEY')

DEBUG = env.bool('DEBUG', default=False)

ALLOWED_HOSTS = env.list(
    'ALLOWED_HOSTS',
    default=['localhost', '127.0.0.1'] if DEBUG else []
)

# E-mails are sent by SMTP or through the Microsoft Graph API with OAuth
EMAIL_BACKENDS = {
    'smtp': 'django.core.mail.backends.smtp.EmailBackend',
    'graph': 'accounts.graph_mail.GraphEmailBackend',
}
EMAIL_TRANSPORT = env('EMAIL_TRANSPORT', default='smtp').strip().lower() or 'smtp'
if EMAIL_TRANSPORT not in EMAIL_BACKENDS:
    raise ImproperlyConfigured("EMAIL_TRANSPORT in the .env file must be 'smtp' or 'graph'.")
EMAIL_BACKEND = EMAIL_BACKENDS[EMAIL_TRANSPORT]

# SMTP
EMAIL_USE_TLS = env.bool('EMAIL_USE_TLS', default=True)
EMAIL_HOST = env('EMAIL_HOST', default='')
EMAIL_PORT = env.int('EMAIL_PORT', default=587)
EMAIL_HOST_USER = env('EMAIL_HOST_USER', default='')
EMAIL_HOST_PASSWORD = env('EMAIL_HOST_PASSWORD', default='')

# Microsoft Graph
MS_GRAPH_TENANT_ID = env('MS_GRAPH_TENANT_ID', default='').strip()
MS_GRAPH_CLIENT_ID = env('MS_GRAPH_CLIENT_ID', default='').strip()
MS_GRAPH_CLIENT_SECRET = env('MS_GRAPH_CLIENT_SECRET', default='').strip()

DEFAULT_FROM_EMAIL = env('DEFAULT_FROM_EMAIL', default='')

# Links in registration and password reset e-mails always use https unless disabled
EMAIL_LINKS_USE_HTTPS = env.bool('EMAIL_LINKS_USE_HTTPS', default=True)

# Registration links expire after this many hours
ACCOUNTS_REGISTRATION_LINK_TIMEOUT_HOURS = env.int('ACCOUNTS_REGISTRATION_LINK_TIMEOUT_HOURS', default=48)

# Enable if eduTools runs behind a reverse proxy that terminates TLS and sets X-Forwarded-Proto
if env.bool('USE_SECURE_PROXY_SSL_HEADER', default=False):
    SECURE_PROXY_SSL_HEADER = ('HTTP_X_FORWARDED_PROTO', 'https')

# Logging: errors when sending e-mails are written
# to the console / web server error log and optionally to LOG_FILE.
LOG_FILE = env('LOG_FILE', default='')
LOGGING = {
    'version': 1,
    'disable_existing_loggers': False,
    'formatters': {
        'simple': {'format': '{asctime} {levelname} {name}: {message}', 'style': '{'},
    },
    'handlers': {
        'console': {'class': 'logging.StreamHandler', 'formatter': 'simple'},
        **({'file': {'class': 'logging.FileHandler', 'filename': LOG_FILE, 'formatter': 'simple'}}
           if LOG_FILE else {}),
    },
    'loggers': {
        'accounts': {
            'handlers': ['console', 'file'] if LOG_FILE else ['console'],
            'level': 'INFO',
            'propagate': False,
        },
        'appointment': {
            'handlers': ['console', 'file'] if LOG_FILE else ['console'],
            'level': 'INFO',
            'propagate': False,
        },
        'edutools_home': {
            'handlers': ['console', 'file'] if LOG_FILE else ['console'],
            'level': 'INFO',
            'propagate': False,
        },
        'terminfinder': {
            'handlers': ['console', 'file'] if LOG_FILE else ['console'],
            'level': 'INFO',
            'propagate': False,
        },
        'devicelist': {
            'handlers': ['console', 'file'] if LOG_FILE else ['console'],
            'level': 'INFO',
            'propagate': False,
        },
        'WLANCodesWebApp': {
            'handlers': ['console', 'file'] if LOG_FILE else ['console'],
            'level': 'INFO',
            'propagate': False,
        },
        'django.contrib.auth': {
            'handlers': ['console', 'file'] if LOG_FILE else ['console'],
            'level': 'WARNING',
            'propagate': False,
        },
    },
}


# Application definition

INSTALLED_APPS = [
    'django.contrib.admin',
    'django.contrib.auth',
    'django.contrib.contenttypes',
    'django.contrib.sessions',
    'django.contrib.messages',
    'django.contrib.staticfiles',
    'edutools_home',
    'WLANCodesWebApp',
    'codeimport',
    'accounts',
    'buchungstool',
    'userlist',
    'devicelist',
    'buchungstool_settings',
    'mkr',
    'qrcode_generator',
    'library_manager',
    'appointment',
    'activity',
    'clubs',
    'eduCards',
    'terminfinder',
    'dsb',
    'upload',
    'django_ckeditor_5',
]

MIDDLEWARE = [
    'django.middleware.security.SecurityMiddleware',
    'django.contrib.sessions.middleware.SessionMiddleware',
    'django.middleware.common.CommonMiddleware',
    'django.middleware.csrf.CsrfViewMiddleware',
    'django.contrib.auth.middleware.AuthenticationMiddleware',
    'django.contrib.messages.middleware.MessageMiddleware',
    'django.middleware.clickjacking.XFrameOptionsMiddleware',
    # add rate limit middleware to get custom error page for rate limit errors
    'django_ratelimit.middleware.RatelimitMiddleware',
]

RATELIMIT_VIEW = "accounts.views.rate_limit_exceeded_view"

ROOT_URLCONF = 'edutools_site.urls'

TEMPLATES = [
    {
        'BACKEND': 'django.template.backends.django.DjangoTemplates',
        'DIRS': [ BASE_DIR / 'templates'],
        'APP_DIRS': True,
        'OPTIONS': {
            'context_processors': [
                'django.template.context_processors.debug',
                'django.template.context_processors.request',
                # add media for logo via context processor
                'django.template.context_processors.media',
                'django.contrib.auth.context_processors.auth',
                'django.contrib.messages.context_processors.messages',
                # make institution name and logo available to all base templates
                'edutools_home.context_processors.get_institution',
                # get logout url for base.html via context processor
                'buchungstool.context_processors.get_logout_url',
                # get login hint for login.html
                'edutools_home.context_processors.get_login_hint',
                # get legal notice link for edutools_base
                'edutools_home.context_processors.get_legal_notice',
                # get privacy policy link for edutools_base
                'edutools_home.context_processors.get_privacy_policy',
            ],
        },
    },
]

WSGI_APPLICATION = 'edutools_site.wsgi.application'


# Database
# https://docs.djangoproject.com/en/4.1/ref/settings/#databases

# In WAL mode, reading and writing do not block each other. SQLite versions before 3.51.3 can in very rare cases
# damage a database in this mode (https://sqlite.org/wal.html#walresetbug), so they keep the default mode.
# 3.44.6 and 3.50.7 contain the fix as well.
SQLITE_WAL = (
    sqlite3.sqlite_version_info >= (3, 51, 3)
    or (3, 50, 7) <= sqlite3.sqlite_version_info < (3, 51)
    or (3, 44, 6) <= sqlite3.sqlite_version_info < (3, 45)
)

DATABASES = {
    'default': {
        'ENGINE': 'django.db.backends.sqlite3',
        'NAME': BASE_DIR / 'db.sqlite3',
        'OPTIONS': {
            # Transactions take the write lock right away and wait for each other. By default, a transaction
            # that starts with a query fails with "database is locked" if somebody else is writing.
            'transaction_mode': 'IMMEDIATE',
            # seconds to wait for the lock
            'timeout': 20,
            **({'init_command': 'PRAGMA journal_mode=WAL'} if SQLITE_WAL else {}),
        },
    }
}

DATA_UPLOAD_MAX_NUMBER_FIELDS = 2000

# Password validation
# https://docs.djangoproject.com/en/4.1/ref/settings/#auth-password-validators

AUTH_PASSWORD_VALIDATORS = [
    {
        'NAME': 'django.contrib.auth.password_validation.UserAttributeSimilarityValidator',
    },
    {
        'NAME': 'django.contrib.auth.password_validation.MinimumLengthValidator',
    },
    {
        'NAME': 'django.contrib.auth.password_validation.CommonPasswordValidator',
    },
    {
        'NAME': 'django.contrib.auth.password_validation.NumericPasswordValidator',
    },
]


# Internationalization
# https://docs.djangoproject.com/en/4.1/topics/i18n/

LANGUAGE_CODE = 'de-de'

# TIME_ZONE = 'UTC'
TIME_ZONE = 'Europe/Berlin'

USE_I18N = True

USE_TZ = True


# Static files (CSS, JavaScript, Images)
# https://docs.djangoproject.com/en/4.1/howto/static-files/

STATIC_URL = 'static/'
STATIC_ROOT = os.path.join(BASE_DIR, 'public/static')

# media root should be kept private on the webserver, so files are served through
# Django with a view which can be access restricted
MEDIA_ROOT = os.path.join(BASE_DIR, 'media')

# Default primary key field type
# https://docs.djangoproject.com/en/4.1/ref/settings/#default-auto-field

DEFAULT_AUTO_FIELD = 'django.db.models.BigAutoField'

LOGIN_REDIRECT_URL = "/"
LOGOUT_REDIRECT_URL = "/"

CKEDITOR_5_CONFIGS = {
    'default': {
        'toolbar': [
            'heading',
            '|',
            'bold',
            'italic',
            'link',
            'bulletedList',
            'numberedList',
            'blockQuote',
            # 'imageUpload',
            ],
    },
    'extends': {
        'toolbar': [
            'heading',
            '|',
            'outdent',
            'indent',
            '|',
            'bold',
            'italic',
            'link',
            'underline',
            'strikethrough',
            'code',
            'subscript',
            'superscript',
            'highlight',
            '|',
            'codeBlock',
            'sourceEditing',
            # 'insertImage',
            'bulletedList',
            'numberedList',
            # 'todoList',
            '|',
            'blockQuote',
            # 'imageUpload',
            '|',
            'fontSize',
            'fontFamily',
            'fontColor',
            'fontBackgroundColor',
            # 'mediaEmbed',
            'removeFormat',
            'insertTable',
            ],
        'table': {
            'contentToolbar': [
                'tableColumn',
                'tableRow',
                'mergeTableCells',
                'tableProperties',
                'tableCellProperties'
                ],
        },
        'wordCount': {
            'displayWords': False,
            'displayCharacters': False
        }
    }
}
