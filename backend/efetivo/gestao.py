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

from core.erros import RegraViolada, SemPermissao
from core.permissoes import exigir
from efetivo.models import Escala, MotivoAusencia, PainelTV, Turno
from efetivo.services import (
    PERM_GERENCIAR,
    dia_de_servico,
    funcao_faz_controle_direto,
    pode_controlar,
    pode_permutar,
)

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
    # A correção do administrador vale como escala oficial: some a marca de permuta (que
    # diz quem estava naquela função, e deixa de fazer sentido se o cadete ou a função muda).
    if cadete_id is not None:
        escala.cadete = _cadete(cadete_id)
        _limpar_permuta(escala)
    if funcao is not None:
        escala.funcao = _funcao(funcao)
        _limpar_permuta(escala)
    if turno is not None:
        escala.turno = _turno(turno)
    escala._change_reason = "Ajuste manual pelo painel"
    return _gravar(escala)


def _limpar_permuta(linha: Escala) -> None:
    linha.cadete_anterior = linha.permutada_por = linha.permutada_em = None


def _marcar_permuta(linha: Escala, anterior, usuario, agora) -> None:
    """A função da linha passou de `anterior` para linha.cadete. Guarda quem estava antes da
    primeira troca; se a função voltou para ele, a marca some."""
    linha.cadete_anterior = linha.cadete_anterior or anterior
    if linha.cadete_anterior.pk == linha.cadete_id:
        _limpar_permuta(linha)
    else:
        linha.permutada_por = usuario
        linha.permutada_em = agora


@transaction.atomic
def permutar(usuario, escala, cadete_id: int) -> list[Escala]:
    """O CAD de Dia ou o AUX de Oficial troca quem está numa função da escala de hoje.

    Se o cadete escolhido já está na escala do dia, os dois trocam de função (permuta entre
    escalados); senão, ele entra no lugar de quem estava. Devolve as linhas alteradas.
    """
    hoje = dia_de_servico()
    # Trava antes de checar: quem acabou de ser permutado para fora da função não faz mais
    # uma troca com a permissão lida antes do commit da outra permuta.
    _travar_escala()
    if not pode_permutar(usuario, hoje):
        raise SemPermissao("Só o CAD de Dia e o AUX de Oficial escalados hoje fazem permutas.")
    linha = _linha_da_escala(escala.pk)
    if linha.data != hoje:
        raise RegraViolada("Só a escala do dia de serviço atual pode ser permutada.")
    novo = _cadete(cadete_id)
    if novo.pk == linha.cadete_id:
        raise RegraViolada("Este cadete já está nesta função.")

    agora = timezone.now()
    motivo = f"Permuta por {usuario.numerica}"
    outra = Escala.objects.select_for_update().filter(data=hoje, cadete=novo).first()
    if outra is None:
        anterior = linha.cadete
        linha.cadete = novo
        _marcar_permuta(linha, anterior, usuario, agora)
        alteradas = [linha]
    else:
        # Cada um vai para a função do outro. Trocam-se função, turno e a origem da função
        # (não os cadetes): a unicidade cadete + dia nunca é violada no meio do caminho.
        for campo in ("funcao", "turno", "cadete_anterior"):
            valor = getattr(linha, campo)
            setattr(linha, campo, getattr(outra, campo))
            setattr(outra, campo, valor)
        _marcar_permuta(linha, outra.cadete, usuario, agora)
        _marcar_permuta(outra, linha.cadete, usuario, agora)
        alteradas = [linha, outra]

    # Quem fica no CAD de Dia ou no AUX de Oficial faz o controle direto do efetivo: precisa
    # poder controlar (3º ano em diante, com a permissão), senão o dia fica sem o direto.
    for alterada in alteradas:
        if funcao_faz_controle_direto(alterada.funcao) and not pode_controlar(alterada.cadete):
            raise RegraViolada(
                f"{alterada.cadete.numerica} não pode assumir {alterada.funcao}: a função faz "
                "o controle do efetivo, que exige cadete do 3º ano em diante com a permissão."
            )

    for alterada in alteradas:
        alterada._change_reason = motivo
        alterada.save()
    return alteradas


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
