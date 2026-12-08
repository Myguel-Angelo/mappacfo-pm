"""Settings comuns a todos os ambientes.

Tudo que muda entre ambientes ou é segredo vem de variável de ambiente (12-factor).
Ver .env.example na raiz do repositório.
"""

from datetime import timedelta
from pathlib import Path

import environ

# backend/
BASE_DIR = Path(__file__).resolve().parent.parent.parent

env = environ.Env()

SECRET_KEY = env("DJANGO_SECRET_KEY")
DEBUG = env.bool("DJANGO_DEBUG", default=False)
ALLOWED_HOSTS = env.list("DJANGO_ALLOWED_HOSTS", default=[])

DATABASES = {"default": env.db("DATABASE_URL")}


# Application definition

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "django.contrib.postgres",
    "simple_history",
    "axes",
    "contas",
    "anotacoes",
    "mappas",
    "administracao",
    "efetivo",
]

AUTH_USER_MODEL = "contas.Usuario"

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "core.limite.LimiteDeCorpoMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
    # Registra request.user como autor de cada mudança no histórico.
    "simple_history.middleware.HistoryRequestMiddleware",
    # Por último: troca a resposta do login pela de bloqueio quando o axes bloqueia.
    "axes.middleware.AxesMiddleware",
]

ROOT_URLCONF = "config.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

WSGI_APPLICATION = "config.wsgi.application"


# Password validation
# https://docs.djangoproject.com/en/5.2/ref/settings/#auth-password-validators

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

# Argon2 para senhas novas; PBKDF2 fica para verificar hashes antigos e migrar no próximo login.
PASSWORD_HASHERS = [
    "django.contrib.auth.hashers.Argon2PasswordHasher",
    "django.contrib.auth.hashers.PBKDF2PasswordHasher",
]


# Sessão e cookies
# CSRF_COOKIE_HTTPONLY continua False: o frontend lê o token do cookie.

SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SAMESITE = "Lax"
CSRF_COOKIE_SAMESITE = "Lax"
SESSION_COOKIE_AGE = 60 * 60 * 12  # 12 horas
SESSION_EXPIRE_AT_BROWSER_CLOSE = False


# Limite de tentativas de login (django-axes)

AUTHENTICATION_BACKENDS = [
    "axes.backends.AxesStandaloneBackend",  # antes dos outros: barra quem está bloqueado
    "contas.login.NomeDeGuerraBackend",  # o login do sistema ("CAD BRUNO" + senha)
    "django.contrib.auth.backends.ModelBackend",  # só o admin do Django, pela numérica
]

AXES_FAILURE_LIMIT = 5
AXES_COOLOFF_TIME = timedelta(minutes=15)
# Bloqueia a combinação conta + IP: os cadetes saem pelo mesmo IP da rede da academia,
# então bloquear só pelo IP derrubaria todo mundo por causa dos erros de um. A "conta" é a
# numérica de quem o nome de guerra digitado aponta (com a tolerância a erro de digitação),
# para que variar a grafia não dê tentativas a mais.
AXES_LOCKOUT_PARAMETERS = [["username", "ip_address"]]
AXES_USERNAME_CALLABLE = "contas.login.usuario_do_axes"
AXES_RESET_ON_SUCCESS = True
AXES_LOCKOUT_CALLABLE = "contas.bloqueio.resposta_bloqueio"
# Em produção o IP vem do X-Forwarded-For posto pelo Traefik (prod.py, core.ip).


# Documentação interativa da API (/api/docs) e schema (/api/openapi.json): desligados em prod.

API_DOCS = True


# Tamanho padrão das listas paginadas da API (o frontend manda page_size explícito)

NINJA_PAGINATION_PER_PAGE = 20


# Internationalization

LANGUAGE_CODE = "pt-br"
TIME_ZONE = "America/Sao_Paulo"
USE_I18N = True
USE_TZ = True


# Controle do efetivo
# O serviço vai de uma passagem à seguinte: antes desta hora ainda é o serviço do dia anterior.
# A escala diz 1º QTU das 07h às 19h e 2º QTU das 19h às 07h.
EFETIVO_HORA_PASSAGEM = env.int("EFETIVO_HORA_PASSAGEM", default=7)
# Funções da escala que fazem o controle direto (comparadas sem acento, caixa e espaço).
EFETIVO_FUNCOES_CONTROLE_DIRETO = env.list(
    "EFETIVO_FUNCOES_CONTROLE_DIRETO", default=["CAD de Dia", "AUX de Oficial"]
)
# Só cadetes a partir deste ano do curso veem e fazem o controle do efetivo. O ano é a posição
# da turma entre as ativas, da mais nova (1º) para a mais antiga.
EFETIVO_ANO_MINIMO = env.int("EFETIVO_ANO_MINIMO", default=3)
# Quantos dias de cada cadete a TV e a página do efetivo mostram.
EFETIVO_DIAS_HISTORICO = env.int("EFETIVO_DIAS_HISTORICO", default=5)


# Arquivos privados (o mappa): volume próprio, fora do MEDIA_ROOT, nunca servido pelo proxy.
# Só saem por view autenticada. O volume precisa entrar no backup junto com o banco (fase 8).
PRIVATE_STORAGE_ROOT = env("PRIVATE_STORAGE_ROOT", default="/data/privado")

# Recuperação de senha por e-mail. Sem EMAIL_HOST o envio falha e só o log da api mostra
# (a resposta é sempre a mesma, para não revelar se há cadastro); o administrador continua
# podendo redefinir a senha pelo painel.
EMAIL_BACKEND = env("EMAIL_BACKEND", default="django.core.mail.backends.smtp.EmailBackend")
EMAIL_HOST = env("EMAIL_HOST", default="")
EMAIL_PORT = env.int("EMAIL_PORT", default=587)
EMAIL_HOST_USER = env("EMAIL_HOST_USER", default="")
EMAIL_HOST_PASSWORD = env("EMAIL_HOST_PASSWORD", default="")
EMAIL_USE_TLS = env.bool("EMAIL_USE_TLS", default=True)
# Envia fora da requisição (ver contas/recuperacao.py); os testes desligam.
EMAIL_EM_SEGUNDO_PLANO = env.bool("EMAIL_EM_SEGUNDO_PLANO", default=True)
EMAIL_TIMEOUT = 10  # segundos: um SMTP fora do ar não pode travar um worker
DEFAULT_FROM_EMAIL = env("DEFAULT_FROM_EMAIL", default="MAPPA CFO <nao-responda@localhost>")
# O link do e-mail usa isto, nunca o Host da requisição (que o cliente controla).
SITE_URL = env("SITE_URL", default="http://localhost:5173")
# O link de redefinição vale por 1 hora (e só uma vez: a troca da senha o invalida).
PASSWORD_RESET_TIMEOUT = 60 * 60


# Static files

STATIC_URL = "static/"

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
