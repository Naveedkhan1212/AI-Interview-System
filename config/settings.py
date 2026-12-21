"""
Django settings for the Automated AI Interview System.

All secrets (SECRET_KEY, database password) come from the .env file,
never from this file. This keeps passwords out of GitHub.
"""
import os
from pathlib import Path

from django.utils.translation import gettext_lazy as _
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")


def env_bool(name, default=False):
    return os.getenv(name, str(default)).strip().lower() in ("1", "true", "yes", "on")


# ---------------------------------------------------------------- Security
SECRET_KEY = os.getenv("DJANGO_SECRET_KEY")
if not SECRET_KEY:
    raise RuntimeError("DJANGO_SECRET_KEY is missing. Copy .env.example to .env and set it.")

DEBUG = env_bool("DJANGO_DEBUG", True)
ALLOWED_HOSTS = [h.strip() for h in os.getenv("DJANGO_ALLOWED_HOSTS", "127.0.0.1,localhost").split(",") if h.strip()]

if not DEBUG:
    # Extra protection when the app is deployed for real
    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True
    SECURE_CONTENT_TYPE_NOSNIFF = True
    # Phase 13: HTTPS options. They are switched on in .env once the site really runs on HTTPS
    # (turning them on without HTTPS would lock you out), so their defaults keep today's behaviour.
    SECURE_SSL_REDIRECT = env_bool("DJANGO_SECURE_SSL_REDIRECT", False)
    SECURE_HSTS_SECONDS = int(os.getenv("DJANGO_HSTS_SECONDS", "0"))
    SECURE_HSTS_INCLUDE_SUBDOMAINS = env_bool("DJANGO_HSTS_INCLUDE_SUBDOMAINS", False)
    if len(SECRET_KEY) < 32 or SECRET_KEY.startswith("change-me"):
        raise RuntimeError("DJANGO_SECRET_KEY is too weak for DEBUG=False. Use a long random value (32+ characters).")

# Only when a reverse proxy (Nginx, a load balancer) terminates HTTPS and sets X-Forwarded-Proto
if env_bool("DJANGO_BEHIND_HTTPS_PROXY", False):
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
# Needed for form posts when the site is served from an https:// address, e.g. https://interviews.example.com
CSRF_TRUSTED_ORIGINS = [o.strip() for o in os.getenv("DJANGO_CSRF_TRUSTED_ORIGINS", "").split(",") if o.strip()]

# ------------------------------------------------------------ Applications
INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    # Our apps
    "apps.accounts",
    "apps.jobs",
    "apps.cv_analysis",
    "apps.interviews",
    "apps.reports",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.locale.LocaleMiddleware",  # picks the user's language
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",  # CSRF protection
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "config.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.debug",
                "django.template.context_processors.request",
                "django.template.context_processors.i18n",
                "config.context_processors.limits",
                "config.context_processors.review_counts",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

WSGI_APPLICATION = "config.wsgi.application"

# ---------------------------------------------------------------- Database
# MySQL with utf8mb4 so names/answers in ANY language (Urdu, Arabic, Chinese...) are stored correctly.
DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.mysql",
        "NAME": os.getenv("DB_NAME", "ai_interview_db"),
        "USER": os.getenv("DB_USER", "root"),
        "PASSWORD": os.getenv("DB_PASSWORD", ""),
        "HOST": os.getenv("DB_HOST", "127.0.0.1"),
        "PORT": os.getenv("DB_PORT", "3306"),
        "OPTIONS": {
            "charset": "utf8mb4",
            "init_command": "SET sql_mode='STRICT_TRANS_TABLES'",
        },
    }
}

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# ---------------------------------------------------------------- Passwords
AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator", "OPTIONS": {"min_length": 8}},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

# ------------------------------------------------ Internationalization (i18n)
LANGUAGE_CODE = "en"
LANGUAGES = [
    ("en", _("English")),
    ("ur", _("Urdu")),
    ("ar", _("Arabic")),
    ("fr", _("French")),
    ("de", _("German")),
    ("es", _("Spanish")),
]
LOCALE_PATHS = [BASE_DIR / "locale"]
USE_I18N = True
USE_L10N = True
TIME_ZONE = "UTC"  # store everything in UTC; show local time to each user later
USE_TZ = True

# ------------------------------------------------------- Static & media files
STATIC_URL = "static/"
STATICFILES_DIRS = [BASE_DIR / "static"]
STATIC_ROOT = BASE_DIR / "staticfiles"

MEDIA_URL = "media/"
MEDIA_ROOT = BASE_DIR / "media"

# CV upload rules (Phase 6)
CV_MAX_UPLOAD_MB = 5
CV_MAX_PAGES = 15
CV_MIN_TEXT_CHARS = 100
DATA_UPLOAD_MAX_MEMORY_SIZE = 6 * 1024 * 1024

# CV files live here. This folder is NOT served as a website address (privacy).
PRIVATE_MEDIA_ROOT = BASE_DIR / "private_media"

# --------------------------------------------------------------- Local AI
OLLAMA_BASE_URL = os.getenv("OLLAMA_BASE_URL", "http://127.0.0.1:11434")
OLLAMA_MODEL = os.getenv("OLLAMA_MODEL", "qwen2.5:3b")
LLM_TIMEOUT = int(os.getenv("LLM_TIMEOUT", "120"))        # seconds to wait for one answer (CPU models are slow)
LLM_NUM_CTX = int(os.getenv("LLM_NUM_CTX", "4096"))        # how much text the model can read at once
LLM_KEEP_ALIVE = os.getenv("LLM_KEEP_ALIVE", "30m")        # keep the model in memory between questions

# Interviews (Phase 9)
INTERVIEW_NUM_QUESTIONS = int(os.getenv("INTERVIEW_NUM_QUESTIONS", "6"))  # 4 to 15
INTERVIEW_BACKGROUND = env_bool("INTERVIEW_BACKGROUND", True)             # prepare questions in a background thread
INTERVIEW_MAX_FOLLOWUPS = int(os.getenv("INTERVIEW_MAX_FOLLOWUPS", "1"))  # follow-up questions per main question
EVAL_SEMANTIC_ENABLED = env_bool("EVAL_SEMANTIC_ENABLED", True)           # use the Sentence Transformers model when available
DISPUTE_WINDOW_DAYS = int(os.getenv("DISPUTE_WINDOW_DAYS", "14"))         # how long after scoring a candidate may dispute
EMBEDDING_MODEL = os.getenv("EMBEDDING_MODEL", "paraphrase-multilingual-MiniLM-L12-v2")

# ------------------------------------------------- Authentication (Phase 3)
AUTH_USER_MODEL = "accounts.User"  # our custom user with a `role` field
AUTHENTICATION_BACKENDS = ["apps.accounts.backends.EmailOrUsernameBackend"]

LOGIN_URL = "accounts:login"
LOGIN_REDIRECT_URL = "accounts:dashboard"
LOGOUT_REDIRECT_URL = "home"

SESSION_COOKIE_AGE = 60 * 60 * 8  # stay logged in for 8 hours
SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SAMESITE = "Lax"

# Make Django's "error" messages use Bootstrap's "danger" colour
from django.contrib.messages import constants as message_constants  # noqa: E402

MESSAGE_TAGS = {message_constants.ERROR: "danger"}
