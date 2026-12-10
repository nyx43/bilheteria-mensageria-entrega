import uuid

from django.db import models
from django.db.models import F, Q
from django.utils import timezone


class Evento(models.Model):
    class Status(models.TextChoices):
        ABERTO = "ABERTO", "Vendas abertas"
        ENCERRADO = "ENCERRADO", "Vendas encerradas"

    nome = models.CharField(max_length=150)
    descricao = models.TextField()
    local = models.CharField(max_length=150)
    data_hora = models.DateTimeField()
    valor_unitario = models.DecimalField(max_digits=9, decimal_places=2)
    total = models.PositiveIntegerField("Quantidade total")
    disponiveis = models.PositiveIntegerField("Ingressos disponíveis")
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.ABERTO)

    class Meta:
        ordering = ["data_hora", "id"]
        constraints = [
            models.CheckConstraint(condition=Q(disponiveis__lte=F("total")), name="estoque_no_limite"),
            models.CheckConstraint(condition=Q(total__gte=1), name="evento_com_ingressos"),
            models.CheckConstraint(condition=Q(valor_unitario__gte=0), name="preco_nao_negativo"),
        ]

    def __str__(self):
        return self.nome


class Compra(models.Model):
    class Status(models.TextChoices):
        AGUARDANDO_PAGAMENTO = "AGUARDANDO_PAGAMENTO", "Aguardando pagamento"
        PROCESSANDO_PAGAMENTO = "PROCESSANDO_PAGAMENTO", "Processando pagamento"
        PAGAMENTO_APROVADO = "PAGAMENTO_APROVADO", "Pagamento aprovado"
        PAGAMENTO_RECUSADO = "PAGAMENTO_RECUSADO", "Pagamento recusado"
        EMITINDO_INGRESSOS = "EMITINDO_INGRESSOS", "Emitindo ingressos"
        AGUARDANDO_NOTIFICACAO = "AGUARDANDO_NOTIFICACAO", "Aguardando notificação"
        CONCLUIDO = "CONCLUIDO", "Compra concluída"
        ERRO = "ERRO", "Falha no processamento"

    class Cenario(models.TextChoices):
        NORMAL = "normal", "Aprovar pagamento"
        RECUSA = "recusa", "Recusar pagamento"
        TEMPORARIA = "temporaria", "Falhar uma vez no pagamento e recuperar"
        PERMANENTE = "permanente", "Esgotar as tentativas de pagamento"

    codigo = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    evento = models.ForeignKey(Evento, on_delete=models.PROTECT)
    nome = models.CharField(max_length=150)
    email = models.EmailField()
    quantidade = models.PositiveIntegerField()
    total = models.DecimalField(max_digits=19, decimal_places=2)
    status = models.CharField(max_length=25, choices=Status.choices, default=Status.AGUARDANDO_PAGAMENTO)
    cenario = models.CharField(max_length=12, choices=Cenario.choices, default=Cenario.NORMAL)
    reserva_liberada = models.BooleanField(default=False)
    criada_em = models.DateTimeField(auto_now_add=True)
    concluida_em = models.DateTimeField(null=True, blank=True)

    class Meta:
        constraints = [models.CheckConstraint(condition=Q(quantidade__gte=1), name="compra_positiva")]

    def __str__(self):
        return str(self.codigo)


class Pagamento(models.Model):
    compra = models.OneToOneField(Compra, on_delete=models.PROTECT, related_name="pagamento")
    aprovado = models.BooleanField()
    processado_em = models.DateTimeField(auto_now_add=True)


class Ingresso(models.Model):
    class Status(models.TextChoices):
        EMITIDO = "EMITIDO", "Emitido"

    codigo = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    compra = models.ForeignKey(Compra, on_delete=models.PROTECT, related_name="ingressos")
    evento = models.ForeignKey(Evento, on_delete=models.PROTECT)
    nome_cliente = models.CharField(max_length=150)
    numero = models.PositiveIntegerField()
    emitido_em = models.DateTimeField(auto_now_add=True)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.EMITIDO)

    class Meta:
        ordering = ["numero"]
        constraints = [models.UniqueConstraint(fields=["compra", "numero"], name="ingresso_unico_por_item")]


class Notificacao(models.Model):
    class Status(models.TextChoices):
        ENVIADA = "ENVIADA", "Enviada (simulação)"

    compra = models.OneToOneField(Compra, on_delete=models.PROTECT, related_name="notificacao")
    destinatario = models.EmailField()
    mensagem = models.TextField()
    enviada_em = models.DateTimeField(auto_now_add=True)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.ENVIADA)


class Mensagem(models.Model):
    """Outbox transacional e histórico de execução das tentativas."""

    class Fila(models.TextChoices):
        PAGAMENTO = "pagamentos", "Pagamento"
        EMISSAO = "ingressos", "Emissão"
        NOTIFICACAO = "notificacoes", "Notificação"

    compra = models.ForeignKey(Compra, on_delete=models.PROTECT, related_name="mensagens")
    fila = models.CharField(max_length=15, choices=Fila.choices)
    tentativa = models.PositiveSmallIntegerField(default=0)
    disponivel_em = models.DateTimeField(default=timezone.now)
    publicada_em = models.DateTimeField(null=True, blank=True)
    processada_em = models.DateTimeField(null=True, blank=True)
    erro = models.TextField(blank=True)

    class Meta:
        constraints = [models.UniqueConstraint(
            fields=["compra", "fila", "tentativa"], name="mensagem_unica_por_tentativa",
        )]
        indexes = [models.Index(fields=["publicada_em", "disponivel_em"], name="mensagens_a_publicar")]
