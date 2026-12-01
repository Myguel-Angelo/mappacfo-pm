"""Importação da escala semanal a partir do PDF que a P/1 já produz e assina.

Duas etapas, como a importação de cadetes: a prévia lê o PDF, casa cada cadete com o
cadastro e guarda o resultado; a confirmação refaz a análise e grava a escala da semana.

O PDF tem, para cada dia, um cabeçalho "ESCALA DE SERVIÇO – 25 DE AGOSTO DE 2026
(TERÇA-FEIRA)" e uma tabela com ORD, FUNÇÃO, POSTO/GRAD., Nº, NOME, ID, CONTATO e H. Só
interessam as linhas "Cad PM". A chave do casamento é a numérica (coluna Nº): o nome de guerra
da escala nem sempre é o do cadastro ("Galgani" na escala é "Alana" no sistema).
"""

import io
import re
import unicodedata
from datetime import date

from django.contrib.auth import get_user_model
from django.db import connection, transaction
from django.utils import timezone

from contas import nome_guerra as ng
from contas import numerica as num
from core.erros import RegraViolada
from core.permissoes import exigir
from efetivo.models import Escala, ImportacaoEscala, Turno
from efetivo.services import PERM_GERENCIAR

Usuario = get_user_model()

TAMANHO_MAXIMO = 5 * 1024 * 1024  # 5 MB (a escala de agosto tem 466 KB)
PAGINAS_MAXIMAS = 30
_TRAVA_IMPORTACAO = 6_000_004

OK, AVISO, ERRO = "ok", "aviso", "erro"

MESES = {
    "JANEIRO": 1,
    "FEVEREIRO": 2,
    "MARCO": 3,
    "ABRIL": 4,
    "MAIO": 5,
    "JUNHO": 6,
    "JULHO": 7,
    "AGOSTO": 8,
    "SETEMBRO": 9,
    "OUTUBRO": 10,
    "NOVEMBRO": 11,
    "DEZEMBRO": 12,
}

# Período no título: "ESCALA DE SERVIÇO – 25/08/2026 A 31/08/2026".
_PERIODO = re.compile(r"(\d{1,2})/(\d{1,2})/(\d{4})\s*A\s*(\d{1,2})/(\d{1,2})/(\d{4})", re.I)
# Cabeçalho do dia, comparado sem espaços nem acentos: o PDF às vezes cola as palavras
# ("ESCALADESERVIÇO28DE AGOSTODE2026").
_DIA = re.compile(r"ESCALADESERVICO\D*?(\d{1,2})DE([A-Z]+?)DE(\d{4})")
# "13 Sentinela Cad PM 22/25 Galgani 870054 (98) 987676471 2º QTU"
_CADETE = re.compile(
    r"^(?P<funcao>.*?)\s*Cad\.?\s*PM\s+(?P<numerica>\d{1,3}\s*/\s*\d{2}\s*[A-Za-z]?)\s+"
    r"(?P<nome>.+?)\s+(?P<id>\d{5,8}(?:-\d)?)\b(?P<resto>.*)$",
    re.I,
)
# ORD no começo da função; no dia 28 o PDF quebra a numeração ("2. .2 AUX de Oficial").
_ORD = re.compile(r"^[\d\s.]+")
_TURNO = re.compile(r"(24\s*H|[12]\s*[º°o]?\s*QTU|SOBREAVISO)\s*$", re.I)


def _sem_acento(texto: str) -> str:
    decomposto = unicodedata.normalize("NFKD", texto)
    return "".join(c for c in decomposto if not unicodedata.combining(c)).upper()


def _turno(resto: str) -> str:
    achou = _TURNO.search(resto.strip())
    if not achou:
        return Turno.OUTRO
    valor = re.sub(r"\s", "", achou.group(1).upper())
    if valor.startswith("24"):
        return Turno.VINTE_QUATRO
    if valor.startswith("1"):
        return Turno.PRIMEIRO_QTU
    if valor.startswith("2"):
        return Turno.SEGUNDO_QTU
    return Turno.SOBREAVISO


def _texto_do_pdf(conteudo: bytes) -> list[str]:
    import pdfplumber  # só aqui: a dependência é pesada e só a importação usa

    if len(conteudo) > TAMANHO_MAXIMO:
        raise RegraViolada("O arquivo passa de 5 MB.")
    if not conteudo.startswith(b"%PDF"):
        raise RegraViolada("Envie o PDF da escala de serviço.")
    try:
        with pdfplumber.open(io.BytesIO(conteudo)) as pdf:
            if len(pdf.pages) > PAGINAS_MAXIMAS:
                raise RegraViolada(f"O PDF passa de {PAGINAS_MAXIMAS} páginas.")
            linhas = []
            for pagina in pdf.pages:
                linhas.extend((pagina.extract_text() or "").splitlines())
    except RegraViolada:
        raise
    except Exception:  # noqa: BLE001 - qualquer PDF corrompido vira a mesma mensagem
        raise RegraViolada("Não foi possível ler o PDF.") from None
    if not any(line.strip() for line in linhas):
        raise RegraViolada("O PDF não tem texto (foi escaneado?). Envie o PDF gerado pelo Word.")
    return linhas


