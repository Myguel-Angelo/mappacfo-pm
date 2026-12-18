"""Regras do controle do efetivo. Toda ação de escrita do domínio passa por aqui.

Cada dia de serviço tem a sua ficha: a chamada (uma Presenca por cadete) do último controle
aplicado naquele dia. Os dias ficam guardados, e a TV e a página do efetivo mostram os últimos
dias de cada cadete. Dia sem controle não herda nada: aparece como "sem registro".

Quem faz o quê:
- ver e controlar: cadetes do 3º ano em diante com a permissão `controlar_efetivo`;
- acompanhar: o administrador e o perfil Efetivo (`acompanhar_efetivo`) veem, confirmam e
  ajustam qualquer dia, sem estar escalados, mas não fazem direto nem indireto. Motivos,
  escala e TVs são de `gerenciar_efetivo`, só do administrador;
- direto: o escalado do dia (CAD de Dia, AUX de Oficial) grava ou reescreve a ficha de hoje;
- indireto: outro cadete antigo propõe a ficha de hoje; vale depois que quem acompanha ou o
  escalado do dia confirma;
- ajuste: quem acompanha corrige a ficha de qualquer dia até hoje.
"""

import re
from collections import defaultdict
from dataclasses import dataclass
from datetime import date, datetime, timedelta

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.db import connection, transaction
from django.utils import timezone
from simple_history.utils import bulk_create_with_history

from contas import nome_guerra as ng
from contas.models import GRUPO_CADETE, Turma
from core.erros import RegraViolada, SemPermissao
from efetivo.models import ControleEfetivo, Escala, MotivoAusencia, Presenca

Usuario = get_user_model()
Status = ControleEfetivo.Status
Tipo = ControleEfetivo.Tipo

PERM_CONTROLAR = "efetivo.controlar_efetivo"
PERM_GERENCIAR = "efetivo.gerenciar_efetivo"  # motivos, escala e TVs
PERM_ACOMPANHAR = "efetivo.acompanhar_efetivo"  # ver, decidir e ajustar qualquer dia

PRESENTE, AUSENTE, SEM_REGISTRO = "presente", "ausente", "sem_registro"

# Chave do pg_advisory_xact_lock que serializa quem aplica controles: dois envios ao mesmo
# tempo não podem, os dois, se achar a ficha mais nova do dia.
_TRAVA_CONTROLE = 6_000_003

# Painel que a TV lê (efetivo/tv.py), guardado por alguns segundos.
CACHE_RESUMO_TV = "efetivo:tv:resumo"


def _limpar_cache_tv():
    """Um controle passou a valer: a TV não precisa esperar o cache vencer."""
    cache.delete(CACHE_RESUMO_TV)


# Dia de serviço, escala e quem pode o quê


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
        .select_related("cadete__turma", "cadete_anterior", "permutada_por")
        .order_by("funcao", "cadete__numerica")
    )


def esta_escalado(usuario, dia: date | None = None) -> bool:
    """Escalado em qualquer função. "Estar escalado" não é permissão: é consulta à escala,
    e acaba sozinho quando o serviço acaba."""
    return Escala.objects.filter(data=dia or dia_de_servico(), cadete=usuario).exists()


def ano_do_curso(turma) -> int:
    """Posição da turma entre as turmas ativas, da mais nova para a mais antiga: a mais nova é
    o 1º ano. Não depende do calendário: só muda quando o cadastro de turmas muda (turma nova,
    turma formada)."""
    anos = set(Turma.objects.filter(ativa=True).values_list("ano_ingresso", flat=True))
    return sum(1 for ano in anos if ano >= turma.ano_ingresso)


def cadete_antigo(usuario) -> bool:
    """Cadete ativo de turma ativa a partir do ano mínimo (EFETIVO_ANO_MINIMO, padrão 3º)."""
    turma = getattr(usuario, "turma", None)
    return (
        usuario.is_active
        and turma is not None
        and turma.ativa
        and usuario.groups.filter(name=GRUPO_CADETE).exists()
        and ano_do_curso(turma) >= settings.EFETIVO_ANO_MINIMO
    )


