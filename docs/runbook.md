# Runbook de produção

Como o MAPPA CFO roda na VPS e o que fazer no dia a dia e quando algo dá errado. Começado na fase 8; o monitoramento entra aqui quando for montado.

## Visão geral

| Item | Valor |
| --- | --- |
| Endereço | https://mappacfo.com.br (`www` redireciona) |
| Servidor | Ubuntu 24.04 LTS, 4 vCPU, 8 GB de RAM, 96 GB de disco, 2 GB de swap |
| Acesso | `ssh mappa` (usuário `deploy`, só chave; root e senha recusados) |
| Código | `/srv/mappacfo-pm`, clone por deploy key só de leitura |
| DNS | Zona no registro.br: `A` de `@` e `www` para o IP da VPS |

```
internet ─ 80/443 ─► Traefik (pilha "traefik", infra/traefik)
                       ├─ Host(dominio) && /api/*  ─► api (gunicorn) ─► db (Postgres, rede interna)
                       ├─ Host(dominio)            ─► web (nginx com o build do React)
                       └─ Host(www.dominio)        ─► redireciona para dominio
```

O Traefik lê os containers por um `docker-socket-proxy` só de leitura. Ver o [ADR 0003](adr/0003-traefik.md).

## Proteções do servidor

| O quê | Onde | Conferir |
| --- | --- | --- |
| SSH só por chave, sem root, só o usuário `deploy` | `/etc/ssh/sshd_config.d/00-hardening.conf` | `sudo sshd -T \| grep -E 'permitroot\|passwordauth'` |
| Firewall: 22 (limit), 80, 443 tcp/udp | `ufw` | `sudo ufw status verbose` |
| Banimento de IP após 5 falhas de SSH em 10 min, por 1 h | `/etc/fail2ban/jail.local` | `sudo fail2ban-client status sshd` |
| Atualizações de segurança diárias, reboot às 04:00 se preciso | `unattended-upgrades`, `/etc/apt/apt.conf.d/52unattended-reboot` | `/var/log/unattended-upgrades/` |
| Logs do Docker rotacionados (3 × 10 MB por container) | `/etc/docker/daemon.json` | |

O Docker passa por cima do `ufw`: uma porta publicada no compose fica aberta para a internet. Só o Traefik publica portas; banco e api nunca.

Se a chave SSH se perder, a entrada é o console web do provedor, com a senha de root (guardada no gerenciador de senhas).

## Primeira publicação

Uma vez só, no servidor:

```bash
cd /srv/mappacfo-pm
infra/gerar-env.sh mappacfo.com.br   # cria o .env com segredos aleatórios
infra/deploy.sh                      # sobe Traefik e mappa
docker compose exec api python manage.py createsuperuser
infra/backup/instalar-cron.sh        # backup diário e restore de teste semanal
```

O primeiro acesso ao domínio pode levar alguns segundos enquanto o Traefik emite os certificados.

## Deploy

Normalmente é automático: todo push na `main` com o CI verde publica sozinho (veja "Deploy automático"). À mão:

```bash
ssh mappa
cd /srv/mappacfo-pm && infra/deploy.sh
```

O script faz um backup `pre-deploy`, busca a `main`, sobe o Traefik se preciso, faz o build com as imagens base atualizadas, roda as migrações e só termina quando os healthchecks ficam verdes. O repositório fica em "detached HEAD" no commit publicado: `git log -1` mostra o que está no ar.

## Deploy automático

O job `deploy` do [CI](../.github/workflows/ci.yml) roda só em push na `main`, depois que `backend` e `frontend` passam. Ele entra na VPS com uma chave exclusiva e manda apenas o SHA do commit testado.

No servidor, essa chave está no `~/.ssh/authorized_keys` do `deploy` presa a um único comando:

```
restrict,command="/srv/mappacfo-pm/infra/deploy-ci.sh" ssh-ed25519 AAAA... github-actions-deploy-mappacfo
```

