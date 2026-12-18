"""Controle do efetivo como ficha diária: quem pode, a chamada completa, a memória dos dias."""

from datetime import UTC, date, datetime, timedelta

import pytest
from django.utils import timezone

from core.erros import RegraViolada, SemPermissao
from efetivo import services
from efetivo.models import ControleEfetivo, MotivoAusencia, Presenca
from efetivo.services import AusenciaIn
from tests.factories import (
    EscalaFactory,
    TurmaFactory,
    UsuarioFactory,
    cadete_antigo,
    turma_antiga,
)

pytestmark = pytest.mark.django_db


def _local(*args):
    return timezone.make_aware(datetime(*args))


@pytest.fixture
def motivo():
    return MotivoAusencia.objects.get(nome="UPA")


@pytest.fixture
def hoje():
    return services.dia_de_servico()


@pytest.fixture
def cad_de_dia(hoje):
    """Cadete do 3º ano escalado hoje como CAD de Dia."""
    cadete = cadete_antigo()
    EscalaFactory(data=hoje, cadete=cadete, funcao="CAD de Dia")
    return cadete


@pytest.fixture
def antigo():
    return cadete_antigo()


@pytest.fixture
def admin():
    return UsuarioFactory(grupo="Administrador")


def fora(cadete, motivo, **kwargs):
    return AusenciaIn(cadete.pk, motivo.pk, kwargs.pop("local", "UPA"), **kwargs)


def aplicar_em(dia, ausentes, motivo, retorno=None):
    """Ficha de um dia passado direto no banco (como se o escalado daquele dia a tivesse feito)."""
    autor = UsuarioFactory(oficial=True)
    controle = ControleEfetivo.objects.create(
        feito_por=autor,
        dia_servico=dia,
        tipo="ajuste",
        status="aplicado",
        aplicado_em=timezone.now(),
    )
    for cadete in services.cadetes_do_efetivo():
        ausente = cadete in ausentes
        Presenca.objects.create(
            controle=controle,
            cadete=cadete,
            turma=cadete.turma,
            presente=not ausente,
            motivo=motivo if ausente else None,
            local="UPA" if ausente else "",
            retorno=retorno if ausente else None,
        )
    return controle


# Dia de serviço


@pytest.mark.parametrize(
    ("agora", "dia"),
    [
        (_local(2026, 8, 27, 2, 0), date(2026, 8, 26)),
        (_local(2026, 8, 27, 6, 59), date(2026, 8, 26)),
        (_local(2026, 8, 27, 7, 0), date(2026, 8, 27)),
        (_local(2026, 9, 1, 3, 0), date(2026, 8, 31)),
        (_local(2027, 1, 1, 0, 10), date(2026, 12, 31)),
    ],
)
def test_dia_de_servico(agora, dia):
    assert services.dia_de_servico(agora) == dia


def test_dia_de_servico_usa_o_fuso_local():
    agora_utc = _local(2026, 8, 27, 23, 30).astimezone(UTC)
    assert services.dia_de_servico(agora_utc) == date(2026, 8, 27)


# Quem pode


def test_so_cadete_do_terceiro_ano_controla():
    calouro = UsuarioFactory(cadete=True, perms=[services.PERM_CONTROLAR])  # turma de 2026
    sem_perm = UsuarioFactory(cadete=True, turma=turma_antiga())
    assert services.ano_do_curso(turma_antiga()) == 3
    assert services.pode_controlar(cadete_antigo())
    assert not services.pode_controlar(calouro)
    assert not services.pode_controlar(sem_perm)
    assert not services.pode_ver(calouro)


def test_ano_minimo_configuravel(settings):
    settings.EFETIVO_ANO_MINIMO = 1
    assert services.pode_controlar(UsuarioFactory(cadete=True, perms=[services.PERM_CONTROLAR]))


