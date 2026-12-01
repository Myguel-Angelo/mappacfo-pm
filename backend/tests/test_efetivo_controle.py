from datetime import timedelta

import pytest
from django.utils import timezone

from core.erros import RegraViolada, SemPermissao
from efetivo import services
from efetivo.models import ControleEfetivo, MotivoAusencia
from efetivo.services import AusenciaIn
from tests.factories import EscalaFactory, TurmaFactory, UsuarioFactory

pytestmark = pytest.mark.django_db

PERM = services.PERM_CONTROLAR


@pytest.fixture
def motivo():
    return MotivoAusencia.objects.get(nome="UPA")


@pytest.fixture
def cad_de_dia():
    """Cadete antigo escalado hoje como CAD de Dia."""
    cadete = UsuarioFactory(cadete=True, perms=[PERM])
    EscalaFactory(data=services.dia_de_servico(), cadete=cadete, funcao="CAD de Dia")
    return cadete


@pytest.fixture
def antigo():
    """Cadete antigo com a permissão, sem escala hoje."""
    return UsuarioFactory(cadete=True, perms=[PERM])


def fora(cadete, motivo, **kwargs):
    return AusenciaIn(
        cadete_id=cadete.pk, motivo_id=motivo.pk, local=kwargs.pop("local", "UPA"), **kwargs
    )


# Registrar


def test_direto_aplica_na_hora(cad_de_dia, motivo):
    turma = TurmaFactory(nome="CFO 1")
    a, b = UsuarioFactory(cadete=True, turma=turma), UsuarioFactory(cadete=True, turma=turma)
    controle = services.registrar_controle(cad_de_dia, "direto", [fora(a, motivo), fora(b, motivo)])

    assert controle.status == "aplicado"
    assert controle.aplicado_em is not None
    assert controle.dia_servico == services.dia_de_servico()
    assert {x.cadete for x in services.ausencias_vigentes()} == {a, b}


def test_direto_com_lista_vazia_deixa_todos_presentes(cad_de_dia, motivo):
    services.registrar_controle(cad_de_dia, "direto", [fora(UsuarioFactory(cadete=True), motivo)])
    services.registrar_controle(cad_de_dia, "direto", [])
    assert list(services.ausencias_vigentes()) == []


def test_direto_exige_escala(antigo, motivo):
    with pytest.raises(SemPermissao):
        services.registrar_controle(antigo, "direto", [])


def test_direto_exige_funcao_do_direto(motivo):
    sentinela = UsuarioFactory(cadete=True, perms=[PERM])
    EscalaFactory(data=services.dia_de_servico(), cadete=sentinela, funcao="Sentinela")
    with pytest.raises(SemPermissao):
        services.registrar_controle(sentinela, "direto", [])


def test_sem_permissao_nao_registra_nem_indireto():
    with pytest.raises(SemPermissao):
        services.registrar_controle(UsuarioFactory(cadete=True), "indireto", [])


def test_indireto_fica_pendente_e_nao_muda_a_situacao(antigo, motivo):
    controle = services.registrar_controle(
        antigo, "indireto", [fora(UsuarioFactory(cadete=True), motivo)]
    )
    assert controle.status == "pendente"
    assert controle.aplicado_em is None
    assert list(services.ausencias_vigentes()) == []


def test_direto_supera_indiretos_pendentes_mais_antigos(cad_de_dia, antigo, motivo):
    indireto = services.registrar_controle(antigo, "indireto", [])
    services.registrar_controle(cad_de_dia, "direto", [])
    indireto.refresh_from_db()
    assert indireto.status == "superado"


# Validação


@pytest.mark.parametrize(
    ("caso", "mensagem"),
    [
        ("repetido", "mais de uma vez"),
        ("oficial", "não é cadete ativo"),
        ("desativado", "não é cadete ativo"),
        ("turma_formada", "não é cadete ativo"),
        ("motivo_inativo", "Motivo inválido"),
        ("local_vazio", "Informe onde"),
        ("retorno_hoje", "depois de hoje"),
    ],
)
def test_validacao(antigo, motivo, caso, mensagem):
    cadete = UsuarioFactory(cadete=True)
    lista = [fora(cadete, motivo)]
    if caso == "repetido":
        lista.append(fora(cadete, motivo))
    elif caso == "oficial":
        lista = [fora(UsuarioFactory(oficial=True), motivo)]
    elif caso == "desativado":
        lista = [fora(UsuarioFactory(cadete=True, is_active=False), motivo)]
    elif caso == "turma_formada":
        lista = [fora(UsuarioFactory(cadete=True, turma=TurmaFactory(ativa=False)), motivo)]
    elif caso == "motivo_inativo":
        lista = [fora(cadete, MotivoAusencia.objects.create(nome="Antigo", ativo=False))]
    elif caso == "local_vazio":
        lista = [fora(cadete, motivo, local="   ")]
    elif caso == "retorno_hoje":
        lista = [fora(cadete, motivo, retorno=timezone.localdate())]

    with pytest.raises(RegraViolada, match=mensagem):
        services.registrar_controle(antigo, "indireto", lista)
    assert not ControleEfetivo.objects.exists()


