from datetime import date, timedelta

import pytest
from django.contrib.auth.models import Permission
from django.core.files.uploadedfile import SimpleUploadedFile
from django.utils import timezone

from core.erros import RegraViolada
from efetivo import importacao, services
from efetivo.models import Escala, ImportacaoEscala
from tests.factories import (
    EscalaFactory,
    TurmaFactory,
    UsuarioFactory,
    cadete_antigo,
    turma_antiga,
)
from tests.pdf_simples import gerar_pdf

pytestmark = pytest.mark.django_db

# Imita a escala real de agosto (nomes, matrículas e telefones inventados), com as manias do
# PDF: palavras coladas no cabeçalho do dia, ORD quebrado, oficiais e praças misturados e a
# relação do expediente no meio.
ESCALA = [
    "ESTADO DO MARANHÃO",
    "ACADEMIA DE POLÍCIA MILITAR GONÇALVES DIAS",
    "ESCALA DE SERVIÇO – 25/08/2026 A 31/08/2026",
    "ESCALADESERVIÇO –25DEAGOSTODE 2026 (TERÇA-FEIRA)",
    "ORD. FUNÇÃO POSTO/GRAD. Nº NOME ID CONTATO H",
    "1. Supervisor de Dia CAP QOEM - Ana 855820 (98) 98811-0000 24H",
    "2. AUX de Oficial Cad PM 40/23 Thais 897215 (98) 99611-0000 24H",
    "3. CAD de Dia Cad PM 10/24 Wenderson 857401 (98) 98575-0000 24H",
    "4. Reserva de Armamento 1º SGT QPPM 738/93 Adeilson 2461788 (99) 98407-0000 07H à 13H",
    "13 Sentinela Cad PM 22/25 Galgani 870054 (98) 987670000 2º QTU",
    "14 Sentinela Cad PM 34/25 Henrique 910637 (98) 984250000 2º QTU",
    "RELAÇÃO DO EFETIVO DE EXPEDIENTE NAS SEÇÕES PARA O DIA 25 DE AGOSTO DE 2026",
    "1. MAJ QOEM Josemar 07H30 ÀS 13H30 Chefe da Divisão de Ensino",
    "OBSERVAÇÕES",
    "1. O 2º QTU será das 19h00min às 07h00min.",
    "ESCALADESERVIÇO28DE AGOSTODE2026 (SEXTA-FEIRA)",
    "2. .2 AUX de Oficial Cad PM 31/23b Jaiane 897202 (98) 98149-0000 24H",
    "15. Sentinela Cad PM 10/23 Ramalho 897208 (98) 98476-0000 2º QTU",
    "16. Sentinela Cad PM 14/25 Fulano 910613 (98) 992230000 2º QTU",
    "ESCALADESERVIÇO31DEAGOSTODE2026 (SEGUNDA-FEIRA)",
    "3. CAD de Dia Cad PM 10/24 Wenderson 857401 (98) 98575-0000 24H",
    "4. Cb da Guarda Cad PM 22/25 Galgani 870054 (98) 987670000 2º QTU",
]


@pytest.fixture
def cadetes():
    cfo3 = turma_antiga("CFO 3")  # cria também CFO 1 e CFO 2
    cfo2 = TurmaFactory(nome="CFO 2")
    return {
        "wenderson": UsuarioFactory(
            cadete=True, turma=cfo3, numerica="´10/24´", nome_guerra="Wenderson"
        ),
        "galgani": UsuarioFactory(
            cadete=True,
            turma=cfo2,
            numerica="22/25",
            nome_guerra="Alana",
            nome="Alana Galgani Pereira",
        ),
        "henrique": UsuarioFactory(
            cadete=True,
            turma=cfo2,
            numerica="34/25",
            nome_guerra="Lima",
            nome="Pedro Henrique Lima",
        ),
        "jaiane": UsuarioFactory(cadete=True, turma=cfo3, numerica="31/23", nome_guerra="Jaiane"),
        "ramalho": UsuarioFactory(
            cadete=True, turma=cfo2, numerica="10/23B", nome_guerra="R. Ramalho"
        ),
        "holanda": UsuarioFactory(
            cadete=True, turma=cfo2, numerica="14/25", nome_guerra="Holanda", nome="Maria Holanda"
        ),
    }


@pytest.fixture
def admin(api):
    usuario = UsuarioFactory(grupo="Administrador")
    assert api.login(usuario.numerica).status_code == 200
    return usuario


