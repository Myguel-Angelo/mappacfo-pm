#!/usr/bin/env bash
# Restaura (ou só testa) um backup feito pelo backup.sh.
#
#   infra/backup/restore.sh --testar [pasta]
#       Restaura num Postgres descartável, sem rede, e compara as contagens com a produção.
#       Não toca no banco de verdade. Sem pasta, usa o diário mais recente. O cron roda isto
#       todo domingo: backup que nunca foi restaurado não é backup.
#
#   infra/backup/restore.sh --aplicar <pasta> --sim-apagar-o-banco-atual
#       Substitui o banco e os mappas de produção pelos do backup. Antes, faz um backup
#       pre-restore do estado atual (dá para voltar). Depois, roda as migrações: um backup
#       antigo sobe para a versão do código que está no ar.
set -euo pipefail
umask 077

DESTINO="${BACKUP_DIR:-$HOME/backups/mappacfo}"
TABELAS="contas_usuario contas_turma anotacoes_anotacao anotacoes_despacho mappas_mappa django_migrations"

conferir() {  # conferir <pasta>: o backup existe e os arquivos são os que foram gravados
  local pasta="$1"
  [ -f "$pasta/SHA256SUMS" ] || { echo "Não é um backup: $pasta" >&2; exit 1; }
  (cd "$pasta" && sha256sum --quiet -c SHA256SUMS) || { echo "Checksum não confere." >&2; exit 1; }
}

contar() {  # contar <comando psql...>: uma linha "tabela n" por tabela
  local sql="" t
  for t in $TABELAS; do sql+="select '$t', count(*) from $t union all "; done
  "$@" -tA -F ' ' -c "${sql% union all }"
}

testar() {
  local pasta="${1:-$(find "$DESTINO/diario" -mindepth 1 -maxdepth 1 -type d -not -name '.*' | sort | tail -1)}"
  [ -n "$pasta" ] || { echo "Nenhum backup diário em $DESTINO/diario." >&2; exit 1; }
  conferir "$pasta"

  # Mesma imagem do banco de produção: o pg_restore precisa ser da mesma versão ou mais novo.
  local imagem nome="mappa-restore-teste-$$"
  imagem="$(docker inspect -f '{{.Config.Image}}' "$(docker compose ps -q db)")"
  # Expande agora: no fim do script a variável local já não existe.
  # shellcheck disable=SC2064
  trap "docker rm -f '$nome' >/dev/null 2>&1 || true" EXIT
  docker run -d --rm --name "$nome" --network none \
    -e POSTGRES_USER=teste -e POSTGRES_PASSWORD=teste -e POSTGRES_DB=teste "$imagem" >/dev/null

  # -h 127.0.0.1: durante a inicialização o Postgres do container sobe um servidor temporário
  # só no socket local; pelo TCP, o pg_isready espera o servidor de verdade.
  local i
  for i in $(seq 60); do
    docker exec "$nome" pg_isready -q -h 127.0.0.1 -U teste && break
    [ "$i" = 60 ] && { echo "Postgres de teste não subiu." >&2; exit 1; }
    sleep 1
  done

  docker exec -i "$nome" pg_restore --no-owner --no-privileges --exit-on-error -U teste -d teste \
    <"$pasta/banco.dump"
  tar -tzf "$pasta/mappas.tar.gz" >/dev/null

  local restaurado atual
  restaurado="$(contar docker exec "$nome" psql -U teste -d teste)"
  # shellcheck disable=SC2016 # expande dentro do container, de propósito
  atual="$(contar docker compose exec -T db sh -c 'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" "$@"' -- </dev/null)"

  echo "Backup: $pasta ($(tar -tzf "$pasta/mappas.tar.gz" | grep -c '\.xlsx$' || true) mappas)"
  printf '%-22s %10s %10s\n' tabela backup producao
  join <(echo "$restaurado" | sort) <(echo "$atual" | sort) | while read -r t b p; do
    printf '%-22s %10s %10s\n' "$t" "$b" "$p"
  done
  echo "$(date '+%F %T') ok restore testado: $(basename "$pasta")"
}

aplicar() {
  local pasta="$1" confirmacao="${2:-}"
  [ "$confirmacao" = --sim-apagar-o-banco-atual ] || {
    echo "Isto substitui o banco de produção. Repita com --sim-apagar-o-banco-atual." >&2
    exit 2
  }
  conferir "$pasta"

  echo "==> Backup do estado atual (pre-restore)"
  "$(dirname "$0")/backup.sh" pre-restore

  echo "==> Parando a api"
  docker compose stop api

  echo "==> Banco"
  docker compose exec -T db sh -c '
    psql -q -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d postgres \
      -c "DROP DATABASE IF EXISTS \"$POSTGRES_DB\" WITH (FORCE)" \
      -c "CREATE DATABASE \"$POSTGRES_DB\" OWNER \"$POSTGRES_USER\""' </dev/null
  docker compose exec -T db sh -c \
    'pg_restore --no-owner --exit-on-error -U "$POSTGRES_USER" -d "$POSTGRES_DB"' <"$pasta/banco.dump"

  echo "==> Mappas"
  docker compose run --rm --no-deps -T --entrypoint sh api \
    -c 'find /data/privado -mindepth 1 -delete && tar -xzf - -C /data' <"$pasta/mappas.tar.gz"

  echo "==> Migrações e api"
  docker compose run --rm api python manage.py migrate --noinput </dev/null
  docker compose up -d --wait api
  echo "==> Restaurado: $(basename "$pasta")"
}

main() {
  cd "$(dirname "$0")/../.."
  case "${1:-}" in
    --testar) testar "${2:-}" ;;
    --aplicar) [ -n "${2:-}" ] || { echo "Falta a pasta do backup." >&2; exit 2; }; aplicar "$2" "${3:-}" ;;
    *) sed -n '2,13p' "$0" | sed 's/^# \{0,1\}//'; exit 2 ;;
  esac
}

main "$@"
