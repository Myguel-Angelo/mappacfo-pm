# ADR 0004 — A TV do efetivo consulta a API a cada 15 segundos

- **Status:** aceita
- **Data:** 30/11/2026
- **Contexto no roteiro:** fase 10, controle do efetivo ([plano](../plano/10-controle-do-efetivo.md), passos 8 e 9)

## Contexto

A TV da academia mostra o efetivo por turma e precisa refletir um controle novo "em tempo real", nas palavras do capitão. Há quatro formas de o navegador da TV saber que algo mudou:

| Opção | A favor | Contra |
| --- | --- | --- |
| **Polling** (uma consulta a cada N segundos) | Nada novo no servidor; funciona atrás de qualquer proxy | Atraso de até N segundos; consultas mesmo sem mudança |
| Long polling | Atraso menor | Prende um worker do gunicorn por TV (são 3 workers síncronos) |
| Server-Sent Events | Push do servidor, HTTP comum | Conexão aberta por TV: mesmo problema do long polling no gunicorn síncrono |
| WebSocket | Push nos dois sentidos | ASGI, Channels e Redis, mais configuração no Traefik |

O efetivo muda poucas vezes por dia, e quem olha a TV não percebe a diferença entre 2 e 15 segundos.

## Decisão

A página `/tv/<chave>` consulta `GET /api/tv/<chave>/efetivo` a cada 15 segundos (`refetchInterval` do React Query, também com a aba em segundo plano).

Para dez TVs não virarem dez consultas pesadas:

- o resumo fica 5 segundos no cache do Django e é apagado quando um controle passa a valer (`transaction.on_commit`), então a TV não espera o cache vencer;
- o resumo sai em três consultas, qualquer que seja o número de turmas e cadetes;
- cada IP tem um limite de 120 requisições por minuto (as TVs da academia saem pelo mesmo IP).

Se a consulta falha, a tela continua com os últimos dados e mostra "sem conexão desde HH:MM": tela vazia na TV é pior que dado um pouco velho.

## Consequências

- Nenhuma dependência nova nem mudança no proxy.
- O cache padrão do Django é por processo (`LocMemCache`): cada worker do gunicorn tem o seu, e a limpeza após um controle só alcança o worker que o gravou. Nos outros, o dado vence em até 5 segundos. Se um dia o atraso importar, um cache compartilhado (Redis ou banco) resolve sem mudar o resto.
- Se o efetivo um dia precisar de atualização instantânea em muitas telas, a troca para SSE ou WebSocket fica restrita à página da TV e a uma rota nova.
