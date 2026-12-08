import pytest
from django.core.cache import cache

from efetivo import gestao, services
from efetivo.models import MotivoAusencia, PainelTV
from tests.factories import EscalaFactory, TurmaFactory, UsuarioFactory, cadete_antigo

pytestmark = pytest.mark.django_db


@pytest.fixture(autouse=True)
def _cache_limpo():
    cache.clear()
    yield
    cache.clear()


@pytest.fixture
def admin():
    return UsuarioFactory(grupo="Administrador")


def test_criar_tv_guarda_so_o_hash(api, admin):
    api.login(admin.numerica)
    resp = api.post("efetivo/gestao/tvs", {"nome": "TV do corpo da guarda"})
    assert resp.status_code == 201
    chave = resp.json()["chave"]
    assert len(chave) >= 40
    painel = PainelTV.objects.get()
    assert painel.chave_hash == gestao.hash_da_chave(chave)
    assert chave not in painel.chave_hash
    # A listagem nunca devolve a chave.
    assert "chave" not in api.get("efetivo/gestao/tvs").json()[0]


def test_tv_mostra_so_o_que_a_tela_precisa(api, admin):
    _, chave = gestao.criar_painel_tv(admin, "TV")
    turma = TurmaFactory(nome="Turma da TV")
    bruno = UsuarioFactory(cadete=True, turma=turma, nome_guerra="Bruno")
    UsuarioFactory(cadete=True, turma=turma)
    cad = cadete_antigo()
    EscalaFactory(data=services.dia_de_servico(), cadete=cad, funcao="CAD de Dia")
    motivo = MotivoAusencia.objects.get(nome="UPA")
    services.registrar_controle(
        cad, "direto", [services.AusenciaIn(bruno.pk, motivo.pk, "UPA da Cohab")]
    )

    resp = api.get(f"tv/{chave}/efetivo")  # sem login
    assert resp.status_code == 200
    dados = resp.json()
    assert dados["nome_tv"] == "TV"
    cfo1 = next(t for t in dados["turmas"] if t["nome"] == "Turma da TV")
    assert (cfo1["efetivo"], cfo1["presentes"]) == (2, 1)
    assert cfo1["ausentes"] == 1
    linha_bruno = next(c for c in cfo1["cadetes"] if c["nome_guerra"] == "Bruno")
    assert linha_bruno == {
        "numerica": bruno.numerica,
        "nome_guerra": "Bruno",
        "presente": False,
        "motivo": "UPA",
        "historico": ["sem_registro"] * 4 + ["ausente"],
    }
    assert dados["atualizado_em"] is not None
    assert "UPA da Cohab" not in resp.content.decode()  # local não sai na TV


def test_chave_invalida_ou_revogada_da_404(api, admin):
    painel, chave = gestao.criar_painel_tv(admin, "TV")
    assert api.get("tv/chave-errada/efetivo").status_code == 404
    gestao.revogar_painel_tv(admin, painel)
    assert api.get(f"tv/{chave}/efetivo").status_code == 404


def test_revogar_pelo_painel(api, admin):
    painel, _ = gestao.criar_painel_tv(admin, "TV")
    api.login(admin.numerica)
    resp = api.post(f"efetivo/gestao/tvs/{painel.pk}/revogar")
    assert resp.json()["ativo"] is False
    assert api.post(f"efetivo/gestao/tvs/{painel.pk}/revogar").status_code == 400


def test_acesso_registra_o_ultimo_acesso(api, admin):
    painel, chave = gestao.criar_painel_tv(admin, "TV")
    api.get(f"tv/{chave}/efetivo")
    painel.refresh_from_db()
    assert painel.ultimo_acesso is not None


def test_controle_aplicado_limpa_o_cache_da_tv(api, admin, django_capture_on_commit_callbacks):
    _, chave = gestao.criar_painel_tv(admin, "TV")
    cadete = UsuarioFactory(cadete=True)
    assert api.get(f"tv/{chave}/efetivo").json()["total"]["ausentes"] == 0

    cad = cadete_antigo()
    EscalaFactory(data=services.dia_de_servico(), cadete=cad, funcao="AUX de Oficial")
    motivo = MotivoAusencia.objects.get(nome="UPA")
    with django_capture_on_commit_callbacks(execute=True):
        services.registrar_controle(
            cad, "direto", [services.AusenciaIn(cadete.pk, motivo.pk, "UPA")]
        )

    assert api.get(f"tv/{chave}/efetivo").json()["total"]["ausentes"] == 1


def test_limite_de_requisicoes_por_ip(api, admin, monkeypatch):
    from efetivo import tv

    _, chave = gestao.criar_painel_tv(admin, "TV")
    # As rotas montadas usam a mesma instância do limite: baixa-se o número só no teste.
    (limite,) = tv.router.throttle
    monkeypatch.setattr(limite, "num_requests", 3)

    codigos = [api.get(f"tv/{chave}/efetivo").status_code for _ in range(5)]
    assert codigos == [200, 200, 200, 429, 429]
