import re
from datetime import timedelta

import pytest
from django.core import mail
from django.utils import timezone

from contas import recuperacao
from contas.models import TentativaRecuperacao, Usuario
from tests.conftest import ClienteApi
from tests.factories import SENHA, UsuarioFactory

pytestmark = pytest.mark.django_db

EMAIL = "fulano@exemplo.com"
SENHA_NOVA = "Nova-senha-9x!Segura"


@pytest.fixture(autouse=True)
def _site(settings):
    settings.SITE_URL = "https://mappa.exemplo.com.br"
    settings.EMAIL_EM_SEGUNDO_PLANO = False  # o e-mail cai em mail.outbox na hora


@pytest.fixture
def fulano():
    return UsuarioFactory(cadete=True, nome="Fulano de Tal", nome_guerra="Fulano", email=EMAIL)


def pedir(api, login="CAD FULANO", email=EMAIL, ip="10.0.0.1", csrf=True):
    api.csrf()
    headers = {"X-CSRFToken": api.cookies["csrftoken"].value} if csrf else {}
    return api.client.post(
        "/api/auth/esqueci-senha",
        {"login": login, "email": email},
        content_type="application/json",
        headers=headers,
        REMOTE_ADDR=ip,
    )


def redefinir(api, uid, token, nova=SENHA_NOVA, confirmacao=None, ip="10.0.0.1"):
    api.csrf()
    return api.client.post(
        "/api/auth/redefinir-senha",
        {
            "uid": uid,
            "token": token,
            "nova_senha": nova,
            "confirmacao": nova if confirmacao is None else confirmacao,
        },
        content_type="application/json",
        headers={"X-CSRFToken": api.cookies["csrftoken"].value},
        REMOTE_ADDR=ip,
    )


def link_do_email():
    [mensagem] = mail.outbox
    achado = re.search(r"https://\S+/redefinir-senha\?uid=([\w-]+)&token=([\w-]+)", mensagem.body)
    assert achado, mensagem.body
    return achado.group(1), achado.group(2)


# --- pedir o link ---------------------------------------------------------------------------


def test_dados_certos_enviam_o_link_por_email(api, fulano):
    resp = pedir(api)

    assert resp.status_code == 200
    [mensagem] = mail.outbox
    assert mensagem.to == [EMAIL]
    assert "https://mappa.exemplo.com.br/redefinir-senha?uid=" in mensagem.body
    assert SENHA not in mensagem.body  # a senha nunca viaja por e-mail


def test_email_sem_caixa_e_com_espacos_ainda_bate(api, fulano):
    assert pedir(api, login="  cad   fulano ", email="  FULANO@Exemplo.COM ").status_code == 200
    assert len(mail.outbox) == 1


@pytest.mark.parametrize(
    ("login", "email"),
    [
        ("CAD FULANO", "outro@exemplo.com"),  # nome certo, e-mail errado
        ("CAD BELTRANO", EMAIL),  # e-mail certo, nome inexistente
        ("FULANO", EMAIL),  # cadete sem o CAD
        ("CAD FULANA", EMAIL),  # erro de digitação: aqui não há tolerância
        ("", EMAIL),
    ],
)
def test_sem_cadastro_responde_igual_e_nao_envia(api, fulano, login, email):
    com_cadastro = pedir(api, ip="10.0.0.9")
    mail.outbox.clear()

    resp = pedir(api, login=login, email=email)

    assert resp.status_code == 200
    assert resp.json() == com_cadastro.json()  # o texto não denuncia se há cadastro
    assert mail.outbox == []


@pytest.mark.parametrize("email", ["", "nao-e-email", "a@b"])
def test_email_com_formato_invalido_e_recusado_para_todos(api, fulano, email):
    assert pedir(api, email=email).status_code == 400
    assert mail.outbox == []


def test_conta_sem_email_cadastrado_nao_casa_com_vazio(api):
    UsuarioFactory(cadete=True, nome_guerra="Semmail", email="")

    assert pedir(api, login="CAD SEMMAIL", email="").status_code == 400
    assert pedir(api, login="CAD SEMMAIL", email="x@exemplo.com").status_code == 200
    assert mail.outbox == []


def test_conta_inativa_nao_recebe(api, fulano):
    fulano.is_active = False
    fulano.save()

    assert pedir(api).status_code == 200
    assert mail.outbox == []


def test_oficial_usa_o_nome_sem_cad(api):
    UsuarioFactory(oficial=True, nome_guerra="Cássio", email="cassio@exemplo.com")

    pedir(api, login="CAD CASSIO", email="cassio@exemplo.com")
    assert mail.outbox == []
    pedir(api, login="Cássio", email="cassio@exemplo.com")
    assert len(mail.outbox) == 1


def test_pedido_exige_csrf(api, fulano):
    assert pedir(api, csrf=False).status_code == 403
    assert mail.outbox == []


