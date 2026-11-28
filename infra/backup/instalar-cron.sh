#!/usr/bin/env bash
# Instala (ou atualiza) o agendamento do backup no crontab do usuário deploy. Sem sudo.
# Rodar de novo não duplica: as linhas marcadas com "# mappa-backup" são substituídas.
#
#   03:00 todo dia  backup diário (antes da janela de reboot automático das 04:00)
#   05:00 domingo   restore de teste do backup mais recente num Postgres descartável
set -euo pipefail

main() {
  local repo log
  repo="$(cd "$(dirname "$0")/../.." && pwd)"
  log="${BACKUP_DIR:-$HOME/backups/mappacfo}/backup.log"
  mkdir -p "$(dirname "$log")"

  {
    crontab -l 2>/dev/null | grep -v '# mappa-backup$' || true
    echo "0 3 * * * $repo/infra/backup/backup.sh >>$log 2>&1 # mappa-backup"
    echo "0 5 * * 0 $repo/infra/backup/restore.sh --testar >>$log 2>&1 # mappa-backup"
  } | crontab -

  crontab -l | grep '# mappa-backup$'
}

main "$@"
