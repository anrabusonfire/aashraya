import os
from pathlib import Path
import dj_database_url

BASE_DIR = Path(__file__).resolve().parents[2]
SECRET_KEY = os.environ.get('DJANGO_SECRET_KEY', 'local-only-change-before-deployment-aashraya')
DEBUG = os.environ.get('DJANGO_DEBUG', 'false').lower() == 'true'
# The application now uses real source data only; synthetic fixtures are not enabled by startup.
DEMO_MODE = False
if not DEBUG and (SECRET_KEY.startswith(('local-','change-')) or len(SECRET_KEY)<50 or DEMO_MODE):
    raise RuntimeError('Production requires a secret key and DEMO_MODE=false.')
ALLOWED_HOSTS = os.environ.get('DJANGO_ALLOWED_HOSTS', 'localhost,127.0.0.1,testserver').split(',')
INSTALLED_APPS = ['django.contrib.admin','django.contrib.auth','django.contrib.contenttypes','django.contrib.sessions','django.contrib.messages','core','django.contrib.staticfiles','rest_framework','drf_spectacular','scraper']
MIDDLEWARE = ['django.middleware.security.SecurityMiddleware','django.contrib.sessions.middleware.SessionMiddleware','django.middleware.common.CommonMiddleware','django.middleware.csrf.CsrfViewMiddleware','django.contrib.auth.middleware.AuthenticationMiddleware','django.contrib.messages.middleware.MessageMiddleware','django.middleware.clickjacking.XFrameOptionsMiddleware','core.security.HeadersMiddleware']
ROOT_URLCONF = 'config.urls'
TEMPLATES = [{'BACKEND':'django.template.backends.django.DjangoTemplates','DIRS':[],'APP_DIRS':True,'OPTIONS':{'context_processors':['django.template.context_processors.request','django.contrib.auth.context_processors.auth','django.contrib.messages.context_processors.messages']}}]
DATABASES = {'default': dj_database_url.parse(os.environ.get('DATABASE_URL', 'postgresql://aashraya:local_dev_password@127.0.0.1:5432/aashraya'), conn_max_age=0 if DEBUG else 60)}
AUTH_USER_MODEL = 'core.User'
AUTH_PASSWORD_VALIDATORS = [{'NAME':'django.contrib.auth.password_validation.UserAttributeSimilarityValidator'},{'NAME':'django.contrib.auth.password_validation.MinimumLengthValidator','OPTIONS':{'min_length':10}},{'NAME':'django.contrib.auth.password_validation.CommonPasswordValidator'},{'NAME':'django.contrib.auth.password_validation.NumericPasswordValidator'}]
TIME_ZONE = 'Asia/Kathmandu'
USE_TZ = True
LANGUAGE_CODE = 'en'
STATIC_URL = '/static/'
STATIC_ROOT = BASE_DIR / 'staticfiles'
DEFAULT_AUTO_FIELD = 'django.db.models.BigAutoField'
SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SAMESITE = 'Lax'
SESSION_COOKIE_SECURE = not DEBUG
CSRF_COOKIE_SECURE = not DEBUG
CSRF_TRUSTED_ORIGINS = os.environ.get('APP_ORIGIN','http://localhost:5173,http://127.0.0.1:5173').split(',')
SECURE_SSL_REDIRECT = not DEBUG
SECURE_PROXY_SSL_HEADER = ('HTTP_X_FORWARDED_PROTO', 'https')
SECURE_CONTENT_TYPE_NOSNIFF = True
SECURE_HSTS_SECONDS = 0 if DEBUG else 31536000
X_FRAME_OPTIONS = 'DENY'
REST_FRAMEWORK = {'DEFAULT_AUTHENTICATION_CLASSES':['rest_framework.authentication.SessionAuthentication'],'DEFAULT_PERMISSION_CLASSES':['rest_framework.permissions.IsAuthenticated'],'DEFAULT_SCHEMA_CLASS':'drf_spectacular.openapi.AutoSchema','DEFAULT_THROTTLE_RATES':{'auth':'20/hour'},'EXCEPTION_HANDLER':'core.security.exception_handler'}
SPECTACULAR_SETTINGS = {'TITLE':'Aashraya API','VERSION':'1.0.0','COMPONENT_SPLIT_REQUEST':True}

# Ingestion is independent of citizen APIs; local model output is saved as drafts.
SCRAPER_ENABLED = os.environ.get('SCRAPER_ENABLED','true').lower()=='true'
SCRAPER_AUTOSTART = os.environ.get('SCRAPER_AUTOSTART','true').lower()=='true'
SCRAPER_REQUIRE_EXPLICIT_POLICY = os.environ.get('SCRAPER_REQUIRE_EXPLICIT_POLICY','false' if DEBUG or DEMO_MODE else 'true').lower()=='true'
SCRAPER_USER_AGENT = os.environ.get('SCRAPER_USER_AGENT','AashrayaBot/0.1 (+mailto:creationdistrict25@gmail.com)')
SCRAPER_ARCHIVE_ROOT = os.environ.get('SCRAPER_ARCHIVE_ROOT',str(BASE_DIR/'.local/scraper-archive'))
SCRAPER_IPC_ROOT = os.environ.get('SCRAPER_IPC_ROOT',str(BASE_DIR/'.local/scraper-ipc'))
SCRAPER_PARSER_MODE = os.environ.get('SCRAPER_PARSER_MODE','ipc')
SCRAPER_PARSER_ISOLATION = os.environ.get('SCRAPER_PARSER_ISOLATION','local')
SCRAPER_LOG_ROOT = os.environ.get('SCRAPER_LOG_ROOT',str(BASE_DIR/'.local'))
SCRAPER_SETUP_MAX_REQUESTS = 28
SCRAPER_SETUP_MAX_SECTIONS = 6
SCRAPER_AI_ENDPOINT = os.environ.get('SCRAPER_AI_ENDPOINT','')
SCRAPER_AI_MODEL = os.environ.get('SCRAPER_AI_MODEL','')
SCRAPER_AI_API_KEY = os.environ.get('SCRAPER_AI_API_KEY','')
SCRAPER_AI_ENABLED = os.environ.get('SCRAPER_AI_ENABLED','true').lower()=='true'
SCRAPER_MAX_HTML_BYTES = int(os.environ.get('SCRAPER_MAX_HTML_BYTES','5242880'))
SCRAPER_MAX_FILE_BYTES = int(os.environ.get('SCRAPER_MAX_FILE_BYTES','41943040'))

# Local structured scheme extraction. The model only creates drafts, never publication approval.
QWEN_ENABLED = os.environ.get('QWEN_ENABLED','true').lower()=='true'
QWEN_MODEL = os.environ.get('QWEN_MODEL','qwen3.5:4b')
QWEN_ENDPOINT = os.environ.get('QWEN_ENDPOINT','http://127.0.0.1:11434')
QWEN_MAX_TEXT_BYTES = 16000
QWEN_MAX_OUTPUT_TOKENS = 4096
QWEN_CONTEXT_TOKENS = 16384
QWEN_TIMEOUT_SECONDS = 600