def pode_controlar(usuario) -> bool:
    """Fazer controle (direto ou indireto): permissão + cadete do 3º ano em diante."""
    return usuario.is_active and usuario.has_perm(PERM_CONTROLAR) and cadete_antigo(usuario)


def pode_acompanhar(usuario) -> bool:
    """Acompanhar o controle o tempo todo, sem estar escalado: o administrador e o perfil
    Efetivo."""
    return usuario.is_active and usuario.has_perm(PERM_ACOMPANHAR)


def pode_ver(usuario) -> bool:
    return pode_controlar(usuario) or pode_acompanhar(usuario)


def pode_controle_direto(usuario, dia: date | None = None) -> bool:
    """Pode controlar + escalado no dia de serviço numa função que faz o direto."""
    if not pode_controlar(usuario):
        return False
    funcoes = Escala.objects.filter(data=dia or dia_de_servico(), cadete=usuario).values_list(
        "funcao", flat=True
    )
    return any(funcao_faz_controle_direto(f) for f in funcoes)


def pode_permutar(usuario, dia: date | None = None) -> bool:
    """Trocar quem está na escala do dia de serviço: o CAD de Dia e o AUX de Oficial
    escalados nele. Não depende da permissão de controlar: a troca é da escala, não do
    efetivo."""
    if not usuario.is_active:
        return False
    funcoes = Escala.objects.filter(data=dia or dia_de_servico(), cadete=usuario).values_list(
        "funcao", flat=True
    )
    return any(funcao_faz_controle_direto(f) for f in funcoes)


def pode_decidir(usuario, controle: ControleEfetivo | None = None) -> bool:
    """Confirma ou rejeita indiretos: quem acompanha o controle (administrador e perfil
    Efetivo), ou o escalado do dia do controle enquanto aquele dia ainda é o dia de serviço.
    Sem controle: decide algum de hoje?"""
    if pode_acompanhar(usuario):
        return True
    hoje = dia_de_servico()
    if controle is not None and controle.dia_servico != hoje:
        return False
    return pode_controle_direto(usuario, hoje)


# A ficha de cada dia


def chave_numerica(numerica: str) -> tuple:
    """Ordem da chamada: "02/24" antes de "10/23B" antes de "21/26" (pelo número, depois o
    ano e a letra)."""
    partes = re.match(r"(\d+)\D*(\d*)(.*)", numerica or "")
    if not partes:
        return (10**9, numerica)
    numero, ano, resto = partes.groups()
    return (int(numero), int(ano or 0), resto, numerica)


def cadetes_do_efetivo() -> list:
    """Quem entra numa chamada nova: cadetes ativos de turmas ativas."""
    return list(Usuario.objects.cadetes().filter(turma__ativa=True).select_related("turma"))


def registro_do_dia(dia: date) -> ControleEfetivo | None:
    """A ficha oficial do dia: o último controle aplicado nele."""
    return (
        ControleEfetivo.objects.filter(dia_servico=dia, status=Status.APLICADO)
        .select_related("feito_por")
        .order_by("-aplicado_em", "-pk")
        .first()
    )


def registros_dos_dias(dias: list[date]) -> dict[date, ControleEfetivo]:
    """A ficha de cada dia da lista, numa consulta só (DISTINCT ON do Postgres)."""
    controles = (
        ControleEfetivo.objects.filter(dia_servico__in=dias, status=Status.APLICADO)
        .order_by("dia_servico", "-aplicado_em", "-pk")
        .distinct("dia_servico")
    )
    return {c.dia_servico: c for c in controles}


@dataclass
class Linha:
    """Um cadete na ficha de um dia."""

    cadete: object
    turma: object
    presente: bool
    motivo: MotivoAusencia | None = None
    local: str = ""
    retorno: date | None = None