def enviar(api, conteudo: bytes, nome="escala.pdf"):
    return api.client.post(
        "/api/efetivo/gestao/importacoes",
        {"arquivo": SimpleUploadedFile(nome, conteudo, content_type="application/pdf")},
        headers={"X-CSRFToken": api.cookies["csrftoken"].value},
    )


# Leitura


def test_le_dias_funcoes_e_turnos():
    lido = importacao.ler_pdf(gerar_pdf(ESCALA))
    assert (lido["data_inicio"], lido["data_fim"]) == (date(2026, 8, 25), date(2026, 8, 31))
    linhas = [
        (linha["data"], linha["funcao"], linha["numerica"], linha["nome"], linha["turno"])
        for linha in lido["linhas"]
    ]
    assert linhas == [
        ("2026-08-25", "AUX de Oficial", "40/23", "Thais", "24h"),
        ("2026-08-25", "CAD de Dia", "10/24", "Wenderson", "24h"),
        ("2026-08-25", "Sentinela", "22/25", "Galgani", "2qtu"),
        ("2026-08-25", "Sentinela", "34/25", "Henrique", "2qtu"),
        ("2026-08-28", "AUX de Oficial", "31/23b", "Jaiane", "24h"),
        ("2026-08-28", "Sentinela", "10/23", "Ramalho", "2qtu"),
        ("2026-08-28", "Sentinela", "14/25", "Fulano", "2qtu"),
        ("2026-08-31", "CAD de Dia", "10/24", "Wenderson", "24h"),
        ("2026-08-31", "Cb da Guarda", "22/25", "Galgani", "2qtu"),
    ]


@pytest.mark.parametrize(
    ("conteudo", "mensagem"),
    [
        (b"numerica;nome\n1;2\n", "Envie o PDF"),
        (
            gerar_pdf(
                ["ESCALADESERVIÇO25DEAGOSTODE2026", "1 CAD de Dia Cad PM 10/24 X 857401 (98) 24H"]
            ),
            "período",
        ),
        (
            gerar_pdf(["ESCALA DE SERVIÇO – 25/08/2026 A 31/08/2026", "Supervisor de Dia CAP"]),
            "nenhuma linha de cadete",
        ),
        (b"%PDF-1.4 quebrado", "Não foi possível ler"),
    ],
)
def test_arquivos_que_nao_servem(conteudo, mensagem):
    with pytest.raises(RegraViolada, match=mensagem):
        importacao.ler_pdf(conteudo)


# Prévia


def test_previa_casa_pela_numerica(api, admin, cadetes):
    resp = enviar(api, gerar_pdf(ESCALA))
    assert resp.status_code == 201, resp.json()
    previa = resp.json()
    assert (previa["data_inicio"], previa["data_fim"]) == ("2026-08-25", "2026-08-31")
    assert previa["totais"] == {"ok": 7, "aviso": 1, "erro": 1, "removida": 0}

    por_linha = {(linha["data"], linha["numerica"]): linha for linha in previa["linhas"]}
    galgani = por_linha[("2026-08-25", "22/25")]
    assert (galgani["acao"], galgani["cadete"]["nome_guerra"]) == ("ok", "Alana")
    assert por_linha[("2026-08-25", "34/25")]["acao"] == "ok"  # "Henrique" está no nome
    assert por_linha[("2026-08-25", "10/24")]["cadete"]["numerica"] == "10/24"  # limpa

    thais = por_linha[("2026-08-25", "40/23")]
    assert thais["acao"] == "erro"
    assert "não cadastrado" in thais["erros"][0]

    # Só a letra do fim difere: a letra é legítima, casa sem aviso.
    assert por_linha[("2026-08-28", "31/23b")]["cadete"]["numerica"] == "31/23"
    assert por_linha[("2026-08-28", "10/23")]["cadete"]["numerica"] == "10/23B"
    for numerica in ["31/23b", "10/23"]:
        assert por_linha[("2026-08-28", numerica)]["acao"] == "ok"
    fulano = por_linha[("2026-08-28", "14/25")]
    assert (fulano["acao"], fulano["cadete"]["nome_guerra"]) == ("aviso", "Holanda")
    assert "Nome diferente" in fulano["avisos"][0]


def test_previa_exige_gerenciar_efetivo(api):
    antigo = cadete_antigo()
    api.login(antigo.numerica)
    assert enviar(api, gerar_pdf(ESCALA)).status_code == 403


# Confirmação