- `restrict` tira shell interativo, túnel, encaminhamento de agente e de portas.
- O [deploy-ci.sh](../infra/deploy-ci.sh) só aceita o SHA completo de um commit que está na `main`, e ignora um deploy atrasado (commit que o que está no ar já contém).
- Quem roubar a chave só consegue republicar uma versão que já está na `main`.

O log do Actions é público (repositório público): lá aparecem só as etapas (`==>`). A saída completa de cada deploy fica em `~/deploys/` na VPS (os 30 últimos).

### Configuração (uma vez)

No GitHub, em Settings → Environments → **New environment** `producao`:

| Onde | Nome | Valor |
| --- | --- | --- |
| Deployment branches | Selected branches | `main` (os segredos só ficam disponíveis para jobs da `main`) |
| Environment secrets | `DEPLOY_SSH_KEY` | a chave privada do CI (arquivo inteiro, com as linhas `BEGIN`/`END`) |
| Environment secrets | `DEPLOY_KNOWN_HOSTS` | `<ip> ssh-ed25519 AAAA...`, a chave do servidor (`cat /etc/ssh/ssh_host_ed25519_key.pub` na VPS) |
| Settings → Secrets and variables → Actions → **Variables → Repository variables** | `DEPLOY_HOST` | o IP da VPS. **No repositório, não no environment:** o `if` do job é avaliado antes de entrar no environment, e lá a variável viria vazia (o job seria sempre pulado) |

Opcional: em **Required reviewers**, colocar você mesmo. Aí cada deploy espera um clique de aprovação no GitHub.

Enquanto a variável de repositório `DEPLOY_HOST` não existir, o job é pulado. **Para desligar o deploy automático, apague essa variável.**

### Trocar ou revogar a chave

1. Na VPS, apagar a linha `github-actions-deploy-mappacfo` do `~/.ssh/authorized_keys`: a chave deixa de valer na hora.
2. Gerar outra (`ssh-keygen -t ed25519 -N "" -C github-actions-deploy-mappacfo -f ci-deploy`), pôr a linha com `restrict,command=...` no `authorized_keys` e a privada no secret `DEPLOY_SSH_KEY`.
3. Apagar a cópia local da chave privada.

## Rollback

```bash
infra/deploy.sh <tag ou commit anterior>
```

Migrações não são desfeitas: se a versão nova mudou o banco, a anterior precisa ser compatível com ele, ou é preciso restaurar o backup `pre-deploy` que o próprio deploy fez (veja abaixo).

## Backup

Tudo fica **na própria VPS**, em `~/backups/mappacfo` (pasta `700`, arquivos `600`, só o usuário `deploy`). Isso protege contra erro humano, migração ruim e dado corrompido, **não contra perder a VPS**. Enquanto não há envio externo (o Google Drive está previsto), copie um backup para fora de vez em quando com `just baixar-backup`, a partir do seu PC.

| Quando | O quê | Retenção |
| --- | --- | --- |
| Todo dia às 03:00 (cron) | `backup.sh`: banco + mappas | 7 diários, 4 semanais (domingo), 12 mensais (dia 1) |
| Todo deploy, antes das migrações | `backup.sh pre-deploy` | 5 |
| Todo restore, antes de apagar o banco | `backup.sh pre-restore` | 5 |
| Domingo às 05:00 (cron) | `restore.sh --testar`: restaura o diário mais recente num Postgres descartável e compara as contagens | — |

Cada backup é uma pasta `AAAA-MM-DD_HHMMSS` (com o commit no nome, nos pre-deploy e pre-restore) contendo:

- `banco.dump`: `pg_dump -Fc`, feito com o banco no ar e conferido com `pg_restore --list`.
- `mappas.tar.gz`: o volume `privado` (as planilhas geradas).
- `SHA256SUMS`: o restore recusa um backup cujos arquivos mudaram.

