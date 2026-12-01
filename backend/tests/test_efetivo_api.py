from datetime import timedelta

import pytest
from django.utils import timezone

from efetivo import services
from efetivo.models import ControleEfetivo, MotivoAusencia
from tests.factories import EscalaFactory, TurmaFactory, UsuarioFactory

pytestmark = pytest.mark.django_db

PERM = services.PERM_CONTROLAR


@pytest.fixture
def motivo():
    return MotivoAusencia.objects.get(nome="Atestado médico")


@pytest.fixture
def cad_de_dia():
    cadete = UsuarioFactory(cadete=True, perms=[PERM])
    EscalaFactory(data=services.dia_de_servico(), cadete=cadete, funcao="CAD de Dia")
    return cadete


@pytest.fixture
def antigo():
    return UsuarioFactory(cadete=True, perms=[PERM])


def entrar(api, usuario):
    assert api.login(usuario.numerica).status_code == 200
    return api


def test_sem_permissao_nao_ve_o_efetivo(api):
    entrar(api, UsuarioFactory(cadete=True))
    for rota in ["efetivo/situacao", "efetivo/cadetes", "efetivo/motivos", "efetivo/controles"]:
        assert api.get(rota).status_code == 403, rota
    assert api.post("efetivo/controles", {"tipo": "indireto", "ausencias": []}).status_code == 403


def test_situacao_do_escalado(api, cad_de_dia):
    entrar(api, cad_de_dia)
    dados = api.get("efetivo/situacao").json()
    assert dados["pode_direto"] is True
    assert dados["pode_decidir"] is True
    assert dados["dia_servico"] == services.dia_de_servico().isoformat()
    assert [e["cadete"]["id"] for e in dados["escalados"]] == [cad_de_dia.pk]
    assert dados["escalados"][0]["funcao"] == "CAD de Dia"


def test_situacao_do_antigo_nao_escalado(api, antigo):
    entrar(api, antigo)
    dados = api.get("efetivo/situacao").json()
    assert (dados["pode_direto"], dados["pode_decidir"], dados["pendentes"]) == (False, False, 0)


def test_direto_pela_api_aparece_na_situacao(api, cad_de_dia, motivo):
    turma = TurmaFactory(nome="CFO 1")
    cadete = UsuarioFactory(cadete=True, turma=turma, nome_guerra="Bruno")
    retorno = timezone.localdate() + timedelta(days=3)
    entrar(api, cad_de_dia)

    resp = api.post(
        "efetivo/controles",
        {
            "tipo": "direto",
            "ausencias": [
                {
                    "cadete_id": cadete.pk,
                    "motivo_id": motivo.pk,
                    "local": "Casa",
                    "retorno": retorno.isoformat(),
                }
            ],
        },
    )
    assert resp.status_code == 201, resp.json()
    assert resp.json()["status"] == "aplicado"

    cfo1 = next(t for t in api.get("efetivo/situacao").json()["turmas"] if t["nome"] == "CFO 1")
    assert (cfo1["efetivo"], cfo1["presentes"]) == (1, 0)
    ausente = cfo1["ausentes"][0]
    assert ausente["cadete"]["nome_guerra"] == "Bruno"
    assert (ausente["motivo"]["nome"], ausente["local"], ausente["retorno"]) == (
        "Atestado médico",
        "Casa",
        retorno.isoformat(),
    )


def test_direto_sem_escala_da_403(api, antigo):
    entrar(api, antigo)
    assert api.post("efetivo/controles", {"tipo": "direto", "ausencias": []}).status_code == 403


def test_validacao_vira_400(api, antigo, motivo):
    entrar(api, antigo)
    cadete = UsuarioFactory(cadete=True)
    resp = api.post(
        "efetivo/controles",
        {
            "tipo": "indireto",
            "ausencias": [{"cadete_id": cadete.pk, "motivo_id": motivo.pk, "local": " "}],
        },
    )
    assert resp.status_code == 400
    assert "Informe onde" in resp.json()["detail"]


def test_fluxo_do_indireto(api, cad_de_dia, antigo):
    entrar(api, antigo)
    indireto = api.post("efetivo/controles", {"tipo": "indireto", "ausencias": []}).json()
    assert indireto["status"] == "pendente"
    # O autor vê o próprio, mas não confirma.
    assert [c["id"] for c in api.get("efetivo/controles").json()] == [indireto["id"]]
    assert api.post(f"efetivo/controles/{indireto['id']}/confirmar").status_code == 403

    api.post("auth/logout")
    entrar(api, cad_de_dia)
    assert api.get("efetivo/situacao").json()["pendentes"] == 1
    pendentes = api.get("efetivo/controles?status=pendente").json()
    assert [c["id"] for c in pendentes] == [indireto["id"]]
    resp = api.post(f"efetivo/controles/{indireto['id']}/confirmar")
    assert resp.status_code == 200
    assert resp.json()["status"] == "aplicado"
    assert resp.json()["decidido_por"]["id"] == cad_de_dia.pk


def test_rejeitar_pela_api(api, cad_de_dia, antigo):
    indireto = services.registrar_controle(antigo, "indireto", [])
    entrar(api, cad_de_dia)
    assert api.post(f"efetivo/controles/{indireto.pk}/rejeitar", {"motivo": ""}).status_code == 422
    resp = api.post(f"efetivo/controles/{indireto.pk}/rejeitar", {"motivo": "Lista errada"})
    assert resp.status_code == 200
    assert resp.json()["motivo_rejeicao"] == "Lista errada"


def test_controle_de_outro_e_404_para_quem_nao_decide(api, antigo):
    alheio = services.registrar_controle(UsuarioFactory(cadete=True, perms=[PERM]), "indireto", [])
    entrar(api, antigo)
    assert api.post(f"efetivo/controles/{alheio.pk}/confirmar").status_code == 404
    assert ControleEfetivo.objects.get(pk=alheio.pk).status == "pendente"


def test_cadetes_e_motivos_para_o_formulario(api, antigo):
    TurmaFactory(nome="Formada", ativa=False)
    UsuarioFactory(cadete=True, turma=TurmaFactory(nome="Formada"))
    MotivoAusencia.objects.create(nome="Velho", ativo=False)
    entrar(api, antigo)

    cadetes = api.get("efetivo/cadetes").json()
    assert all(c["turma"]["nome"] != "Formada" for c in cadetes)
    assert antigo.pk in [c["id"] for c in cadetes]
    assert "Velho" not in [m["nome"] for m in api.get("efetivo/motivos").json()]
