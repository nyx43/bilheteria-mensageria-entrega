from django import forms

from .models import Compra, Evento


class CompraForm(forms.Form):
    nome = forms.CharField(label="Nome completo", max_length=150)
    email = forms.EmailField(label="E-mail", max_length=254)
    quantidade = forms.IntegerField(label="Quantidade", min_value=1, initial=1)
    cenario = forms.ChoiceField(label="Simulação de pagamento", choices=Compra.Cenario.choices)


class SimulacaoForm(forms.Form):
    evento = forms.ModelChoiceField(label="Evento", queryset=Evento.objects.none())
    quantidade = forms.TypedChoiceField(
        label="Solicitações", choices=[(10, "10"), (50, "50"), (100, "100")], coerce=int,
    )

    def __init__(self, *args, **kwargs):
        from django.utils import timezone

        super().__init__(*args, **kwargs)
        self.fields["evento"].queryset = Evento.objects.filter(
            status=Evento.Status.ABERTO, data_hora__gt=timezone.now(),
        )
