from io import BytesIO
from pathlib import Path

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from PIL import Image

from contas import foto
from tests.factories import UsuarioFactory

pytestmark = pytest.mark.django_db

URL = "/api/auth/me/foto"


def imagem(formato="JPEG", tamanho=(800, 600), cor=(200, 30, 30), modo="RGB") -> bytes:
    saida = BytesIO()
    Image.new(modo, tamanho, cor).save(saida, format=formato)
    return saida.getvalue()


def enviar(api, conteudo: bytes, nome="foto.jpg"):
    return api.client.post(
        URL,
        {"arquivo": SimpleUploadedFile(nome, conteudo)},
        headers={"X-CSRFToken": api.cookies["csrftoken"].value},
    )


@pytest.fixture
def usuario(armazenamento):
    return UsuarioFactory(cadete=True, deve_trocar_senha=False)


@pytest.fixture
def api_logada(api, usuario):
    api.login(usuario.numerica)
    return api


def arquivos(armazenamento) -> list[Path]:
    return sorted(p for p in armazenamento.rglob("*") if p.is_file())


def test_envio_guarda_webp_quadrado_e_devolve_o_link(api_logada, usuario, armazenamento):
    resp = enviar(api_logada, imagem(tamanho=(800, 600)))

    assert resp.status_code == 200
    assert resp.json()["foto_url"].startswith("/api/auth/me/foto?v=")
    [guardado] = arquivos(armazenamento)
    assert guardado.suffix == ".webp"
    with Image.open(guardado) as img:
        assert img.format == "WEBP"
        assert img.size == (foto.LADO, foto.LADO)
    # nunca o nome que o usuário mandou
    assert "foto.jpg" not in guardado.name


def test_png_com_transparencia_vira_fundo_branco(api_logada, armazenamento):
    resp = enviar(api_logada, imagem("PNG", (100, 100), (0, 0, 0, 0), "RGBA"), "foto.png")

    assert resp.status_code == 200
    with Image.open(arquivos(armazenamento)[0]) as img:
        assert img.convert("RGB").getpixel((10, 10)) == (255, 255, 255)


def test_foto_aparece_no_me_e_baixa_so_com_sessao(api_logada, api, usuario):
    assert api_logada.get("auth/me").json()["foto_url"] is None
    enviar(api_logada, imagem())

    url = api_logada.get("auth/me").json()["foto_url"]
    resp = api_logada.get(url)
    assert resp.status_code == 200
    assert resp["Content-Type"] == "image/webp"
    assert "private" in resp["Cache-Control"]
    assert resp["Content-Type"] and Image.open(BytesIO(b"".join(resp.streaming_content)))

    api.client.logout()
    assert api.get(url).status_code in (401, 403)


def test_sem_foto_devolve_404(api_logada):
    assert api_logada.get(URL).status_code == 404


def test_trocar_a_foto_apaga_a_antiga_e_muda_o_link(
    api_logada, armazenamento, django_capture_on_commit_callbacks
):
    with django_capture_on_commit_callbacks(execute=True):
        primeiro = enviar(api_logada, imagem()).json()["foto_url"]
    with django_capture_on_commit_callbacks(execute=True):
        segundo = enviar(api_logada, imagem(cor=(0, 0, 200))).json()["foto_url"]

    assert primeiro != segundo
    assert len(arquivos(armazenamento)) == 1


def test_remover_apaga_o_arquivo(
    api_logada, usuario, armazenamento, django_capture_on_commit_callbacks
):
    enviar(api_logada, imagem())

    with django_capture_on_commit_callbacks(execute=True):
        resp = api_logada.delete(URL)

    assert resp.status_code == 200
    assert resp.json()["foto_url"] is None
    assert arquivos(armazenamento) == []
    usuario.refresh_from_db()
    assert not usuario.foto


def test_remover_sem_foto_nao_falha(api_logada):
    assert api_logada.delete(URL).status_code == 200


def test_foto_acima_do_limite_e_recusada(api_logada, armazenamento, monkeypatch):
    monkeypatch.setattr(foto, "LIMITE_BYTES", 1000)

    resp = enviar(api_logada, imagem(tamanho=(400, 400)))

    assert resp.status_code == 400
    assert "MB" in resp.json()["detail"] or "passa" in resp.json()["detail"]
    assert arquivos(armazenamento) == []