def test_direto_precisa_de_escala_na_funcao_certa(hoje):
    cad = cadete_antigo()
    EscalaFactory(data=hoje, cadete=cad, funcao="CAD de Dia")
    sentinela = cadete_antigo()
    EscalaFactory(data=hoje, cadete=sentinela, funcao="Sentinela")
    calouro_escalado = UsuarioFactory(cadete=True, perms=[services.PERM_CONTROLAR])
    EscalaFactory(data=hoje, cadete=calouro_escalado, funcao="CAD de Dia")

    assert services.pode_controle_direto(cad, hoje)
    assert not services.pode_controle_direto(cad, hoje + timedelta(days=1))
    assert not services.pode_controle_direto(sentinela, hoje)
    assert not services.pode_controle_direto(calouro_escalado, hoje)


def test_ordem_da_chamada_pela_numerica():
    numericas = ["21/26", "10/23B", "02/24", "01/24", "100/25", "21/21"]
    assert sorted(numericas, key=services.chave_numerica) == [
        "01/24",
        "02/24",
        "10/23B",
        "21/21",
        "21/26",
        "100/25",
    ]


# A ficha do dia


def test_direto_grava_a_chamada_completa(cad_de_dia, motivo, hoje):
    turma = turma_antiga()
    a, b = UsuarioFactory(cadete=True, turma=turma), UsuarioFactory(cadete=True, turma=turma)
    controle = services.registrar_controle(cad_de_dia, "direto", [fora(a, motivo)])

    assert (controle.status, controle.dia_servico) == ("aplicado", hoje)
    presencas = {p.cadete_id: p for p in controle.presencas.all()}
    assert len(presencas) == len(services.cadetes_do_efetivo())  # todos, inclusive presentes
    assert presencas[a.pk].presente is False
    assert presencas[b.pk].presente is True
    assert services.registro_do_dia(hoje) == controle


def test_direto_de_novo_reescreve_so_o_dia(cad_de_dia, motivo, hoje):
    cadete = UsuarioFactory(cadete=True)
    ontem = aplicar_em(hoje - timedelta(days=1), [cadete], motivo)
    services.registrar_controle(cad_de_dia, "direto", [fora(cadete, motivo)])
    segundo = services.registrar_controle(cad_de_dia, "direto", [])

    assert services.registro_do_dia(hoje) == segundo
    assert services.registro_do_dia(hoje - timedelta(days=1)) == ontem  # o passado fica


def test_dia_sem_chamada_e_projetado_do_anterior(motivo, hoje):
    viaja, volta = UsuarioFactory(cadete=True), UsuarioFactory(cadete=True)
    aplicar_em(hoje - timedelta(days=2), [viaja], motivo)
    controle = aplicar_em(hoje - timedelta(days=1), [viaja, volta], motivo)
    Presenca.objects.filter(controle=controle, cadete=volta).update(retorno=hoje)
    novato = UsuarioFactory(cadete=True)  # entrou depois da última chamada

    registro, linhas = services.ficha_do_dia(hoje)
    estado = {linha.cadete.pk: linha.presente for linha in linhas}
    assert registro is None
    assert estado[viaja.pk] is False  # sem retorno: continua fora
    assert estado[volta.pk] is True  # retorno hoje: volta presente
    assert estado[novato.pk] is True


def test_historico_dos_ultimos_dias(motivo, hoje):
    cadete = UsuarioFactory(cadete=True)
    aplicar_em(hoje - timedelta(days=4), [], motivo)
    aplicar_em(hoje - timedelta(days=3), [cadete], motivo)
    # dia -2 sem chamada
    aplicar_em(hoje - timedelta(days=1), [], motivo)

    datas, hist = services.historico([cadete.pk], hoje)
    assert datas == [hoje - timedelta(days=i) for i in range(4, -1, -1)]
    assert hist[cadete.pk] == ["presente", "ausente", "sem_registro", "presente", "sem_registro"]


def test_a_ficha_guarda_a_turma_do_dia(motivo, hoje):
    cadete = UsuarioFactory(cadete=True, turma=TurmaFactory(nome="Antes"))
    aplicar_em(hoje - timedelta(days=1), [], motivo)
    cadete.turma = TurmaFactory(nome="Depois")
    cadete.save()

    _, linhas = services.ficha_do_dia(hoje - timedelta(days=1))
    assert next(x for x in linhas if x.cadete.pk == cadete.pk).turma.nome == "Antes"


