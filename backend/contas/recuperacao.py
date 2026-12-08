"""Recuperação de senha por e-mail ("esqueci a senha").

A pessoa informa o nome de guerra e o e-mail cadastrado. Se os dois batem com uma conta
ativa, recebe um link de uso único (vale 1 hora) para escolher a senha nova; a senha nunca
viaja por e-mail. O link é o token do Django (PasswordResetTokenGenerator): ele é amarrado
ao hash da senha e ao último login, então qualquer troca de senha ou login o invalida.

Segurança:
- Os dois dados precisam bater, exatos (sem a tolerância de erro de digitação do login).
- Limite por IP e por nome em janela de 1 hora, contado no banco (vale para todos os workers).
- O endereço do link vem de settings.SITE_URL, nunca do Host da requisição.
- Nada além do nome normalizado e do IP é guardado nas tentativas.
"""

import logging
from datetime import timedelta

from axes.utils import reset as axes_reset
from django.conf import settings
from django.contrib.auth.password_validation import validate_password
from django.contrib.auth.tokens import default_token_generator
from django.core.exceptions import ValidationError
from django.core.mail import send_mail
from django.core.validators import validate_email
from django.db import transaction
from django.utils import timezone
from django.utils.encoding import force_bytes, force_str
from django.utils.http import urlsafe_base64_decode, urlsafe_base64_encode

from contas import nome_guerra as ng
from contas.models import TentativaRecuperacao, Usuario
from core.erros import RegraViolada

logger = logging.getLogger(__name__)

JANELA = timedelta(hours=1)
LIMITE_POR_IP = 10  # pedidos por hora
LIMITE_POR_NOME = 5  # pedidos por hora para o mesmo nome de guerra
LIMITE_REDEFINIR_POR_IP = 20

MSG_NAO_ENCONTRADO = (
    "Não encontramos um cadastro com este nome e e-mail. Confira os dados ou procure "
    "o administrador."
)
MSG_LINK_INVALIDO = "Este link é inválido ou expirou. Peça um novo em “Esqueci minha senha”."


class LimiteExcedido(Exception):
    """Muitos pedidos (vira 429)."""


class EnvioFalhou(Exception):
    """O e-mail não pôde ser enviado (vira 503)."""


def _chave_do_texto(login: str) -> str:
    _, resto = ng.separar_prefixo(login)
    return ng.chave(resto)[:40]


def _limitar(tipo: str, chave: str, ip: str | None, *, por_ip: int, por_nome: int | None) -> None:
    """Confere os limites e registra o pedido. Pedido barrado não é registrado: o bloqueio
    acaba quando a janela passa, em vez de se renovar a cada insistência."""
    agora = timezone.now()
    TentativaRecuperacao.objects.filter(criado_em__lt=agora - timedelta(days=1)).delete()
    recentes = TentativaRecuperacao.objects.filter(tipo=tipo, criado_em__gte=agora - JANELA)
    if ip is not None and recentes.filter(ip=ip).count() >= por_ip:
        raise LimiteExcedido
    if por_nome is not None and chave and recentes.filter(chave=chave).count() >= por_nome:
        raise LimiteExcedido
    TentativaRecuperacao.objects.create(tipo=tipo, chave=chave, ip=ip)


def localizar(login: str, email: str) -> Usuario | None:
    """A conta ativa cujo nome de guerra e e-mail batem exatamente com o informado."""
    email = email.strip()
    if not email:
        return None
    cadete, resto = ng.separar_prefixo(login)
    chave = ng.chave(resto)
    if not chave:
        return None
    usuario = Usuario.objects.filter(chave_login=chave, is_active=True).first()
    if usuario is None or usuario.eh_cadete != cadete:
        return None
    if not usuario.email or usuario.email.strip().casefold() != email.casefold():
        return None
    return usuario


def _link(usuario: Usuario) -> str:
    uid = urlsafe_base64_encode(force_bytes(usuario.pk))
    token = default_token_generator.make_token(usuario)
    return f"{settings.SITE_URL.rstrip('/')}/redefinir-senha?uid={uid}&token={token}"


