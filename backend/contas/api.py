from django.contrib.auth import authenticate, login, logout, update_session_auth_hash
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.http import FileResponse
from django.middleware.csrf import get_token
from ninja import Field, File, Router, Schema, Status
from ninja.errors import HttpError
from ninja.files import UploadedFile
from ninja.utils import check_csrf

from contas import foto, recuperacao
from core.auth import sessao_troca_pendente
from core.ip import ip_confiavel
from core.schemas import ErroOut

router = Router(tags=["auth"])


class TurmaResumoOut(Schema):
    id: int
    nome: str


def pode_ver_efetivo(usuario) -> bool:
    from efetivo.services import pode_ver  # o efetivo depende de contas, não o contrário

    return pode_ver(usuario)


class MeOut(Schema):
    numerica: str
    nome: str
    nome_guerra: str
    email: str
    turma: TurmaResumoOut | None
    perfil: str
    grupos: list[str]
    permissoes: list[str]
    deve_trocar_senha: bool
    ve_efetivo: bool  # cadete do 3º ano em diante com a permissão, ou administrador do efetivo
    foto_url: str | None  # com ?v= do arquivo: foto nova muda o link e fura o cache


class CsrfOut(Schema):
    csrftoken: str


class LoginIn(Schema):
    login: str = Field(max_length=80)  # nome de guerra; cadetes com "CAD " na frente
    senha: str


class EsqueciSenhaIn(Schema):
    login: str = Field(max_length=80)  # como no login: cadetes com "CAD " na frente
    email: str = Field(max_length=254)


class RedefinirSenhaIn(Schema):
    uid: str = Field(max_length=40)
    token: str = Field(max_length=80)
    nova_senha: str = Field(max_length=128)
    confirmacao: str = Field(max_length=128)


class MensagemOut(Schema):
    detail: str


class TrocaSenhaIn(Schema):
    senha_atual: str
    nova_senha: str
    confirmacao: str


def url_da_foto(usuario) -> str | None:
    if not usuario.foto:
        return None
    versao = usuario.foto.name.rsplit("/", 1)[-1].removesuffix(".webp")
    return f"/api/auth/me/foto?v={versao}"


def dados_me(usuario):
    return {
        "numerica": usuario.numerica,
        "nome": usuario.nome,
        "nome_guerra": usuario.nome_guerra,
        "email": usuario.email,
        "turma": usuario.turma,
        "perfil": usuario.perfil,
        "grupos": sorted(usuario.groups.values_list("name", flat=True)),
        "permissoes": sorted(usuario.get_all_permissions()),
        "deve_trocar_senha": usuario.deve_trocar_senha,
        "ve_efetivo": pode_ver_efetivo(usuario),
        "foto_url": url_da_foto(usuario),
    }


@router.get("/csrf", auth=None, response=CsrfOut)
def csrf(request):
    # get_token marca o cookie para ser enviado pelo CsrfViewMiddleware na resposta.
    return {"csrftoken": get_token(request)}


@router.post("/login", auth=None, response={200: MeOut, 401: ErroOut})
def entrar(request, dados: LoginIn):
    # Rotas do Ninja são csrf_exempt; sem auth de sessão, o CSRF precisa ser checado aqui.
    if check_csrf(request):
        raise HttpError(403, "Falha na verificação CSRF.")

    usuario = authenticate(request, login=dados.login, password=dados.senha)
    if usuario is None:
        # Mesma mensagem para nome inexistente e senha errada.
        # Se o axes bloquear, o AxesMiddleware troca esta resposta pelo 429.
        return Status(401, {"detail": "Nome de guerra ou senha incorreta."})

    login(request, usuario)  # gera nova sessão (evita session fixation)
    return Status(200, dados_me(usuario))


@router.post("/logout", auth=sessao_troca_pendente, response={204: None})
def sair(request):
    logout(request)
    return Status(204, None)


@router.get("/me", auth=sessao_troca_pendente, response=MeOut)
def me(request):
    return dados_me(request.user)


