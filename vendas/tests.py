from datetime import timedelta
from decimal import Decimal
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.test import TestCase, TransactionTestCase
from django.urls import reverse
from django.utils import timezone

from .demanda import simular_demanda
from .models import Compra, Evento, Mensagem, Pagamento
from .services import reservar
from .tasks import processar


def evento(disponiveis=5):
    return Evento.objects.create(
        nome="Evento de teste", descricao="Descrição", local="Auditório",
        data_hora=timezone.now() + timedelta(days=1), valor_unitario=Decimal("10.50"),
        total=disponiveis, disponiveis=disponiveis,
    )


@patch("vendas.tasks.sleep", return_value=None)
class FluxoTest(TestCase):
    def setUp(self):
        self.evento = evento()

    def reservar(self, cenario=Compra.Cenario.NORMAL):
        return reservar(self.evento.pk, "Pessoa Teste", "teste@example.com", 2, cenario)

    def processar(self, compra, fila, tentativa=0):
        mensagem = compra.mensagens.get(fila=fila, tentativa=tentativa)
        processar.run(mensagem.pk)
        processar.run(mensagem.pk)  # entrega duplicada
        compra.refresh_from_db()
        return mensagem

    def test_compra_http_registra_outbox_sem_publicar(self, _sleep):
        with patch("config.celery.app.send_task") as publicar:
            resposta = self.client.post(reverse("comprar", args=[self.evento.pk]), {
                "nome": "Pessoa Teste", "email": "teste@example.com", "quantidade": 2, "cenario": "normal",
            })
        compra = Compra.objects.get()
        self.assertEqual(resposta.status_code, 303)
        self.assertEqual(resposta["Location"], reverse("acompanhar", args=[compra.codigo]))
        self.assertFalse(publicar.called)
        self.assertEqual(compra.mensagens.get().fila, Mensagem.Fila.PAGAMENTO)
        self.assertEqual(compra.total, Decimal("21.00"))

    def test_aprovacao_emissao_e_notificacao_com_reentrega(self, _sleep):
        compra = self.reservar()
        self.processar(compra, Mensagem.Fila.PAGAMENTO)
        self.assertEqual(compra.status, Compra.Status.PAGAMENTO_APROVADO)
        self.processar(compra, Mensagem.Fila.EMISSAO)
        self.assertEqual(compra.status, Compra.Status.AGUARDANDO_NOTIFICACAO)
        estado = self.client.get(reverse("estado", args=[compra.codigo])).json()
        self.assertEqual(len(estado["ingressos"]), 2)
        self.processar(compra, Mensagem.Fila.NOTIFICACAO)
        self.assertEqual(compra.status, Compra.Status.CONCLUIDO)
        self.assertEqual(Pagamento.objects.filter(compra=compra).count(), 1)
        self.assertEqual(compra.ingressos.count(), 2)
        self.assertEqual(compra.notificacao.destinatario, compra.email)

    def test_recusa_devolve_estoque_uma_vez(self, _sleep):
        compra = self.reservar(Compra.Cenario.RECUSA)
        self.processar(compra, Mensagem.Fila.PAGAMENTO)
        self.evento.refresh_from_db()
        self.assertEqual(self.evento.disponiveis, 5)
        self.assertEqual(compra.status, Compra.Status.PAGAMENTO_RECUSADO)
        self.assertEqual(compra.mensagens.count(), 1)
        self.assertFalse(compra.pagamento.aprovado)

    def test_falha_temporaria_registra_erro_e_agenda_tentativa(self, _sleep):
        compra = self.reservar(Compra.Cenario.TEMPORARIA)
        mensagem = self.processar(compra, Mensagem.Fila.PAGAMENTO)
        mensagem.refresh_from_db()
        retry = compra.mensagens.get(tentativa=1)
        self.assertGreater(retry.disponivel_em, mensagem.processada_em)
        self.assertIn("Falha controlada", mensagem.erro)
        self.processar(compra, Mensagem.Fila.PAGAMENTO, 1)
        self.assertEqual(compra.status, Compra.Status.PAGAMENTO_APROVADO)

    def test_limita_a_tres_novas_tentativas(self, _sleep):
        compra = self.reservar(Compra.Cenario.PERMANENTE)
        for tentativa in range(4):
            self.processar(compra, Mensagem.Fila.PAGAMENTO, tentativa)
        self.assertEqual(compra.mensagens.count(), 4)
        self.assertEqual(compra.status, Compra.Status.ERRO)
        self.assertTrue(compra.reserva_liberada)

    def test_painel_requer_staff(self, _sleep):
        url = reverse("dados_painel")
        self.assertEqual(self.client.get(url).status_code, 302)
        usuario = get_user_model().objects.create_user("equipe", is_staff=True)
        self.client.force_login(usuario)
        self.assertEqual(self.client.get(url).json()["metricas"]["eventos"], 1)

    def test_admin_preserva_reservas_ao_editar_estoque(self, _sleep):
        self.reservar()
        self.client.force_login(get_user_model().objects.create_superuser("admin"))
        url = reverse("admin:vendas_evento_change", args=[self.evento.pk])
        dados = {
            "nome": self.evento.nome, "descricao": "Atualizada", "local": "Auditório",
            "data_hora_0": "2050-12-01", "data_hora_1": "20:00:00", "valor_unitario": "10.50",
            "total": "8", "status": Evento.Status.ABERTO,
        }
        self.assertEqual(self.client.post(url, dados).status_code, 302)
        self.evento.refresh_from_db()
        self.assertEqual((self.evento.total, self.evento.disponiveis), (8, 6))
        dados["total"] = "1"
        self.assertContains(self.client.post(url, dados), "cubra as reservas existentes")
        exclusao = reverse("admin:vendas_evento_delete", args=[self.evento.pk])
        self.assertEqual(self.client.post(exclusao, {"post": "yes"}).status_code, 200)
        self.assertTrue(Evento.objects.filter(pk=self.evento.pk).exists())


class ConcorrenciaTest(TransactionTestCase):
    def test_dez_reservas_concorrem_pelo_ultimo_ingresso(self):
        ultimo = evento(1)
        ids = simular_demanda(ultimo.pk, 10)
        ultimo.refresh_from_db()
        self.assertEqual(len(ids), 1)
        self.assertEqual(ultimo.disponiveis, 0)
        self.assertEqual(Mensagem.objects.filter(compra__evento=ultimo).count(), 1)
