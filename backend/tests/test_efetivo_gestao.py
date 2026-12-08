from datetime import timedelta

import pytest

from efetivo import services
from efetivo.models import Escala, MotivoAusencia
from tests.factories import EscalaFactory, UsuarioFactory, cadete_antigo, turma_antiga

pytestmark = pytest.mark.django_db


@pytest.fixture
def admin(api):
    usuario = UsuarioFactory(grupo="Administrador")
    assert api.login(usuario.numerica).status_code == 200
    return usuario


def test_gestao_exige_gerenciar_efetivo(api):
    antigo = cadete_antigo()
    api.login(antigo.numerica)
    assert api.get("efetivo/gestao/motivos").status_code == 403
    assert api.get("efetivo/gestao/escala").status_code == 403
    assert api.post("efetivo/gestao/motivos", {"nome": "Férias"}).status_code == 403


# Motivos


def test_criar_renomear_e_desativar_motivo(api, admin):
    resp = api.post("efetivo/gestao/motivos", {"nome": "  Dispensa   médica "})
    assert resp.status_code == 201
    motivo = resp.json()
    assert (motivo["nome"], motivo["ativo"], motivo["total_ausencias"]) == (
        "Dispensa médica",
        True,
        0,
    )

    assert api.post("efetivo/gestao/motivos", {"nome": "Dispensa médica"}).status_code == 400

    resp = api.patch(f"efetivo/gestao/motivos/{motivo['id']}", {"ativo": False, "nome": "Dispensa"})
    assert (resp.json()["nome"], resp.json()["ativo"]) == ("Dispensa", False)
    assert MotivoAusencia.objects.filter(nome="Dispensa", ativo=False).exists()


# Escala


def test_escala_da_semana(api, admin):
    hoje = services.dia_de_servico()
    EscalaFactory(data=hoje, funcao="CAD de Dia")
    EscalaFactory(data=hoje + timedelta(days=6), funcao="Sentinela", turno="2qtu")
    EscalaFactory(data=hoje + timedelta(days=7))  # fora da semana

    escala = api.get("efetivo/gestao/escala").json()
    assert [(e["funcao"], e["importada"]) for e in escala] == [
        ("CAD de Dia", False),
        ("Sentinela", False),
    ]

    proxima = api.get(
        f"efetivo/gestao/escala?inicio={(hoje + timedelta(days=7)).isoformat()}&dias=1"
    )
    assert len(proxima.json()) == 1


def test_escalar_trocar_e_tirar(api, admin):
    hoje = services.dia_de_servico()
    a, b = UsuarioFactory(cadete=True), UsuarioFactory(cadete=True)

    resp = api.post(
        "efetivo/gestao/escala",
        {"data": hoje.isoformat(), "cadete_id": a.pk, "funcao": "CAD de Dia", "turno": "24h"},
    )
    assert resp.status_code == 201
    escala_id = resp.json()["id"]

    repetido = api.post(
        "efetivo/gestao/escala",
        {"data": hoje.isoformat(), "cadete_id": a.pk, "funcao": "Sentinela"},
    )
    assert repetido.status_code == 400
    assert "já está na escala" in repetido.json()["detail"]

    # Troca de serviço: B assume no lugar de A.
    resp = api.patch(f"efetivo/gestao/escala/{escala_id}", {"cadete_id": b.pk})
    assert resp.json()["cadete"]["id"] == b.pk

    assert api.delete(f"efetivo/gestao/escala/{escala_id}").status_code == 204
    assert not Escala.objects.exists()
    assert Escala.history.filter(id=escala_id, history_type="-").exists()


def test_so_cadete_ativo_entra_na_escala(api, admin):
    oficial = UsuarioFactory(oficial=True)
    resp = api.post(
        "efetivo/gestao/escala",
        {
            "data": services.dia_de_servico().isoformat(),
            "cadete_id": oficial.pk,
            "funcao": "CAD de Dia",
        },
    )
    assert resp.status_code == 400


# Permissão no painel de usuários


def test_painel_da_e_tira_controlar_efetivo(api, admin):
    cadete = UsuarioFactory(cadete=True, turma=turma_antiga())
    resp = api.patch(f"admin/usuarios/{cadete.pk}", {"controlar_efetivo": True})
    assert resp.status_code == 200
    assert resp.json()["controlar_efetivo"] is True
    assert resp.json()["anotar"] is False
    cadete.refresh_from_db()
    assert cadete.has_perm(services.PERM_CONTROLAR)

    resp = api.post(
        "admin/usuarios/lote",
        {"usuario_ids": [cadete.pk], "acao": "retirar_controlar_efetivo"},
    )
    assert resp.json()["quantidade"] == 1
    assert (
        api.get(f"admin/usuarios?busca={cadete.numerica}").json()["items"][0]["controlar_efetivo"]
        is False
    )


def test_controles_aparecem_na_auditoria(api, admin):
    antigo = cadete_antigo()
    services.registrar_controle(antigo, "indireto", [])
    itens = api.get("admin/auditoria?tipo=controle").json()["items"]
    assert itens and "Controle indireto" in itens[0]["descricao"]


def test_nao_escala_cadete_de_turma_arquivada(api, admin):
    from tests.factories import TurmaFactory

    arquivado = UsuarioFactory(cadete=True, turma=TurmaFactory(nome="Formada", ativa=False))
    resp = api.post(
        "efetivo/gestao/escala",
        {
            "data": services.dia_de_servico().isoformat(),
            "cadete_id": arquivado.pk,
            "funcao": "Sentinela",
        },
    )
    assert resp.status_code == 400


def test_tirar_linha_que_ja_saiu_nao_da_500(api, admin):
    escala = EscalaFactory()
    pk = escala.pk
    escala.delete()
    assert api.delete(f"efetivo/gestao/escala/{pk}").status_code == 404
