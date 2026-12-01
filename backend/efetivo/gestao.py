"""Gestão do efetivo pelo painel: motivos de ausência e ajustes na escala.

A escala da semana entra pela importação do PDF (efetivo/importacao.py); aqui ficam as
trocas e correções de um dia. Motivo não é apagado: sai de uso desativado.
"""

from datetime import date

from django.contrib.auth import get_user_model
from django.db import IntegrityError, transaction

from core.erros import RegraViolada
from core.permissoes import exigir
from efetivo.models import Escala, MotivoAusencia, Turno
from efetivo.services import PERM_GERENCIAR

Usuario = get_user_model()


# Motivos


def _nome_motivo(nome: str, *, exceto=None) -> str:
    nome = " ".join(nome.split())
    if not nome:
        raise RegraViolada("Informe o nome do motivo.")
    repetido = MotivoAusencia.objects.filter(nome__iexact=nome)
    if exceto is not None:
        repetido = repetido.exclude(pk=exceto.pk)
    if repetido.exists():
        raise RegraViolada("Já existe um motivo com este nome.")
    return nome


@transaction.atomic
def criar_motivo(admin, nome: str) -> MotivoAusencia:
    exigir(admin, PERM_GERENCIAR)
    return MotivoAusencia.objects.create(nome=_nome_motivo(nome))


@transaction.atomic
def editar_motivo(admin, motivo, *, nome=None, ativo=None) -> MotivoAusencia:
    exigir(admin, PERM_GERENCIAR)
    motivo = MotivoAusencia.objects.select_for_update().get(pk=motivo.pk)
    if nome is not None:
        motivo.nome = _nome_motivo(nome, exceto=motivo)
    if ativo is not None:
        motivo.ativo = ativo
    motivo.save()
    return motivo


# Escala


def _cadete(cadete_id) -> Usuario:
    cadete = Usuario.objects.cadetes().filter(pk=cadete_id).first()
    if cadete is None:
        raise RegraViolada("Escolha um cadete ativo.")
    return cadete


def _funcao(funcao: str) -> str:
    funcao = " ".join(funcao.split())
    if not funcao:
        raise RegraViolada("Informe a função.")
    if len(funcao) > 60:
        raise RegraViolada("A função pode ter até 60 caracteres.")
    return funcao


def _turno(turno: str) -> str:
    if turno not in Turno.values:
        raise RegraViolada("Turno inválido.")
    return turno


def _gravar(escala: Escala) -> Escala:
    try:
        with transaction.atomic():
            escala.save()
    except IntegrityError:
        raise RegraViolada("Este cadete já está na escala deste dia.") from None
    return escala


@transaction.atomic
def escalar(admin, *, data: date, cadete_id: int, funcao: str, turno: str) -> Escala:
    exigir(admin, PERM_GERENCIAR)
    escala = Escala(
        data=data, cadete=_cadete(cadete_id), funcao=_funcao(funcao), turno=_turno(turno)
    )
    escala._change_reason = "Ajuste manual pelo painel"
    return _gravar(escala)


@transaction.atomic
def editar_escala(admin, escala, *, cadete_id=None, funcao=None, turno=None) -> Escala:
    """Troca de serviço: outro cadete na mesma função, ou outra função/turno."""
    exigir(admin, PERM_GERENCIAR)
    escala = Escala.objects.select_for_update().get(pk=escala.pk)
    if cadete_id is not None:
        escala.cadete = _cadete(cadete_id)
    if funcao is not None:
        escala.funcao = _funcao(funcao)
    if turno is not None:
        escala.turno = _turno(turno)
    escala._change_reason = "Ajuste manual pelo painel"
    return _gravar(escala)


@transaction.atomic
def tirar_da_escala(admin, escala) -> None:
    """Tira o cadete do serviço daquele dia. O histórico guarda a linha."""
    exigir(admin, PERM_GERENCIAR)
    escala = Escala.objects.select_for_update().get(pk=escala.pk)
    escala._change_reason = "Retirado da escala pelo painel"
    escala.delete()