def test_o_link_usa_site_url_e_nao_o_host_da_requisicao(api, fulano):
    api.csrf()
    api.client.post(
        "/api/auth/esqueci-senha",
        {"login": "CAD FULANO", "email": EMAIL},
        content_type="application/json",
        headers={
            "X-CSRFToken": api.cookies["csrftoken"].value,
            "X-Forwarded-Host": "malicioso.example",
        },
        HTTP_HOST="localhost",
    )

    assert "malicioso" not in mail.outbox[0].body
    assert "mappa.exemplo.com.br" in mail.outbox[0].body


def test_falha_no_envio_nao_muda_a_resposta_nem_vaza_o_erro(api, fulano, monkeypatch, caplog):
    def quebrar(*args, **kwargs):
        raise OSError("smtp://usuario:segredo@servidor caiu")

    monkeypatch.setattr(recuperacao, "send_mail", quebrar)

    resp = pedir(api)

    assert resp.status_code == 200
    assert "segredo" not in resp.content.decode()
    assert "Falha ao enviar" in caplog.text


def test_envio_vai_para_segundo_plano_quando_ligado(api, fulano, settings, monkeypatch):
    settings.EMAIL_EM_SEGUNDO_PLANO = True
    iniciadas = []

    class FioFalso:
        def __init__(self, target, args, daemon):
            iniciadas.append((target, args, daemon))

        def start(self):
            pass

    monkeypatch.setattr(recuperacao.threading, "Thread", FioFalso)

    assert pedir(api).status_code == 200

    [(alvo, args, daemon)] = iniciadas
    assert alvo is recuperacao._enviar
    assert args[2] == EMAIL
    assert daemon is True
    assert mail.outbox == []


# --- limites ---------------------------------------------------------------------------------


def test_digitar_o_nome_de_outra_pessoa_nao_tranca_a_recuperacao_dela(api, fulano):
    for _ in range(10):
        assert pedir(api, email="errado@exemplo.com").status_code == 200

    assert pedir(api).status_code == 200
    assert len(mail.outbox) == 1


def test_emails_por_conta_tem_limite_por_hora_e_a_resposta_nao_muda(api, fulano):
    respostas = [pedir(api) for _ in range(recuperacao.LIMITE_ENVIOS_POR_CONTA + 2)]

    assert {r.status_code for r in respostas} == {200}
    assert len({r.content for r in respostas}) == 1
    assert len(mail.outbox) == recuperacao.LIMITE_ENVIOS_POR_CONTA


def test_o_mesmo_ip_tem_limite_por_hora_mesmo_trocando_de_nome(api, fulano):
    for n in range(recuperacao.LIMITE_POR_IP):
        assert pedir(api, login=f"CAD NOME{n}").status_code == 200

    assert pedir(api, login="CAD OUTRO").status_code == 429
    assert pedir(api, login="CAD OUTRO", ip="10.0.0.2").status_code == 200  # outro IP


def test_limite_passa_com_a_janela(api, fulano):
    for n in range(recuperacao.LIMITE_POR_IP):
        pedir(api, login=f"CAD NOME{n}")
    assert pedir(api).status_code == 429

    TentativaRecuperacao.objects.update(criado_em=timezone.now() - timedelta(hours=2))

    assert pedir(api).status_code == 200
    assert len(mail.outbox) == 1


def test_pedido_barrado_nao_renova_o_bloqueio(api, fulano):
    for n in range(recuperacao.LIMITE_POR_IP):
        pedir(api, login=f"CAD NOME{n}")
    pedir(api)
    pedir(api)

    assert TentativaRecuperacao.objects.count() == recuperacao.LIMITE_POR_IP


def test_tentativas_velhas_sao_apagadas(api, fulano):
    TentativaRecuperacao.objects.create(tipo="solicitar", chave="x", ip="10.9.9.9")
    TentativaRecuperacao.objects.update(criado_em=timezone.now() - timedelta(days=2))

    pedir(api)

    assert not TentativaRecuperacao.objects.filter(chave="x").exists()


def test_so_guarda_o_ip_e_o_nome_de_quem_recebeu(api, fulano):
    pedir(api, login="CAD BELTRANO", email="qualquer@exemplo.com")
    pedir(api, login="CAD Fulano")

    solicitacoes = TentativaRecuperacao.objects.filter(tipo="solicitar")
    assert {(t.chave, t.ip) for t in solicitacoes} == {("", "10.0.0.1")}
    [enviado] = TentativaRecuperacao.objects.filter(tipo="enviado")
    assert enviado.chave == "FULANO"
    assert "qualquer" not in str(TentativaRecuperacao.objects.values())


# --- redefinir pelo link ---------------------------------------------------------------------


@pytest.fixture
def link(api, fulano):
    pedir(api)
    return link_do_email()


def test_link_troca_a_senha_e_so_vale_uma_vez(api, fulano, link):
    uid, token = link

    resp = redefinir(api, uid, token)

    assert resp.status_code == 200
    fulano.refresh_from_db()
    assert fulano.check_password(SENHA_NOVA)
    assert not fulano.deve_trocar_senha
    assert len(mail.outbox) == 2  # o link e o aviso de senha alterada
    assert "alterada" in mail.outbox[1].subject
    assert SENHA_NOVA not in mail.outbox[1].body

    de_novo = redefinir(api, uid, token, nova="Outra-senha-7y!Forte")
    assert de_novo.status_code == 400
    fulano.refresh_from_db()
    assert fulano.check_password(SENHA_NOVA)