def test_limite_padrao_e_2_mb():
    assert foto.LIMITE_BYTES == 2 * 1024 * 1024


@pytest.mark.parametrize(
    "conteudo",
    [b"isto nao e imagem", b"%PDF-1.4 falso", b"<svg xmlns='http://www.w3.org/2000/svg'/>", b""],
)
def test_arquivo_que_nao_e_foto_e_recusado(api_logada, armazenamento, conteudo):
    assert enviar(api_logada, conteudo).status_code == 400
    assert arquivos(armazenamento) == []


def test_formato_fora_da_lista_e_recusado(api_logada, armazenamento):
    assert enviar(api_logada, imagem("GIF", (50, 50), 1, "P"), "a.gif").status_code == 400
    assert arquivos(armazenamento) == []


def test_imagem_com_pixels_demais_e_recusada(api_logada, armazenamento, monkeypatch):
    monkeypatch.setattr(foto, "LIMITE_PIXELS", 1000)

    assert enviar(api_logada, imagem(tamanho=(100, 100))).status_code == 400
    assert arquivos(armazenamento) == []


def test_envio_corrompido_e_recusado(api_logada, armazenamento):
    corrompido = imagem()[:200]

    assert enviar(api_logada, corrompido).status_code == 400
    assert arquivos(armazenamento) == []


def test_exif_e_descartado(api_logada, armazenamento):
    img = Image.new("RGB", (50, 50), (1, 2, 3))
    exif = Image.Exif()
    exif[0x010F] = "FabricanteSecreto"
    saida = BytesIO()
    img.save(saida, format="JPEG", exif=exif)

    enviar(api_logada, saida.getvalue())

    assert b"FabricanteSecreto" not in arquivos(armazenamento)[0].read_bytes()


def test_exige_login_e_csrf(api, usuario, armazenamento):
    api.csrf()
    resp = api.client.post(
        URL,
        {"arquivo": SimpleUploadedFile("f.jpg", imagem())},
        headers={"X-CSRFToken": api.cookies["csrftoken"].value},
    )
    assert resp.status_code in (401, 403)
    assert api.delete(URL).status_code in (401, 403)


def test_envio_sem_csrf_e_recusado(api_logada, armazenamento):
    resp = api_logada.client.post(URL, {"arquivo": SimpleUploadedFile("f.jpg", imagem())})

    assert resp.status_code == 403
    assert arquivos(armazenamento) == []


def test_envio_so_afeta_o_proprio_usuario(api_logada, armazenamento):
    outro = UsuarioFactory(cadete=True)

    enviar(api_logada, imagem())

    outro.refresh_from_db()
    assert not outro.foto


def test_foto_na_troca_de_senha_pendente_so_le(api, armazenamento):
    pendente = UsuarioFactory(cadete=True, deve_trocar_senha=True)
    api.login(pendente.numerica)

    assert api.get(URL).status_code == 404  # leitura liberada (o menu mostra a foto)
    assert enviar(api, imagem()).status_code == 403


def test_corpo_gigante_e_cortado_antes_de_ler(api_logada, armazenamento):
    resp = api_logada.client.post(
        URL,
        {"arquivo": SimpleUploadedFile("f.jpg", b"0" * (4 * 1024 * 1024))},
        headers={"X-CSRFToken": api_logada.cookies["csrftoken"].value},
    )

    assert resp.status_code == 413
    assert arquivos(armazenamento) == []


def test_falha_ao_gravar_nao_deixa_arquivo_orfao(api_logada, usuario, armazenamento, monkeypatch):
    original = type(usuario).save

    def quebrar(self, *args, **kwargs):
        if kwargs.get("update_fields") == ["foto"]:
            raise RuntimeError("banco caiu")
        return original(self, *args, **kwargs)

    monkeypatch.setattr(type(usuario), "save", quebrar)
    api_logada.client.raise_request_exception = False

    resp = enviar(api_logada, imagem())

    assert resp.status_code == 500
    assert arquivos(armazenamento) == []
