"""Perfil Efetivo: acompanha o controle o tempo todo, como o administrador, sem gerir motivos,
escala e TVs e sem fazer a chamada."""

from datetime import timedelta

import pytest

from administracao import usuarios
from core.erros import SemPermissao
from efetivo import services
from efetivo.models import ControleEfetivo, MotivoAusencia
from efetivo.services import AusenciaIn
from tests.factories import EscalaFactory, UsuarioFactory, cadete_antigo

pytestmark = pytest.mark.django_db


@pytest.fixture
def efetivo():
    return UsuarioFactory(grupo="Efetivo")


@pytest.fixture
def hoje():
    return services.dia_de_servico()


@pytest.fixture
def motivo():
    return MotivoAusencia.objects.get(nome="UPA")


def entrar(api, usuario):
    assert api.login(usuario.numerica).status_code == 200
    return api


def test_acompanha_sem_gerenciar(efetivo):
    assert services.pode_acompanhar(efetivo)
    assert services.pode_ver(efetivo)
    assert services.pode_decidir(efetivo)
    assert not efetivo.has_perm(services.PERM_GERENCIAR)
    assert not services.pode_controlar(efetivo)
    assert efetivo.perfil == ""  # "Efetivo Fulano" não é título


def test_administrador_continua_acompanhando():
    assert services.pode_acompanhar(UsuarioFactory(grupo="Administrador"))


def test_ajusta_qualquer_dia_ate_hoje(efetivo, motivo, hoje):
    cadete = UsuarioFactory(cadete=True)
    ontem = hoje - timedelta(days=1)
    ausencia = AusenciaIn(cadete.pk, motivo.pk, "UPA")
    ajuste = services.registrar_controle(efetivo, "ajuste", [ausencia], dia=ontem)
    assert (ajuste.dia_servico, ajuste.status) == (ontem, "aplicado")


def test_confirma_indireto_sem_estar_escalado(efetivo):
    indireto = services.registrar_controle(cadete_antigo(), "indireto", [])
    assert services.confirmar_controle(efetivo, indireto).status == "aplicado"


def test_nao_faz_a_chamada(efetivo, hoje):
    EscalaFactory(data=hoje, cadete=efetivo, funcao="CAD de Dia")
    for tipo in ("direto", "indireto"):
        with pytest.raises(SemPermissao):
            services.registrar_controle(efetivo, tipo, [])


def test_painel_e_propostas_pela_api(api, efetivo, hoje):
    de_ontem = services.registrar_controle(cadete_antigo(), "indireto", [])
    ControleEfetivo.objects.filter(pk=de_ontem.pk).update(dia_servico=hoje - timedelta(days=1))
    services.registrar_controle(cadete_antigo(), "indireto", [])

    entrar(api, efetivo)
    assert api.get("auth/me").json()["ve_efetivo"] is True
    dados = api.get(f"efetivo/painel?dia={(hoje - timedelta(days=3)).isoformat()}").json()
    assert (dados["pode_direto"], dados["pode_indireto"], dados["pode_ajustar"]) == (
        False,
        False,
        True,
    )
    assert dados["pode_decidir"] is True
    assert dados["pendentes"] == 2
    assert len(api.get("efetivo/controles?status=pendente").json()) == 2


def test_sem_gestao_nem_administracao(api, efetivo):
    entrar(api, efetivo)
    assert api.get("efetivo/gestao/motivos").status_code == 403
    assert api.get("efetivo/gestao/escala").status_code == 403
    assert api.post("efetivo/gestao/motivos", {"nome": "Férias"}).status_code == 403
    assert api.get("admin/usuarios").status_code == 403


def test_quem_so_gerencia_a_escala_lista_os_cadetes(api):
    gestor = UsuarioFactory(oficial=True, perms=[services.PERM_GERENCIAR])
    entrar(api, gestor)
    assert api.get("efetivo/cadetes").status_code == 200
    assert api.get("efetivo/painel").status_code == 403


def test_administrador_cria_usuario_no_perfil():
    admin = UsuarioFactory(grupo="Administrador")
    usuario, _ = usuarios.criar_usuario(
        admin, numerica="sgt silva", nome="Silva", nome_guerra="Silva", grupos=["Efetivo"]
    )
    assert services.pode_acompanhar(usuario)
