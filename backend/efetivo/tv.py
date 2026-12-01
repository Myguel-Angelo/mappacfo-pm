"""Endpoint da TV: sem login, pela chave do painel.

A resposta traz só o que a tela mostra (turma, totais, nome de guerra e motivo dos
ausentes): nem local nem retorno. Dez TVs consultando a cada 15 s não podem virar dez
consultas pesadas, então o resumo fica alguns segundos em cache, e cada IP tem um limite de
requisições.
"""

from datetime import date, datetime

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


class TvAusenteOut(Schema):
    numerica: str
    nome_guerra: str
    motivo: str


class TvTurmaOut(Schema):
    nome: str
    efetivo: int
    presentes: int
    ausentes: list[TvAusenteOut]


class TvTotalOut(Schema):
    efetivo: int
    presentes: int
    ausentes: int


class TvEfetivoOut(Schema):
    nome_tv: str
    atualizado_em: datetime | None  # último controle aplicado
    dia_servico: date
    turmas: list[TvTurmaOut]
    total: TvTotalOut


def _resumo_da_tv() -> dict:
    resumo = services.resumo()
    return {
        "atualizado_em": resumo["atualizado_em"],
        "dia_servico": services.dia_de_servico(),
        "total": resumo["total"],
        "turmas": [
            {
                "nome": t["nome"],
                "efetivo": t["efetivo"],
                "presentes": t["presentes"],
                "ausentes": [
                    {
                        "numerica": a.cadete.numerica,
                        "nome_guerra": a.cadete.nome_guerra,
                        "motivo": a.motivo.nome,
                    }
                    for a in t["ausentes"]
                ],
            }
            for t in resumo["turmas"]
        ],
    }


@router.get("/{chave}/efetivo", response={200: TvEfetivoOut, 404: ErroOut, 429: ErroOut})
def efetivo_da_tv(request, chave: str):
    painel = gestao.painel_pela_chave(chave)
    if painel is None:
        return Status(404, {"detail": "TV não encontrada ou revogada."})
    dados = cache.get_or_set(services.CACHE_RESUMO_TV, _resumo_da_tv, SEGUNDOS_CACHE)
    return {**dados, "nome_tv": painel.nome}