def test_retorno_amanha_vale(antigo, motivo):
    amanha = timezone.localdate() + timedelta(days=1)
    controle = services.registrar_controle(
        antigo, "indireto", [fora(UsuarioFactory(cadete=True), motivo, retorno=amanha)]
    )
    assert controle.ausencias.get().retorno == amanha


# Confirmar e rejeitar


@pytest.fixture
def admin_efetivo():
    return UsuarioFactory(grupo="Administrador")


def test_escalado_confirma_e_a_lista_passa_a_valer(cad_de_dia, antigo, motivo):
    cadete = UsuarioFactory(cadete=True)
    indireto = services.registrar_controle(antigo, "indireto", [fora(cadete, motivo)])

    services.confirmar_controle(cad_de_dia, indireto)

    indireto.refresh_from_db()
    assert (indireto.status, indireto.decidido_por) == ("aplicado", cad_de_dia)
    assert indireto.aplicado_em is not None
    assert [a.cadete for a in services.ausencias_vigentes()] == [cadete]


def test_administrador_confirma(admin_efetivo, antigo):
    indireto = services.registrar_controle(antigo, "indireto", [])
    assert services.confirmar_controle(admin_efetivo, indireto).status == "aplicado"


def test_quem_nao_esta_escalado_nao_decide(antigo):
    indireto = services.registrar_controle(antigo, "indireto", [])
    outro_antigo = UsuarioFactory(cadete=True, perms=[PERM])
    with pytest.raises(SemPermissao):
        services.confirmar_controle(outro_antigo, indireto)


def test_autor_nao_decide_o_proprio(cad_de_dia):
    indireto = services.registrar_controle(cad_de_dia, "indireto", [])
    with pytest.raises(RegraViolada, match="próprio"):
        services.confirmar_controle(cad_de_dia, indireto)


def test_rejeitar_exige_motivo_e_nao_muda_a_situacao(cad_de_dia, antigo, motivo):
    indireto = services.registrar_controle(
        antigo, "indireto", [fora(UsuarioFactory(cadete=True), motivo)]
    )
    with pytest.raises(RegraViolada, match="motivo"):
        services.rejeitar_controle(cad_de_dia, indireto, "  ")

    services.rejeitar_controle(cad_de_dia, indireto, "Lista errada")

    indireto.refresh_from_db()
    assert (indireto.status, indireto.motivo_rejeicao) == ("rejeitado", "Lista errada")
    assert list(services.ausencias_vigentes()) == []


def test_so_pendente_pode_ser_decidido(cad_de_dia, admin_efetivo, antigo):
    indireto = services.registrar_controle(antigo, "indireto", [])
    services.rejeitar_controle(cad_de_dia, indireto, "Lista errada")
    with pytest.raises(RegraViolada, match="já foi decidido"):
        services.confirmar_controle(admin_efetivo, indireto)


def test_indireto_superado_nao_pode_ser_confirmado(cad_de_dia, admin_efetivo, antigo):
    indireto = services.registrar_controle(antigo, "indireto", [])
    services.registrar_controle(cad_de_dia, "direto", [])
    with pytest.raises(RegraViolada, match="mais recente"):
        services.confirmar_controle(admin_efetivo, indireto)


def test_confirmar_supera_pendentes_mais_antigos(admin_efetivo, antigo):
    velho = services.registrar_controle(antigo, "indireto", [])
    novo = services.registrar_controle(UsuarioFactory(cadete=True, perms=[PERM]), "indireto", [])
    services.confirmar_controle(admin_efetivo, novo)
    velho.refresh_from_db()
    assert velho.status == "superado"