def test_confirmar_grava_as_validas_e_substitui_a_semana(api, admin, cadetes):
    manual = EscalaFactory(data=date(2026, 8, 26), funcao="Sentinela")  # some na importação
    fora = EscalaFactory(data=date(2026, 9, 1))  # fora do período: fica

    previa = enviar(api, gerar_pdf(ESCALA)).json()
    assert previa["existentes"] == 1
    resp = api.post(f"efetivo/gestao/importacoes/{previa['id']}/confirmar")
    assert resp.status_code == 200, resp.json()
    assert resp.json() == {"gravadas": 8, "ignoradas": 1, "substituidas": 1}

    assert not Escala.objects.filter(pk=manual.pk).exists()
    assert Escala.objects.filter(pk=fora.pk).exists()
    importadas = Escala.objects.exclude(pk=fora.pk)
    assert importadas.count() == 8
    assert all(e.importacao_id is not None for e in importadas)
    galgani_31 = importadas.get(data=date(2026, 8, 31), cadete=cadetes["galgani"])
    assert (galgani_31.funcao, galgani_31.turno) == ("Cb da Guarda", "2qtu")

    # O CAD de Dia importado faz o controle direto no dia dele.
    cadetes["wenderson"].user_permissions.add(Permission.objects.get(codename="controlar_efetivo"))
    wenderson = type(cadetes["wenderson"]).objects.get(pk=cadetes["wenderson"].pk)
    assert services.pode_controle_direto(wenderson, date(2026, 8, 25))
    assert not services.pode_controle_direto(wenderson, date(2026, 8, 26))


def test_reimportar_a_mesma_semana_nao_duplica(api, admin, cadetes):
    for _ in range(2):
        previa = enviar(api, gerar_pdf(ESCALA)).json()
        assert api.post(f"efetivo/gestao/importacoes/{previa['id']}/confirmar").status_code == 200
    assert Escala.objects.count() == 8


def test_confirmar_so_uma_vez_e_so_quem_fez(api, admin, cadetes):
    previa = enviar(api, gerar_pdf(ESCALA)).json()
    outro = UsuarioFactory(grupo="Administrador")
    with pytest.raises(RegraViolada, match="outro administrador"):
        importacao.confirmar(outro, ImportacaoEscala.objects.get(pk=previa["id"]))

    assert api.post(f"efetivo/gestao/importacoes/{previa['id']}/confirmar").status_code == 200
    segunda = api.post(f"efetivo/gestao/importacoes/{previa['id']}/confirmar")
    assert segunda.status_code == 400
    assert "já foi confirmada" in segunda.json()["detail"]


def test_previa_expirada(api, admin, cadetes):
    previa = enviar(api, gerar_pdf(ESCALA)).json()
    uma_hora_atras = timezone.now() - timedelta(hours=1)
    ImportacaoEscala.objects.filter(pk=previa["id"]).update(
        criada_em=uma_hora_atras, atualizada_em=uma_hora_atras
    )
    resp = api.post(f"efetivo/gestao/importacoes/{previa['id']}/confirmar")
    assert resp.status_code == 400
    assert "expirou" in resp.json()["detail"]
    assert not Escala.objects.exists()


def test_sem_nenhuma_linha_valida_nada_muda(api, admin):
    # Nome fixo: um nome aleatório do Faker ("... Henrique ...") casaria pela regra do nome.
    manual = EscalaFactory(data=date(2026, 8, 26), cadete__nome="Zacarias Zuleide")
    previa = enviar(api, gerar_pdf(ESCALA)).json()  # ninguém cadastrado
    resp = api.post(f"efetivo/gestao/importacoes/{previa['id']}/confirmar")
    assert resp.status_code == 400
    assert Escala.objects.filter(pk=manual.pk).exists()


# Correções na prévia


def _linha(previa, data, numerica):
    return next(x for x in previa["linhas"] if x["data"] == data and x["numerica"] == numerica)


def editar(api, previa, numero, **dados):
    return api.patch(f"efetivo/gestao/importacoes/{previa['id']}/linhas/{numero}", dados)


def test_escolher_o_cadete_de_quem_nao_tem_cadastro(api, admin, cadetes):
    # Nome que não bate com "Thais": a linha só se resolve escolhendo à mão.
    thais = UsuarioFactory(
        cadete=True, turma=TurmaFactory(nome="CFO 3"), nome_guerra="Rocha", nome="Ana Rocha"
    )
    previa = enviar(api, gerar_pdf(ESCALA)).json()
    linha = _linha(previa, "2026-08-25", "40/23")
    assert linha["acao"] == "erro"

    resp = editar(api, previa, linha["linha"], cadete_id=thais.pk)
    assert resp.status_code == 200, resp.json()
    corrigida = _linha(resp.json(), "2026-08-25", "40/23")
    assert (corrigida["acao"], corrigida["editada"], corrigida["cadete"]["id"]) == (
        "ok",
        True,
        thais.pk,
    )

    api.post(f"efetivo/gestao/importacoes/{previa['id']}/confirmar")
    assert Escala.objects.filter(data=date(2026, 8, 25), cadete=thais).exists()


