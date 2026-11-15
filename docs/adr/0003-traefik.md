# ADR 0003 — Traefik como proxy reverso da VPS

- **Status:** aceita
- **Data:** 15/11/2026
- **Contexto no roteiro:** NORTE, seção 4 (arquitetura); implementação na fase 8 ([plano](../plano/08-producao.md), passos 3 e 4)

## Contexto

O NORTE e o plano da fase 8 previam o Caddy na frente do sistema: HTTPS automático, entrega do build do React e repasse de `/api` ao Django, tudo num container. Na hora de montar a VPS surgiu outro requisito: o servidor deve receber outros serviços além do mappa (Portainer adiante, talvez Uptime Kuma ou GlitchTip), cada um com o seu domínio ou subdomínio.

| Opção | A favor | Contra |
| --- | --- | --- |
| Caddy servindo o mappa | Um container só; Caddyfile curto | Cada serviço novo é uma edição no Caddyfile do repositório do mappa |
| **Traefik numa pilha própria** | Serviços se anunciam por labels; o proxy não é de nenhum projeto | Não serve arquivos: o build do React precisa de um nginx; lê a API do Docker |

## Decisão

- O Traefik roda numa pilha separada (`infra/traefik/`), dono das portas 80 e 443 e dos certificados (Let's Encrypt, desafio HTTP-01). Cria a rede `proxy`, que os outros projetos usam como `external`.
- O Traefik não recebe o `docker.sock`: lê a API do Docker por um `docker-socket-proxy` que só libera leitura de containers e eventos, numa rede interna sem saída para a internet.
- Headers de segurança, redirecionamento `www` → domínio e TLS mínimo 1.2 ficam no provedor de arquivo (`infra/traefik/dinamico/`), reaproveitáveis por qualquer router.
- O mappa publica dois serviços: `web` (nginx sem root com o build do React) e `api` (gunicorn), roteado por `Host(dominio) && PathPrefix(/api/)`.
- O admin do Django não é publicado: `/admin` é rota do painel em React. A documentação interativa da API também fica desligada em produção.

## Consequências

- Um container a mais (nginx) em relação ao Caddy, em troca de um proxy que não precisa mudar quando um serviço novo chega.
- Quem estiver no grupo `docker` do servidor continua com poder de root: o socket-proxy protege contra um Traefik comprometido, não contra o usuário `deploy`.
- Um Portainer futuro precisa do socket completo (ou do próprio agente) e de autenticação forte; vai num ADR próprio.
- Mudança na configuração estática (`traefik.yml`) exige recriar o container; a dinâmica é recarregada sozinha.
