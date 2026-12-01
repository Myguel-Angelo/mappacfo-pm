from datetime import date, timedelta

import pytest
from django.contrib.auth.models import Permission
from django.core.files.uploadedfile import SimpleUploadedFile
from django.utils import timezone

from core.erros import RegraViolada
from efetivo import importacao, services
from efetivo.models import Escala, ImportacaoEscala
from tests.factories import EscalaFactory, TurmaFactory, UsuarioFactory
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
    cfo2, cfo3 = TurmaFactory(nome="CFO 2"), TurmaFactory(nome="CFO 3")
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
    assert previa["totais"] == {"ok": 5, "aviso": 3, "erro": 1}

    por_linha = {(linha["data"], linha["numerica"]): linha for linha in previa["linhas"]}
    galgani = por_linha[("2026-08-25", "22/25")]
    assert (galgani["acao"], galgani["cadete"]["nome_guerra"]) == ("ok", "Alana")
    assert por_linha[("2026-08-25", "34/25")]["acao"] == "ok"  # "Henrique" está no nome
    assert por_linha[("2026-08-25", "10/24")]["cadete"]["numerica"] == "10/24"  # limpa

    thais = por_linha[("2026-08-25", "40/23")]
    assert thais["acao"] == "erro"
    assert "não cadastrado" in thais["erros"][0]

    for numerica in ["31/23b", "10/23"]:
        assert por_linha[("2026-08-28", numerica)]["acao"] == "aviso"
        assert "no cadastro" in por_linha[("2026-08-28", numerica)]["avisos"][0]
    fulano = por_linha[("2026-08-28", "14/25")]
    assert (fulano["acao"], fulano["cadete"]["nome_guerra"]) == ("aviso", "Holanda")
    assert "Nome diferente" in fulano["avisos"][0]


def test_previa_exige_gerenciar_efetivo(api):
    antigo = UsuarioFactory(cadete=True, perms=[services.PERM_CONTROLAR])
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
    ImportacaoEscala.objects.filter(pk=previa["id"]).update(
        criada_em=timezone.now() - timedelta(hours=1)
    )
    resp = api.post(f"efetivo/gestao/importacoes/{previa['id']}/confirmar")
    assert resp.status_code == 400
    assert "expirou" in resp.json()["detail"]
    assert not Escala.objects.exists()


def test_sem_nenhuma_linha_valida_nada_muda(api, admin):
    manual = EscalaFactory(data=date(2026, 8, 26))
    previa = enviar(api, gerar_pdf(ESCALA)).json()  # ninguém cadastrado
    resp = api.post(f"efetivo/gestao/importacoes/{previa['id']}/confirmar")
    assert resp.status_code == 400
    assert Escala.objects.filter(pk=manual.pk).exists()
