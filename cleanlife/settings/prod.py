import dj_database_url
from .base import *  # noqa: F401, F403
from .base import env, BASE_DIR  # noqa: F401

DEBUG = False

DATABASES = {
    "default": dj_database_url.config(
        default=env("DATABASE_URL", default=""),
        conn_max_age=600,
        ssl_require=True,
    )
}

EMAIL_BACKEND = "django.core.mail.backends.smtp.EmailBackend"

SECURE_SSL_REDIRECT = True
SECURE_HSTS_SECONDS = 31536000
SECURE_HSTS_INCLUDE_SUBDOMAINS = True
SECURE_HSTS_PRELOAD = True
SESSION_COOKIE_SECURE = True
CSRF_COOKIE_SECURE = True
SECURE_BROWSER_XSS_FILTER = True
X_FRAME_OPTIONS = "DENY"
SECURE_CONTENT_TYPE_NOSNIFF = True

CSRF_TRUSTED_ORIGINS = [env("SITE_URL", default="https://cleanlife.onrender.com")]