def test_tirar_e_devolver_uma_linha(api, admin, cadetes):
    previa = enviar(api, gerar_pdf(ESCALA)).json()
    linha = _linha(previa, "2026-08-25", "34/25")
    tirada = editar(api, previa, linha["linha"], removida=True).json()
    assert _linha(tirada, "2026-08-25", "34/25")["acao"] == "removida"
    assert tirada["totais"]["removida"] == 1

    api.post(f"efetivo/gestao/importacoes/{previa['id']}/confirmar")
    assert not Escala.objects.filter(cadete=cadetes["henrique"], data=date(2026, 8, 25)).exists()


def test_corrigir_funcao_turno_e_dia(api, admin, cadetes):
    previa = enviar(api, gerar_pdf(ESCALA)).json()
    linha = _linha(previa, "2026-08-25", "22/25")
    resp = editar(
        api, previa, linha["linha"], funcao="Plantonista", turno="1qtu", data="2026-08-26"
    )
    nova = next(x for x in resp.json()["linhas"] if x["linha"] == linha["linha"])
    assert (nova["data"], nova["funcao"], nova["turno"]) == ("2026-08-26", "Plantonista", "1qtu")

    fora = editar(api, previa, linha["linha"], data="2026-09-30")
    assert fora.status_code == 400


def test_incluir_linha_que_faltou_no_pdf(api, admin, cadetes):
    previa = enviar(api, gerar_pdf(ESCALA)).json()
    dia_26 = next(d for d in previa["dias"] if d["data"] == "2026-08-26")
    assert dia_26["avisos"] == ["Ninguém escalado neste dia."]

    resp = api.post(
        f"efetivo/gestao/importacoes/{previa['id']}/linhas",
        {"data": "2026-08-26", "cadete_id": cadetes["henrique"].pk, "funcao": "Sentinela"},
    )
    assert resp.status_code == 201, resp.json()
    dia_26 = next(d for d in resp.json()["dias"] if d["data"] == "2026-08-26")
    # Agora tem gente, mas ninguém que faça o controle direto.
    assert "controle direto" in dia_26["avisos"][0]
    incluida = resp.json()["linhas"][-1]
    assert (incluida["origem"], incluida["acao"]) == ("manual", "ok")


def test_avisa_o_dia_sem_controle_direto(api, admin, cadetes):
    previa = enviar(api, gerar_pdf(ESCALA)).json()
    dia_28 = next(d for d in previa["dias"] if d["data"] == "2026-08-28")
    assert dia_28["avisos"] == []  # AUX de Oficial (Jaiane) faz o direto
    jaiane = _linha(previa, "2026-08-28", "31/23b")
    resp = editar(api, previa, jaiane["linha"], removida=True).json()
    dia_28 = next(d for d in resp["dias"] if d["data"] == "2026-08-28")
    assert "controle direto" in dia_28["avisos"][0]


def test_avisa_cadete_escalado_que_esta_fora(api, admin, cadetes):
    cad = cadete_antigo()
    EscalaFactory(data=services.dia_de_servico(), cadete=cad, funcao="CAD de Dia")
    from efetivo.models import MotivoAusencia

    motivo = MotivoAusencia.objects.get(nome="UPA")
    services.registrar_controle(
        cad, "direto", [services.AusenciaIn(cadetes["galgani"].pk, motivo.pk, "UPA")]
    )
    previa = enviar(api, gerar_pdf(ESCALA)).json()
    galgani = _linha(previa, "2026-08-25", "22/25")
    assert galgani["acao"] == "aviso"
    assert "fora da unidade" in galgani["avisos"][0]


def test_linha_ilegivel_corrigida_na_mao(api, admin, cadetes):
    escala = [*ESCALA[:4], "5. Sentinela Cad PM ilegível sem numérica", *ESCALA[4:]]
    previa = enviar(api, gerar_pdf(escala)).json()
    ilegivel = next(x for x in previa["linhas"] if x["numerica"] is None)
    assert ilegivel["acao"] == "erro"

    resp = editar(
        api,
        previa,
        ilegivel["linha"],
        cadete_id=cadetes["henrique"].pk,
        funcao="Sentinela",
        turno="2qtu",
    )
    corrigida = next(x for x in resp.json()["linhas"] if x["linha"] == ilegivel["linha"])
    assert corrigida["acao"] == "ok"


