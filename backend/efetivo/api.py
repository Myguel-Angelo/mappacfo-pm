from django.contrib.auth import get_user_model
from django.db.models import Prefetch
from django.shortcuts import get_object_or_404
from ninja import Query, Router, Status

from core.erros import SemPermissao
from core.schemas import ErroOut
from efetivo import services
from efetivo.models import Ausencia, ControleEfetivo, MotivoAusencia
from efetivo.schemas import (
    CadeteEfetivoOut,
    ControleFiltros,
    ControleIn,
    ControleOut,
    MotivoOut,
    RejeitarIn,
    SituacaoOut,
)

Usuario = get_user_model()

router = Router(tags=["efetivo"])

ERROS = {400: ErroOut, 403: ErroOut, 404: ErroOut}
LIMITE_CONTROLES = 50


def _pode_ver(usuario):
    """Ver o efetivo: quem controla (cadete antigo) ou quem gerencia."""
    if not (usuario.has_perm(services.PERM_CONTROLAR) or usuario.has_perm(services.PERM_GERENCIAR)):
        raise SemPermissao


def _controles():
    return ControleEfetivo.objects.select_related("feito_por", "decidido_por").prefetch_related(
        Prefetch(
            "ausencias",
            queryset=Ausencia.objects.select_related("cadete__turma", "motivo").order_by(
                "cadete__turma__nome", "cadete__numerica"
            ),
        )
    )


def _controles_visiveis(usuario):
    """Quem decide vê todos; os demais, só os próprios."""
    qs = _controles()
    if services.pode_decidir(usuario):
        return qs
    return qs.filter(feito_por=usuario)


@router.get("/situacao", response={200: SituacaoOut, 403: ErroOut})
def situacao(request):
    _pode_ver(request.user)
    dia = services.dia_de_servico()
    pode_decidir = services.pode_decidir(request.user)
    pendentes = (
        ControleEfetivo.objects.filter(status=ControleEfetivo.Status.PENDENTE).count()
        if pode_decidir
        else 0
    )
    return {
        **services.resumo(),
        "dia_servico": dia,
        "pode_direto": services.pode_controle_direto(request.user, dia),
        "pode_decidir": pode_decidir,
        "pendentes": pendentes,
        "escalados": services.escala_do_dia(dia),
    }


@router.get("/cadetes", response={200: list[CadeteEfetivoOut], 403: ErroOut})
def listar_cadetes(request):
    """Cadetes ativos de turmas ativas, para montar o formulário do controle."""
    _pode_ver(request.user)
    return (
        Usuario.objects.cadetes()
        .filter(turma__ativa=True)
        .select_related("turma")
        .order_by("turma__nome", "numerica")
    )


@router.get("/motivos", response={200: list[MotivoOut], 403: ErroOut})
def listar_motivos(request):
    _pode_ver(request.user)
    return MotivoAusencia.objects.filter(ativo=True)


@router.get("/controles", response={200: list[ControleOut], 403: ErroOut})
def listar_controles(request, filtros: Query[ControleFiltros]):
    """Os mais recentes primeiro (até 50). Quem decide vê todos; os demais, os próprios."""
    _pode_ver(request.user)
    qs = _controles_visiveis(request.user)
    if filtros.status is not None:
        qs = qs.filter(status=filtros.status)
    return qs.order_by("-feito_em")[:LIMITE_CONTROLES]


@router.post("/controles", response={201: ControleOut, **ERROS})
def registrar_controle(request, dados: ControleIn):
    controle = services.registrar_controle(
        request.user,
        dados.tipo,
        [services.AusenciaIn(**a.dict()) for a in dados.ausencias],
    )
    return Status(201, _controles().get(pk=controle.pk))


def _controle(request, controle_id):
    _pode_ver(request.user)
    return get_object_or_404(_controles_visiveis(request.user), pk=controle_id)


@router.post("/controles/{controle_id}/confirmar", response={200: ControleOut, **ERROS})
def confirmar_controle(request, controle_id: int):
    controle = _controle(request, controle_id)
    services.confirmar_controle(request.user, controle)
    return _controles().get(pk=controle_id)


@router.post("/controles/{controle_id}/rejeitar", response={200: ControleOut, **ERROS})
def rejeitar_controle(request, controle_id: int, dados: RejeitarIn):
    controle = _controle(request, controle_id)
    services.rejeitar_controle(request.user, controle, dados.motivo)
    return _controles().get(pk=controle_id)
