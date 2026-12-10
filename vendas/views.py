from django.contrib import messages
from django.contrib.admin.views.decorators import staff_member_required
from django.core.exceptions import ValidationError
from django.db.models import Count, Q
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_http_methods, require_POST, require_safe

from .demanda import simular_demanda
from .forms import CompraForm, SimulacaoForm
from .models import Compra, Evento, Ingresso, Pagamento
from .services import reservar

TERMINAIS = (Compra.Status.CONCLUIDO, Compra.Status.PAGAMENTO_RECUSADO, Compra.Status.ERRO)


@require_safe
def catalogo(request):
    eventos = Evento.objects.filter(
        status=Evento.Status.ABERTO, data_hora__gt=timezone.now(), disponiveis__gt=0,
    )
    return render(request, "vendas/catalogo.html", {"eventos": eventos})


@require_http_methods(["GET", "HEAD", "POST"])
def comprar(request, evento_id):
    evento = get_object_or_404(Evento, pk=evento_id)
    form = CompraForm(request.POST if request.method == "POST" else None)
    if request.method == "POST" and form.is_valid():
        try:
            compra = reservar(evento.pk, **form.cleaned_data)
        except ValidationError as erro:
            form.add_error(None, erro)
            evento.refresh_from_db()
        except Evento.DoesNotExist:
            form.add_error(None, "Este evento foi removido.")
        else:
            resposta = redirect("acompanhar", codigo=compra.codigo)
            resposta.status_code = 303
            return resposta
    return render(request, "vendas/comprar.html", {"evento": evento, "form": form})


@require_safe
@never_cache
def acompanhar(request, codigo):
    compra = get_object_or_404(Compra.objects.select_related("evento"), codigo=codigo)
    return render(request, "vendas/acompanhar.html", {"compra": compra})


@require_safe
@never_cache
def estado(request, codigo):
    # Ler o estado antes dos ingressos permite que o próximo polling capture
    # um commit concorrente sem encerrar a atualização com uma lista antiga.
    compra = get_object_or_404(Compra, codigo=codigo)
    ingressos = list(compra.ingressos.values("codigo", "numero", "emitido_em", "status"))
    return JsonResponse({
        "status": compra.status,
        "rotulo": compra.get_status_display(),
        "terminal": compra.status in TERMINAIS,
        "reserva_liberada": compra.reserva_liberada,
        "ingressos": ingressos,
    })


@staff_member_required
@require_safe
def painel(request):
    return render(request, "vendas/painel.html", {"form": SimulacaoForm()})


@staff_member_required
@require_safe
@never_cache
def dados_painel(request):
    metricas = Compra.objects.aggregate(
        compras=Count("pk"),
        pendentes=Count("pk", filter=~Q(status__in=TERMINAIS)),
        concluidas=Count("pk", filter=Q(status=Compra.Status.CONCLUIDO)),
        falhas=Count("pk", filter=Q(status=Compra.Status.ERRO)),
    )
    pagamentos = Pagamento.objects.aggregate(
        aprovados=Count("pk", filter=Q(aprovado=True)),
        recusados=Count("pk", filter=Q(aprovado=False)),
    )
    compras = [{
        "codigo": compra.codigo, "evento": compra.evento.nome, "quantidade": compra.quantidade,
        "status": compra.get_status_display(), "criada_em": compra.criada_em,
    } for compra in Compra.objects.select_related("evento").order_by("-pk")[:100]]
    return JsonResponse({
        "metricas": {**metricas, **pagamentos, "eventos": Evento.objects.count(),
                     "ingressos": Ingresso.objects.count()},
        "compras": compras,
    })


@staff_member_required
@require_POST
def simular(request):
    form = SimulacaoForm(request.POST)
    if form.is_valid():
        solicitacoes = form.cleaned_data["quantidade"]
        compras = simular_demanda(form.cleaned_data["evento"].pk, solicitacoes)
        messages.success(request, f"{len(compras)} de {solicitacoes} reservas aceitas. Veja as filas no RabbitMQ.")
    else:
        messages.error(request, "Selecione um evento aberto e uma quantidade válida.")
    return redirect("painel")
