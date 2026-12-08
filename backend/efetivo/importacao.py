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
from datetime import date, timedelta

from django.conf import settings
from django.contrib.auth import get_user_model
from django.db import IntegrityError, connection, transaction
from django.utils import timezone

from contas import nome_guerra as ng
from contas import numerica as num
from core.erros import RegraViolada
from core.permissoes import exigir
from efetivo import services
from efetivo.models import Escala, ImportacaoEscala, Turno
from efetivo.services import PERM_GERENCIAR

Usuario = get_user_model()

TAMANHO_MAXIMO = 5 * 1024 * 1024  # 5 MB (a escala de agosto tem 466 KB)
PAGINAS_MAXIMAS = 30
TRAVA_IMPORTACAO = 6_000_004  # também usada pelos ajustes manuais da escala (gestao.py)

OK, AVISO, ERRO, REMOVIDA = "ok", "aviso", "erro", "removida"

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

# Período no título: "ESCALA DE SERVIÇO – 25/08/2026 A 31/08/2026" ou "01/12 A 07/12/2026" (o
# primeiro ano pode faltar).
_PERIODO = re.compile(r"(\d{1,2})/(\d{1,2})(?:/(\d{4}))?\s*A\s*(\d{1,2})/(\d{1,2})/(\d{4})", re.I)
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
    "id_funcional", "turno", "texto", "origem", "erro_leitura"}]}. Linha "Cad PM" que não se
    consegue ler vem com "erro_leitura" e os campos vazios."""
    texto = _texto_do_pdf(conteudo)

    periodo = next((p for p in map(_PERIODO.search, texto) if p), None)
    if periodo is None:
        raise RegraViolada(
            'Não achei o período da escala no título ("ESCALA DE SERVIÇO – 01/12 A 07/12/2026").'
        )
    d1, m1, a1, d2, m2, a2 = periodo.groups()
    d1, m1, d2, m2, a2 = int(d1), int(m1), int(d2), int(m2), int(a2)
    # Sem o primeiro ano: o da segunda data, ou o anterior se a escala vira o ano (29/12 A 04/01).
    a1 = int(a1) if a1 else (a2 - 1 if m1 > m2 else a2)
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

        base = {
            "linha": len(linhas) + 1,
            "data": dia.isoformat() if dia else None,
            "texto": " ".join(bruta.split()),
            "origem": "pdf",
        }
        achou = _CADETE.match(bruta.strip())
        if achou is None:
            vazia = dict.fromkeys(["funcao", "numerica", "nome", "id_funcional", "turno"])
            linhas.append({**base, **vazia, "erro_leitura": "Não consegui ler esta linha."})
            continue
        linhas.append(
            {
                **base,
                "funcao": " ".join(_ORD.sub("", achou.group("funcao")).split()),
                "numerica": re.sub(r"\s", "", achou.group("numerica")),
                "nome": " ".join(achou.group("nome").split()),
                "id_funcional": achou.group("id"),
                "turno": _turno(achou.group("resto")),
                "erro_leitura": None,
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
    """Decide o que cada linha faz. Não grava nada.

    Uma linha guarda o que veio do PDF (data, funcao, numerica, nome, turno, erro_leitura) e o
    que foi corrigido na prévia (cadete_escolhido_id, removida, editada). O resultado
    (cadete_id, cadete, erros, avisos, acao) é recalculado a cada análise.
    """
    cadetes = list(Usuario.objects.cadetes().filter(turma__ativa=True).select_related("turma"))
    por_id = {c.pk: c for c in cadetes}
    por_chave = {num.chave(c.numerica): c for c in cadetes}
    por_base: dict[str, list] = {}
    for c in cadetes:
        por_base.setdefault(_base(num.chave(c.numerica)), []).append(c)
    fora = services.ausentes_em(services.dia_de_servico())

    vistos: dict[tuple, int] = {}
    resultado = []
    for linha in linhas:
        erros: list[str] = []
        avisos: list[str] = []
        cadete = None
        if linha.get("removida"):
            resultado.append(
                {
                    **linha,
                    "cadete_id": None,
                    "cadete": _resumo_cadete(None),
                    "erros": [],
                    "avisos": [],
                    "acao": REMOVIDA,
                }
            )
            continue

        if linha.get("erro_leitura"):
            erros.append(f"{linha['erro_leitura']} Escolha o cadete, a função e o turno.")
        if linha.get("data") is None:
            erros.append("Sem dia: escolha o dia.")
        elif not inicio.isoformat() <= linha["data"] <= fim.isoformat():
            erros.append("Dia fora do período da escala.")
        if not (linha.get("funcao") or "").strip() and not linha.get("erro_leitura"):
            erros.append("Sem função: informe a função.")

        escolhido = linha.get("cadete_escolhido_id")
        if escolhido is not None:
            cadete = por_id.get(escolhido)
            if cadete is None:
                erros.append("O cadete escolhido não é mais um cadete ativo.")
        elif linha.get("numerica"):
            chave = num.chave(linha["numerica"])
            cadete = por_chave.get(chave)
            if cadete is None:
                # A letra do fim é legítima (turma antiga, caso específico) e às vezes falta
                # num dos lados: "31/23B" na escala é o "31/23" do cadastro, sem aviso.
                parecidos = por_base.get(_base(chave), [])
                if len(parecidos) == 1:
                    cadete = parecidos[0]
            if cadete is None:
                # Numérica diferente de vez ("21/26" na escala, "21/21" no cadastro): tenta
                # pelo nome, e só aceita se um único cadete tiver esse nome.
                pelo_nome = [c for c in cadetes if _nome_confere(linha.get("nome") or "", c)]
                if len(pelo_nome) == 1:
                    cadete = pelo_nome[0]
                    avisos.append(
                        f"Numérica {linha['numerica']} na escala, {cadete.numerica} no "
                        f"cadastro: casado pelo nome ({cadete.nome_guerra}). Confira."
                    )
            if cadete is None:
                erros.append(
                    f"Cadete {linha['numerica']} não cadastrado (ou desativado): "
                    "escolha o cadete certo ou tire a linha."
                )
            elif not avisos and not _nome_confere(linha.get("nome") or "", cadete):
                avisos.append(
                    f'Nome diferente: "{linha["nome"]}" na escala, '
                    f'"{cadete.nome_guerra}" ({cadete.nome}) no cadastro.'
                )

        if linha.get("turno") == Turno.OUTRO:
            avisos.append("Turno não reconhecido: escolha o turno.")
        if cadete is not None and linha.get("data"):
            ausencia = fora.get(cadete.pk)
            if ausencia and (
                ausencia.retorno is None or ausencia.retorno.isoformat() > linha["data"]
            ):
                avisos.append(
                    f"{cadete.nome_guerra} está fora da unidade neste dia "
                    f"({ausencia.motivo.nome}): confira a troca."
                )
            chave_dia = (linha["data"], cadete.pk)
            if chave_dia in vistos:
                erros.append(f"Cadete repetido no mesmo dia (também na linha {vistos[chave_dia]}).")
            else:
                vistos[chave_dia] = linha["linha"]

        resultado.append(
            {
                **linha,
                "cadete_id": cadete.pk if cadete and not erros else None,
                "cadete": _resumo_cadete(cadete),
                "erros": erros,
                "avisos": avisos,
                "acao": ERRO if erros else AVISO if avisos else OK,
            }
        )
    return resultado


def _resumo_cadete(cadete) -> dict | None:
    if cadete is None:
        return None
    return {
        "id": cadete.pk,
        "numerica": cadete.numerica,
        "nome_guerra": cadete.nome_guerra,
        "turma": cadete.turma.nome,
    }


def dias(linhas: list[dict], inicio: date, fim: date) -> list[dict]:
    """Resumo de cada dia do período, com o que falta no dia inteiro (não numa linha só)."""
    resultado = []
    dia = inicio
    while dia <= fim:
        do_dia = [x for x in linhas if x.get("data") == dia.isoformat()]
        contagem = totais(do_dia)
        validas = [x for x in do_dia if x["acao"] in (OK, AVISO)]
        avisos = []
        if not validas:
            avisos.append("Ninguém escalado neste dia.")
        elif not any(services.funcao_faz_controle_direto(x["funcao"]) for x in validas):
            funcoes = " ou ".join(settings.EFETIVO_FUNCOES_CONTROLE_DIRETO)
            avisos.append(f"Ninguém para o controle direto do efetivo ({funcoes}).")
        resultado.append({"data": dia, **contagem, "avisos": avisos})
        dia += timedelta(days=1)
    return resultado


def totais(linhas: list[dict]) -> dict:
    contagem = {OK: 0, AVISO: 0, ERRO: 0, REMOVIDA: 0}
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


def _previa_aberta(admin, importacao) -> ImportacaoEscala:
    """Relê a prévia travada e confere que ainda pode ser mexida por este administrador."""
    exigir(admin, PERM_GERENCIAR)
    importacao = ImportacaoEscala.objects.select_for_update().get(pk=importacao.pk)
    if importacao.criada_por_id != admin.pk:
        raise RegraViolada("Esta prévia foi feita por outro administrador.")
    if importacao.confirmada_em is not None:
        raise RegraViolada("Esta importação já foi confirmada.")
    if importacao.expirada:
        raise RegraViolada("A prévia expirou (30 minutos sem mexer). Envie o PDF de novo.")
    return importacao


def _reanalisar_e_salvar(importacao) -> ImportacaoEscala:
    importacao.linhas = analisar(importacao.linhas, importacao.data_inicio, importacao.data_fim)
    importacao.save(update_fields=["linhas", "atualizada_em"])  # renova a validade
    return importacao


def _validar_edicao(importacao, *, data=None, cadete_id=None, funcao=None, turno=None):
    if data is not None and not importacao.data_inicio <= data <= importacao.data_fim:
        raise RegraViolada("O dia precisa estar dentro do período da escala.")
    if (
        cadete_id is not None
        and not Usuario.objects.cadetes().filter(pk=cadete_id, turma__ativa=True).exists()
    ):
        raise RegraViolada("Escolha um cadete ativo.")
    if funcao is not None and not 0 < len(" ".join(funcao.split())) <= 60:
        raise RegraViolada("A função precisa ter de 1 a 60 caracteres.")
    if turno is not None and turno not in Turno.values:
        raise RegraViolada("Turno inválido.")


@transaction.atomic
def editar_linha(admin, importacao, numero: int, **campos) -> ImportacaoEscala:
    """Corrige uma linha da prévia: cadete_id, funcao, turno, data e removida (tirar ou
    devolver). Só os campos informados mudam."""
    importacao = _previa_aberta(admin, importacao)
    linha = next((x for x in importacao.linhas if x["linha"] == numero), None)
    if linha is None:
        raise RegraViolada("Esta linha não existe na prévia.")
    _validar_edicao(
        importacao,
        data=campos.get("data"),
        cadete_id=campos.get("cadete_id"),
        funcao=campos.get("funcao"),
        turno=campos.get("turno"),
    )
    if "cadete_id" in campos and campos["cadete_id"] is not None:
        linha["cadete_escolhido_id"] = campos["cadete_id"]
    if campos.get("funcao") is not None:
        linha["funcao"] = " ".join(campos["funcao"].split())
    if campos.get("turno") is not None:
        linha["turno"] = campos["turno"]
    if campos.get("data") is not None:
        linha["data"] = campos["data"].isoformat()
    if campos.get("removida") is not None:
        linha["removida"] = campos["removida"]
    # Linha ilegível que ganhou cadete e função deixa de ser erro de leitura.
    if linha.get("erro_leitura") and linha.get("cadete_escolhido_id") and linha.get("funcao"):
        linha["erro_leitura"] = None
        linha["turno"] = linha.get("turno") or Turno.VINTE_QUATRO
    linha["editada"] = True
    return _reanalisar_e_salvar(importacao)


@transaction.atomic
def incluir_linha(admin, importacao, *, data, cadete_id, funcao, turno) -> ImportacaoEscala:
    """Linha que não estava no PDF (um dia sem CAD de Dia, por exemplo)."""
    importacao = _previa_aberta(admin, importacao)
    _validar_edicao(importacao, data=data, cadete_id=cadete_id, funcao=funcao, turno=turno)
    importacao.linhas.append(
        {
            "linha": max((x["linha"] for x in importacao.linhas), default=0) + 1,
            "data": data.isoformat(),
            "funcao": " ".join(funcao.split()),
            "numerica": None,
            "nome": None,
            "id_funcional": None,
            "turno": turno,
            "texto": "Incluída na prévia",
            "origem": "manual",
            "erro_leitura": None,
            "cadete_escolhido_id": cadete_id,
            "editada": True,
        }
    )
    return _reanalisar_e_salvar(importacao)


@transaction.atomic
def confirmar(admin, importacao) -> dict:
    """Preenche a escala do período com as linhas sem erro, já com as correções da prévia, e
    substitui o que havia nesses dias. Linhas com erro ou tiradas ficam de fora."""
    importacao = _previa_aberta(admin, importacao)
    with connection.cursor() as cursor:
        cursor.execute("SELECT pg_advisory_xact_lock(%s)", [TRAVA_IMPORTACAO])
    # O cadastro pode ter mudado desde a prévia: analisa de novo.
    linhas = analisar(importacao.linhas, importacao.data_inicio, importacao.data_fim)
    validas = [linha for linha in linhas if linha["acao"] in (OK, AVISO)]
    if not validas:
        raise RegraViolada("Nenhuma linha da escala pode ser gravada. Nada foi alterado.")

    substituidas, _ = Escala.objects.filter(
        data__gte=importacao.data_inicio, data__lte=importacao.data_fim
    ).delete()  # o histórico guarda o que saiu
    try:
        with transaction.atomic():
            for linha in validas:  # create() um a um: cada linha entra no histórico
                Escala.objects.create(
                    data=linha["data"],
                    cadete_id=linha["cadete_id"],
                    funcao=linha["funcao"][:60],
                    turno=linha["turno"],
                    importacao=importacao,
                )
    except IntegrityError:
        raise RegraViolada(
            "A escala desses dias mudou enquanto a importação era gravada. Nada foi alterado: "
            "confirme de novo."
        ) from None

    importacao.linhas = linhas
    importacao.confirmada_em = timezone.now()
    importacao.resumo = {
        "gravadas": len(validas),
        "ignoradas": len(linhas) - len(validas),
        "substituidas": substituidas,
    }
    importacao.save(update_fields=["linhas", "confirmada_em", "resumo"])
    return importacao.resumo
