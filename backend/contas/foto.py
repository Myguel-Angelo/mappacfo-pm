"""Foto de perfil: valida, normaliza e guarda no storage privado.

O que vai para o disco nunca é o arquivo enviado: é uma imagem nova, quadrada, em WebP, sem
metadados (EXIF, GPS). Isso derruba arquivos disfarçados de imagem e limita o espaço usado.
"""

from io import BytesIO
from uuid import uuid4

from django.core.files.base import ContentFile
from django.db import transaction
from PIL import Image, ImageOps, UnidentifiedImageError

from core.erros import RegraViolada

LIMITE_BYTES = 2 * 1024 * 1024  # do arquivo enviado
LIMITE_PIXELS = 25_000_000  # largura x altura; acima disso a decodificação pesa demais
LADO = 512  # a foto guardada é LADO x LADO
FORMATOS = {"JPEG", "PNG", "WEBP"}


def caminho_foto(instance, filename):
    # O nome no disco nunca vem do usuário e muda a cada envio (o navegador não reaproveita
    # a foto antiga em cache).
    return f"fotos/{uuid4().hex}.webp"


def processar(arquivo) -> bytes:
    """Devolve a foto pronta (WebP quadrado) ou levanta RegraViolada."""
    if arquivo.size > LIMITE_BYTES:
        raise RegraViolada(f"A foto passa de {LIMITE_BYTES // (1024 * 1024)} MB.")
    try:
        with Image.open(arquivo) as imagem:
            if imagem.format not in FORMATOS:
                raise RegraViolada("Use uma foto JPG, PNG ou WebP.")
            if imagem.width * imagem.height > LIMITE_PIXELS:
                raise RegraViolada("A foto tem dimensões grandes demais.")
            imagem.load()
            imagem = ImageOps.exif_transpose(imagem)  # o celular grava a foto "deitada"
            if imagem.mode in ("RGBA", "LA", "P"):
                imagem = imagem.convert("RGBA")
                fundo = Image.new("RGBA", imagem.size, (255, 255, 255, 255))
                imagem = Image.alpha_composite(fundo, imagem)
            imagem = ImageOps.fit(imagem.convert("RGB"), (LADO, LADO), Image.Resampling.LANCZOS)
    except RegraViolada:
        raise
    except (UnidentifiedImageError, OSError, ValueError, Image.DecompressionBombError):
        raise RegraViolada(
            "Não foi possível ler esta imagem. Use uma foto JPG, PNG ou WebP."
        ) from None
    saida = BytesIO()
    imagem.save(saida, format="WEBP", quality=85)
    return saida.getvalue()


def salvar_foto(usuario, arquivo) -> None:
    conteudo = processar(arquivo)
    with transaction.atomic():
        # Trava a linha: dois envios simultâneos não leem a mesma foto "antiga" (e um deles
        # deixaria seu arquivo órfão no disco).
        atual = usuario._meta.model.objects.select_for_update().get(pk=usuario.pk)
        antiga = atual.foto.name
        atual.foto.save("foto.webp", ContentFile(conteudo), save=False)
        novo = atual.foto.name
        try:
            atual.save(update_fields=["foto"])
        except Exception:
            atual.foto.storage.delete(novo)  # nada aponta para o arquivo novo
            raise
        usuario.foto = novo
        _apagar_depois(atual.foto.storage, antiga)


def remover_foto(usuario) -> None:
    antiga = usuario.foto.name
    if not antiga:
        return
    usuario.foto = ""
    usuario.save(update_fields=["foto"])
    _apagar_depois(usuario.foto.storage, antiga)


def _apagar_depois(storage, nome) -> None:
    """Só apaga o arquivo antigo se a troca foi gravada: sem isto, um rollback deixaria o
    banco apontando para um arquivo que não existe mais."""
    if nome:
        transaction.on_commit(lambda: storage.delete(nome))