def test_painel_por_turma_em_ordem_de_numerica(motivo, hoje, django_assert_max_num_queries):
    cfo1, cfo2 = TurmaFactory(nome="CFO 1"), TurmaFactory(nome="CFO 2")
    b = UsuarioFactory(cadete=True, turma=cfo1, numerica="10/26")
    a = UsuarioFactory(cadete=True, turma=cfo1, numerica="02/26")
    UsuarioFactory(cadete=True, turma=cfo2, numerica="01/25")
    aplicar_em(hoje - timedelta(days=1), [b], motivo)

    with django_assert_max_num_queries(6):
        painel = services.painel(hoje)

    nomes = [t["nome"] for t in painel["turmas"]]
    assert nomes.index("CFO 1") < nomes.index("CFO 2")
    cfo1_painel = next(t for t in painel["turmas"] if t["nome"] == "CFO 1")
    assert [c["id"] for c in cfo1_painel["cadetes"]][:2] == [a.pk, b.pk]
    assert (cfo1_painel["efetivo"], cfo1_painel["ausentes"]) == (2, 1)
    assert cfo1_painel["cadetes"][1]["historico"][-2:] == ["ausente", "sem_registro"]
    assert painel["registro"] is None


# Indireto, confirmação e ajuste


def test_indireto_fica_pendente_e_o_escalado_confirma(cad_de_dia, antigo, motivo, hoje):
    cadete = UsuarioFactory(cadete=True)
    indireto = services.registrar_controle(antigo, "indireto", [fora(cadete, motivo)])
    assert indireto.status == "pendente"
    assert services.registro_do_dia(hoje) is None

    services.confirmar_controle(cad_de_dia, indireto)
    assert services.registro_do_dia(hoje) == indireto


def test_quem_decide_o_indireto(cad_de_dia, antigo, admin):
    indireto = services.registrar_controle(antigo, "indireto", [])
    with pytest.raises(SemPermissao):
        services.confirmar_controle(cadete_antigo(), indireto)  # antigo não escalado
    with pytest.raises(RegraViolada, match="próprio"):
        indireto_do_cad = services.registrar_controle(cad_de_dia, "indireto", [])
        services.confirmar_controle(cad_de_dia, indireto_do_cad)
    assert services.confirmar_controle(admin, indireto).status == "aplicado"


def test_escalado_de_outro_dia_nao_decide(antigo, hoje):
    indireto = services.registrar_controle(antigo, "indireto", [])
    ControleEfetivo.objects.filter(pk=indireto.pk).update(dia_servico=hoje - timedelta(days=1))
    cad_de_ontem = cadete_antigo()
    EscalaFactory(data=hoje - timedelta(days=1), cadete=cad_de_ontem, funcao="CAD de Dia")
    EscalaFactory(data=hoje, cadete=cad_de_ontem, funcao="CAD de Dia")
    with pytest.raises(SemPermissao):
        services.confirmar_controle(cad_de_ontem, indireto)


def test_direto_supera_indireto_do_dia(cad_de_dia, antigo):
    indireto = services.registrar_controle(antigo, "indireto", [])
    services.registrar_controle(cad_de_dia, "direto", [])
    indireto.refresh_from_db()
    assert indireto.status == "superado"
    with pytest.raises(RegraViolada, match="mais recente"):
        services.confirmar_controle(UsuarioFactory(grupo="Administrador"), indireto)


def test_rejeitar_exige_motivo(cad_de_dia, antigo):
    indireto = services.registrar_controle(antigo, "indireto", [])
    with pytest.raises(RegraViolada, match="motivo"):
        services.rejeitar_controle(cad_de_dia, indireto, " ")
    assert services.rejeitar_controle(cad_de_dia, indireto, "Lista errada").status == "rejeitado"


def test_ajuste_do_administrador_em_dia_passado(admin, motivo, hoje):
    cadete = UsuarioFactory(cadete=True)
    ontem = hoje - timedelta(days=1)
    ajuste = services.registrar_controle(admin, "ajuste", [fora(cadete, motivo)], dia=ontem)
    assert (ajuste.dia_servico, ajuste.status) == (ontem, "aplicado")
    with pytest.raises(RegraViolada, match="ainda não chegou"):
        services.registrar_controle(admin, "ajuste", [], dia=hoje + timedelta(days=1))


