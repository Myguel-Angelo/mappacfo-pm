#!/usr/bin/env bash
# Backup local do MAPPA na própria VPS: banco (pg_dump) + mappas (volume privado).
#
#   infra/backup/backup.sh              # diário, pelo cron (infra/backup/instalar-cron.sh)
#   infra/backup/backup.sh pre-deploy   # antes das migrações, chamado pelo deploy.sh
#   infra/backup/backup.sh pre-restore  # antes de um restore, chamado pelo restore.sh
#
# Cada backup é uma pasta com banco.dump, mappas.tar.gz e SHA256SUMS. A pasta só aparece
# com o nome final depois de conferida: backup pela metade nunca parece completo.
#
# Retenção: 7 diários, 4 semanais (domingo), 12 mensais (dia 1), 5 pré-deploy e 5
# pré-restore. Semanal e mensal são hard links do diário: não ocupam espaço a mais.
#
# Só protege contra erro humano, migração ruim e dado corrompido. Perder a VPS perde os
# backups junto: copiar para fora (just baixar-backup) até existir envio externo.
set -euo pipefail
umask 077

DESTINO="${BACKUP_DIR:-$HOME/backups/mappacfo}"

manter() {  # manter <pasta> <quantos>: apaga os mais antigos (os nomes ordenam por data)
  local pasta="$1" quantos="$2"
  [ -d "$pasta" ] || return 0
  find "$pasta" -mindepth 1 -maxdepth 1 -type d -not -name '.*' | sort | head -n "-$quantos" \
    | xargs -r rm -rf --
}

main() {
  local tipo="${1:-diario}"
  case "$tipo" in diario | pre-deploy | pre-restore) ;; *) echo "Uso: $0 [diario|pre-deploy|pre-restore]" >&2; exit 2 ;; esac

  cd "$(dirname "$0")/../.."
  mkdir -p "$DESTINO"/{diario,semanal,mensal,pre-deploy,pre-restore}

  # Cron e deploy no mesmo minuto não podem escrever ao mesmo tempo.
  exec 9>"$DESTINO/.trava"
  flock -w 600 9 || { echo "Outro backup não terminou em 10 min." >&2; exit 1; }

  local nome
  nome="$(date +%Y-%m-%d_%H%M%S)"
  [ "$tipo" != diario ] && nome="${nome}_$(git rev-parse --short HEAD)"
  local parcial="$DESTINO/$tipo/.parcial-$nome"
  # Expande agora: no fim do script a variável local já não existe.
  # shellcheck disable=SC2064
  trap "rm -rf '$parcial'" EXIT
  mkdir "$parcial"

  # -Fc: formato custom, comprimido, restaurável tabela a tabela. Consistente com o banco no ar.
  # </dev/null: sem isso o exec engole o stdin de quem chamou (o resto de um heredoc, por ex.).
  docker compose exec -T db sh -c 'pg_dump -Fc -U "$POSTGRES_USER" "$POSTGRES_DB"' \
    </dev/null >"$parcial/banco.dump"
  # O dump só vale se o pg_restore consegue ler o índice dele.
  docker compose exec -T db pg_restore --list <"$parcial/banco.dump" >/dev/null

  docker compose exec -T api tar -czf - -C /data privado </dev/null >"$parcial/mappas.tar.gz"
  tar -tzf "$parcial/mappas.tar.gz" >/dev/null

  (cd "$parcial" && sha256sum banco.dump mappas.tar.gz >SHA256SUMS)
  mv "$parcial" "$DESTINO/$tipo/$nome"
  trap - EXIT

  if [ "$tipo" = diario ]; then
    [ "$(date +%u)" = 7 ] && cp -al "$DESTINO/diario/$nome" "$DESTINO/semanal/$nome"
    [ "$(date +%d)" = 01 ] && cp -al "$DESTINO/diario/$nome" "$DESTINO/mensal/$nome"
    manter "$DESTINO/diario" 7
    manter "$DESTINO/semanal" 4
    manter "$DESTINO/mensal" 12
  else
    manter "$DESTINO/$tipo" 5
  fi

  echo "$(date '+%F %T') ok $tipo/$nome banco=$(du -h "$DESTINO/$tipo/$nome/banco.dump" | cut -f1)"
}

main "$@"
