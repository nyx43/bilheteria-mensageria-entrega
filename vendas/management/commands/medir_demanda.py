import base64
import json
from datetime import timedelta
from decimal import Decimal
from time import monotonic, sleep
from urllib.error import URLError
from urllib.request import Request, urlopen

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db.models import Max
from django.utils import timezone

from vendas.demanda import simular_demanda
from vendas.models import Compra, Evento, Mensagem, Pagamento


def filas():
    credenciais = f"{settings.BROKER_USER}:{settings.BROKER_PASSWORD}".encode()
    autenticacao = "Basic " + base64.b64encode(credenciais).decode()
    url = settings.RABBIT_MANAGEMENT_URL + "/api/queues/%2F"
    with urlopen(Request(url, headers={"Authorization": autenticacao}), timeout=5) as resposta:
        return {fila["name"]: fila for fila in json.load(resposta)}


class Command(BaseCommand):
    help = "Mede um lote isolado mantendo os tempos e a concorrência por worker fixos."

    def add_arguments(self, parser):
        parser.add_argument("--workers", type=int, choices=(1, 2, 3), required=True)
        parser.add_argument("--compras", type=int, choices=(10, 50, 100), default=10)

    def handle(self, *args, **opcoes):
        workers = opcoes["workers"]
        quantidade = opcoes["compras"]
        self.aguardar_consumidores(workers)
        evento = Evento.objects.create(
            nome=f"Benchmark {quantidade} compras / {workers} workers", descricao="Lote de teste.",
            local="Laboratório", data_hora=timezone.now() + timedelta(days=1),
            valor_unitario=Decimal("25.00"), total=quantidade, disponiveis=quantidade,
        )
        inicio = timezone.now()
        relogio = monotonic()
        ids = simular_demanda(evento.pk, quantidade)
        if len(ids) != quantidade:
            raise CommandError("O evento de teste não reservou o lote completo.")
        compras = Compra.objects.filter(pk__in=ids)
        pagamentos = Pagamento.objects.filter(compra_id__in=ids)
        historico = []

        while monotonic() - relogio < quantidade * settings.PAGAMENTO_SEGUNDOS + 90:
            fila = filas()[Mensagem.Fila.PAGAMENTO]
            historico.append({
                "segundos": round(monotonic() - relogio, 2),
                "prontas": fila.get("messages_ready", 0),
                "sem_ack": fila.get("messages_unacknowledged", 0),
                "pagamentos_finalizados": pagamentos.count(),
            })
            if compras.filter(status=Compra.Status.CONCLUIDO).count() == quantidade:
                break
            if compras.filter(status=Compra.Status.ERRO).exists():
                raise CommandError("Uma compra falhou durante o teste.")
            sleep(1)
        else:
            raise CommandError("O lote não concluiu no prazo.")

        ultimo_pagamento = pagamentos.aggregate(ultimo=Max("processado_em"))["ultimo"]
        ultima_compra = compras.aggregate(ultima=Max("concluida_em"))["ultima"]
        self.stdout.write(json.dumps({
            "workers_pagamento": workers,
            "compras_concluidas": quantidade,
            "pagamento_simulado_s": settings.PAGAMENTO_SEGUNDOS,
            "emissao_simulada_s": settings.EMISSAO_SEGUNDOS,
            "tempo_pagamentos_s": round((ultimo_pagamento - inicio).total_seconds(), 2),
            "tempo_lote_completo_s": round((ultima_compra - inicio).total_seconds(), 2),
            "pico_prontas": max(amostra["prontas"] for amostra in historico),
            "pico_sem_ack": max(amostra["sem_ack"] for amostra in historico),
            "amostras_fila_pagamentos": historico,
        }, indent=2))

    def aguardar_consumidores(self, workers):
        prazo = monotonic() + 60
        ativos = tuple(Mensagem.Fila.values)
        while monotonic() < prazo:
            try:
                estado = filas()
            except (OSError, URLError):
                sleep(1)
                continue
            if all(
                estado.get(nome, {}).get("consumers", 0) == (
                    workers if nome == Mensagem.Fila.PAGAMENTO else 1
                )
                for nome in ativos
            ):
                if any(estado[nome].get("messages", 0) for nome in ativos) or (
                    Mensagem.objects.filter(processada_em__isnull=True).exists()
                ):
                    raise CommandError("Aguarde todas as tarefas anteriores antes de iniciar a medição.")
                return
            sleep(1)
        raise CommandError("Os consumidores esperados não apareceram no RabbitMQ Management.")
