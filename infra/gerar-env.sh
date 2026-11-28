#!/usr/bin/env bash
# Cria o .env de produção na raiz do repositório, com segredos aleatórios gerados aqui
# mesmo (nunca passam pelo terminal, pelo histórico do shell nem pelo git).
#
#   infra/gerar-env.sh mappacfo.com.br
#
# Não sobrescreve um .env existente. Os segredos não precisam ser anotados: o banco pode
# ser restaurado com outra senha, e uma SECRET_KEY nova só derruba as sessões abertas.
set -euo pipefail
cd "$(dirname "$0")/.."

dominio="${1:?uso: infra/gerar-env.sh <dominio>}"

if [ -e .env ]; then
  echo ".env já existe; nada foi feito." >&2
  exit 1
fi

segredo() { python3 -c "import secrets; print(secrets.token_urlsafe($1))"; }
senha_db="$(segredo 32)"

umask 077
cat > .env <<EOF
# Produção. Gerado por infra/gerar-env.sh em $(date +%F). Não versionar.

# O compose usa os dois arquivos sem precisar de -f (e nunca carrega o override de dev).
COMPOSE_FILE=compose.yaml:compose.prod.yaml
COMPOSE_PROJECT_NAME=mappacfo
DOMINIO=${dominio}

DJANGO_SETTINGS_MODULE=config.settings.prod
DJANGO_SECRET_KEY=$(segredo 50)
DJANGO_ALLOWED_HOSTS=${dominio}
DJANGO_CSRF_TRUSTED_ORIGINS=https://${dominio}

POSTGRES_DB=mappacfo
POSTGRES_USER=mappacfo
POSTGRES_PASSWORD=${senha_db}
DATABASE_URL=postgres://mappacfo:${senha_db}@db:5432/mappacfo
EOF

echo ".env criado para ${dominio} (permissão 600)."
