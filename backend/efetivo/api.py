from datetime import date, timedelta
from uuid import UUID

from django.contrib.auth import get_user_model
from django.db.models import Count, Prefetch, Q
from django.shortcuts import get_object_or_404
from ninja import File, Query, Router, Status
from ninja.files import UploadedFile

from core.erros import SemPermissao
from core.permissoes import exigir
from core.schemas import ErroOut
from efetivo import gestao, importacao, services
from efetivo.models import (
    ControleEfetivo,
    Escala,
    ImportacaoEscala,
    MotivoAusencia,
    PainelTV,
    Presenca,
)
from efetivo.schemas import (
    CadeteEfetivoOut,
    ControleFiltros,
    ControleIn,
    ControleOut,
    EscaladoOut,
    EscalaEditarIn,
    EscalaFiltros,
    EscalaIn,
    EscalaOut,
    ImportacaoEscalaOut,
    LinhaEditarIn,
    LinhaIncluirIn,
    MeuServicoOut,
    MotivoEditarIn,
    MotivoGestaoOut,
    MotivoIn,
    MotivoOut,
    PainelOut,
    PainelTvCriadoOut,
    PainelTvIn,
    PainelTvOut,
    PermutaIn,
    RejeitarIn,
    ResultadoImportacaoEscalaOut,
)

Usuario = get_user_model()

router = Router(tags=["efetivo"])

ERROS = {400: ErroOut, 403: ErroOut, 404: ErroOut}
LIMITE_CONTROLES = 50


def _pode_ver(usuario):
    """Ver o efetivo: cadete do 3º ano em diante com a permissão, ou quem acompanha o
    controle (administrador e perfil Efetivo)."""
    if not services.pode_ver(usuario):
        raise SemPermissao


def _controles():
    return (
        ControleEfetivo.objects.select_related("feito_por", "decidido_por")
        .annotate(efetivo=Count("presencas"))
        .prefetch_related(
            Prefetch(
                "presencas",
                queryset=Presenca.objects.filter(presente=False)
                .select_related("cadete__turma", "turma", "motivo")
                .order_by("turma__nome", "cadete__numerica"),
                to_attr="lista_ausentes",
            )
        )
    )


def _controles_visiveis(usuario):
    """Quem acompanha o controle vê todos (e decide os de qualquer dia). O escalado de hoje vê
    os seus e os de hoje, que são os que ele pode decidir. Os demais, só os próprios."""
    qs = _controles()
    if services.pode_acompanhar(usuario):
        return qs
    if services.pode_decidir(usuario):
        return qs.filter(Q(feito_por=usuario) | Q(dia_servico=services.dia_de_servico()))
    return qs.filter(feito_por=usuario)


@router.get("/painel", response={200: PainelOut, 403: ErroOut})
def painel(request, dia: date | None = None):
    """A ficha de um dia (padrão: o dia de serviço atual), por turma, com os últimos dias de
    cada cadete."""
    _pode_ver(request.user)
    hoje = services.dia_de_servico()
    dia = min(dia or hoje, hoje)
    pode_decidir = services.pode_decidir(request.user)
    pendentes = (
        ControleEfetivo.objects.filter(
            status=ControleEfetivo.Status.PENDENTE,
            **({} if services.pode_acompanhar(request.user) else {"dia_servico": hoje}),
        )
        .exclude(feito_por=request.user)  # ninguém decide a própria proposta
        .count()
        if pode_decidir
        else 0
    )
    return {
        **services.painel(dia),
        "hoje": hoje,
        "pode_direto": dia == hoje and services.pode_controle_direto(request.user, hoje),
        "pode_indireto": dia == hoje and services.pode_controlar(request.user),
        "pode_ajustar": services.pode_acompanhar(request.user),
        "pode_decidir": pode_decidir,
        "pendentes": pendentes,
        "escalados": services.escala_do_dia(dia),
    }


