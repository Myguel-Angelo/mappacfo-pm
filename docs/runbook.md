# Runbook de produção

Como o MAPPA CFO roda na VPS e o que fazer no dia a dia e quando algo dá errado. Começado na fase 8; backup, restore e monitoramento entram aqui conforme forem montados.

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
```

O primeiro acesso ao domínio pode levar alguns segundos enquanto o Traefik emite os certificados.

## Deploy

```bash
ssh mappa
cd /srv/mappacfo-pm && infra/deploy.sh
```

O script busca a `main`, sobe o Traefik se preciso, faz o build com as imagens base atualizadas, roda as migrações e só termina quando os healthchecks ficam verdes. O repositório fica em "detached HEAD" no commit publicado: `git log -1` mostra o que está no ar.

## Rollback

```bash
infra/deploy.sh <tag ou commit anterior>
```

Migrações não são desfeitas: se a versão nova mudou o banco, a anterior precisa ser compatível com ele (ou é preciso restaurar o backup).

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
