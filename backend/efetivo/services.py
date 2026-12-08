"""Regras do controle do efetivo. Toda ação de escrita do domínio passa por aqui.

Estado derivado: ninguém marca "presente" no cadete. A situação vigente são as ausências
do último controle aplicado que ainda não chegaram à data de retorno. A ausência continua
sozinha nos dias seguintes e expira sozinha no retorno.
"""

from collections import defaultdict
from dataclasses import dataclass
from datetime import date, datetime, timedelta

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.db import connection, transaction
from django.db.models import Count, Q
from django.utils import timezone

from contas import nome_guerra as ng
from contas.models import GRUPO_CADETE, Turma
from core.erros import RegraViolada, SemPermissao
from core.permissoes import exigir
from efetivo.models import Ausencia, ControleEfetivo, Escala, MotivoAusencia

Usuario = get_user_model()
Status = ControleEfetivo.Status

PERM_CONTROLAR = "efetivo.controlar_efetivo"
PERM_GERENCIAR = "efetivo.gerenciar_efetivo"

# Chave do pg_advisory_xact_lock que serializa quem aplica controles: dois cadetes enviando
# ao mesmo tempo não podem, os dois, se achar o último.
_TRAVA_CONTROLE = 6_000_003

# Resumo que a TV lê (efetivo/tv.py), guardado por alguns segundos.
CACHE_RESUMO_TV = "efetivo:tv:resumo"


def _limpar_cache_tv():
    """Um controle passou a valer: a TV não precisa esperar o cache vencer."""
    cache.delete(CACHE_RESUMO_TV)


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
    # Ordem explícita: consulta com Count ignora o Meta.ordering (CFO 1, CFO 2, CFO 3).
    turmas = list(
        Turma.objects.filter(ativa=True)
        .order_by("nome")
        .annotate(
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


# Registrar, confirmar e rejeitar


@dataclass(frozen=True)
class AusenciaIn:
    cadete_id: int
    motivo_id: int
    local: str
    retorno: date | None = None


def _travar_controles():
    with connection.cursor() as cursor:
        cursor.execute("SELECT pg_advisory_xact_lock(%s)", [_TRAVA_CONTROLE])


def _validar_ausencias(ausencias: list[AusenciaIn], hoje: date) -> list[dict]:
    ids = [a.cadete_id for a in ausencias]
    if len(ids) != len(set(ids)):
        raise RegraViolada("O mesmo cadete aparece mais de uma vez na lista.")
    cadetes = {c.pk: c for c in Usuario.objects.cadetes().filter(pk__in=ids, turma__ativa=True)}
    if len(cadetes) != len(ids):
        raise RegraViolada("A lista tem alguém que não é cadete ativo de uma turma ativa.")
    motivos = {m.pk: m for m in MotivoAusencia.objects.filter(ativo=True)}

    validas = []
    for a in ausencias:
        cadete = cadetes[a.cadete_id]
        motivo = motivos.get(a.motivo_id)
        if motivo is None:
            raise RegraViolada(f"Motivo inválido ou desativado para {cadete.nome_guerra}.")
        local = " ".join(a.local.split())
        if not local:
            raise RegraViolada(f"Informe onde está o cadete {cadete.nome_guerra}.")
        if len(local) > 120:
            raise RegraViolada("O local pode ter até 120 caracteres.")
        if a.retorno is not None and a.retorno <= hoje:
            raise RegraViolada(
                f"O retorno de {cadete.nome_guerra} deve ser depois de hoje "
                "(deixe vazio se não houver previsão)."
            )
        validas.append({"cadete": cadete, "motivo": motivo, "local": local, "retorno": a.retorno})
    return validas


def _superar_pendentes(antes_de: datetime, exceto: ControleEfetivo | None = None):
    """Indiretos feitos antes de um controle que acabou de ser aplicado têm a lista velha:
    confirmá-los sobrescreveria uma conferência mais nova."""
    pendentes = ControleEfetivo.objects.filter(status=Status.PENDENTE, feito_em__lt=antes_de)
    if exceto is not None:
        pendentes = pendentes.exclude(pk=exceto.pk)
    for controle in pendentes:  # save() um a um: cada mudança entra no histórico
        controle.status = Status.SUPERADO
        controle._change_reason = "Houve um controle mais recente"
        controle.save(update_fields=["status"])


@transaction.atomic
def registrar_controle(usuario, tipo: str, ausencias: list[AusenciaIn]) -> ControleEfetivo:
    """Uma conferência completa: `ausencias` é a lista de todos os ausentes agora (vazia =
    todos presentes). Direto vale na hora; indireto fica pendente."""
    exigir(usuario, PERM_CONTROLAR)
    if tipo not in ControleEfetivo.Tipo.values:
        raise RegraViolada("Tipo de controle inválido.")
    agora = timezone.now()
    dia = dia_de_servico(agora)
    if tipo == ControleEfetivo.Tipo.DIRETO and not pode_controle_direto(usuario, dia):
        raise SemPermissao
    validas = _validar_ausencias(ausencias, timezone.localdate(agora))

    if tipo == ControleEfetivo.Tipo.DIRETO:
        _travar_controles()
        controle = ControleEfetivo.objects.create(
            feito_por=usuario,
            dia_servico=dia,
            tipo=tipo,
            status=Status.APLICADO,
            aplicado_em=timezone.now(),
        )
        _superar_pendentes(controle.feito_em, exceto=controle)
        transaction.on_commit(_limpar_cache_tv)
    else:
        controle = ControleEfetivo.objects.create(
            feito_por=usuario, dia_servico=dia, tipo=tipo, status=Status.PENDENTE
        )
    for ausencia in validas:  # create() um a um: bulk_create não grava o histórico
        Ausencia.objects.create(controle=controle, **ausencia)
    return controle


def _decidir(usuario, controle) -> ControleEfetivo:
    if not pode_decidir(usuario):
        raise SemPermissao
    _travar_controles()
    controle = ControleEfetivo.objects.select_for_update().get(pk=controle.pk)
    if controle.feito_por_id == usuario.pk:
        raise RegraViolada("Você não pode decidir o próprio controle; peça a outro escalado.")
    if controle.status == Status.SUPERADO:
        raise RegraViolada("Já houve um controle mais recente; faça um novo.")
    if controle.status != Status.PENDENTE:
        raise RegraViolada("Este controle já foi decidido.")
    return controle


@transaction.atomic
def confirmar_controle(usuario, controle) -> ControleEfetivo:
    """Pode confirmar o administrador do efetivo ou quem faz o direto agora. A lista do
    indireto passa a valer, e os pendentes mais antigos que ele ficam superados."""
    controle = _decidir(usuario, controle)
    agora = timezone.now()
    controle.status = Status.APLICADO
    controle.aplicado_em = agora
    controle.decidido_por = usuario
    controle.decidido_em = agora
    controle.save(update_fields=["status", "aplicado_em", "decidido_por", "decidido_em"])
    _superar_pendentes(controle.feito_em, exceto=controle)
    transaction.on_commit(_limpar_cache_tv)
    return controle


@transaction.atomic
def rejeitar_controle(usuario, controle, motivo: str) -> ControleEfetivo:
    motivo = " ".join(motivo.split())
    if not motivo:
        raise RegraViolada("Informe o motivo da rejeição.")
    controle = _decidir(usuario, controle)
    controle.status = Status.REJEITADO
    controle.motivo_rejeicao = motivo
    controle.decidido_por = usuario
    controle.decidido_em = timezone.now()
    controle.save(update_fields=["status", "motivo_rejeicao", "decidido_por", "decidido_em"])
    return controle
