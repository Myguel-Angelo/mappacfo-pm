"""Recuperação de senha por e-mail ("esqueci a senha").

A pessoa informa o nome de guerra e o e-mail cadastrado. Se os dois batem com uma conta
ativa, recebe um link de uso único (vale 1 hora) para escolher a senha nova; a senha nunca
viaja por e-mail. A resposta é a mesma haja cadastro ou não, e o envio roda em segundo
plano: nem o texto nem o tempo da resposta dizem se o par nome + e-mail existe.

O link é o token do Django (PasswordResetTokenGenerator): ele é amarrado ao hash da senha
e ao último login, então qualquer troca de senha ou login o invalida.

Segurança:
- Os dois dados precisam bater, exatos (sem a tolerância de erro de digitação do login).
- Limites em janela de 1 hora, contados no banco com trava (valem para todos os workers e
  para pedidos simultâneos): por IP, e e-mails por conta só para quem acertou os dois dados.
- O endereço do link vem de settings.SITE_URL, nunca do Host da requisição.
- As tentativas guardam só o IP, ou o nome normalizado de uma conta que recebeu o e-mail.
"""

import logging
import threading
from datetime import timedelta

from axes.utils import reset as axes_reset
from django.conf import settings
from django.contrib.auth.password_validation import validate_password
from django.contrib.auth.tokens import default_token_generator
from django.core.exceptions import ValidationError
from django.core.mail import send_mail
from django.core.validators import validate_email
from django.db import connection, transaction
from django.utils import timezone
from django.utils.encoding import force_bytes, force_str
from django.utils.http import urlsafe_base64_decode, urlsafe_base64_encode

from contas import nome_guerra as ng
from contas.models import TentativaRecuperacao, Usuario
from core.erros import RegraViolada

logger = logging.getLogger(__name__)

JANELA = timedelta(hours=1)
# Os limites por IP são só um freio de abuso: a academia inteira pode sair pelo mesmo IP, então
# eles ficam folgados. O que protege a caixa de e-mail de alguém é o limite de envios por conta.
LIMITE_POR_IP = 30  # pedidos de link por hora
LIMITE_ENVIOS_POR_CONTA = 3  # e-mails de link por hora para a mesma conta
LIMITE_REDEFINIR_POR_IP = 20  # links inválidos por hora (os que dão certo não contam)
_TRAVA = 6_000_010  # pg_advisory_xact_lock: conferir e registrar o limite sem corrida

MSG_LINK_INVALIDO = "Este link é inválido ou expirou. Peça um novo em “Esqueci minha senha”."


class LimiteExcedido(Exception):
    """Muitos pedidos (vira 429)."""


def _chave_do_texto(login: str) -> str:
    _, resto = ng.separar_prefixo(login)
    return ng.chave(resto)[:40]


def _recentes(tipo: str):
    return TentativaRecuperacao.objects.filter(tipo=tipo, criado_em__gte=timezone.now() - JANELA)


def _travar() -> None:
    with connection.cursor() as cursor:
        cursor.execute("SELECT pg_advisory_xact_lock(%s)", [_TRAVA])


def _barrar_por_ip(tipo: str, ip: str | None, limite: int, *, registrar: bool) -> None:
    """Levanta LimiteExcedido se o IP já fez `limite` pedidos na janela; senão, registra o
    pedido (se `registrar`). Pedido barrado não é registrado: o bloqueio acaba quando a janela
    passa, em vez de se renovar a cada insistência. A trava serializa contar e registrar, então
    pedidos simultâneos não furam o limite."""
    with transaction.atomic():
        _travar()
        TentativaRecuperacao.objects.filter(
            criado_em__lt=timezone.now() - timedelta(days=1)
        ).delete()
        if ip is not None and _recentes(tipo).filter(ip=ip).count() >= limite:
            raise LimiteExcedido
        if registrar:
            TentativaRecuperacao.objects.create(tipo=tipo, ip=ip)


def _pode_enviar(usuario: Usuario) -> bool:
    """Limita os e-mails por conta. Só conta quem acertou nome e e-mail: assim ninguém tranca
    a recuperação alheia só digitando o nome de outra pessoa. Passou do limite, não envia e a
    resposta continua igual (nada revela que a conta existe)."""
    with transaction.atomic():
        _travar()
        if _recentes(TentativaRecuperacao.ENVIADO).filter(chave=usuario.chave_login).count() >= (
            LIMITE_ENVIOS_POR_CONTA
        ):
            return False
        TentativaRecuperacao.objects.create(
            tipo=TentativaRecuperacao.ENVIADO, chave=usuario.chave_login or ""
        )
        return True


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


def _enviar(assunto: str, corpo: str, destino: str) -> None:
    try:
        send_mail(assunto, corpo, None, [destino])
    except Exception:  # SMTP fora do ar, sem configuração, recusado...
        logger.exception("Falha ao enviar e-mail de recuperação de senha")


def _despachar(*args) -> None:
    """Manda o e-mail sem fazer a resposta esperar o SMTP (e sem deixar o tempo dela
    denunciar que havia cadastro). Os testes desligam o segundo plano."""
    if settings.EMAIL_EM_SEGUNDO_PLANO:
        threading.Thread(target=_enviar, args=args, daemon=True).start()
    else:
        _enviar(*args)


def solicitar(login: str, email: str, ip: str | None) -> None:
    """Envia o link se houver cadastro; sem cadastro, não faz nada (e não avisa). Levanta
    RegraViolada (e-mail com formato inválido) ou LimiteExcedido."""
    login = " ".join(login.split())
    email = email.strip()
    _barrar_por_ip(TentativaRecuperacao.SOLICITAR, ip, LIMITE_POR_IP, registrar=True)
    try:
        validate_email(email)
    except ValidationError:
        raise RegraViolada("Informe um e-mail válido.") from None

    usuario = localizar(login, email)
    if usuario is None or not _pode_enviar(usuario):
        return

    corpo = (
        f"Olá, {usuario.nome}.\n\n"
        "Recebemos um pedido para redefinir a senha da sua conta no MAPPA CFO.\n"
        "Para escolher uma senha nova, abra o link abaixo (vale por 1 hora e só pode "
        "ser usado uma vez):\n\n"
        f"{_link(usuario)}\n\n"
        "Se não foi você, ignore esta mensagem: a sua senha continua a mesma.\n"
    )
    _despachar("MAPPA CFO — redefinição de senha", corpo, usuario.email)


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
    _barrar_por_ip(TentativaRecuperacao.REDEFINIR, ip, LIMITE_REDEFINIR_POR_IP, registrar=False)
    usuario = _usuario_do_link(uid, token)
    if usuario is None:
        TentativaRecuperacao.objects.create(tipo=TentativaRecuperacao.REDEFINIR, ip=ip)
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
    try:
        # Quem esqueceu a senha costuma ter errado várias vezes: libera o bloqueio do axes.
        axes_reset(username=usuario.numerica)
    except Exception:  # a senha já mudou: um erro aqui não pode virar 500
        logger.exception("Falha ao liberar o bloqueio do axes depois da redefinição")

    _despachar(
        "MAPPA CFO — sua senha foi alterada",
        f"Olá, {usuario.nome}.\n\nA senha da sua conta no MAPPA CFO acabou de ser "
        "alterada. Se não foi você, procure o administrador agora.\n",
        usuario.email,
    )
