#!/usr/bin/env bash
# Porta de entrada do deploy automático (GitHub Actions). À mão, use infra/deploy.sh.
#
# A chave do CI fica no ~/.ssh/authorized_keys do deploy presa a este script:
#   restrict,command="/srv/mappacfo-pm/infra/deploy-ci.sh" ssh-ed25519 AAAA... ci-deploy
# Seja o que for que o CI mande, aqui só chega como $SSH_ORIGINAL_COMMAND, e só é aceito o
# SHA completo de um commit que está na main. Quem roubar a chave só consegue republicar
# uma versão que já está na main.
set -euo pipefail

LOGS="$HOME/deploys"

main() {
  cd "$(dirname "$0")/.."
  local sha="${SSH_ORIGINAL_COMMAND:-}"
  [[ "$sha" =~ ^[0-9a-f]{40}$ ]] || { echo "Esperado o SHA completo de um commit." >&2; exit 2; }

  git fetch --quiet origin main
  git merge-base --is-ancestor "$sha" origin/main 2>/dev/null || {
    echo "${sha:0:7} não está na main." >&2
    exit 2
  }
  # Um deploy atrasado não volta a versão: se o que está no ar já contém este commit, para aqui.
  if [ "$(git rev-parse HEAD)" != "$sha" ] && git merge-base --is-ancestor "$sha" HEAD; then
    echo "==> No ar já está $(git rev-parse --short HEAD), que contém ${sha:0:7}. Nada a fazer."
    exit 0
  fi

  # Repositório público: o log do Actions é público. Lá aparecem só as etapas (==>); a saída
  # completa fica aqui, um arquivo por deploy (os 30 últimos).
  mkdir -p "$LOGS"
  local log
  log="$LOGS/$(date +%Y-%m-%d_%H%M%S)_${sha:0:7}.log"
  local status=0
  infra/deploy.sh "$sha" >"$log" 2>&1 || status=$?
  grep '^==>' "$log" || true
  find "$LOGS" -maxdepth 1 -name '*.log' | sort | head -n -30 | xargs -r rm -f --
  if [ "$status" -ne 0 ]; then
    echo "Deploy falhou (código $status). Log completo na VPS: $log" >&2
    exit 1
  fi
}

# "; exit" na mesma linha: o deploy troca este arquivo no meio da execução, e o bash não pode
# continuar lendo o arquivo novo depois que main() terminar.
main "$@"; exit
