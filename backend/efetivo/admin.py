from django.contrib import admin
from simple_history.admin import SimpleHistoryAdmin

from efetivo.models import ControleEfetivo, Escala, MotivoAusencia, PainelTV, Presenca


@admin.register(MotivoAusencia)
class MotivoAusenciaAdmin(SimpleHistoryAdmin):
    list_display = ["nome", "ativo"]


@admin.register(Escala)
class EscalaAdmin(SimpleHistoryAdmin):
    list_display = ["data", "funcao", "turno", "cadete"]
    list_filter = ["data"]
    raw_id_fields = ["cadete", "importacao"]
    list_select_related = ["cadete"]


class PresencaInline(admin.TabularInline):
    model = Presenca
    raw_id_fields = ["cadete", "turma"]
    extra = 0
    can_delete = False


@admin.register(ControleEfetivo)
class ControleEfetivoAdmin(SimpleHistoryAdmin):
    list_display = ["id", "tipo", "status", "feito_por", "feito_em", "aplicado_em"]
    list_filter = ["status", "tipo"]
    raw_id_fields = ["feito_por", "decidido_por"]
    inlines = [PresencaInline]

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(PainelTV)
class PainelTVAdmin(SimpleHistoryAdmin):
    list_display = ["nome", "ativo", "criado_em", "ultimo_acesso"]
    readonly_fields = ["chave_hash", "ultimo_acesso"]