def test_so_o_administrador_ajusta(cad_de_dia, hoje):
    with pytest.raises(SemPermissao):
        services.registrar_controle(cad_de_dia, "ajuste", [], dia=hoje - timedelta(days=1))


def test_quem_nao_pode_nao_registra(antigo, hoje):
    with pytest.raises(SemPermissao):
        services.registrar_controle(antigo, "direto", [])  # não escalado
    with pytest.raises(SemPermissao):
        calouro = UsuarioFactory(cadete=True, perms=[services.PERM_CONTROLAR])
        services.registrar_controle(calouro, "indireto", [])


@pytest.mark.parametrize(
    ("caso", "mensagem"),
    [
        ("repetido", "mais de uma vez"),
        ("fora_do_efetivo", "não está no efetivo"),
        ("motivo_inativo", "Motivo inválido"),
        ("retorno_no_dia", "depois do dia"),
    ],
)
def test_validacao_da_chamada(antigo, motivo, hoje, caso, mensagem):
    cadete = UsuarioFactory(cadete=True)
    lista = [fora(cadete, motivo)]
    if caso == "repetido":
        lista.append(fora(cadete, motivo))
    elif caso == "fora_do_efetivo":
        lista = [fora(UsuarioFactory(oficial=True), motivo)]
    elif caso == "motivo_inativo":
        lista = [fora(cadete, MotivoAusencia.objects.create(nome="Velho", ativo=False))]
    elif caso == "retorno_no_dia":
        lista = [fora(cadete, motivo, retorno=hoje)]
    with pytest.raises(RegraViolada, match=mensagem):
        services.registrar_controle(antigo, "indireto", lista)
    assert not ControleEfetivo.objects.exists()


# API


def entrar(api, usuario):
    assert api.login(usuario.numerica).status_code == 200
    return api


def test_calouro_nao_ve_o_efetivo(api):
    entrar(api, UsuarioFactory(cadete=True, perms=[services.PERM_CONTROLAR]))
    assert api.get("efetivo/painel").status_code == 403
    assert api.post("efetivo/controles", {"tipo": "indireto", "ausencias": []}).status_code == 403


def test_painel_mostra_as_permissoes(api, cad_de_dia, antigo, admin, hoje):
    entrar(api, cad_de_dia)
    dados = api.get("efetivo/painel").json()
    assert (dados["pode_direto"], dados["pode_indireto"], dados["pode_ajustar"]) == (
        True,
        True,
        False,
    )
    assert dados["dia"] == dados["hoje"] == hoje.isoformat()
    assert len(dados["dias_historico"]) == 5

    api.post("auth/logout")
    entrar(api, admin)
    dados = api.get(f"efetivo/painel?dia={(hoje - timedelta(days=3)).isoformat()}").json()
    assert (dados["pode_direto"], dados["pode_ajustar"]) == (False, True)


def test_chamada_pela_api(api, cad_de_dia, motivo, hoje):
    turma = turma_antiga()
    ausente = UsuarioFactory(cadete=True, turma=turma, nome_guerra="Bruno")
    entrar(api, cad_de_dia)
    resp = api.post(
        "efetivo/controles",
        {
            "tipo": "direto",
            "ausencias": [{"cadete_id": ausente.pk, "motivo_id": motivo.pk, "local": "Casa"}],
        },
    )
    assert resp.status_code == 201, resp.json()
    assert resp.json()["efetivo"] == len(services.cadetes_do_efetivo())
    assert [a["cadete"]["nome_guerra"] for a in resp.json()["ausentes"]] == ["Bruno"]

    painel = api.get("efetivo/painel").json()
    assert painel["registro"]["tipo"] == "direto"
    cfo3 = next(t for t in painel["turmas"] if t["nome"] == turma.nome)
    bruno = next(c for c in cfo3["cadetes"] if c["id"] == ausente.pk)
    assert (bruno["presente"], bruno["motivo"]["nome"], bruno["historico"][-1]) == (
        False,
        "UPA",
        "ausente",
    )


