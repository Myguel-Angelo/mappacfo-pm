"""Gera um PDF de texto puro para os testes da importação da escala.

A escala real não entra no repositório (tem telefone e matrícula de todo mundo). Este PDF
imita só o que a leitura usa: linhas de texto, uma por linha da tabela, em Helvetica.
"""

LINHAS_POR_PAGINA = 60


def _escapar(texto: str) -> bytes:
    bruto = texto.encode("cp1252")
    return bruto.replace(b"\\", b"\\\\").replace(b"(", b"\\(").replace(b")", b"\\)")


def gerar_pdf(linhas: list[str]) -> bytes:
    paginas = [
        linhas[i : i + LINHAS_POR_PAGINA] for i in range(0, len(linhas), LINHAS_POR_PAGINA)
    ] or [[]]
    objetos: list[bytes] = []

    def novo(conteudo: bytes) -> int:
        objetos.append(conteudo)
        return len(objetos)

    fonte = novo(
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>"
    )
    raiz_paginas = novo(b"")  # preenchido depois, com os filhos
    filhos = []
    for pagina in paginas:
        fluxo = b"BT /F1 9 Tf 12 TL 40 800 Td\n"
        fluxo += b"".join(b"(" + _escapar(linha) + b") Tj T*\n" for linha in pagina)
        fluxo += b"ET"
        conteudo = novo(b"<< /Length %d >>\nstream\n" % len(fluxo) + fluxo + b"\nendstream")
        filhos.append(
            novo(
                b"<< /Type /Page /Parent %d 0 R /MediaBox [0 0 842 842] "
                b"/Resources << /Font << /F1 %d 0 R >> >> /Contents %d 0 R >>"
                % (raiz_paginas, fonte, conteudo)
            )
        )
    kids = b" ".join(b"%d 0 R" % f for f in filhos)
    objetos[raiz_paginas - 1] = b"<< /Type /Pages /Kids [%s] /Count %d >>" % (kids, len(filhos))
    catalogo = novo(b"<< /Type /Catalog /Pages %d 0 R >>" % raiz_paginas)

    saida = b"%PDF-1.4\n"
    posicoes = []
    for numero, conteudo in enumerate(objetos, start=1):
        posicoes.append(len(saida))
        saida += b"%d 0 obj\n" % numero + conteudo + b"\nendobj\n"
    inicio_xref = len(saida)
    saida += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objetos) + 1)
    saida += b"".join(b"%010d 00000 n \n" % p for p in posicoes)
    saida += b"trailer\n<< /Size %d /Root %d 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (
        len(objetos) + 1,
        catalogo,
        inicio_xref,
    )
    return saida