def ficha_do_dia(dia: date) -> tuple[ControleEfetivo | None, list[Linha]]:
    """(registro, linhas). Sem registro no dia, as linhas são a projeção: a chamada do último
    dia registrado antes dele, com os ausentes cujo retorno já passou voltando a presentes, e
    o efetivo atual (quem entrou depois aparece presente). É o que preenche uma chamada nova.
    """
    registro = registro_do_dia(dia)
    if registro is not None:
        presencas = Presenca.objects.filter(controle=registro).select_related(
            "cadete", "turma", "motivo"
        )
        linhas = [
            Linha(p.cadete, p.turma, p.presente, p.motivo, p.local, p.retorno) for p in presencas
        ]
        if dia == dia_de_servico():
            # Hoje a ficha acompanha o efetivo atual: quem entrou (ou foi reativado) depois da
            # chamada aparece presente, e quem saiu (desativado, turma arquivada) sai.
            atuais = {c.pk: c for c in cadetes_do_efetivo()}
            linhas = [linha for linha in linhas if linha.cadete.pk in atuais]
            na_ficha = {linha.cadete.pk for linha in linhas}
            linhas += [Linha(c, c.turma, True) for pk, c in atuais.items() if pk not in na_ficha]
        return registro, linhas

    anterior = (
        ControleEfetivo.objects.filter(dia_servico__lt=dia, status=Status.APLICADO)
        .order_by("-dia_servico", "-aplicado_em", "-pk")
        .first()
    )
    fora = {}
    if anterior is not None:
        for p in Presenca.objects.filter(controle=anterior, presente=False).select_related(
            "motivo"
        ):
            if p.retorno is None or p.retorno > dia:
                fora[p.cadete_id] = p
    linhas = []
    for cadete in cadetes_do_efetivo():
        p = fora.get(cadete.pk)
        if p is None:
            linhas.append(Linha(cadete, cadete.turma, True))
        else:
            linhas.append(Linha(cadete, cadete.turma, False, p.motivo, p.local, p.retorno))
    return None, linhas


def ausentes_em(dia: date) -> dict[int, Linha]:
    """Quem está fora naquele dia (ficha ou projeção), por id do cadete."""
    _, linhas = ficha_do_dia(dia)
    return {linha.cadete.pk: linha for linha in linhas if not linha.presente}


def historico(cadete_ids, ate: date, dias: int | None = None) -> tuple[list[date], dict]:
    """(dias, {cadete_id: [estado por dia]}) dos últimos `dias` dias até `ate` (o último é
    `ate`). Estado: presente, ausente ou sem_registro (dia sem controle, ou o cadete não
    estava na chamada daquele dia). Duas consultas."""
    dias = dias or settings.EFETIVO_DIAS_HISTORICO
    datas = [ate - timedelta(days=i) for i in range(dias - 1, -1, -1)]
    registros = registros_dos_dias(datas)
    por_controle = {c.pk: d for d, c in registros.items()}
    estado: dict[tuple, str] = {}
    for controle_id, cadete_id, presente in Presenca.objects.filter(
        controle_id__in=por_controle, cadete_id__in=cadete_ids
    ).values_list("controle_id", "cadete_id", "presente"):
        estado[(por_controle[controle_id], cadete_id)] = PRESENTE if presente else AUSENTE
    return datas, {cid: [estado.get((d, cid), SEM_REGISTRO) for d in datas] for cid in cadete_ids}


