import django.utils.timezone
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("efetivo", "0002_motivos_e_permissoes"),
    ]

    operations = [
        migrations.AddField(
            model_name="importacaoescala",
            name="atualizada_em",
            field=models.DateTimeField(auto_now=True, default=django.utils.timezone.now),
            preserve_default=False,
        ),
    ]
