import logging
from time import sleep

from django.core.management.base import BaseCommand
from django.db import close_old_connections, transaction
from django.utils import timezone

from config.celery import app
from vendas.models import Mensagem

logger = logging.getLogger(__name__)


def publicar(producer):
    with transaction.atomic():
        mensagem = (
            Mensagem.objects.select_for_update(skip_locked=True)
            .filter(publicada_em__isnull=True, disponivel_em__lte=timezone.now())
            .order_by("disponivel_em", "pk")
            .first()
        )
        if mensagem is None:
            return False
        app.send_task(
            "vendas.processar", args=[mensagem.pk], queue=mensagem.fila,
            task_id=f"mensagem-{mensagem.pk}", producer=producer,
            retry=False, confirm_timeout=5, delivery_mode=2,
        )
        mensagem.publicada_em = timezone.now()
        mensagem.save(update_fields=["publicada_em"])
        return True


class Command(BaseCommand):
    help = "Envia ao RabbitMQ as tarefas gravadas na outbox do PostgreSQL."

    def handle(self, *args, **options):
        while True:
            close_old_connections()
            try:
                with app.connection_for_write() as connection:
                    producer = connection.Producer()
                    while publicar(producer):
                        pass
            except Exception:
                logger.exception("Publicação pendente. Nova tentativa em 2 segundos.")
                sleep(2)
            else:
                sleep(0.25)