@router.get("/meu-servico", response=MeuServicoOut)
def meu_servico(request):
    """Para a tela inicial de qualquer usuário: se está escalado hoje, a sua função e a equipe
    de serviço do dia. Não mostra o efetivo, só a escala."""
    hoje = services.dia_de_servico()
    escala = list(services.escala_do_dia(hoje))
    minhas = [e.funcao for e in escala if e.cadete_id == request.user.pk]
    return {
        "dia": hoje,
        "minhas_funcoes": minhas,
        "escalados": escala if minhas else [],
        "pode_permutar": bool(minhas) and services.pode_permutar(request.user, hoje),
    }


@router.post("/escala/{escala_id}/permutar", response={200: list[EscaladoOut], **ERROS})
def permutar(request, escala_id: int, dados: PermutaIn):
    """O CAD de Dia ou o AUX de Oficial troca quem está numa função da escala de hoje."""
    # Permissão antes da busca: quem não permuta não descobre quais ids existem (403 x 404).
    if not services.pode_permutar(request.user):
        raise SemPermissao
    escala = get_object_or_404(Escala, pk=escala_id)
    alteradas = gestao.permutar(request.user, escala, dados.cadete_id)
    return services.escala_do_dia(alteradas[0].data).filter(pk__in=[e.pk for e in alteradas])


@router.get("/cadetes", response={200: list[CadeteEfetivoOut], 403: ErroOut})
def listar_cadetes(request):
    """Cadetes ativos de turmas ativas (formulários da escala e da permuta)."""
    usuario = request.user
    if not (services.pode_permutar(usuario) or usuario.has_perm(services.PERM_GERENCIAR)):
        _pode_ver(usuario)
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
    if filtros.dia is not None:
        qs = qs.filter(dia_servico=filtros.dia)
    return qs.order_by("-feito_em")[:LIMITE_CONTROLES]