@router.post("/trocar-senha", auth=sessao_troca_pendente, response={200: MeOut, 400: ErroOut})
def trocar_senha(request, dados: TrocaSenhaIn):
    usuario = request.user

    if not usuario.check_password(dados.senha_atual):
        return Status(400, {"detail": "Senha atual incorreta."})
    if dados.nova_senha != dados.confirmacao:
        return Status(400, {"detail": "A confirmação não confere com a nova senha."})
    if dados.nova_senha == dados.senha_atual:
        return Status(400, {"detail": "A nova senha precisa ser diferente da atual."})
    try:
        validate_password(dados.nova_senha, usuario)
    except ValidationError as exc:
        return Status(400, {"detail": "A nova senha não atende às regras.", "erros": exc.messages})

    usuario.set_password(dados.nova_senha)
    usuario.deve_trocar_senha = False
    usuario.save(update_fields=["password", "deve_trocar_senha"])
    update_session_auth_hash(request, usuario)  # sem isto, a troca desloga o usuário
    return Status(200, dados_me(usuario))


@router.get("/me/foto", auth=sessao_troca_pendente, response={200: None, 404: ErroOut})
def ver_foto(request):
    if not request.user.foto:
        return Status(404, {"detail": "Sem foto de perfil."})
    try:
        arquivo = request.user.foto.open("rb")
    except FileNotFoundError:
        return Status(404, {"detail": "Sem foto de perfil."})
    resposta = FileResponse(arquivo, content_type="image/webp")
    # O link muda a cada foto nova (?v=), então o navegador pode guardar; proxy não.
    resposta["Cache-Control"] = "private, max-age=31536000, immutable"
    return resposta


@router.post("/me/foto", response={200: MeOut, 400: ErroOut})
def enviar_foto(request, arquivo: File[UploadedFile]):
    foto.salvar_foto(request.user, arquivo)
    return dados_me(request.user)


@router.delete("/me/foto", response={200: MeOut})
def remover_foto(request):
    foto.remover_foto(request.user)
    return dados_me(request.user)


def _exigir_csrf(request):
    # Rotas sem sessão são csrf_exempt no Ninja; o token é conferido aqui, como no login.
    if check_csrf(request):
        raise HttpError(403, "Falha na verificação CSRF.")


@router.post(
    "/esqueci-senha",
    auth=None,
    response={200: MensagemOut, 400: ErroOut, 429: ErroOut, 503: ErroOut},
)
def esqueci_senha(request, dados: EsqueciSenhaIn):
    _exigir_csrf(request)
    try:
        recuperacao.solicitar(dados.login, dados.email, ip_confiavel(request))
    except recuperacao.LimiteExcedido:
        return Status(
            429,
            {
                "detail": "Muitos pedidos em pouco tempo. Aguarde um pouco e tente de novo, "
                "ou procure o administrador.",
                "codigo": "muitos_pedidos",
            },
        )
    except recuperacao.EnvioFalhou:
        return Status(
            503,
            {
                "detail": "Não foi possível enviar o e-mail agora. Tente mais tarde ou "
                "procure o administrador.",
                "codigo": "envio_falhou",
            },
        )
    return Status(200, {"detail": "Enviamos um link para o seu e-mail. Ele vale por 1 hora."})


@router.post("/redefinir-senha", auth=None, response={200: MensagemOut, 400: ErroOut, 429: ErroOut})
def redefinir_senha(request, dados: RedefinirSenhaIn):
    _exigir_csrf(request)
    try:
        recuperacao.redefinir(
            dados.uid, dados.token, dados.nova_senha, dados.confirmacao, ip_confiavel(request)
        )
    except recuperacao.LimiteExcedido:
        return Status(
            429,
            {
                "detail": "Muitas tentativas. Aguarde um pouco e tente de novo.",
                "codigo": "muitos_pedidos",
            },
        )
    return Status(200, {"detail": "Senha alterada. Entre com a senha nova."})
