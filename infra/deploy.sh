#!/usr/bin/env bash
# Publica uma versão no servidor (rodar como deploy, em /srv/mappacfo-pm).
#
#   infra/deploy.sh               # o que está na main do GitHub
#   infra/deploy.sh v2026.11.15   # rollback: uma tag ou commit anterior
#
# Tudo fica dentro de main(): o git checkout troca este próprio arquivo no meio da
# execução, e o bash só lê a função inteira antes de começar.
set -euo pipefail

main() {
  cd "$(dirname "$0")/.."
  local ref="${1:-origin/main}"

  if [ ! -f .env ]; then
    echo "Falta o .env de produção: rode infra/gerar-env.sh <dominio>." >&2
    exit 1
  fi

  git fetch --quiet --tags --prune origin
  git checkout --quiet --detach "$ref"
  echo "==> Publicando $(git log -1 --format='%h %s (%cd)' --date=short)"

  # Migração não se desfaz: o backup é o caminho de volta se a versão nova estragar o banco.
  # Só quando o banco já está no ar (na primeira publicação ainda não há o que guardar).
  if [ -n "$(docker compose ps -q --status running db)" ]; then
    echo "==> Backup pre-deploy"
    infra/backup/backup.sh pre-deploy
  fi

  echo "==> Traefik"
  # -p explícito: o COMPOSE_PROJECT_NAME do .env do mappa não pode renomear esta pilha.
  docker compose -p traefik -f infra/traefik/compose.yaml up -d --wait

  echo "==> Build"
  docker compose build --pull

  echo "==> Migrações"
  docker compose run --rm api python manage.py migrate --noinput

  echo "==> Subindo"
  # --wait: só termina com os healthchecks verdes; se a api não subir, o deploy falha.
  docker compose up -d --wait --remove-orphans

  docker image prune -f >/dev/null
  echo "==> Publicado: $(git rev-parse --short HEAD)"
}

main "$@"; exit
