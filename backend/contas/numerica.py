"""Numérica: como é guardada e como se compara.

A numérica é o número do militar ("13/25", "738/93", "10/23B"). Planilhas do Excel às vezes
trazem aspas ou acentos soltos em volta (o "´01/24´" de quem forçou o texto na célula): eles
saem antes de gravar. Letras e caixa ficam como vieram, porque a numérica também é o login do
admin do Django.
"""

import re

# Espaços e aspas/acentos soltos: ´ ` ' " ‘ ’ “ ” e o acento agudo combinante.
_SUJEIRA = re.compile("[\\s´`'\"‘’“”́]")


def limpar(texto: str) -> str:
    """Forma guardada: "´01/24´" → "01/24", " 13/25 " → "13/25"."""
    return _SUJEIRA.sub("", texto or "")


def chave(texto: str) -> str:
    """Forma de comparar (escala x cadastro): maiúscula, só letras, dígitos e barra.
    "31/23b" → "31/23B"."""
    return re.sub(r"[^0-9A-Z/]", "", limpar(texto).upper())
