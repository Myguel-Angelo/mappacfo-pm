"""Regras do controle do efetivo. Toda ação de escrita do domínio passa por aqui.

Estado derivado: ninguém marca "presente" no cadete. A situação vigente são as ausências
do último controle aplicado que ainda não chegaram à data de retorno. A ausência continua
sozinha nos dias seguintes e expira sozinha no retorno.
"""

from collections import defaultdict
from datetime import date, datetime, timedelta

from django.conf import settings
from django.contrib.auth import get_user_model
from django.db.models import Count, Q
from django.utils import timezone

from contas import nome_guerra as ng
from contas.models import GRUPO_CADETE, Turma
from efetivo.models import Ausencia, ControleEfetivo, Escala

Usuario = get_user_model()
Status = ControleEfetivo.Status

PERM_CONTROLAR = "efetivo.controlar_efetivo"
PERM_GERENCIAR = "efetivo.gerenciar_efetivo"


# Dia de serviço e escala


def dia_de_servico(agora: datetime | None = None) -> date:
    """Antes da hora da passagem, ainda é o serviço do dia anterior: o escalado do dia 26
    continua de serviço às 2h do dia 27."""
    agora = timezone.localtime(agora)
    if agora.hour < settings.EFETIVO_HORA_PASSAGEM:
        return agora.date() - timedelta(days=1)
    return agora.date()


def _funcoes_do_direto() -> set[str]:
    return {ng.chave(f) for f in settings.EFETIVO_FUNCOES_CONTROLE_DIRETO}


def funcao_faz_controle_direto(funcao: str) -> bool:
    return ng.chave(funcao) in _funcoes_do_direto()


def escala_do_dia(dia: date | None = None):
    dia = dia or dia_de_servico()
    return (
        Escala.objects.filter(data=dia)
        .select_related("cadete__turma")
        .order_by("funcao", "cadete__numerica")
    )


def esta_escalado(usuario, dia: date | None = None) -> bool:
    """Escalado em qualquer função. "Estar escalado" não é permissão: é consulta à escala,
    e acaba sozinho quando o serviço acaba."""
    return Escala.objects.filter(data=dia or dia_de_servico(), cadete=usuario).exists()


def pode_controle_direto(usuario, dia: date | None = None) -> bool:
    """Permissão de controlar + escalado no dia de serviço numa função que faz o direto."""
    if not usuario.is_active or not usuario.has_perm(PERM_CONTROLAR):
        return False
    funcoes = Escala.objects.filter(data=dia or dia_de_servico(), cadete=usuario).values_list(
        "funcao", flat=True
    )
    return any(funcao_faz_controle_direto(f) for f in funcoes)


def pode_decidir(usuario) -> bool:
    """Quem confirma ou rejeita indiretos: o administrador do efetivo ou quem faz o direto
    agora."""
    return usuario.has_perm(PERM_GERENCIAR) or pode_controle_direto(usuario)


# Situação vigente


def ultimo_aplicado() -> ControleEfetivo | None:
    return (
        ControleEfetivo.objects.filter(status=Status.APLICADO)
        .order_by("-aplicado_em", "-pk")
        .first()
    )


def ausencias_vigentes(hoje: date | None = None, controle: ControleEfetivo | None = None):
    """Ausências do último controle aplicado com retorno vazio ou depois de hoje, só de
    cadetes ativos de turmas ativas."""
    hoje = hoje or timezone.localdate()
    controle = controle or ultimo_aplicado()
    if controle is None:
        return Ausencia.objects.none()
    return (
        Ausencia.objects.filter(controle=controle)
        .filter(Q(retorno__isnull=True) | Q(retorno__gt=hoje))
        .filter(
            cadete__is_active=True,
            cadete__turma__ativa=True,
            cadete__groups__name=GRUPO_CADETE,
        )
        .select_related("cadete__turma", "motivo")
        .order_by("cadete__turma__nome", "cadete__numerica")
    )


def resumo(hoje: date | None = None) -> dict:
    """Efetivo por turma e total: é o que a TV e a tela do cadete mostram.

    Três consultas, qualquer que seja o número de turmas e cadetes: a TV chama isto a cada
    15 segundos.
    """
    controle = ultimo_aplicado()
    turmas = list(
        Turma.objects.filter(ativa=True).annotate(
            efetivo=Count(
                "usuarios",
                filter=Q(usuarios__is_active=True, usuarios__groups__name=GRUPO_CADETE),
                distinct=True,
            )
        )
    )
    por_turma = defaultdict(list)
    for ausencia in ausencias_vigentes(hoje, controle):
        por_turma[ausencia.cadete.turma_id].append(ausencia)

    linhas = []
    for turma in turmas:
        ausentes = por_turma.get(turma.pk, [])
        linhas.append(
            {
                "id": turma.pk,
                "nome": turma.nome,
                "efetivo": turma.efetivo,
                "presentes": turma.efetivo - len(ausentes),
                "ausentes": ausentes,
            }
        )
    efetivo = sum(t["efetivo"] for t in linhas)
    ausentes = sum(len(t["ausentes"]) for t in linhas)
    return {
        "atualizado_em": controle.aplicado_em if controle else None,
        "turmas": linhas,
        "total": {"efetivo": efetivo, "presentes": efetivo - ausentes, "ausentes": ausentes},
    }