O log fica em `~/backups/mappacfo/backup.log`. **Não há aviso automático se o backup falhar**: confira o log de vez em quando (`tail ~/backups/mappacfo/backup.log`) até existir um monitor de heartbeat.

O agendamento é instalado com `infra/backup/instalar-cron.sh`. Rodar de novo não duplica as linhas. Para conferir: `crontab -l`.

### Testar um backup (não toca na produção)

```bash
infra/backup/restore.sh --testar                                # o diário mais recente
infra/backup/restore.sh --testar ~/backups/mappacfo/mensal/<pasta>
```

### Restaurar em produção

```bash
infra/backup/restore.sh --aplicar ~/backups/mappacfo/diario/<pasta> --sim-apagar-o-banco-atual
```

Faz um backup `pre-restore` do estado atual, para a api, recria o banco, restaura os mappas, roda as migrações e sobe a api. Um backup de uma versão mais antiga sobe para a versão do código que está no ar. Para desfazer, restaure o `pre-restore` que ele acabou de criar.

### Restaurar num servidor novo

1. Seguir a "Primeira publicação" até o `infra/deploy.sh` (sem o `createsuperuser`).
2. Copiar a pasta do backup para `~/backups/mappacfo/diario/` (com `scp` do seu PC).
3. `infra/backup/restore.sh --aplicar ~/backups/mappacfo/diario/<pasta> --sim-apagar-o-banco-atual`.
4. `infra/backup/instalar-cron.sh`.

O `.env` não entra no backup: o `gerar-env.sh` cria outro. O único efeito de uma `SECRET_KEY` nova é que todos precisam entrar de novo.

## Controle do efetivo

| Tarefa | Onde |
| --- | --- |
| Dar a um cadete do 3º ano em diante o controle do efetivo | Administração → Usuários → editar → "Pode fazer o controle do efetivo" (ou em lote) |
| Importar a escala da semana | Administração → Importar escala: o PDF que a P/1 assina. Linhas com erro (cadete sem cadastro) ficam de fora sem travar as outras |
| Trocar um cadete de serviço | Administração → Escala → Trocar |
| Ligar uma TV | Administração → TVs → Nova TV. O link aparece uma vez; abrir no navegador da TV e tocar em "Tela cheia" |
| TV com link vazado ou aposentada | Administração → TVs → Revogar e criar outra |

Configuração por variável de ambiente (opcional; os padrões valem para a escala atual):

| Variável | Padrão | O que é |
| --- | --- | --- |
| `EFETIVO_HORA_PASSAGEM` | `7` | Hora em que o serviço passa para o dia seguinte |
| `EFETIVO_FUNCOES_CONTROLE_DIRETO` | `CAD de Dia,AUX de Oficial` | Funções da escala que fazem o controle direto |
| `EFETIVO_ANO_MINIMO` | `3` | Ano do curso a partir do qual o cadete vê e faz o controle (posição da turma entre as ativas, da mais nova = 1º) |
| `EFETIVO_DIAS_HISTORICO` | `5` | Quantos dias de cada cadete a TV e a página do efetivo mostram |

Ver os ADRs [0004](adr/0004-tv-por-polling.md) e [0005](adr/0005-tv-por-chave.md).

## Comandos úteis

| Para | Comando (em `/srv/mappacfo-pm`) |
| --- | --- |
| Ver o estado | `docker compose ps` |
| Logs da api / do frontend | `docker compose logs -f api` / `docker compose logs -f web` |
| Logs do Traefik (certificados, acessos) | `docker compose -p traefik logs -f traefik` |
| Shell do Django | `docker compose exec api python manage.py shell` |
| psql | `docker compose exec db sh -c 'psql -U "$POSTGRES_USER" "$POSTGRES_DB"'` |
| Reiniciar a api | `docker compose restart api` |

