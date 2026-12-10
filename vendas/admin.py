from django import forms
from django.contrib import admin
from django.db import transaction

from .models import Compra, Evento, Ingresso, Mensagem, Notificacao, Pagamento


class EventoForm(forms.ModelForm):
    class Meta:
        model = Evento
        exclude = ["disponiveis"]

    def clean_total(self):
        total = self.cleaned_data["total"]
        comprometidos = self.instance.total - self.instance.disponiveis if self.instance.pk else 0
        if total < max(1, comprometidos):
            raise forms.ValidationError("Mantenha pelo menos 1 ingresso e cubra as reservas existentes.")
        return total


@admin.register(Evento)
class EventoAdmin(admin.ModelAdmin):
    form = EventoForm
    list_display = ("nome", "data_hora", "valor_unitario", "total", "disponiveis", "status")
    list_filter = ("status",)
    search_fields = ("nome", "local")
    readonly_fields = ("disponiveis",)

    def changeform_view(self, request, object_id=None, form_url="", extra_context=None):
        if request.method == "POST" and object_id is not None:
            with transaction.atomic():
                request.bloquear_evento = True
                return super().changeform_view(request, object_id, form_url, extra_context)
        return super().changeform_view(request, object_id, form_url, extra_context)

    def get_queryset(self, request):
        queryset = super().get_queryset(request)
        return queryset.select_for_update() if getattr(request, "bloquear_evento", False) else queryset

    def save_model(self, request, obj, form, change):
        anterior = Evento.objects.get(pk=obj.pk) if change else None
        comprometidos = anterior.total - anterior.disponiveis if anterior else 0
        obj.disponiveis = obj.total - comprometidos
        super().save_model(request, obj, form, change)


class ConsultaAdmin(admin.ModelAdmin):
    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(Compra)
class CompraAdmin(ConsultaAdmin):
    list_display = ("codigo", "evento", "quantidade", "status", "criada_em")
    list_filter = ("status",)
    search_fields = ("codigo", "nome", "email")


@admin.register(Mensagem)
class MensagemAdmin(ConsultaAdmin):
    list_display = ("id", "compra", "fila", "tentativa", "publicada_em", "processada_em", "erro")
    list_filter = ("fila", "tentativa")


admin.site.register([Pagamento, Ingresso, Notificacao], ConsultaAdmin)
