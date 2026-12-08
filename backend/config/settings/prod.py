from .base import *  # noqa: F403
from .base import ALLOWED_HOSTS, env

# Fixo: em produção o debug não pode ser ligado pelo ambiente.
DEBUG = False

# Atrás do Traefik: ele termina o HTTPS e fala HTTP com o gunicorn, avisando o protocolo
# original neste header. Sem isso o Django acha que a requisição é HTTP e entra em loop
# com o SECURE_SSL_REDIRECT. Só é seguro porque a api não publica porta: todo acesso
# passa pelo Traefik, que sobrescreve o header.
SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
SECURE_SSL_REDIRECT = True
# O healthcheck do container fala HTTP direto com o gunicorn, sem passar pelo proxy.
SECURE_REDIRECT_EXEMPT = [r"^api/health$"]
ALLOWED_HOSTS = [*ALLOWED_HOSTS, "localhost"]

# O Traefik também manda o HSTS; aqui ele vale mesmo se o proxy mudar.
SECURE_HSTS_SECONDS = 60 * 60 * 24 * 365
SECURE_HSTS_INCLUDE_SUBDOMAINS = True
# Preload põe o domínio na lista embutida dos navegadores e é difícil de desfazer:
# decisão para depois de o HTTPS estar estável.
SILENCED_SYSTEM_CHECKS = ["security.W021"]

SESSION_COOKIE_SECURE = True
CSRF_COOKIE_SECURE = True
CSRF_TRUSTED_ORIGINS = env.list("DJANGO_CSRF_TRUSTED_ORIGINS")
# O endereço público (https://...) para o link do e-mail; sem SITE_URL vale a 1ª origem do CSRF.
SITE_URL = env("SITE_URL", default=CSRF_TRUSTED_ORIGINS[0])

# O REMOTE_ADDR é o IP do Traefik: o axes lê o IP real do X-Forwarded-For.
AXES_CLIENT_IP_CALLABLE = "core.ip.ip_do_cliente"

# A documentação interativa e o schema só servem para desenvolver.
API_DOCS = False

# Sem isto o Django de produção (DEBUG=False) não escreve os erros 500 em lugar nenhum.
# Tudo no stdout; o daemon do Docker guarda e rotaciona.
LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {
        "simples": {"format": "{asctime} {levelname} {name}: {message}", "style": "{"},
    },
    "handlers": {
        "console": {"class": "logging.StreamHandler", "formatter": "simples"},
    },
    "root": {"handlers": ["console"], "level": "INFO"},
}
