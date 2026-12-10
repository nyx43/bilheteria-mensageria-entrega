from uuid import UUID

from django.core.management.base import BaseCommand, CommandError

from config.celery import app
from vendas.models import Compra


class Command(BaseCommand):
    help = "Republica as mensagens originais de uma compra concluída ou recusada."

    def add_arguments(self, parser):
        parser.add_argument("codigo", type=UUID)

    def handle(self, *args, **options):
        compra = Compra.objects.filter(
            codigo=options["codigo"], status__in=[Compra.Status.CONCLUIDO, Compra.Status.PAGAMENTO_RECUSADO],
        ).first()
        if compra is None:
            raise CommandError("Informe o UUID de uma compra concluída ou recusada.")
        mensagens = list(compra.mensagens.filter(processada_em__isnull=False))
        for mensagem in mensagens:
            app.send_task("vendas.processar", args=[mensagem.pk], queue=mensagem.fila)
        self.stdout.write(f"{len(mensagens)} mensagem(ns) republicada(s) para conferir a idempotência.")
