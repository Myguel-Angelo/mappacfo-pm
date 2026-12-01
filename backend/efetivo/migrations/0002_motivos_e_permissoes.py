from django.db import migrations

from core.migracoes import dar_permissoes, tirar_permissoes

MOTIVOS = ["Atestado médico", "Doença", "Hospitalar", "UPA", "Outro"]
GRUPOS = {"Administrador": ["gerenciar_efetivo"]}


def criar(apps, schema_editor):
    MotivoAusencia = apps.get_model("efetivo", "MotivoAusencia")
    for nome in MOTIVOS:
        MotivoAusencia.objects.get_or_create(nome=nome)
    dar_permissoes(apps, GRUPOS, "efetivo")


def desfazer(apps, schema_editor):
    tirar_permissoes(apps, GRUPOS, "efetivo")


class Migration(migrations.Migration):
    dependencies = [
        ("efetivo", "0001_inicial"),
        ("contas", "0002_grupos"),
    ]

    operations = [migrations.RunPython(criar, desfazer)]