def test_fluxo_do_indireto_pela_api(api, cad_de_dia, antigo):
    entrar(api, antigo)
    indireto = api.post("efetivo/controles", {"tipo": "indireto", "ausencias": []}).json()
    assert indireto["status"] == "pendente"
    assert api.post(f"efetivo/controles/{indireto['id']}/confirmar").status_code == 403

    api.post("auth/logout")
    entrar(api, cad_de_dia)
    assert api.get("efetivo/painel").json()["pendentes"] == 1
    resp = api.post(f"efetivo/controles/{indireto['id']}/confirmar")
    assert (resp.status_code, resp.json()["status"]) == (200, "aplicado")


def test_painel_permite_ver_dia_passado_e_nao_futuro(api, admin, motivo, hoje):
    cadete = UsuarioFactory(cadete=True)
    aplicar_em(hoje - timedelta(days=2), [cadete], motivo)
    entrar(api, admin)
    passado = api.get(f"efetivo/painel?dia={(hoje - timedelta(days=2)).isoformat()}").json()
    assert passado["registro"] is not None
    assert passado["total"]["ausentes"] == 1
    futuro = api.get(f"efetivo/painel?dia={(hoje + timedelta(days=5)).isoformat()}").json()
    assert futuro["dia"] == hoje.isoformat()


def test_painel_nao_da_permissao_a_calouro_pelo_painel_de_usuarios(api, admin):
    calouro = UsuarioFactory(cadete=True)
    entrar(api, admin)
    resp = api.patch(f"admin/usuarios/{calouro.pk}", {"controlar_efetivo": True})
    assert resp.status_code == 400
    assert "3º ano" in resp.json()["detail"]


def test_ano_do_curso_vem_das_turmas_e_nao_do_calendario():
    terceiro = turma_antiga()
    segundo = TurmaFactory(nome="CFO 2")
    assert (services.ano_do_curso(terceiro), services.ano_do_curso(segundo)) == (3, 2)
    # Turma nova entra: todas sobem um ano. Turma formada sai: as demais descem.
    TurmaFactory(nome="CFO 0", ano_ingresso=timezone.localdate().year + 1)
    assert services.ano_do_curso(segundo) == 3
    terceiro.ativa = False
    terceiro.save()
    assert services.ano_do_curso(segundo) == 3


def test_ausente_sem_localizacao(antigo, motivo):
    cadete = UsuarioFactory(cadete=True)
    controle = services.registrar_controle(antigo, "indireto", [fora(cadete, motivo, local="  ")])
    assert controle.presencas.get(cadete=cadete).local == ""


def test_meu_servico_mostra_a_equipe_so_para_quem_esta_escalado(api, hoje):
    sentinela = UsuarioFactory(cadete=True)  # 1º ano também vê a própria escala
    EscalaFactory(data=hoje, cadete=sentinela, funcao="Sentinela")
    cad = cadete_antigo()
    EscalaFactory(data=hoje, cadete=cad, funcao="CAD de Dia")

    entrar(api, sentinela)
    dados = api.get("efetivo/meu-servico").json()
    assert dados["minhas_funcoes"] == ["Sentinela"]
    assert {e["funcao"] for e in dados["escalados"]} == {"Sentinela", "CAD de Dia"}

    api.post("auth/logout")
    entrar(api, UsuarioFactory(cadete=True))
    assert api.get("efetivo/meu-servico").json() == {
        "dia": hoje.isoformat(),
        "minhas_funcoes": [],
        "escalados": [],
        "pode_permutar": False,
    }


# Correções da revisão


def test_indireto_antigo_nao_confirma_por_cima_de_ficha_mais_nova(cad_de_dia, antigo, admin, hoje):
    indireto = services.registrar_controle(antigo, "indireto", [])
    services.registrar_controle(cad_de_dia, "direto", [])
    # Simula a corrida: o indireto continuou pendente mesmo com uma ficha mais nova.
    ControleEfetivo.objects.filter(pk=indireto.pk).update(status="pendente")
    with pytest.raises(RegraViolada, match="mais recente"):
        services.confirmar_controle(admin, indireto)


def test_cadete_que_entra_no_meio_do_dia_entra_na_chamada(cad_de_dia, motivo):
    services.registrar_controle(cad_de_dia, "direto", [])
    novato = UsuarioFactory(cadete=True)
    controle = services.registrar_controle(cad_de_dia, "direto", [fora(novato, motivo)])
    assert controle.presencas.get(cadete=novato).presente is False


