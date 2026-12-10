import os
from pathlib import Path
from urllib.parse import quote

from kombu import Queue

BASE_DIR = Path(__file__).resolve().parent.parent
SECRET_KEY = os.environ.get("DJANGO_SECRET_KEY", "chave-local-da-bilheteria-demonstracao")
DEBUG = False
ALLOWED_HOSTS = os.environ.get("DJANGO_ALLOWED_HOSTS", "localhost,127.0.0.1").split(",")
ROOT_URLCONF = "config.urls"
WSGI_APPLICATION = "config.wsgi.application"
INSTALLED_APPS = [
    "django.contrib.admin", "django.contrib.auth", "django.contrib.contenttypes",
    "django.contrib.sessions", "django.contrib.messages", "django.contrib.staticfiles",
    "vendas",
]
MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]
TEMPLATES = [{
    "BACKEND": "django.template.backends.django.DjangoTemplates",
    "DIRS": [BASE_DIR / "templates"],
    "APP_DIRS": True,
    "OPTIONS": {"context_processors": [
        "django.template.context_processors.request",
        "django.contrib.auth.context_processors.auth",
        "django.contrib.messages.context_processors.messages",
    ]},
}]
DATABASES = {"default": {
    "ENGINE": "django.db.backends.postgresql",
    "NAME": os.environ.get("POSTGRES_DB", "bilheteria"),
    "USER": os.environ.get("POSTGRES_USER", "bilheteria"),
    "PASSWORD": os.environ.get("POSTGRES_PASSWORD", "bilheteria_local"),
    "HOST": os.environ.get("POSTGRES_HOST", "127.0.0.1"),
    "PORT": os.environ.get("POSTGRES_PORT", "5432"),
}}
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
LANGUAGE_CODE = "pt-br"
TIME_ZONE = "America/Sao_Paulo"
USE_TZ = True
STATIC_URL = "/static/"
STATIC_ROOT = BASE_DIR / "staticfiles"
STATICFILES_DIRS = [BASE_DIR / "static"]

BROKER_USER = os.environ.get("RABBITMQ_DEFAULT_USER", "bilheteria")
BROKER_PASSWORD = os.environ.get("RABBITMQ_DEFAULT_PASS", "filas_local")
BROKER_HOST = os.environ.get("RABBITMQ_HOST", "127.0.0.1")
BROKER_PORT = os.environ.get("RABBITMQ_PORT", "5672")
CELERY_BROKER_URL = f"amqp://{quote(BROKER_USER, safe='')}:{quote(BROKER_PASSWORD, safe='')}@{BROKER_HOST}:{BROKER_PORT}//"
RABBIT_MANAGEMENT_URL = os.environ.get("RABBIT_MANAGEMENT_URL", f"http://{BROKER_HOST}:15672")
CELERY_BROKER_CONNECTION_RETRY_ON_STARTUP = True
CELERY_BROKER_CONNECTION_TIMEOUT = 3
CELERY_BROKER_TRANSPORT_OPTIONS = {"confirm_publish": True}
CELERY_TASK_QUEUES = tuple(Queue(nome, routing_key=nome, durable=True) for nome in (
    "pagamentos", "ingressos", "notificacoes",
))
CELERY_TASK_DEFAULT_QUEUE = "pagamentos"
CELERY_TASK_CREATE_MISSING_QUEUES = False
CELERY_TASK_ACKS_LATE = True
CELERY_TASK_REJECT_ON_WORKER_LOST = True
CELERY_WORKER_CANCEL_LONG_RUNNING_TASKS_ON_CONNECTION_LOSS = True
CELERY_WORKER_PREFETCH_MULTIPLIER = 1
CELERY_TASK_IGNORE_RESULT = True
CELERY_ACCEPT_CONTENT = ["json"]
CELERY_WORKER_SEND_TASK_EVENTS = True

PAGAMENTO_SEGUNDOS = int(os.environ.get("PAGAMENTO_SEGUNDOS", "8"))
EMISSAO_SEGUNDOS = int(os.environ.get("EMISSAO_SEGUNDOS", "4"))
if not 5 <= PAGAMENTO_SEGUNDOS <= 10 or not 3 <= EMISSAO_SEGUNDOS <= 5:
    raise ValueError("Configure 5–10 segundos para pagamento e 3–5 para emissão.")
