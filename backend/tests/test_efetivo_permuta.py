"""Permuta na escala do dia pelo CAD de Dia e pelo AUX de Oficial."""

from datetime import timedelta

import pytest

from core.erros import RegraViolada, SemPermissao
from efetivo import gestao, services
from efetivo.models import Escala
from tests.factories import EscalaFactory, UsuarioFactory, cadete_antigo

pytestmark = pytest.mark.django_db


@pytest.fixture
def hoje():
    return services.dia_de_servico()


@pytest.fixture
def cad_de_dia(hoje):
    # 1º ano basta: permutar não depende da permissão de controlar o efetivo.
    return EscalaFactory(data=hoje, funcao="CAD de Dia").cadete


@pytest.fixture
def sentinela(hoje):
    return EscalaFactory(data=hoje, funcao="Sentinela")


def entrar(api, usuario):
    assert api.login(usuario.numerica).status_code == 200
    return api


@pytest.mark.parametrize("funcao", ["CAD de Dia", "AUX de Oficial", "cad  de dia"])
def test_pode_permutar_quem_esta_escalado_na_funcao(hoje, funcao):
    escalado = EscalaFactory(data=hoje, funcao=funcao).cadete
    assert services.pode_permutar(escalado)


def test_nao_pode_permutar(hoje, sentinela):
    ontem = EscalaFactory(data=hoje - timedelta(days=1), funcao="CAD de Dia").cadete
    inativo = EscalaFactory(data=hoje, funcao="AUX de Oficial", cadete__is_active=False).cadete

    assert not services.pode_permutar(sentinela.cadete)
    assert not services.pode_permutar(ontem)
    assert not services.pode_permutar(inativo)
    assert not services.pode_permutar(UsuarioFactory(grupo="Administrador"))


def test_substituir_por_quem_nao_esta_na_escala(cad_de_dia, sentinela):
    original = sentinela.cadete
    substituto = UsuarioFactory(cadete=True)

    [linha] = gestao.permutar(cad_de_dia, sentinela, substituto.pk)

    linha.refresh_from_db()
    assert linha.cadete == substituto
    assert linha.funcao == "Sentinela"
    assert linha.cadete_anterior == original
    assert linha.permutada_por == cad_de_dia
    assert linha.permutada_em is not None
    assert linha.history.first().history_change_reason == f"Permuta por {cad_de_dia.numerica}"


def test_permuta_entre_dois_escalados_troca_as_funcoes(hoje, cad_de_dia, sentinela):
    plantao = EscalaFactory(data=hoje, funcao="Plantão", turno="1qtu")
    a, b = sentinela.cadete, plantao.cadete

    gestao.permutar(cad_de_dia, sentinela, b.pk)

    de_a = Escala.objects.get(data=hoje, cadete=a)
    de_b = Escala.objects.get(data=hoje, cadete=b)
    assert (de_a.funcao, de_a.turno, de_a.cadete_anterior) == ("Plantão", "1qtu", b)
    assert (de_b.funcao, de_b.turno, de_b.cadete_anterior) == ("Sentinela", "24h", a)


def test_voltar_para_quem_estava_tira_a_marca(cad_de_dia, sentinela):
    original = sentinela.cadete
    primeiro, segundo = UsuarioFactory(cadete=True), UsuarioFactory(cadete=True)

    gestao.permutar(cad_de_dia, sentinela, primeiro.pk)
    gestao.permutar(cad_de_dia, sentinela, segundo.pk)
    sentinela.refresh_from_db()
    assert sentinela.cadete_anterior == original  # guarda quem estava antes da 1ª troca

    gestao.permutar(cad_de_dia, sentinela, original.pk)
    sentinela.refresh_from_db()
    assert not sentinela.permutada
    assert sentinela.permutada_por is None


def test_permuta_de_ida_e_volta_entre_escalados_tira_as_marcas(hoje, cad_de_dia, sentinela):
    plantao = EscalaFactory(data=hoje, funcao="Plantão")
    a, b = sentinela.cadete, plantao.cadete

    gestao.permutar(cad_de_dia, sentinela, b.pk)
    gestao.permutar(cad_de_dia, Escala.objects.get(data=hoje, cadete=a), b.pk)

    assert not Escala.objects.filter(data=hoje, cadete_anterior__isnull=False).exists()
    assert Escala.objects.get(data=hoje, cadete=a).funcao == "Sentinela"


def test_permutar_exige_ser_cad_de_dia_ou_aux(sentinela):
    outro = EscalaFactory(data=sentinela.data, funcao="Plantão").cadete
    with pytest.raises(SemPermissao):
        gestao.permutar(outro, sentinela, UsuarioFactory(cadete=True).pk)


