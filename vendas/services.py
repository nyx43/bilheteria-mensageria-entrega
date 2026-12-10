from decimal import Decimal

from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import F
from django.utils import timezone

from .models import Compra, Evento, Mensagem


@transaction.atomic
def reservar(evento_id, nome, email, quantidade, cenario=Compra.Cenario.NORMAL):
    evento = Evento.objects.select_for_update().get(pk=evento_id)
    if evento.status != Evento.Status.ABERTO or evento.data_hora <= timezone.now():
        raise ValidationError("As vendas deste evento estão encerradas.")
    if quantidade < 1 or quantidade > evento.disponiveis:
        raise ValidationError("A quantidade solicitada não está disponível.")
    evento.disponiveis -= quantidade
    evento.save(update_fields=["disponiveis"])
    compra = Compra.objects.create(
        evento=evento, nome=nome, email=email, quantidade=quantidade,
        total=evento.valor_unitario * Decimal(quantidade), cenario=cenario,
    )
    Mensagem.objects.create(compra=compra, fila=Mensagem.Fila.PAGAMENTO)
    return compra


def liberar_reserva(compra):
    """Executar enquanto a compra estiver bloqueada na transação da etapa."""
    if not compra.reserva_liberada:
        Evento.objects.filter(pk=compra.evento_id).update(disponiveis=F("disponiveis") + compra.quantidade)
        compra.reserva_liberada = True
