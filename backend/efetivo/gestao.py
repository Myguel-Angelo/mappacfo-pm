"""Gestão do efetivo pelo painel: motivos de ausência e ajustes na escala.

A escala da semana entra pela importação do PDF (efetivo/importacao.py); aqui ficam as
trocas e correções de um dia. Motivo não é apagado: sai de uso desativado.
"""

import hashlib
import secrets
from datetime import date, timedelta

from django.contrib.auth import get_user_model
from django.db import IntegrityError, connection, transaction
from django.utils import timezone

from core.erros import RegraViolada
from core.permissoes import exigir
from efetivo.models import Escala, MotivoAusencia, PainelTV, Turno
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
    cadete = Usuario.objects.cadetes().filter(pk=cadete_id, turma__ativa=True).first()
    if cadete is None:
        raise RegraViolada("Escolha um cadete ativo de uma turma ativa.")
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


def _travar_escala():
    """A mesma trava da confirmação da importação: um lançamento manual espera a importação
    terminar (e vice-versa), em vez de as duas gravarem o mesmo dia ao mesmo tempo."""
    from efetivo.importacao import TRAVA_IMPORTACAO

    with connection.cursor() as cursor:
        cursor.execute("SELECT pg_advisory_xact_lock(%s)", [TRAVA_IMPORTACAO])


def _linha_da_escala(pk) -> Escala:
    escala = Escala.objects.select_for_update().filter(pk=pk).first()
    if escala is None:  # uma importação confirmada agora substituiu a escala do dia
        raise RegraViolada("Esta linha não está mais na escala; recarregue a página.")
    return escala


@transaction.atomic
def escalar(admin, *, data: date, cadete_id: int, funcao: str, turno: str) -> Escala:
    exigir(admin, PERM_GERENCIAR)
    _travar_escala()
    escala = Escala(
        data=data, cadete=_cadete(cadete_id), funcao=_funcao(funcao), turno=_turno(turno)
    )
    escala._change_reason = "Ajuste manual pelo painel"
    return _gravar(escala)


@transaction.atomic
def editar_escala(admin, escala, *, cadete_id=None, funcao=None, turno=None) -> Escala:
    """Troca de serviço: outro cadete na mesma função, ou outra função/turno."""
    exigir(admin, PERM_GERENCIAR)
    _travar_escala()
    escala = _linha_da_escala(escala.pk)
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
    _travar_escala()
    escala = _linha_da_escala(escala.pk)
    escala._change_reason = "Retirado da escala pelo painel"
    escala.delete()


# TVs


def hash_da_chave(chave: str) -> str:
    return hashlib.sha256(chave.encode()).hexdigest()


@transaction.atomic
def criar_painel_tv(admin, nome: str) -> tuple[PainelTV, str]:
    """Devolve (painel, chave). A chave só existe nesta resposta: o banco guarda o hash."""
    exigir(admin, PERM_GERENCIAR)
    nome = " ".join(nome.split())
    if not nome:
        raise RegraViolada("Dê um nome à TV (por exemplo, TV do corpo da guarda).")
    chave = secrets.token_urlsafe(32)
    painel = PainelTV.objects.create(
        nome=nome[:80], chave_hash=hash_da_chave(chave), criado_por=admin
    )
    return painel, chave


@transaction.atomic
def revogar_painel_tv(admin, painel) -> PainelTV:
    """A TV deixa de atualizar e o link passa a dar 404. Para voltar, cria-se outra chave."""
    exigir(admin, PERM_GERENCIAR)
    painel = PainelTV.objects.select_for_update().get(pk=painel.pk)
    if not painel.ativo:
        raise RegraViolada("Esta TV já foi revogada.")
    painel.ativo = False
    painel.save(update_fields=["ativo"])
    return painel


def painel_pela_chave(chave: str) -> PainelTV | None:
    """O painel ativo desta chave, ou None. Registra o último acesso no máximo uma vez por
    minuto (a TV consulta a cada 15 s)."""
    painel = PainelTV.objects.filter(chave_hash=hash_da_chave(chave), ativo=True).first()
    if painel is None:
        return None
    agora = timezone.now()
    if painel.ultimo_acesso is None or agora - painel.ultimo_acesso > timedelta(minutes=1):
        # update() direto: o último acesso fica fora do histórico.
        PainelTV.objects.filter(pk=painel.pk).update(ultimo_acesso=agora)
    return painel
