import pytest
from django.db import IntegrityError, transaction
from django.utils import timezone

from efetivo.models import ControleEfetivo, MotivoAusencia, Presenca
from tests.factories import EscalaFactory, UsuarioFactory

pytestmark = pytest.mark.django_db


def _controle(**kwargs):
    feito_por = kwargs.pop("feito_por", None) or UsuarioFactory(cadete=True)
    dados = {
        "feito_por": feito_por,
        "dia_servico": timezone.localdate(),
        "tipo": "direto",
        "status": "aplicado",
        "aplicado_em": timezone.now(),
    }
    dados.update(kwargs)
    return ControleEfetivo.objects.create(**dados)


def _falha(**kwargs):
    with pytest.raises(IntegrityError), transaction.atomic():
        _controle(**kwargs)


def test_motivos_iniciais():
    assert set(MotivoAusencia.objects.values_list("nome", flat=True)) >= {
        "Atestado médico",
        "Doença",
        "Hospitalar",
        "UPA",
        "Outro",
    }


def test_administrador_gerencia_efetivo():
    admin = UsuarioFactory(grupo="Administrador")
    assert admin.has_perm("efetivo.gerenciar_efetivo")
    assert not admin.has_perm("efetivo.controlar_efetivo")


def test_ninguem_decide_o_proprio_indireto():
    autor = UsuarioFactory(cadete=True)
    _falha(
        feito_por=autor,
        tipo="indireto",
        status="rejeitado",
        aplicado_em=None,
        decidido_por=autor,
        motivo_rejeicao="x",
    )


def test_aplicado_precisa_de_aplicado_em():
    _falha(aplicado_em=None)


def test_pendente_nao_tem_aplicado_em():
    _falha(tipo="indireto", status="pendente")


def test_direto_nasce_aplicado():
    _falha(status="pendente", aplicado_em=None)


def test_rejeitado_precisa_de_motivo():
    _falha(tipo="indireto", status="rejeitado", aplicado_em=None, decidido_por=UsuarioFactory())


def test_presenca_uma_vez_por_controle_e_ausente_com_motivo_e_local():
    controle = _controle()
    cadete = UsuarioFactory(cadete=True)
    motivo = MotivoAusencia.objects.get(nome="UPA")
    Presenca.objects.create(controle=controle, cadete=cadete, turma=cadete.turma)
    with pytest.raises(IntegrityError), transaction.atomic():
        Presenca.objects.create(controle=controle, cadete=cadete, turma=cadete.turma)
    outro = UsuarioFactory(cadete=True)
    for dados in [
        {"presente": False},  # ausente sem motivo
        {"presente": False, "motivo": motivo},  # ausente sem local
        {"presente": True, "motivo": motivo, "local": "UPA"},  # presente com motivo
    ]:
        with pytest.raises(IntegrityError), transaction.atomic():
            Presenca.objects.create(controle=controle, cadete=outro, turma=outro.turma, **dados)


def test_cadete_uma_vez_por_dia_na_escala():
    escala = EscalaFactory()
    with pytest.raises(IntegrityError), transaction.atomic():
        EscalaFactory(data=escala.data, cadete=escala.cadete, funcao="Sentinela")
