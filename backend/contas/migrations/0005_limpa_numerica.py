import re

from django.db import migrations

# Cópia de contas.numerica.limpar do dia desta migração: a migração não pode mudar de
# comportamento se a função mudar depois.
_SUJEIRA = re.compile("[\\s´`'\"‘’“”́]")


def limpar_numericas(apps, schema_editor):
    """Tira espaços e aspas/acentos soltos das numéricas ("´01/24´" → "01/24").

    Só altera; não apaga ninguém. Se duas numéricas ficarem iguais depois de limpas, para
    com erro e não grava nada: a escolha de qual vale é de uma pessoa, pelo painel.
    """
    Usuario = apps.get_model("contas", "Usuario")
    todas = dict(Usuario.objects.values_list("pk", "numerica"))
    mudam = {pk: _SUJEIRA.sub("", n) for pk, n in todas.items() if _SUJEIRA.sub("", n) != n}
    if not mudam:
        return

    finais = {pk: mudam.get(pk, n).lower() for pk, n in todas.items()}
    for pk, nova in mudam.items():
        outros = [p for p, n in finais.items() if n == nova.lower() and p != pk]
        if outros:
            raise RuntimeError(
                f"A numérica {todas[pk]!r} limpa vira {nova!r}, que já é de outro usuário "
                f"(id {outros[0]}). Corrija uma delas pelo painel e rode a migração de novo."
            )
    for pk, nova in mudam.items():
        Usuario.objects.filter(pk=pk).update(numerica=nova)


class Migration(migrations.Migration):
    dependencies = [
        ("contas", "0004_nome_guerra"),
    ]

    operations = [migrations.RunPython(limpar_numericas, migrations.RunPython.noop)]
