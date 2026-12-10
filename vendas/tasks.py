import logging
from datetime import timedelta
from time import sleep

from celery import shared_task
from celery.exceptions import Reject
from django.conf import settings
from django.db import DatabaseError, transaction
from django.utils import timezone

from .models import Compra, Ingresso, Mensagem, Notificacao, Pagamento
from .services import liberar_reserva

logger = logging.getLogger(__name__)
Status = Compra.Status
Fila = Mensagem.Fila
ATIVAS = {
    Fila.PAGAMENTO: (Status.AGUARDANDO_PAGAMENTO, Status.PROCESSANDO_PAGAMENTO),
    Fila.EMISSAO: (Status.PAGAMENTO_APROVADO, Status.EMITINDO_INGRESSOS),
    Fila.NOTIFICACAO: (Status.AGUARDANDO_NOTIFICACAO,),
}
EM_ANDAMENTO = {
    Fila.PAGAMENTO: Status.PROCESSANDO_PAGAMENTO,
    Fila.EMISSAO: Status.EMITINDO_INGRESSOS,
}
ATRASOS = (3, 6, 9)


@shared_task(name="vendas.processar")
def processar(mensagem_id):
    """ACK tardio. Uma tentativa já aplicada é ignorada se for entregue de novo."""
    try:
        if iniciar(mensagem_id):
            executar(mensagem_id)
    except Exception as erro:
        registrar_ou_reentregar(mensagem_id, erro)


def registrar_ou_reentregar(mensagem_id, erro):
    logger.exception("Falha na mensagem %s", mensagem_id)
    try:
        registrar_falha(mensagem_id, erro)
    except DatabaseError as banco_indisponivel:
        # Sem persistir uma nova tentativa, a entrega atual ainda precisa ser recuperada.
        sleep(3)
        raise Reject(str(banco_indisponivel), requeue=True) from banco_indisponivel


def bloquear(mensagem_id):
    compra_id = Mensagem.objects.values_list("compra_id", flat=True).filter(pk=mensagem_id).first()
    if compra_id is None:
        return None, None
    compra = Compra.objects.select_for_update().get(pk=compra_id)
    mensagem = Mensagem.objects.select_for_update().get(pk=mensagem_id)
    if mensagem.processada_em or compra.status not in ATIVAS[mensagem.fila]:
        return None, None
    return compra, mensagem


@transaction.atomic
def iniciar(mensagem_id):
    compra, mensagem = bloquear(mensagem_id)
    if mensagem is None:
        return False
    status = EM_ANDAMENTO.get(mensagem.fila)
    if status and compra.status != status:
        compra.status = status
        compra.save(update_fields=["status"])
    return True


@transaction.atomic
def executar(mensagem_id):
    compra, mensagem = bloquear(mensagem_id)
    if mensagem is None:
        return
    if mensagem.fila == Fila.PAGAMENTO:
        processar_pagamento(compra, mensagem.tentativa)
    elif mensagem.fila == Fila.EMISSAO:
        emitir(compra)
    else:
        notificar(compra)
    compra.save(update_fields=["status", "reserva_liberada", "concluida_em"])
    mensagem.processada_em = timezone.now()
    mensagem.save(update_fields=["processada_em"])
    logger.info("Compra %s, fila %s, status %s", compra.codigo, mensagem.fila, compra.status)


def processar_pagamento(compra, tentativa):
    if compra.cenario == Compra.Cenario.PERMANENTE or (
        compra.cenario == Compra.Cenario.TEMPORARIA and tentativa == 0
    ):
        raise RuntimeError("Falha controlada no simulador de pagamento.")
    sleep(settings.PAGAMENTO_SEGUNDOS)
    aprovado = compra.cenario != Compra.Cenario.RECUSA
    Pagamento.objects.create(compra=compra, aprovado=aprovado)
    if aprovado:
        compra.status = Status.PAGAMENTO_APROVADO
        Mensagem.objects.create(compra=compra, fila=Fila.EMISSAO)
    else:
        liberar_reserva(compra)
        compra.status = Status.PAGAMENTO_RECUSADO


def emitir(compra):
    sleep(settings.EMISSAO_SEGUNDOS)
    Ingresso.objects.bulk_create([
        Ingresso(compra=compra, evento_id=compra.evento_id, nome_cliente=compra.nome, numero=numero)
        for numero in range(1, compra.quantidade + 1)
    ], batch_size=1000)
    compra.status = Status.AGUARDANDO_NOTIFICACAO
    Mensagem.objects.create(compra=compra, fila=Fila.NOTIFICACAO)


def notificar(compra):
    Notificacao.objects.create(
        compra=compra, destinatario=compra.email,
        mensagem=f"{compra.nome}, sua compra de {compra.quantidade} ingresso(s) está confirmada.",
    )
    compra.status = Status.CONCLUIDO
    compra.concluida_em = timezone.now()


@transaction.atomic
def registrar_falha(mensagem_id, erro):
    compra, mensagem = bloquear(mensagem_id)
    if mensagem is None:
        return
    mensagem.erro = f"{type(erro).__name__}: {erro}"[:2000]
    mensagem.processada_em = timezone.now()
    mensagem.save(update_fields=["erro", "processada_em"])
    if mensagem.tentativa < len(ATRASOS):
        espera = ATRASOS[mensagem.tentativa]
        Mensagem.objects.create(
            compra=compra, fila=mensagem.fila, tentativa=mensagem.tentativa + 1,
            disponivel_em=timezone.now() + timedelta(seconds=espera),
        )
        logger.warning("Nova tentativa em %ss para a compra %s", espera, compra.codigo)
        return
    if mensagem.fila == Fila.PAGAMENTO:
        liberar_reserva(compra)
    compra.status = Status.ERRO
    compra.save(update_fields=["status", "reserva_liberada"])
