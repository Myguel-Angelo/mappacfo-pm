from .base import *  # noqa: F403
from .base import env

# Sem SMTP no desenvolvimento: o e-mail sai no log do container (docker compose logs api).
EMAIL_BACKEND = env("EMAIL_BACKEND", default="django.core.mail.backends.console.EmailBackend")

DEBUG = env.bool("DJANGO_DEBUG", default=True)

# O navegador fala com o Vite (localhost:5173), que repassa /api ao Django.
# O .env.example deixa a variável vazia (ela é obrigatória só em prod): vazio usa o padrão.
CSRF_TRUSTED_ORIGINS = env.list("DJANGO_CSRF_TRUSTED_ORIGINS", default=[]) or [
    "http://localhost:5173",
    "http://127.0.0.1:5173",
]

# "api" é o nome do serviço no compose: o container web gera os tipos do frontend
# a partir de http://api:8000/api/openapi.json.
ALLOWED_HOSTS = [*ALLOWED_HOSTS, "api"]  # noqa: F405
