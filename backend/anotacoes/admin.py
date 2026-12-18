from django.contrib import admin
from simple_history.admin import SimpleHistoryAdmin

from anotacoes.models import Anotacao, Compensacao, Despacho, TipoPunicao


@admin.register(TipoPunicao)
class TipoPunicaoAdmin(SimpleHistoryAdmin):
    list_display = ["nome", "ativo"]


@admin.register(Anotacao)
class AnotacaoAdmin(SimpleHistoryAdmin):
    list_display = ["id", "tipo", "status", "cadete", "autor", "criada_em"]
    list_filter = ["status", "tipo"]
    search_fields = ["cadete__numerica", "cadete__nome", "motivo"]
    raw_id_fields = ["cadete", "autor", "anulada_por", "excluida_por"]
    list_select_related = ["cadete", "autor"]

    def get_queryset(self, request):
        # O admin do Django mostra também as excluídas, que o sistema esconde.
        return Anotacao.todas.select_related(*self.list_select_related)

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(Despacho)
class DespachoAdmin(SimpleHistoryAdmin):
    list_display = ["anotacao", "punicao", "data_cumprimento", "despachado_por"]
    raw_id_fields = ["anotacao", "despachado_por"]

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(Compensacao)
class CompensacaoAdmin(SimpleHistoryAdmin):
    list_display = ["positiva", "negativa", "feita_por", "feita_em"]
    raw_id_fields = ["positiva", "negativa", "feita_por"]

    def has_delete_permission(self, request, obj=None):
        return False
