"""Endpoint da TV: sem login, pela chave do painel.

A resposta traz só o que a tela mostra (turma, totais e, de cada cadete, numérica, nome de
guerra, motivo da ausência e os últimos dias): nem local nem retorno. Dez TVs consultando a
cada 15 s não podem virar dez consultas pesadas, então o resumo fica alguns segundos em cache,
e cada IP tem um limite de requisições.
"""

from datetime import date, datetime
from typing import Literal

from django.conf import settings
from django.core.cache import cache
from ninja import Router, Schema, Status
from ninja.throttling import AnonRateThrottle

from core.ip import ip_do_cliente
from core.schemas import ErroOut
from efetivo import gestao, services

SEGUNDOS_CACHE = 5


class LimitePorIp(AnonRateThrottle):
    """Os aparelhos da academia saem pelo mesmo IP: o limite comporta várias TVs."""

    def get_ident(self, request):
        # Atrás do Traefik (produção) o IP real vem do X-Forwarded-For, como no axes.
        if getattr(settings, "AXES_CLIENT_IP_CALLABLE", None):
            return ip_do_cliente(request)
        return request.META.get("REMOTE_ADDR")


router = Router(tags=["tv"], auth=None, throttle=[LimitePorIp("120/m")])


class TvCadeteOut(Schema):
    numerica: str
    nome_guerra: str
    presente: bool
    motivo: str | None  # só o nome do motivo; local e retorno não saem na TV
    historico: list[Literal["presente", "ausente", "sem_registro"]]


class TvTurmaOut(Schema):
    nome: str
    efetivo: int
    presentes: int
    ausentes: int
    cadetes: list[TvCadeteOut]  # em ordem de numérica


class TvTotalOut(Schema):
    efetivo: int
    presentes: int
    ausentes: int


class TvEfetivoOut(Schema):
    nome_tv: str
    dia: date  # o dia de serviço
    dias_historico: list[date]
    atualizado_em: datetime | None  # a chamada de hoje; None = ainda não feita
    turmas: list[TvTurmaOut]
    total: TvTotalOut


def _resumo_da_tv() -> dict:
    painel = services.painel()
    registro = painel["registro"]
    return {
        "dia": painel["dia"],
        "dias_historico": painel["dias_historico"],
        "atualizado_em": registro.aplicado_em if registro else None,
        "total": painel["total"],
        "turmas": [
            {
                "nome": t["nome"],
                "efetivo": t["efetivo"],
                "presentes": t["presentes"],
                "ausentes": t["ausentes"],
                "cadetes": [
                    {
                        "numerica": c["numerica"],
                        "nome_guerra": c["nome_guerra"],
                        "presente": c["presente"],
                        "motivo": c["motivo"].nome if c["motivo"] else None,
                        "historico": c["historico"],
                    }
                    for c in t["cadetes"]
                ],
            }
            for t in painel["turmas"]
        ],
    }


@router.get("/{chave}/efetivo", response={200: TvEfetivoOut, 404: ErroOut, 429: ErroOut})
def efetivo_da_tv(request, chave: str):
    painel = gestao.painel_pela_chave(chave)
    if painel is None:
        return Status(404, {"detail": "TV não encontrada ou revogada."})
    dados = cache.get_or_set(services.CACHE_RESUMO_TV, _resumo_da_tv, SEGUNDOS_CACHE)
    return {**dados, "nome_tv": painel.nome}