def _data(dia: int, mes: int, ano: int) -> date | None:
    try:
        return date(ano, mes, dia)
    except ValueError:
        return None


def ler_pdf(conteudo: bytes) -> dict:
    """{"data_inicio", "data_fim", "linhas": [{"linha", "data", "funcao", "numerica", "nome",
    "id_funcional", "turno", "texto"}]}. Linha "Cad PM" que não se consegue ler vem com
    "erros"."""
    texto = _texto_do_pdf(conteudo)

    periodo = next((p for p in map(_PERIODO.search, texto) if p), None)
    if periodo is None:
        raise RegraViolada(
            'Não achei o período da escala no título ("ESCALA DE SERVIÇO – 25/08/2026 A '
            '31/08/2026").'
        )
    d1, m1, a1, d2, m2, a2 = map(int, periodo.groups())
    inicio, fim = _data(d1, m1, a1), _data(d2, m2, a2)
    if inicio is None or fim is None or fim < inicio or (fim - inicio).days > 31:
        raise RegraViolada("O período no título da escala é inválido.")

    dia: date | None = None
    linhas = []
    for bruta in texto:
        compacta = re.sub(r"\s", "", _sem_acento(bruta))
        cabecalho = _DIA.search(compacta)
        if cabecalho:
            mes = MESES.get(cabecalho.group(2))
            dia = _data(int(cabecalho.group(1)), mes, int(cabecalho.group(3))) if mes else None
            continue
        if not re.search(r"CAD\.?\s*PM", _sem_acento(bruta)):
            continue

        base = {"linha": len(linhas) + 1, "data": dia.isoformat() if dia else None}
        base["texto"] = " ".join(bruta.split())
        achou = _CADETE.match(bruta.strip())
        if achou is None:
            linhas.append({**base, "erros": ["Não consegui ler esta linha."]})
            continue
        linhas.append(
            {
                **base,
                "funcao": " ".join(_ORD.sub("", achou.group("funcao")).split()),
                "numerica": re.sub(r"\s", "", achou.group("numerica")),
                "nome": " ".join(achou.group("nome").split()),
                "id_funcional": achou.group("id"),
                "turno": _turno(achou.group("resto")),
                "erros": [],
            }
        )
    if not linhas:
        raise RegraViolada("O PDF não tem nenhuma linha de cadete (Cad PM).")
    return {"data_inicio": inicio, "data_fim": fim, "linhas": linhas}


# Análise


def _base(chave: str) -> str:
    """Numérica sem a letra do fim: "10/23B" → "10/23"."""
    return re.sub(r"[A-Z]+$", "", chave)


def _nome_confere(nome_escala: str, cadete) -> bool:
    escala = ng.chave(nome_escala)
    guerra = ng.chave(cadete.nome_guerra)
    if escala and guerra and (escala in guerra or guerra in escala):
        return True
    # "Galgani" na escala, "Alana" no cadastro, "Alana Galgani Pereira e Silva" de nome.
    palavras_nome = {ng.chave(p) for p in cadete.nome.split()}
    palavras_escala = [ng.chave(p) for p in nome_escala.split() if len(ng.chave(p)) > 1]
    return bool(palavras_escala) and all(p in palavras_nome for p in palavras_escala)