O `.env` de produção fixa `COMPOSE_FILE=compose.yaml:compose.prod.yaml`, então `docker compose` sem `-f` já usa os arquivos de produção.

Para ver o banco do seu PC, use túnel SSH, nunca porta aberta: `docker compose exec` ou `ssh -L`.

## Problemas conhecidos

| Sintoma | Causa provável | O que fazer |
| --- | --- | --- |
| `ssh: connect ... Connection timed out` de vez em quando | Perda de pacotes no caminho até a VPS | Tentar de novo; `pathping -n <IP>` no momento da falha mostra onde |
| `Connection refused` no SSH | fail2ban ou `ufw limit` bloquearam o seu IP | Esperar 1 h, ou entrar por outra rede e `sudo fail2ban-client set sshd unbanip <IP>` |
| Certificado inválido / "TRAEFIK DEFAULT CERT" | DNS ainda não aponta para a VPS, ou limite do Let's Encrypt | `docker compose -p traefik logs traefik \| grep -i acme` |
| 404 do Traefik no domínio | Container sem healthcheck verde (o Traefik ignora) | `docker compose ps` |
| Job `deploy` falha com `Permission denied (publickey)` | Chave do CI fora do `authorized_keys` ou secret errado | Conferir a linha no `authorized_keys` e o `DEPLOY_SSH_KEY` |
| Job `deploy` falha com `Host key verification failed` | Chave do servidor mudou (VPS reinstalada) ou `DEPLOY_KNOWN_HOSTS` errado | Conferir com `cat /etc/ssh/ssh_host_ed25519_key.pub`; se a VPS não foi reinstalada, investigar antes de trocar |
| Job `deploy` falha com "Deploy falhou" | Erro no `deploy.sh` | Log completo em `~/deploys/` na VPS |
| Deploy para em "Backup pre-deploy" | Backup falhou (disco cheio, api fora do ar) | `df -h ~`, `docker compose ps`; o deploy não segue sem backup, de propósito |
| `Checksum não confere` no restore | Arquivo do backup alterado ou corrompido | Usar outro backup; nunca editar o `SHA256SUMS` para passar |

## Esqueci minha senha e foto de perfil

- **E-mail:** a recuperação de senha manda um link de uso único (1 hora) para o e-mail do
  cadastro. Em produção, defina no `.env` da VPS `EMAIL_HOST`, `EMAIL_PORT`, `EMAIL_HOST_USER`,
  `EMAIL_HOST_PASSWORD`, `EMAIL_USE_TLS` e `DEFAULT_FROM_EMAIL` (e `SITE_URL`, se o endereço
  público não for a primeira origem de `DJANGO_CSRF_TRUSTED_ORIGINS`), e reinicie a `api`. Sem
  `EMAIL_HOST` o envio falha (só o log da `api` mostra) e o administrador continua redefinindo pelo painel.
- **A resposta não revela se o cadastro existe** (mesmo texto e tempo; o e-mail sai em segundo plano).
- **Quem não tem e-mail no cadastro** não consegue usar a recuperação: o administrador cadastra o
  e-mail no painel de usuários ou redefine a senha.
- **Limites:** 30 pedidos por hora por IP (a academia inteira pode sair por um IP só), 3 e-mails de
  link por hora para a mesma conta e 20 links inválidos por hora por IP (tabela
  `contas_tentativarecuperacao`, limpa a cada pedido). Quem digita o nome de outra pessoa não
  tranca a recuperação dela: só conta quem acerta nome e e-mail. Para liberar uma conta:
  `DELETE FROM contas_tentativarecuperacao WHERE chave = 'NOME';`.
- **Conferir o e-mail:** se ninguém recebe o link, veja `docker compose logs api` (a resposta da
  tela é sempre igual, haja ou não cadastro ou SMTP funcionando).
- **Fotos de perfil** ficam em `/data/privado/fotos` (volume `privado`, já no backup) e só saem
  pela API autenticada.
