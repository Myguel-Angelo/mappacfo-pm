from datetime import timedelta

import factory
from django.contrib.auth.models import Group, Permission
from django.utils import timezone
from factory.django import DjangoModelFactory, Password

from anotacoes.models import Anotacao, Despacho, TipoPunicao
from contas.models import Turma, Usuario

SENHA = "Senha-de-teste-42"


class TurmaFactory(DjangoModelFactory):
    class Meta:
        model = Turma
        django_get_or_create = ["nome"]

    nome = factory.Sequence(lambda n: f"CFO {n}")
    ano_ingresso = 2026


class UsuarioFactory(DjangoModelFactory):
    """UsuarioFactory(grupo="Cadete"), ou os traits cadete/oficial/comandante.

    `perms=["anotacoes.anotar"]` dá permissões individuais.
    """

    class Meta:
        model = Usuario
        skip_postgeneration_save = True

    class Params:
        cadete = factory.Trait(grupo="Cadete", turma=factory.SubFactory(TurmaFactory))
        oficial = factory.Trait(grupo="Oficial")
        comandante = factory.Trait(grupo="Comandante")

    numerica = factory.Sequence(lambda n: f"{100000 + n}")
    nome = factory.Faker("name", locale="pt_BR")
    nome_guerra = factory.Sequence(lambda n: f"Guerra {n}")
    password = Password(SENHA)
    deve_trocar_senha = False
    grupo = None

    @classmethod
    def _create(cls, model_class, *args, grupo=None, **kwargs):
        usuario = super()._create(model_class, *args, **kwargs)
        if grupo:
            usuario.groups.add(Group.objects.get(name=grupo))
        return usuario

    @factory.post_generation
    def perms(obj, create, extracted, **kwargs):
        for perm in extracted or []:
            app_label, codename = perm.split(".")
            obj.user_permissions.add(
                Permission.objects.get(content_type__app_label=app_label, codename=codename)
            )


class TipoPunicaoFactory(DjangoModelFactory):
    class Meta:
        model = TipoPunicao
        django_get_or_create = ["nome"]

    nome = "Pernoite"


class AnotacaoFactory(DjangoModelFactory):
    class Meta:
        model = Anotacao

    tipo = Anotacao.Tipo.NEGATIVA
    motivo = factory.Faker("sentence", locale="pt_BR")
    cadete = factory.SubFactory(UsuarioFactory, cadete=True)
    autor = factory.SubFactory(UsuarioFactory, oficial=True)


class DespachoFactory(DjangoModelFactory):
    """Cria o despacho e deixa a anotação como despachada (sem passar pelo serviço)."""

    class Meta:
        model = Despacho

    anotacao = factory.SubFactory(AnotacaoFactory, status=Anotacao.Status.DESPACHADA)
    punicao = factory.SubFactory(TipoPunicaoFactory)
    data_cumprimento = factory.LazyFunction(lambda: timezone.localdate() + timedelta(days=1))
    despachado_por = factory.SubFactory(UsuarioFactory, comandante=True)


# Controle do efetivo


class MotivoAusenciaFactory(DjangoModelFactory):
    class Meta:
        model = "efetivo.MotivoAusencia"
        django_get_or_create = ["nome"]

    nome = "Doença"


class EscalaFactory(DjangoModelFactory):
    class Meta:
        model = "efetivo.Escala"

    data = factory.LazyFunction(timezone.localdate)
    cadete = factory.SubFactory(UsuarioFactory, cadete=True)
    funcao = "CAD de Dia"
    turno = "24h"


def turma_antiga(nome="CFO 3"):
    """Turma do 3º ano: a mais antiga de três turmas ativas (só cadetes a partir do 3º ano veem
    e fazem o controle do efetivo)."""
    ano = timezone.localdate().year
    TurmaFactory(nome="CFO 1", ano_ingresso=ano)
    TurmaFactory(nome="CFO 2", ano_ingresso=ano - 1)
    return TurmaFactory(nome=nome, ano_ingresso=ano - 2)


def cadete_antigo(**kwargs):
    """Cadete do 3º ano com a permissão de controlar o efetivo."""
    kwargs.setdefault("turma", turma_antiga())
    kwargs.setdefault("perms", ["efetivo.controlar_efetivo"])
    return UsuarioFactory(cadete=True, **kwargs)