def analisar(linhas: list[dict], inicio: date, fim: date) -> list[dict]:
    """Decide o que cada linha faz. Não grava nada."""
    cadetes = list(Usuario.objects.cadetes().filter(turma__ativa=True).select_related("turma"))
    por_chave = {num.chave(c.numerica): c for c in cadetes}
    por_base: dict[str, list] = {}
    for c in cadetes:
        por_base.setdefault(_base(num.chave(c.numerica)), []).append(c)

    vistos: dict[tuple, int] = {}
    resultado = []
    for linha in linhas:
        erros = list(linha.get("erros") or [])
        avisos: list[str] = []
        cadete = None
        if not erros:
            if linha["data"] is None:
                erros.append("Linha antes do primeiro cabeçalho de dia.")
            elif not inicio.isoformat() <= linha["data"] <= fim.isoformat():
                erros.append("Dia fora do período do título.")

            chave = num.chave(linha["numerica"])
            cadete = por_chave.get(chave)
            if cadete is None:
                parecidos = por_base.get(_base(chave), [])
                if len(parecidos) == 1:
                    cadete = parecidos[0]
                    avisos.append(
                        f"Numérica {linha['numerica']} na escala, {cadete.numerica} no cadastro."
                    )
            if cadete is None:
                erros.append(f"Cadete {linha['numerica']} não cadastrado (ou desativado).")
            else:
                if not _nome_confere(linha["nome"], cadete):
                    avisos.append(
                        f'Nome diferente: "{linha["nome"]}" na escala, '
                        f'"{cadete.nome_guerra}" ({cadete.nome}) no cadastro.'
                    )
                chave_dia = (linha["data"], cadete.pk)
                if chave_dia in vistos:
                    erros.append(
                        f"Cadete repetido no mesmo dia (também na linha {vistos[chave_dia]})."
                    )
                else:
                    vistos[chave_dia] = linha["linha"]

        resultado.append(
            {
                **linha,
                "cadete_id": cadete.pk if cadete and not erros else None,
                "cadete": (
                    {
                        "numerica": cadete.numerica,
                        "nome_guerra": cadete.nome_guerra,
                        "turma": cadete.turma.nome,
                    }
                    if cadete
                    else None
                ),
                "erros": erros,
                "avisos": avisos,
                "acao": ERRO if erros else AVISO if avisos else OK,
            }
        )
    return resultado


def totais(linhas: list[dict]) -> dict:
    contagem = {OK: 0, AVISO: 0, ERRO: 0}
    for linha in linhas:
        contagem[linha["acao"]] += 1
    return contagem


def existentes(importacao) -> int:
    """Quantas linhas de escala já existem no período (vão ser substituídas)."""
    return Escala.objects.filter(
        data__gte=importacao.data_inicio, data__lte=importacao.data_fim
    ).count()


# Etapas


def criar_previa(admin, nome_arquivo: str, conteudo: bytes) -> ImportacaoEscala:
    exigir(admin, PERM_GERENCIAR)
    lido = ler_pdf(conteudo)
    return ImportacaoEscala.objects.create(
        criada_por=admin,
        nome_arquivo=nome_arquivo[:255],
        data_inicio=lido["data_inicio"],
        data_fim=lido["data_fim"],
        linhas=analisar(lido["linhas"], lido["data_inicio"], lido["data_fim"]),
    )


_CAMPOS_LIDOS = ["linha", "data", "funcao", "numerica", "nome", "id_funcional", "turno", "texto"]


@transaction.atomic
def confirmar(admin, importacao) -> dict:
    """Substitui a escala dos dias do período pelas linhas sem erro. As linhas com erro (um
    cadete sem cadastro, por exemplo) ficam de fora sem travar a semana inteira."""
    exigir(admin, PERM_GERENCIAR)
    importacao = ImportacaoEscala.objects.select_for_update().get(pk=importacao.pk)
    if importacao.criada_por_id != admin.pk:
        raise RegraViolada("Esta prévia foi feita por outro administrador.")
    if importacao.confirmada_em is not None:
        raise RegraViolada("Esta importação já foi confirmada.")
    if importacao.expirada:
        raise RegraViolada("A prévia expirou (30 minutos). Envie o PDF de novo.")

    with connection.cursor() as cursor:
        cursor.execute("SELECT pg_advisory_xact_lock(%s)", [_TRAVA_IMPORTACAO])
    # O cadastro pode ter mudado desde a prévia: analisa de novo.
    lidas = [
        {
            **{c: linha.get(c) for c in _CAMPOS_LIDOS},
            "erros": [] if "funcao" in linha else linha["erros"],
        }
        for linha in importacao.linhas
    ]
    linhas = analisar(lidas, importacao.data_inicio, importacao.data_fim)
    validas = [linha for linha in linhas if linha["acao"] != ERRO]
    if not validas:
        raise RegraViolada("Nenhuma linha da escala pode ser gravada. Nada foi alterado.")

    substituidas, _ = Escala.objects.filter(
        data__gte=importacao.data_inicio, data__lte=importacao.data_fim
    ).delete()  # o histórico guarda o que saiu
    for linha in validas:  # create() um a um: cada linha entra no histórico
        Escala.objects.create(
            data=linha["data"],
            cadete_id=linha["cadete_id"],
            funcao=linha["funcao"][:60] or "Serviço",
            turno=linha["turno"],
            importacao=importacao,
        )

    importacao.linhas = linhas
    importacao.confirmada_em = timezone.now()
    importacao.resumo = {
        "gravadas": len(validas),
        "ignoradas": len(linhas) - len(validas),
        "substituidas": substituidas,
    }
    importacao.save(update_fields=["linhas", "confirmada_em", "resumo"])
    return importacao.resumo