def painel(dia: date | None = None) -> dict:
    """A ficha do dia por turma, cada cadete com os últimos dias: é o que a TV e a página do
    efetivo mostram."""
    dia = dia or dia_de_servico()
    registro, linhas = ficha_do_dia(dia)
    datas, hist = historico([linha.cadete.pk for linha in linhas], dia)

    por_turma = defaultdict(list)
    turmas = {}
    for linha in linhas:
        turmas[linha.turma.pk] = linha.turma
        por_turma[linha.turma.pk].append(linha)

    saida = []
    for turma in sorted(turmas.values(), key=lambda t: t.nome):
        cadetes = sorted(por_turma[turma.pk], key=lambda x: chave_numerica(x.cadete.numerica))
        ausentes = sum(1 for x in cadetes if not x.presente)
        saida.append(
            {
                "id": turma.pk,
                "nome": turma.nome,
                "efetivo": len(cadetes),
                "presentes": len(cadetes) - ausentes,
                "ausentes": ausentes,
                "cadetes": [
                    {
                        "id": x.cadete.pk,
                        "numerica": x.cadete.numerica,
                        "nome_guerra": x.cadete.nome_guerra,
                        "nome": x.cadete.nome,
                        "presente": x.presente,
                        "motivo": x.motivo,
                        "local": x.local,
                        "retorno": x.retorno,
                        "historico": hist[x.cadete.pk],
                    }
                    for x in cadetes
                ],
            }
        )
    efetivo = sum(t["efetivo"] for t in saida)
    ausentes = sum(t["ausentes"] for t in saida)
    return {
        "dia": dia,
        "dias_historico": datas,
        "registro": registro,
        "turmas": saida,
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


def _chamada(dia: date, ausencias: list[AusenciaIn]) -> list[Linha]:
    """A chamada completa do dia: quem está na ficha (ou no efetivo atual, numa ficha nova),
    todos presentes menos os ausentes informados."""
    _, linhas = ficha_do_dia(dia)
    efetivo = {linha.cadete.pk: linha for linha in linhas}
    if dia == dia_de_servico():
        # Hoje a chamada é do efetivo atual: quem entrou (ou foi reativado) depois da última
        # chamada do dia também entra, presente até que digam o contrário.
        for cadete in cadetes_do_efetivo():
            efetivo.setdefault(cadete.pk, Linha(cadete, cadete.turma, True))

    ids = [a.cadete_id for a in ausencias]
    if len(ids) != len(set(ids)):
        raise RegraViolada("O mesmo cadete aparece mais de uma vez na lista.")
    estranhos = [i for i in ids if i not in efetivo]
    if estranhos:
        raise RegraViolada("A lista tem alguém que não está no efetivo deste dia.")
    motivos = {m.pk: m for m in MotivoAusencia.objects.filter(ativo=True)}

    fora = {}
    for a in ausencias:
        cadete = efetivo[a.cadete_id].cadete
        motivo = motivos.get(a.motivo_id)
        if motivo is None:
            raise RegraViolada(f"Motivo inválido ou desativado para {cadete.nome_guerra}.")
        local = " ".join(a.local.split())  # vazio: sem localização
        if len(local) > 120:
            raise RegraViolada("O local pode ter até 120 caracteres.")
        if a.retorno is not None and a.retorno <= dia:
            raise RegraViolada(
                f"O retorno de {cadete.nome_guerra} deve ser depois do dia do controle "
                "(deixe vazio se não houver previsão)."
            )
        fora[a.cadete_id] = (motivo, local, a.retorno)

    chamada = []
    for cid, linha in efetivo.items():
        if cid in fora:
            motivo, local, retorno = fora[cid]
            chamada.append(Linha(linha.cadete, linha.turma, False, motivo, local, retorno))
        else:
            chamada.append(Linha(linha.cadete, linha.turma, True))
    return chamada


def _superar_pendentes(dia: date, antes_de: datetime, exceto: ControleEfetivo | None = None):
    """Indiretos do mesmo dia feitos antes de uma ficha que acabou de valer têm a lista velha:
    confirmá-los sobrescreveria uma chamada mais nova."""
    pendentes = ControleEfetivo.objects.filter(
        status=Status.PENDENTE, dia_servico=dia, feito_em__lt=antes_de
    )
    if exceto is not None:
        pendentes = pendentes.exclude(pk=exceto.pk)
    for controle in pendentes:  # save() um a um: cada mudança entra no histórico
        controle.status = Status.SUPERADO
        controle._change_reason = "Houve uma chamada mais recente do dia"
        controle.save(update_fields=["status"])


@transaction.atomic
def registrar_controle(
    usuario, tipo: str, ausencias: list[AusenciaIn], dia: date | None = None
) -> ControleEfetivo:
    """A chamada completa de um dia: `ausencias` são todos os ausentes (vazia = todos
    presentes). Direto e indireto são sempre do dia de serviço atual; o ajuste de quem
    acompanha pode ser de qualquer dia até hoje."""
    hoje = dia_de_servico()
    if tipo in (Tipo.DIRETO, Tipo.INDIRETO) and dia is not None and dia != hoje:
        # A tela foi aberta antes da passagem de serviço e enviada depois dela.
        raise RegraViolada(
            f"O dia de serviço mudou desde que a chamada foi aberta (era {dia:%d/%m}, agora é "
            f"{hoje:%d/%m}). Recarregue a página e faça a chamada do dia atual."
        )
    if tipo == Tipo.DIRETO:
        if not pode_controle_direto(usuario, hoje):
            raise SemPermissao
        dia = hoje
    elif tipo == Tipo.INDIRETO:
        if not pode_controlar(usuario):
            raise SemPermissao
        dia = hoje
    elif tipo == Tipo.AJUSTE:
        if not pode_acompanhar(usuario):
            raise SemPermissao
        dia = dia or hoje
        if dia > hoje:
            raise RegraViolada("Não dá para registrar o efetivo de um dia que ainda não chegou.")
    else:
        raise RegraViolada("Tipo de controle inválido.")

    # Todos os tipos passam pela trava: um indireto gravado ao mesmo tempo que um direto
    # precisa ficar visível para quem marca os pendentes antigos como superados.
    _travar_controles()
    chamada = _chamada(dia, ausencias)
    aplicado = tipo != Tipo.INDIRETO
    controle = ControleEfetivo.objects.create(
        feito_por=usuario,
        dia_servico=dia,
        tipo=tipo,
        status=Status.APLICADO if aplicado else Status.PENDENTE,
        aplicado_em=timezone.now() if aplicado else None,
    )
    bulk_create_with_history(
        [
            Presenca(
                controle=controle,
                cadete=linha.cadete,
                turma=linha.turma,
                presente=linha.presente,
                motivo=linha.motivo,
                local=linha.local,
                retorno=linha.retorno,
            )
            for linha in chamada
        ],
        Presenca,
        default_user=usuario,
    )
    if aplicado:
        _superar_pendentes(dia, controle.feito_em, exceto=controle)
        transaction.on_commit(_limpar_cache_tv)
    return controle


def _decidir(usuario, controle, *, conferir_ficha: bool = True) -> ControleEfetivo:
    _travar_controles()
    controle = ControleEfetivo.objects.select_for_update().get(pk=controle.pk)
    if not pode_decidir(usuario, controle):
        raise SemPermissao
    if controle.feito_por_id == usuario.pk:
        raise RegraViolada("Você não pode decidir o próprio controle; peça a outro escalado.")
    if controle.status == Status.SUPERADO:
        raise RegraViolada("Já houve uma chamada mais recente deste dia; faça uma nova.")
    if controle.status != Status.PENDENTE:
        raise RegraViolada("Este controle já foi decidido.")
    ficha = registro_do_dia(controle.dia_servico) if conferir_ficha else None
    if ficha is not None and ficha.aplicado_em > controle.feito_em:
        # Defesa extra: a proposta é mais antiga que a ficha que vale; confirmar sobrescreveria
        # uma chamada mais nova.
        raise RegraViolada("Já houve uma chamada mais recente deste dia; faça uma nova.")
    return controle


@transaction.atomic
def confirmar_controle(usuario, controle) -> ControleEfetivo:
    """A chamada do indireto passa a ser a ficha do dia; os pendentes mais antigos do mesmo
    dia ficam superados."""
    controle = _decidir(usuario, controle)
    agora = timezone.now()
    controle.status = Status.APLICADO
    controle.aplicado_em = agora
    controle.decidido_por = usuario
    controle.decidido_em = agora
    controle.save(update_fields=["status", "aplicado_em", "decidido_por", "decidido_em"])
    # Todo pendente do dia que sobrar é mais antigo que esta ficha: fica superado (confirmar
    # depois sobrescreveria uma ficha mais nova).
    _superar_pendentes(controle.dia_servico, timezone.now(), exceto=controle)
    transaction.on_commit(_limpar_cache_tv)
    return controle


@transaction.atomic
def rejeitar_controle(usuario, controle, motivo: str) -> ControleEfetivo:
    motivo = " ".join(motivo.split())
    if not motivo:
        raise RegraViolada("Informe o motivo da rejeição.")
    # Rejeitar não muda a ficha: vale mesmo para proposta mais antiga que ela.
    controle = _decidir(usuario, controle, conferir_ficha=False)
    controle.status = Status.REJEITADO
    controle.motivo_rejeicao = motivo
    controle.decidido_por = usuario
    controle.decidido_em = timezone.now()
    controle.save(update_fields=["status", "motivo_rejeicao", "decidido_por", "decidido_em"])
    return controle
