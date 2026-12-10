import os
from datetime import timedelta
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand
from django.utils import timezone

from vendas.models import Evento


class Command(BaseCommand):
    help = "Cria o usuário administrativo local e, no primeiro uso, três eventos de exemplo."

    def handle(self, *args, **options):
        usuario = get_user_model()
        if not usuario.objects.filter(username="admin").exists():
            usuario.objects.create_superuser(
                "admin", "admin@example.com", os.environ.get("DEMO_ADMIN_PASSWORD", "aula_local"),
            )
        if not Evento.objects.exists():
            agora = timezone.now()
            Evento.objects.bulk_create([
                Evento(
                    nome="Festival Horizonte", descricao="Shows ao ar livre com artistas da região.",
                    local="Parque da Cidade", data_hora=agora + timedelta(days=27),
                    valor_unitario=Decimal("89.00"), total=150, disponiveis=150,
                ),
                Evento(
                    nome="Noite de Jazz", descricao="Uma noite de música instrumental no teatro.",
                    local="Teatro Municipal", data_hora=agora + timedelta(days=40),
                    valor_unitario=Decimal("55.00"), total=60, disponiveis=60,
                ),
                Evento(
                    nome="Último ingresso", descricao="Evento de teste para duas compras simultâneas.",
                    local="Auditório Central", data_hora=agora + timedelta(days=55),
                    valor_unitario=Decimal("20.00"), total=1, disponiveis=1,
                ),
            ])
        self.stdout.write(self.style.SUCCESS("Dados iniciais disponíveis."))