def test_editar_renova_a_validade(api, admin, cadetes):
    previa = enviar(api, gerar_pdf(ESCALA)).json()
    vinte_cinco_min = timezone.now() - timedelta(minutes=25)
    ImportacaoEscala.objects.filter(pk=previa["id"]).update(
        criada_em=vinte_cinco_min, atualizada_em=vinte_cinco_min
    )
    linha = _linha(previa, "2026-08-25", "34/25")
    resp = editar(api, previa, linha["linha"], turno="24h")
    assert resp.status_code == 200
    assert ImportacaoEscala.objects.get(pk=previa["id"]).expira_em > timezone.now() + timedelta(
        minutes=29
    )


def test_previa_confirmada_nao_se_edita(api, admin, cadetes):
    previa = enviar(api, gerar_pdf(ESCALA)).json()
    api.post(f"efetivo/gestao/importacoes/{previa['id']}/confirmar")
    linha = _linha(previa, "2026-08-25", "34/25")
    resp = editar(api, previa, linha["linha"], removida=True)
    assert resp.status_code == 400
    assert "já foi confirmada" in resp.json()["detail"]


@pytest.mark.parametrize(
    ("titulo", "inicio", "fim"),
    [
        ("ESCALA DE SERVIÇO – 01/12 A 07/12/2026", date(2026, 12, 1), date(2026, 12, 7)),
        ("ESCALA DE SERVIÇO – 29/12 A 04/01/2027", date(2026, 12, 29), date(2027, 1, 4)),
        ("ESCALA DE SERVIÇO – 25/08/2026 A 31/08/2026", date(2026, 8, 25), date(2026, 8, 31)),
    ],
)
def test_periodo_com_ou_sem_o_primeiro_ano(titulo, inicio, fim):
    pdf = gerar_pdf([titulo, "ESCALA DE SERVIÇO – 01 DE DEZEMBRO DE 2026", ESCALA[6]])
    lido = importacao.ler_pdf(pdf)
    assert (lido["data_inicio"], lido["data_fim"]) == (inicio, fim)


def test_numerica_diferente_casa_pelo_nome_unico(api, admin, cadetes):
    # Escala com "21/26 Silva Maia"; no cadastro ele é 21/21 (numérica legítima, turma antiga).
    silva = UsuarioFactory(
        cadete=True, turma=TurmaFactory(nome="CFO 1"), numerica="21/21", nome_guerra="Silva Maia"
    )
    escala = [*ESCALA[:7], "20. Plantão de alojamento Cad PM 21/26 Silva Maia 869465 (99) 2º QTU"]
    previa = enviar(api, gerar_pdf(escala)).json()
    linha = _linha(previa, "2026-08-25", "21/26")
    assert (linha["acao"], linha["cadete"]["id"]) == ("aviso", silva.pk)
    assert "casado pelo nome" in linha["avisos"][0]


def test_nome_ambiguo_nao_casa(api, admin, cadetes):
    for numerica in ["50/21", "51/21"]:
        UsuarioFactory(
            cadete=True, numerica=numerica, nome_guerra=f"Silva {numerica[:2]}", nome="Fulano Silva"
        )
    escala = [*ESCALA[:7], "20. Sentinela Cad PM 99/26 Silva 869465 (99) 2º QTU"]
    previa = enviar(api, gerar_pdf(escala)).json()
    assert _linha(previa, "2026-08-25", "99/26")["acao"] == "erro"


def test_conflito_ao_gravar_vira_mensagem(api, admin, cadetes, monkeypatch):
    from django.db import IntegrityError

    previa = enviar(api, gerar_pdf(ESCALA)).json()
    manual = EscalaFactory(data=date(2026, 8, 26))

    def conflito(*args, **kwargs):
        raise IntegrityError("escala_cadete_uma_vez_no_dia")

    monkeypatch.setattr(Escala.objects, "create", conflito)
    resp = api.post(f"efetivo/gestao/importacoes/{previa['id']}/confirmar")
    assert resp.status_code == 400
    assert "confirme de novo" in resp.json()["detail"]
    assert Escala.objects.filter(pk=manual.pk).exists()  # nada foi alterado
