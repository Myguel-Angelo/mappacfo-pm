from django.contrib import admin
from simple_history.admin import SimpleHistoryAdmin

from efetivo.models import Ausencia, ControleEfetivo, Escala, MotivoAusencia, PainelTV


@admin.register(MotivoAusencia)
class MotivoAusenciaAdmin(SimpleHistoryAdmin):
    list_display = ["nome", "ativo"]


@admin.register(Escala)
class EscalaAdmin(SimpleHistoryAdmin):
    list_display = ["data", "funcao", "turno", "cadete"]
    list_filter = ["data"]
    raw_id_fields = ["cadete", "importacao"]
    list_select_related = ["cadete"]


class AusenciaInline(admin.TabularInline):
    model = Ausencia
    raw_id_fields = ["cadete"]
    extra = 0
    can_delete = False


@admin.register(ControleEfetivo)
class ControleEfetivoAdmin(SimpleHistoryAdmin):
    list_display = ["id", "tipo", "status", "feito_por", "feito_em", "aplicado_em"]
    list_filter = ["status", "tipo"]
    raw_id_fields = ["feito_por", "decidido_por"]
    inlines = [AusenciaInline]

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(PainelTV)
class PainelTVAdmin(SimpleHistoryAdmin):
    list_display = ["nome", "ativo", "criado_em", "ultimo_acesso"]
    readonly_fields = ["chave_hash", "ultimo_acesso"]