def solicitar(login: str, email: str, ip: str | None) -> None:
    """Envia o link se houver cadastro. Levanta RegraViolada (sem cadastro), LimiteExcedido
    ou EnvioFalhou."""
    login = " ".join(login.split())
    email = email.strip()
    _limitar(
        TentativaRecuperacao.SOLICITAR,
        _chave_do_texto(login),
        ip,
        por_ip=LIMITE_POR_IP,
        por_nome=LIMITE_POR_NOME,
    )
    try:
        validate_email(email)
    except ValidationError:
        raise RegraViolada("Informe um e-mail válido.") from None

    usuario = localizar(login, email)
    if usuario is None:
        raise RegraViolada(MSG_NAO_ENCONTRADO)

    corpo = (
        f"Olá, {usuario.nome}.\n\n"
        "Recebemos um pedido para redefinir a senha da sua conta no MAPPA CFO.\n"
        "Para escolher uma senha nova, abra o link abaixo (vale por 1 hora e só pode "
        "ser usado uma vez):\n\n"
        f"{_link(usuario)}\n\n"
        "Se não foi você, ignore esta mensagem: a sua senha continua a mesma.\n"
    )
    try:
        send_mail("MAPPA CFO — redefinição de senha", corpo, None, [usuario.email])
    except Exception:  # SMTP fora do ar, sem configuração, recusado...
        logger.exception("Falha ao enviar o e-mail de redefinição de senha")
        raise EnvioFalhou from None


def _usuario_do_link(uid: str, token: str) -> Usuario | None:
    try:
        pk = int(force_str(urlsafe_base64_decode(uid)))
    except (ValueError, TypeError, OverflowError):
        return None
    usuario = Usuario.objects.filter(pk=pk, is_active=True).first()
    if usuario is None or not default_token_generator.check_token(usuario, token):
        return None
    return usuario


def redefinir(uid: str, token: str, nova_senha: str, confirmacao: str, ip: str | None) -> None:
    """Troca a senha pelo link. Levanta RegraViolada (link ruim, senha fraca) ou
    LimiteExcedido."""
    _limitar(TentativaRecuperacao.REDEFINIR, "", ip, por_ip=LIMITE_REDEFINIR_POR_IP, por_nome=None)
    usuario = _usuario_do_link(uid, token)
    if usuario is None:
        raise RegraViolada(MSG_LINK_INVALIDO)
    if nova_senha != confirmacao:
        raise RegraViolada("A confirmação não confere com a nova senha.")
    try:
        validate_password(nova_senha, usuario)
    except ValidationError as exc:
        regra = RegraViolada("A nova senha não atende às regras.")
        regra.erros = exc.messages
        raise regra from None

    with transaction.atomic():
        # Trava a linha: dois cliques no mesmo link não trocam a senha duas vezes.
        usuario = Usuario.objects.select_for_update().get(pk=usuario.pk)
        if not default_token_generator.check_token(usuario, token):
            raise RegraViolada(MSG_LINK_INVALIDO)
        usuario.set_password(nova_senha)  # derruba as sessões abertas (ADR 0002)
        usuario.deve_trocar_senha = False  # a senha agora é só da pessoa
        usuario._change_reason = "Senha redefinida pelo e-mail"
        usuario.save(update_fields=["password", "deve_trocar_senha"])
    axes_reset(username=usuario.numerica)  # quem esqueceu a senha costuma ter errado várias vezes

    try:
        send_mail(
            "MAPPA CFO — sua senha foi alterada",
            f"Olá, {usuario.nome}.\n\nA senha da sua conta no MAPPA CFO acabou de ser "
            "alterada. Se não foi você, procure o administrador agora.\n",
            None,
            [usuario.email],
        )
    except Exception:  # o aviso é um extra: a troca já valeu
        logger.exception("Falha ao enviar o aviso de senha alterada")