def test_me_diz_quem_ve_o_efetivo(api):
    antigo = cadete_antigo()
    entrar(api, antigo)
    assert api.get("auth/me").json()["ve_efetivo"] is True
    api.post("auth/logout")
    entrar(api, UsuarioFactory(cadete=True, perms=[services.PERM_CONTROLAR]))
    assert api.get("auth/me").json()["ve_efetivo"] is False


# Segunda revisão


def test_escalado_so_ve_as_propostas_de_hoje(api, cad_de_dia, antigo, admin, hoje):
    de_ontem = services.registrar_controle(antigo, "indireto", [])
    ControleEfetivo.objects.filter(pk=de_ontem.pk).update(dia_servico=hoje - timedelta(days=1))
    de_hoje = services.registrar_controle(cadete_antigo(), "indireto", [])

    entrar(api, cad_de_dia)
    ids = [c["id"] for c in api.get("efetivo/controles?status=pendente").json()]
    assert ids == [de_hoje.pk]
    assert api.get("efetivo/painel").json()["pendentes"] == 1

    api.post("auth/logout")
    entrar(api, admin)  # o administrador vê e decide os de qualquer dia
    assert len(api.get("efetivo/controles?status=pendente").json()) == 2


def test_quem_deixou_de_ser_antigo_continua_editavel(api, admin):
    cadete = cadete_antigo()
    turma = cadete.turma
    turma.ativa = False
    turma.save()
    entrar(api, admin)
    resp = api.patch(
        f"admin/usuarios/{cadete.pk}", {"email": "novo@exemplo.com", "controlar_efetivo": True}
    )
    assert resp.status_code == 200, resp.json()
    assert resp.json()["email"] == "novo@exemplo.com"


# Terceira revisão


def test_confirmar_uma_proposta_supera_as_outras_do_dia(cad_de_dia, antigo):
    primeira = services.registrar_controle(antigo, "indireto", [])
    segunda = services.registrar_controle(cadete_antigo(), "indireto", [])
    services.confirmar_controle(cad_de_dia, primeira)
    segunda.refresh_from_db()
    assert segunda.status == "superado"


def test_rejeitar_funciona_mesmo_com_ficha_mais_nova(cad_de_dia, antigo, admin):
    indireto = services.registrar_controle(antigo, "indireto", [])
    services.registrar_controle(cad_de_dia, "direto", [])
    ControleEfetivo.objects.filter(pk=indireto.pk).update(status="pendente")
    assert services.rejeitar_controle(admin, indireto, "Velha").status == "rejeitado"


def test_novato_aparece_no_painel_depois_da_chamada(cad_de_dia, hoje):
    services.registrar_controle(cad_de_dia, "direto", [])
    novato = UsuarioFactory(cadete=True)
    ids = [c["id"] for t in services.painel(hoje)["turmas"] for c in t["cadetes"]]
    assert novato.pk in ids


def test_chamada_aberta_antes_da_passagem_nao_grava_no_dia_seguinte(cad_de_dia, hoje):
    with pytest.raises(RegraViolada, match="dia de serviço mudou"):
        services.registrar_controle(cad_de_dia, "direto", [], dia=hoje - timedelta(days=1))


def test_contador_do_escalado_nao_inclui_a_propria_proposta(api, cad_de_dia):
    services.registrar_controle(cad_de_dia, "indireto", [])
    entrar(api, cad_de_dia)
    assert api.get("efetivo/painel").json()["pendentes"] == 0


def test_desativado_depois_da_chamada_sai_da_ficha_de_hoje(cad_de_dia, hoje):
    saiu = UsuarioFactory(cadete=True)
    services.registrar_controle(cad_de_dia, "direto", [])
    saiu.is_active = False
    saiu.save()
    ids = [c["id"] for t in services.painel(hoje)["turmas"] for c in t["cadetes"]]
    assert saiu.pk not in ids
    segunda = services.registrar_controle(cad_de_dia, "direto", [])
    assert not segunda.presencas.filter(cadete=saiu).exists()
