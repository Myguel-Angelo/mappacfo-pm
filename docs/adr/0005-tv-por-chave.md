# ADR 0005 — A TV acessa o efetivo por uma chave revogável, sem login

- **Status:** aceita
- **Data:** 30/11/2026
- **Contexto no roteiro:** fase 10, controle do efetivo ([plano](../plano/10-controle-do-efetivo.md), passo 8)

## Contexto

A TV fica ligada o dia inteiro num lugar de passagem. Ela precisa ver o efetivo sem que ninguém digite senha nela, e sem virar uma porta de entrada para o resto do sistema.

| Opção | A favor | Contra |
| --- | --- | --- |
| TV logada com a conta de alguém | Nada novo | A sessão daquela pessoa fica exposta na TV, com todas as permissões dela; desligar a TV não encerra nada |
| Página pública sem chave | Simples | Qualquer pessoa na internet vê nome e motivo de afastamento dos cadetes |
| **Chave por TV no link** | Acesso só ao resumo; uma TV é revogada sem afetar as outras | O link é um segredo e precisa ser tratado como tal |

## Decisão

- O painel administrativo cria uma TV com `secrets.token_urlsafe(32)` e mostra o link `/tv/<chave>` **uma vez**. O banco guarda só o SHA-256 da chave (`PainelTV.chave_hash`), como se faz com senha.
- `GET /api/tv/<chave>/efetivo` não usa sessão: busca o painel pelo hash e devolve só o que a tela mostra (turma, totais, nome de guerra, numérica e motivo dos ausentes). Local e data de retorno ficam de fora.
- Chave inválida ou revogada: 404, sem dizer qual dos dois.
- Revogar desativa o painel; para voltar, cria-se outra chave. O último acesso de cada TV fica registrado (no máximo uma escrita por minuto), para o administrador ver qual TV está em uso.

Não há HMAC nem expiração: a chave tem 256 bits de entropia, e o risco que importa é o vazamento do link, que se resolve revogando.

## Consequências

- Quem tiver o link vê o efetivo. O link não deve ir para grupos de mensagem nem ficar em lugar público; se vazar, revoga-se e cria-se outro.
- A página da TV não carrega recurso de terceiros, então a chave não sai pelo cabeçalho `Referer`.
- Se o log de acesso do Traefik estiver ligado, a chave aparece nele (está no caminho da URL). Esse log fica na VPS, com o mesmo nível de proteção do banco.