def test_so_a_escala_de_hoje(hoje, cad_de_dia):
    amanha = EscalaFactory(data=hoje + timedelta(days=1), funcao="Sentinela")
    with pytest.raises(RegraViolada, match="dia de serviço atual"):
        gestao.permutar(cad_de_dia, amanha, UsuarioFactory(cadete=True).pk)


def test_mesmo_cadete_ou_cadete_invalido(cad_de_dia, sentinela):
    with pytest.raises(RegraViolada, match="já está nesta função"):
        gestao.permutar(cad_de_dia, sentinela, sentinela.cadete_id)
    with pytest.raises(RegraViolada, match="cadete ativo"):
        gestao.permutar(cad_de_dia, sentinela, UsuarioFactory(grupo="Oficial").pk)


def test_ajuste_do_administrador_tira_a_marca(cad_de_dia, sentinela):
    gestao.permutar(cad_de_dia, sentinela, UsuarioFactory(cadete=True).pk)
    admin = UsuarioFactory(grupo="Administrador")

    gestao.editar_escala(admin, sentinela, cadete_id=UsuarioFactory(cadete=True).pk)

    sentinela.refresh_from_db()
    assert not sentinela.permutada


def test_quem_assume_cad_de_dia_precisa_poder_controlar(hoje, cad_de_dia):
    aux = EscalaFactory(data=hoje, funcao="AUX de Oficial")
    calouro = UsuarioFactory(cadete=True)
    sentinela_calouro = EscalaFactory(data=hoje, funcao="Sentinela", cadete=calouro)

    with pytest.raises(RegraViolada, match="controle do efetivo"):
        gestao.permutar(cad_de_dia, aux, calouro.pk)  # substituição
    with pytest.raises(RegraViolada, match="controle do efetivo"):
        gestao.permutar(cad_de_dia, sentinela_calouro, aux.cadete_id)  # troca entre escalados

    apto = cadete_antigo()
    [linha] = gestao.permutar(cad_de_dia, aux, apto.pk)
    assert linha.cadete == apto


def test_quem_saiu_da_funcao_nao_permuta_mais(hoje, cad_de_dia, sentinela):
    aux = EscalaFactory(data=hoje, funcao="AUX de Oficial").cadete
    linha_cad = Escala.objects.get(data=hoje, cadete=cad_de_dia)
    apto = cadete_antigo()

    gestao.permutar(aux, linha_cad, apto.pk)

    with pytest.raises(SemPermissao):
        gestao.permutar(cad_de_dia, sentinela, UsuarioFactory(cadete=True).pk)


def test_ajuste_da_funcao_pelo_administrador_tira_a_marca(cad_de_dia, sentinela):
    gestao.permutar(cad_de_dia, sentinela, UsuarioFactory(cadete=True).pk)

    gestao.editar_escala(UsuarioFactory(grupo="Administrador"), sentinela, funcao="Plantão")

    sentinela.refresh_from_db()
    assert not sentinela.permutada


# API


def test_api_permutar_e_meu_servico(api, cad_de_dia, sentinela):
    substituto = UsuarioFactory(cadete=True)
    entrar(api, cad_de_dia)

    assert api.get("efetivo/meu-servico").json()["pode_permutar"] is True
    assert api.get("efetivo/cadetes").status_code == 200

    resp = api.post(f"efetivo/escala/{sentinela.pk}/permutar", {"cadete_id": substituto.pk})
    assert resp.status_code == 200
    [linha] = resp.json()
    assert linha["cadete"]["id"] == substituto.pk
    assert linha["cadete_anterior"]["id"] == sentinela.cadete_id
    assert linha["permutada_por"]["id"] == cad_de_dia.pk

    escalados = api.get("efetivo/meu-servico").json()["escalados"]
    marcada = next(e for e in escalados if e["funcao"] == "Sentinela")
    assert marcada["cadete_anterior"]["id"] == sentinela.cadete_id


def test_api_quem_nao_pode_permutar_recebe_403(api, sentinela):
    entrar(api, sentinela.cadete)

    assert api.get("efetivo/meu-servico").json()["pode_permutar"] is False
    assert api.get("efetivo/cadetes").status_code == 403
    resp = api.post(
        f"efetivo/escala/{sentinela.pk}/permutar", {"cadete_id": UsuarioFactory(cadete=True).pk}
    )
    assert resp.status_code == 403
    # Id inexistente também dá 403: quem não permuta não descobre quais linhas existem.
    assert api.post("efetivo/escala/999999/permutar", {"cadete_id": 1}).status_code == 403
