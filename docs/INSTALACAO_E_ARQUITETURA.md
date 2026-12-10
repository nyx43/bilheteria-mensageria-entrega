# Bilheteria

Sistema didático de venda de ingressos com Django, PostgreSQL, RabbitMQ e Celery. O comprador recebe o link de acompanhamento assim que a reserva é registrada. Pagamento, emissão e confirmação são processados em segundo plano por consumidores independentes.

## Executar com Docker

A execução exige Docker em funcionamento e o plugin Docker Compose. As portas locais 8000 e 15672 devem estar livres.

```bash
docker compose up -d --build --wait
docker compose ps
```

| Tela | Endereço | Login local |
| --- | --- | --- |
| Eventos e compras | [localhost:8000](http://localhost:8000/) | Acesso público |
| Painel e simulação de demanda | [localhost:8000/painel](http://localhost:8000/painel/) | `admin` / `aula_local` |
| Cadastro e histórico | [localhost:8000/admin](http://localhost:8000/admin/) | `admin` / `aula_local` |
| RabbitMQ Management | [localhost:15672/#/queues](http://localhost:15672/#/queues) | `bilheteria` / `filas_local` |

O serviço `preparar` aplica as migrações e cria o administrador e os eventos de demonstração no primeiro uso. Para definir senhas próprias, copie `.env.example` para `.env` e ajuste os valores antes da primeira subida. O pagamento e a notificação são simulações. As portas publicadas aceitam conexões locais.

```bash
docker compose logs -f publicador worker-pagamentos worker-ingressos worker-notificacoes
docker compose exec web python manage.py test vendas
docker compose down
```

`docker compose down` preserva os dados. O primeiro build precisa de internet. Antes da aula, conclua o build e verifique os dois endereços no computador da apresentação.

## Arquitetura

```mermaid
flowchart LR
    B["Navegador"] <-->|"HTTP e consultas periódicas"| W["Django"]
    W <-->|"Compra + reserva + outbox"| DB[("PostgreSQL")]
    DB -->|"Mensagens pendentes"| P["Publicador"]
    P -->|"AMQP com confirmação"| R["RabbitMQ"]
    R --> QP["pagamentos"]
    R --> QI["ingressos"]
    R --> QN["notificacoes"]
    QP --> WP["Celery · pagamento"]
    QI --> WI["Celery · emissão"]
    QN --> WN["Celery · notificação"]
    WP --> DB
    WI --> DB
    WN --> DB
    R --> M["RabbitMQ Management"]
```

| Fila | Worker no Compose | O que grava |
| --- | --- | --- |
| `pagamentos` | `worker-pagamentos` | Resultado do pagamento, em 8 s por padrão. Se aprovado, agenda emissão. Se recusado, libera a reserva. |
| `ingressos` | `worker-ingressos` | Um ingresso por unidade comprada, em 4 s por padrão, e a tarefa de confirmação. |
| `notificacoes` | `worker-notificacoes` | Confirmação simulada com destinatário, mensagem, data e status. Conclui a compra. |

### Fluxo de mensageria

```mermaid
sequenceDiagram
    actor Cliente
    participant Web as Django
    participant DB as PostgreSQL
    participant Pub as Publicador da outbox
    participant MQ as RabbitMQ
    participant P as Worker de pagamentos
    participant I as Worker de ingressos
    participant N as Worker de notificações
    Cliente->>Web: POST da compra
    Web->>DB: Reserva, compra e tarefa na mesma transação
    Web-->>Cliente: HTTP 303 para acompanhar a compra
    DB->>Pub: Registros disponíveis na outbox
    Pub->>MQ: Publicação persistente em pagamentos
    MQ->>P: Entrega sem ACK inicial
    alt Pagamento recusado
        P->>DB: Grava recusa e devolve estoque
        P-->>MQ: ACK depois do commit
    else Pagamento aprovado
        P->>DB: Grava aprovação e tarefa de emissão
        P-->>MQ: ACK depois do commit
        Pub->>MQ: Publica em ingressos
        MQ->>I: Entrega a tarefa
        I->>DB: Emite ingressos e agenda notificação
        I-->>MQ: ACK depois do commit
        Pub->>MQ: Publica em notificacoes
        MQ->>N: Entrega a tarefa
        N->>DB: Grava notificação e conclui compra
        N-->>MQ: ACK depois do commit
    end
    Cliente->>Web: Consulta periódica de estado e ingressos
```

O PostgreSQL bloqueia a linha do evento com `SELECT … FOR UPDATE` durante a reserva. A edição do estoque mantém as unidades já comprometidas e a exclusão é bloqueada quando há compra vinculada. As alterações de cada etapa ocorrem sob bloqueio da compra. Restrições de unicidade impedem múltiplos pagamentos, notificações e ingressos para a mesma unidade da compra.

A outbox guarda a tarefa na mesma transação da etapa que a criou. O publicador marca a mensagem depois da confirmação do RabbitMQ. Se ele interromper entre a publicação e a gravação dessa confirmação, pode publicar de novo. Cada consumidor verifica a tentativa sob bloqueio antes de produzir efeitos. Se o worker cair com uma entrega sem ACK, o RabbitMQ pode entregar a mesma mensagem novamente. O histórico e as chaves de unicidade tornam esse reprocessamento idempotente.

Quando uma tarefa encontra uma falha e consegue registrar o erro no banco, a outbox agenda até três novas tentativas, após 3, 6 e 9 segundos. O worker confirma a entrega atual depois de gravar essa decisão. Na falha definitiva, a compra passa para `ERRO`. Se o pagamento falhar antes de produzir resultado, o sistema devolve a reserva. Se uma etapa posterior ao pagamento falhar definitivamente, a compra continua registrada para análise administrativa. Com o banco indisponível durante o registro do erro, a entrega é rejeitada com reenvio até ser possível persistir o estado.

### Estados persistidos

`AGUARDANDO_PAGAMENTO` → `PROCESSANDO_PAGAMENTO` → `PAGAMENTO_APROVADO` → `EMITINDO_INGRESSOS` → `AGUARDANDO_NOTIFICACAO` → `CONCLUIDO`. As saídas alternativas são `PAGAMENTO_RECUSADO` e `ERRO`. O navegador consulta o estado a cada 750 ms e o painel atualiza os indicadores a cada 1,5 s.

## Escalar e medir

```bash
docker compose up -d --no-deps --scale worker-pagamentos=3 worker-pagamentos
bash scripts/benchmark.sh 10
```

O roteiro automatizado mede lotes equivalentes com um, dois e três workers de pagamento e grava as amostras de fila e os resultados em JSON. Também aceita lotes de 50 ou 100. Deixe a aplicação sem outras compras sendo processadas durante a medição. O painel gera demanda de 10, 50 ou 100 compras de um ingresso, passando pelo mesmo serviço de reserva que atende o formulário público.

- [Resultados medidos](RESULTADOS.md)
- [Roteiro de apresentação](APRESENTACAO.md)
- [PDF para a apresentação com consulta rápida](Roteiro_de_apresentacao.pdf)