@router.post("/controles", response={201: ControleOut, **ERROS})
def registrar_controle(request, dados: ControleIn):
    controle = services.registrar_controle(
        request.user,
        dados.tipo,
        [services.AusenciaIn(**a.dict()) for a in dados.ausencias],
        dia=dados.dia,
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


# Gestão (painel administrativo). Toda rota daqui exige efetivo.gerenciar_efetivo.


def _gestor(request):
    exigir(request.user, services.PERM_GERENCIAR)


def _motivos():
    return MotivoAusencia.objects.annotate(total_ausencias=Count("presencas")).order_by(
        "-ativo", "nome"
    )


@router.get("/gestao/motivos", response={200: list[MotivoGestaoOut], 403: ErroOut})
def gestao_listar_motivos(request):
    _gestor(request)
    return _motivos()


@router.post("/gestao/motivos", response={201: MotivoGestaoOut, **ERROS})
def gestao_criar_motivo(request, dados: MotivoIn):
    motivo = gestao.criar_motivo(request.user, dados.nome)
    return Status(201, _motivos().get(pk=motivo.pk))


@router.patch("/gestao/motivos/{motivo_id}", response={200: MotivoGestaoOut, **ERROS})
def gestao_editar_motivo(request, motivo_id: int, dados: MotivoEditarIn):
    _gestor(request)
    motivo = get_object_or_404(MotivoAusencia, pk=motivo_id)
    gestao.editar_motivo(request.user, motivo, **dados.dict(exclude_unset=True))
    return _motivos().get(pk=motivo_id)


def _escalas():
    return Escala.objects.select_related("cadete__turma", "cadete_anterior", "permutada_por")


@router.get("/gestao/escala", response={200: list[EscalaOut], 403: ErroOut})
def gestao_listar_escala(request, filtros: Query[EscalaFiltros]):
    """A escala de `dias` dias a partir de `inicio` (padrão: o dia de serviço atual)."""
    _gestor(request)
    inicio = filtros.inicio or services.dia_de_servico()
    return (
        _escalas()
        .filter(data__gte=inicio, data__lt=inicio + timedelta(days=filtros.dias))
        .order_by("data", "turno", "funcao", "cadete__numerica")
    )


@router.post("/gestao/escala", response={201: EscalaOut, **ERROS})
def gestao_escalar(request, dados: EscalaIn):
    escala = gestao.escalar(request.user, **dados.dict())
    return Status(201, _escalas().get(pk=escala.pk))


@router.patch("/gestao/escala/{escala_id}", response={200: EscalaOut, **ERROS})
def gestao_editar_escala(request, escala_id: int, dados: EscalaEditarIn):
    _gestor(request)
    escala = get_object_or_404(Escala, pk=escala_id)
    gestao.editar_escala(request.user, escala, **dados.dict(exclude_unset=True))
    return _escalas().get(pk=escala_id)


@router.delete("/gestao/escala/{escala_id}", response={204: None, **ERROS})
def gestao_tirar_da_escala(request, escala_id: int):
    _gestor(request)
    gestao.tirar_da_escala(request.user, get_object_or_404(Escala, pk=escala_id))
    return Status(204, None)


def _paineis():
    return PainelTV.objects.select_related("criado_por").order_by("-ativo", "nome")


@router.get("/gestao/tvs", response={200: list[PainelTvOut], 403: ErroOut})
def gestao_listar_tvs(request):
    _gestor(request)
    return _paineis()


@router.post("/gestao/tvs", response={201: PainelTvCriadoOut, **ERROS})
def gestao_criar_tv(request, dados: PainelTvIn):
    painel, chave = gestao.criar_painel_tv(request.user, dados.nome)
    return Status(201, {"painel": _paineis().get(pk=painel.pk), "chave": chave})


@router.post("/gestao/tvs/{painel_id}/revogar", response={200: PainelTvOut, **ERROS})
def gestao_revogar_tv(request, painel_id: int):
    _gestor(request)
    gestao.revogar_painel_tv(request.user, get_object_or_404(PainelTV, pk=painel_id))
    return _paineis().get(pk=painel_id)


# Importação da escala (PDF semanal)


def _previa(previa: ImportacaoEscala) -> dict:
    return {
        "id": previa.id,
        "nome_arquivo": previa.nome_arquivo,
        "data_inicio": previa.data_inicio,
        "data_fim": previa.data_fim,
        "expira_em": previa.expira_em,
        "linhas": previa.linhas,
        "totais": importacao.totais(previa.linhas),
        "dias": importacao.dias(previa.linhas, previa.data_inicio, previa.data_fim),
        "existentes": importacao.existentes(previa),
    }


@router.post("/gestao/importacoes", response={201: ImportacaoEscalaOut, **ERROS})
def gestao_previa_escala(request, arquivo: File[UploadedFile]):
    _gestor(request)  # antes de ler o arquivo
    previa = importacao.criar_previa(
        request.user, arquivo.name or "escala.pdf", arquivo.read(importacao.TAMANHO_MAXIMO + 1)
    )
    return Status(201, _previa(previa))


@router.post(
    "/gestao/importacoes/{importacao_id}/confirmar",
    response={200: ResultadoImportacaoEscalaOut, **ERROS},
)
def gestao_confirmar_escala(request, importacao_id: UUID):
    _gestor(request)
    previa = get_object_or_404(ImportacaoEscala, pk=importacao_id)
    return importacao.confirmar(request.user, previa)


@router.patch(
    "/gestao/importacoes/{importacao_id}/linhas/{numero}",
    response={200: ImportacaoEscalaOut, **ERROS},
)
def gestao_editar_linha(request, importacao_id: UUID, numero: int, dados: LinhaEditarIn):
    _gestor(request)
    previa = get_object_or_404(ImportacaoEscala, pk=importacao_id)
    previa = importacao.editar_linha(request.user, previa, numero, **dados.dict(exclude_unset=True))
    return _previa(previa)


@router.post(
    "/gestao/importacoes/{importacao_id}/linhas",
    response={201: ImportacaoEscalaOut, **ERROS},
)
def gestao_incluir_linha(request, importacao_id: UUID, dados: LinhaIncluirIn):
    _gestor(request)
    previa = get_object_or_404(ImportacaoEscala, pk=importacao_id)
    return Status(201, _previa(importacao.incluir_linha(request.user, previa, **dados.dict())))
