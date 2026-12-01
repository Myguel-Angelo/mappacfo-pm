from importlib import import_module

import pytest
from django.apps import apps as django_apps

from contas import numerica as num
from tests.factories import UsuarioFactory

migracao = import_module("contas.migrations.0005_limpa_numerica")


@pytest.mark.parametrize(
    ("texto", "esperado"),
    [
        ("´01/24´", "01/24"),
        (" 13/25 ", "13/25"),
        ("'40/24'", "40/24"),
        ("‘31/23’", "31/23"),
        ("10/23B", "10/23B"),
        ("31/23b", "31/23b"),  # caixa fica como veio
        ("100001", "100001"),
        ("", ""),
    ],
)
def test_limpar(texto, esperado):
    assert num.limpar(texto) == esperado


@pytest.mark.parametrize(
    ("texto", "esperado"),
    [("31/23b", "31/23B"), ("´01/24´", "01/24"), ("10/23 B", "10/23B"), ("13/25.", "13/25")],
)
def test_chave(texto, esperado):
    assert num.chave(texto) == esperado


@pytest.mark.django_db
def test_save_limpa_a_numerica():
    usuario = UsuarioFactory(numerica="´02/24´")
    usuario.refresh_from_db()
    assert usuario.numerica == "02/24"


@pytest.mark.django_db
def test_migracao_limpa_sem_apagar():
    sujo = UsuarioFactory()
    limpo = UsuarioFactory(numerica="05/25")
    # O save limpa; o update simula o dado antigo, gravado antes da limpeza existir.
    type(sujo).objects.filter(pk=sujo.pk).update(numerica="´01/24´")
    total = type(sujo).objects.count()

    migracao.limpar_numericas(django_apps, None)

    sujo.refresh_from_db()
    limpo.refresh_from_db()
    assert (sujo.numerica, limpo.numerica) == ("01/24", "05/25")
    assert type(sujo).objects.count() == total


@pytest.mark.django_db
def test_migracao_para_se_a_limpeza_colide():
    sujo = UsuarioFactory()
    UsuarioFactory(numerica="01/24")
    type(sujo).objects.filter(pk=sujo.pk).update(numerica="´01/24´")

    with pytest.raises(RuntimeError, match="já é de outro usuário"):
        migracao.limpar_numericas(django_apps, None)
    sujo.refresh_from_db()
    assert sujo.numerica == "´01/24´"


def test_importacao_de_cadetes_limpa_a_numerica():
    from administracao.importacao import ler_arquivo

    csv = "numerica;nome;nome_guerra;turma\n´01/24´;Fulano de Tal;Fulano;CFO 3\n".encode()
    assert ler_arquivo("cadetes.csv", csv)[0]["numerica"] == "01/24"
