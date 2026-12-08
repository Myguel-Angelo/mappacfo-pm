from datetime import UTC, date, datetime, timedelta

import pytest
from django.utils import timezone

from efetivo import services
from efetivo.models import Ausencia, ControleEfetivo, MotivoAusencia
from tests.factories import EscalaFactory, TurmaFactory, UsuarioFactory

pytestmark = pytest.mark.django_db


def _local(*args):
    return timezone.make_aware(datetime(*args))


def aplicar(ausentes, *, quando=None, status="aplicado", retorno=None):
    """Controle aplicado direto no banco (sem o serviço), com estes cadetes ausentes."""
    quando = quando or timezone.now()
    controle = ControleEfetivo.objects.create(
        feito_por=UsuarioFactory(oficial=True),
        dia_servico=timezone.localdate(quando),
        tipo="direto" if status == "aplicado" else "indireto",
        status=status,
        aplicado_em=quando if status == "aplicado" else None,
    )
    motivo = MotivoAusencia.objects.get(nome="UPA")
    for cadete in ausentes:
        Ausencia.objects.create(
            controle=controle, cadete=cadete, motivo=motivo, local="UPA", retorno=retorno
        )
    return controle


# Dia de serviço


@pytest.mark.parametrize(
    ("agora", "dia"),
    [
        (_local(2026, 8, 27, 2, 0), date(2026, 8, 26)),
        (_local(2026, 8, 27, 6, 59), date(2026, 8, 26)),
        (_local(2026, 8, 27, 7, 0), date(2026, 8, 27)),
        (_local(2026, 8, 27, 23, 30), date(2026, 8, 27)),
        (_local(2026, 9, 1, 3, 0), date(2026, 8, 31)),  # virada do mês
        (_local(2027, 1, 1, 0, 10), date(2026, 12, 31)),  # virada do ano
    ],
)
def test_dia_de_servico(agora, dia):
    assert services.dia_de_servico(agora) == dia


def test_dia_de_servico_usa_o_fuso_local():
    # 23h30 em São Luís já é dia seguinte em UTC.
    agora_utc = _local(2026, 8, 27, 23, 30).astimezone(UTC)
    assert services.dia_de_servico(agora_utc) == date(2026, 8, 27)


def test_hora_da_passagem_configuravel(settings):
    settings.EFETIVO_HORA_PASSAGEM = 8
    assert services.dia_de_servico(_local(2026, 8, 27, 7, 30)) == date(2026, 8, 26)


# Quem faz o direto


def test_controle_direto_precisa_de_permissao_escala_e_funcao():
    dia = date(2026, 8, 26)
    sem_perm = EscalaFactory(data=dia, funcao="CAD de Dia").cadete
    cad_dia = EscalaFactory(
        data=dia,
        funcao="CAD de Dia",
        cadete=UsuarioFactory(cadete=True, perms=[services.PERM_CONTROLAR]),
    ).cadete
    aux = EscalaFactory(
        data=dia,
        funcao="aux de oficial",
        cadete=UsuarioFactory(cadete=True, perms=[services.PERM_CONTROLAR]),
    ).cadete
    sentinela = EscalaFactory(
        data=dia,
        funcao="Sentinela",
        cadete=UsuarioFactory(cadete=True, perms=[services.PERM_CONTROLAR]),
    ).cadete
    nao_escalado = UsuarioFactory(cadete=True, perms=[services.PERM_CONTROLAR])

    assert services.pode_controle_direto(cad_dia, dia)
    assert services.pode_controle_direto(aux, dia)
    assert not services.pode_controle_direto(sem_perm, dia)
    assert not services.pode_controle_direto(sentinela, dia)
    assert not services.pode_controle_direto(nao_escalado, dia)
    assert not services.pode_controle_direto(cad_dia, dia + timedelta(days=1))
    assert services.esta_escalado(sentinela, dia)


def test_funcoes_do_direto_configuraveis(settings):
    settings.EFETIVO_FUNCOES_CONTROLE_DIRETO = ["Sentinela"]
    assert services.funcao_faz_controle_direto("SENTINELA")
    assert not services.funcao_faz_controle_direto("CAD de Dia")


# Situação vigente


def test_sem_controle_ninguem_esta_ausente():
    cadete = UsuarioFactory(cadete=True)
    resumo = services.resumo()
    turma = next(t for t in resumo["turmas"] if t["id"] == cadete.turma_id)
    assert (turma["efetivo"], turma["presentes"], turma["ausentes"]) == (1, 1, [])
    assert resumo["atualizado_em"] is None


def test_ausencia_continua_nos_dias_seguintes_e_expira_no_retorno():
    cadete = UsuarioFactory(cadete=True)
    hoje = timezone.localdate()
    aplicar([cadete], retorno=hoje + timedelta(days=2))

    assert [a.cadete for a in services.ausencias_vigentes(hoje)] == [cadete]
    assert [a.cadete for a in services.ausencias_vigentes(hoje + timedelta(days=1))] == [cadete]
    assert list(services.ausencias_vigentes(hoje + timedelta(days=2))) == []


def test_retorno_vazio_nao_expira():
    cadete = UsuarioFactory(cadete=True)
    aplicar([cadete])
    assert services.ausencias_vigentes(timezone.localdate() + timedelta(days=365)).count() == 1


def test_so_conta_o_ultimo_aplicado():
    a, b = UsuarioFactory(cadete=True), UsuarioFactory(cadete=True)
    aplicar([a], quando=timezone.now() - timedelta(hours=2))
    aplicar([b], quando=timezone.now() - timedelta(hours=1))
    aplicar([a], status="pendente")  # indireto pendente não vale

    assert [x.cadete for x in services.ausencias_vigentes()] == [b]


def test_resumo_por_turma_e_total(django_assert_max_num_queries):
    cfo1, cfo2 = TurmaFactory(nome="CFO 1"), TurmaFactory(nome="CFO 2")
    turma1 = [UsuarioFactory(cadete=True, turma=cfo1) for _ in range(3)]
    UsuarioFactory(cadete=True, turma=cfo2)
    UsuarioFactory(cadete=True, turma=cfo1, is_active=False)  # desativado não conta
    formada = TurmaFactory(nome="CFO formada", ativa=False)
    ex_cadete = UsuarioFactory(cadete=True, turma=formada)
    UsuarioFactory(oficial=True, turma=cfo1)  # não é cadete
    aplicar([turma1[0], turma1[1], ex_cadete])

    with django_assert_max_num_queries(3):
        resumo = services.resumo()

    por_nome = {t["nome"]: t for t in resumo["turmas"]}
    assert "CFO formada" not in por_nome
    assert (por_nome["CFO 1"]["efetivo"], por_nome["CFO 1"]["presentes"]) == (3, 1)
    assert {a.cadete for a in por_nome["CFO 1"]["ausentes"]} == {turma1[0], turma1[1]}
    assert (por_nome["CFO 2"]["efetivo"], por_nome["CFO 2"]["presentes"]) == (1, 1)
    assert resumo["total"] == {"efetivo": 4, "presentes": 2, "ausentes": 2}


def test_turmas_em_ordem_de_nome():
    for nome in ["CFO 3", "CFO 1", "CFO 2"]:
        UsuarioFactory(cadete=True, turma=TurmaFactory(nome=nome))
    nomes = [t["nome"] for t in services.resumo()["turmas"]]
    assert [n for n in nomes if n.startswith("CFO ") and len(n) == 5] == ["CFO 1", "CFO 2", "CFO 3"]
