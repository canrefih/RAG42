import os

from django.core.management.utils import get_random_secret_key


# Ephemeral key for this stateless development scaffold. Set a stable key
# through the environment before adding sessions or authentication.
SECRET_KEY = os.environ.get("DJANGO_SECRET_KEY") or get_random_secret_key()
DEBUG = os.environ.get("DJANGO_DEBUG", "False") == "True"
ALLOWED_HOSTS = os.environ.get(
    "DJANGO_ALLOWED_HOSTS", "localhost,127.0.0.1,backend,nginx"
).split(",")

ROOT_URLCONF = "config.urls"
WSGI_APPLICATION = "config.wsgi.application"
INSTALLED_APPS = [
    "django.contrib.contenttypes", #registre
    "django.contrib.auth", #give USER GROUP and PERMISSION
    "django.contrib.sessions", #User Session reminder
    "accounts", #Model table user
    "documents", #Model table documents
]
MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware", #Session's cookies
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware", #need for sessionmdleware to se request.user
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.postgresql",
        "HOST": os.environ.get("POSTGRES_HOST", "postgres"),
        "PORT": os.environ.get("POSTGRES_PORT", "5432"),
        "NAME": os.environ.get("POSTGRES_DB", "rag42"),
        "USER": os.environ.get("POSTGRES_USER", "rag42"),
        "PASSWORD": os.environ.get("POSTGRES_PASSWORD", ""),
    }
}

LANGUAGE_CODE = "en-us"
TIME_ZONE = "UTC"
USE_TZ = True
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
AUTH_USER_MODEL = "accounts.User"
OIDC_CLIENT_ID = os.environ.get("OIDC_CLIENT_ID", "")
OIDC_CLIENT_SECRET = os.environ.get("OIDC_CLIENT_SECRET", "")
OIDC_METADATA_URL = os.environ.get("OIDC_METADATA_URL", "")
SECURE_COOKIES = os.environ.get("DJANGO_SECURE_COOKIES", "False") == "True"
SESSION_COOKIE_SECURE = SECURE_COOKIES
CSRF_COOKIE_SECURE = SECURE_COOKIES
AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"}, #MDP to near form username
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"}, #mdp to short
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},#mdp to easy to find
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"}, # unique password with numbers
]

