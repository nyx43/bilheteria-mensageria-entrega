from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4

from django.core.exceptions import ValidationError
from django.db import connections

from .models import Evento
from .services import reservar


def simular_demanda(evento_id, quantidade):
    lote = uuid4().hex[:12]

    def solicitar(indice):
        try:
            return reservar(
                evento_id, f"Cliente de teste {indice}", f"teste-{lote}-{indice}@example.com", 1,
            ).pk
        except (ValidationError, Evento.DoesNotExist):
            return None
        finally:
            connections.close_all()

    with ThreadPoolExecutor(max_workers=min(16, quantidade)) as executor:
        return [pk for pk in executor.map(solicitar, range(1, quantidade + 1)) if pk is not None]