def test_depois_da_troca_a_senha_nova_entra_e_a_velha_nao(api, fulano, link):
    redefinir(api, *link)

    assert ClienteApi().entrar(fulano.texto_login, SENHA).status_code == 401
    assert ClienteApi().entrar(fulano.texto_login, SENHA_NOVA).status_code == 200


def test_troca_derruba_as_sessoes_abertas(api, fulano):
    aberta = ClienteApi()
    assert aberta.login(fulano.numerica).status_code == 200
    pedir(api)  # o login veio antes: um login depois do pedido invalidaria o link

    assert redefinir(api, *link_do_email()).status_code == 200

    assert aberta.get("auth/me").status_code in (401, 403)


def test_troca_libera_o_bloqueio_do_axes(api, fulano, link):
    for _ in range(10):
        ClienteApi().entrar(fulano.texto_login, "errada")

    redefinir(api, *link)

    assert ClienteApi().entrar(fulano.texto_login, SENHA_NOVA).status_code == 200


def test_senha_fraca_e_recusada_e_o_link_continua_valendo(api, fulano, link):
    resp = redefinir(api, *link, nova="12345678")

    assert resp.status_code == 400
    assert resp.json()["erros"]
    fulano.refresh_from_db()
    assert fulano.check_password(SENHA)
    assert redefinir(api, *link).status_code == 200


def test_confirmacao_diferente_e_recusada(api, fulano, link):
    assert redefinir(api, *link, confirmacao="outra").status_code == 400
    fulano.refresh_from_db()
    assert fulano.check_password(SENHA)


@pytest.mark.parametrize(
    ("uid", "token"),
    [("", ""), ("x", "y"), ("!!!", "abc-def"), ("MQ", "token-falso"), ("é" * 5, "é")],
)
def test_link_adulterado_e_recusado(api, fulano, uid, token):
    assert redefinir(api, uid, token).status_code == 400


def test_token_de_outra_conta_nao_serve(api, fulano, link):
    outro = UsuarioFactory(cadete=True, nome_guerra="Outro", email="outro@exemplo.com")
    uid_outro = recuperacao.urlsafe_base64_encode(str(outro.pk).encode())

    assert redefinir(api, uid_outro, link[1]).status_code == 400
    outro.refresh_from_db()
    assert outro.check_password(SENHA)


def test_link_expira_em_uma_hora(api, fulano, link, monkeypatch):
    gerador = recuperacao.default_token_generator
    agora = gerador._now()
    monkeypatch.setattr(gerador, "_now", lambda: agora + timedelta(hours=1, minutes=1))

    assert redefinir(api, *link).status_code == 400


def test_login_depois_do_pedido_invalida_o_link(api, fulano, link):
    ClienteApi().login(fulano.numerica)  # muda o last_login

    assert redefinir(api, *link).status_code == 400


def test_conta_desativada_depois_do_pedido_nao_troca(api, fulano, link):
    fulano.is_active = False
    fulano.save()

    assert redefinir(api, *link).status_code == 400


def test_redefinir_exige_csrf(api, fulano, link):
    resp = api.client.post(
        "/api/auth/redefinir-senha",
        {"uid": link[0], "token": link[1], "nova_senha": SENHA_NOVA, "confirmacao": SENHA_NOVA},
        content_type="application/json",
    )

    assert resp.status_code == 403


def test_redefinir_tem_limite_de_links_invalidos_por_ip(api, fulano):
    for _ in range(recuperacao.LIMITE_REDEFINIR_POR_IP):
        assert redefinir(api, "x", "y").status_code == 400

    assert redefinir(api, "x", "y").status_code == 429
    assert redefinir(api, "x", "y", ip="10.0.0.2").status_code == 400


def test_links_bons_nao_gastam_o_limite(api, fulano, link):
    assert redefinir(api, *link).status_code == 200

    assert TentativaRecuperacao.objects.filter(tipo="redefinir").count() == 0


def test_falha_do_axes_nao_vira_500_depois_da_troca(api, fulano, link, monkeypatch):
    def quebrar(**kwargs):
        raise RuntimeError("axes fora do ar")

    monkeypatch.setattr(recuperacao, "axes_reset", quebrar)

    assert redefinir(api, *link).status_code == 200
    fulano.refresh_from_db()
    assert fulano.check_password(SENHA_NOVA)
    assert len(mail.outbox) == 2  # o aviso de senha alterada ainda sai


def test_troca_fica_no_historico_sem_a_senha(api, fulano, link):
    redefinir(api, *link)

    ultimo = Usuario.history.filter(id=fulano.pk).first()
    assert ultimo.history_change_reason == "Senha redefinida pelo e-mail"
    assert not hasattr(ultimo, "password")


def test_campos_enormes_sao_recusados_pelo_schema(api, fulano):
    assert pedir(api, login="A" * 500).status_code == 422
    assert redefinir(api, "1", "t" * 500).status_code == 422
