# Resultados dos testes

## Escalabilidade com 1, 2 e 3 workers

Medições realizadas em 9 de dezembro de 2026 com Python 3.12, Django 5.2.20, Celery 5.6.3, PostgreSQL 18.7 e RabbitMQ 4.2.5. Os serviços rodaram como processos locais independentes no mesmo computador. Cada cenário partiu de filas vazias e gerou 10 compras concorrentes, de um ingresso cada, com pagamento aprovado. Cada worker teve concorrência 1 e prefetch 1. O pagamento levou 8 s por tarefa e a emissão, 4 s. Emissão e notificação mantiveram um consumidor cada.

| Workers de pagamento | Compras concluídas | Pico em Ready | Pico em Unacked | Até o último pagamento | Até a última notificação |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | 10/10 | 9 | 1 | 80,53 s | 84,94 s |
| 2 | 10/10 | 8 | 2 | 40,45 s | 49,02 s |
| 3 | 10/10 | 7 | 3 | 32,32 s | 48,96 s |

O relógio começa imediatamente antes da geração de cada lote. Os tempos finais vêm dos registros de pagamento e conclusão no PostgreSQL. Os picos são os máximos das amostras coletadas a cada segundo pela API do RabbitMQ Management.

Com três workers, a etapa de pagamento levou cerca de 60% menos tempo e o pico de mensagens prontas caiu de 9 para 7. O tempo do lote completo ficou perto de 49 s com dois e com três workers. A emissão, com um consumidor de 4 s por tarefa, passou a limitar o ritmo. Foi executado um lote por cenário. A diferença de 0,06 s no tempo completo de dois para três workers é pequena demais para concluir que houve ganho nessa etapa.

Amostras e resultados completos em [1 worker](medicoes/workers-1.json), [2 workers](medicoes/workers-2.json) e [3 workers](medicoes/workers-3.json). Para repetir com Docker, suba o ambiente de [instalação](INSTALACAO_E_ARQUITETURA.md) e execute `bash scripts/benchmark.sh 10`.

## Verificações do projeto

- Oito testes automatizados aprovados no PostgreSQL. A suíte verifica reserva e resposta HTTP 303, fluxo aprovado, recusa, reentrega idempotente, falhas e tentativas, controle de acesso, integridade do CRUD e concorrência pelo último ingresso.
- Chromium validou catálogo, formulário em tela móvel, login administrativo, atualização do painel e exibição dos ingressos.
- `docker compose config --quiet` validou o arquivo, e as referências das três imagens foram confirmadas no registro. A subida via Docker Compose ficou sem execução neste ambiente por falta de um daemon Docker disponível.

## Integração com RabbitMQ e workers reais

| Cenário | Resultado observado |
| --- | --- |
| Compra com o worker de pagamento parado | HTTP 303 em 0,0406 s no teste local. A compra ficou aguardando pagamento e uma mensagem apareceu em Ready. |
| Queda abrupta durante o pagamento | O worker recebeu SIGKILL enquanto havia uma entrega em Unacked. O RabbitMQ retornou a mensagem para Ready. |
| Reinício do worker | A mesma entrega foi processada. A compra terminou com dois ingressos de códigos distintos e uma notificação. |
| Reprocessamento | As três mensagens originais foram republicadas. O pagamento, os dois ingressos e a notificação continuaram únicos. |
| Pagamento recusado | A reserva de uma unidade foi liberada e o estoque voltou de 2 para 3. |
| Falha temporária | O erro da primeira tentativa foi gravado. A nova tentativa foi agendada após 3 s e a compra foi concluída. |
| Compras simultâneas | Dez solicitações disputaram um ingresso. Uma reserva foi aceita e o saldo ficou em zero. |
