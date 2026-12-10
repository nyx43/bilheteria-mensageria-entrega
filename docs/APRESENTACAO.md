# Bilheteria · Mapa do código para a apresentação

## Por onde começar

Abra estes três pontos para explicar a compra em cerca de 30 segundos.

### 1. O cliente envia a compra

vendas/views.py:28 · comprar

O Django valida o formulário, chama reservar e responde com um redirecionamento HTTP 303 para a página de acompanhamento. O pagamento pode continuar na fila.

### 2. A aplicação reserva os ingressos

vendas/services.py:12 · reservar

O PostgreSQL bloqueia o evento. A função confere o saldo, desconta a quantidade e grava juntos a compra e o pedido de processamento do pagamento.

### 3. A mensagem chega ao RabbitMQ

vendas/management/commands/publicar.py:24 · app.send_task

O publicador envia o ID da mensagem à fila indicada. Daqui em diante, um worker processa o pagamento, outro emite os ingressos e outro registra a confirmação.

### Se ele perguntar onde estão as filas

config/settings.py:63 · CELERY_TASK_QUEUES

Os três nomes aparecem juntos. Cada fila é durável. Em compose.yaml, linhas 85, 90 e 95, a opção -Q liga cada worker à sua fila.

### Como encontrar qualquer trecho durante a arguição

Exemplo no VS Code: vendas/services.py:13

Pressione Ctrl+P, digite o caminho com dois-pontos e o número da linha e pressione Enter. No arquivo já aberto, Ctrl+G leva direto à linha.

### Onde procurar as próximas respostas

Pág. 2 · filas e falhas     |     Pág. 3 · dados e testes     |     Pág. 4 · símbolos

Para iniciar a aplicação: docker compose up -d --build --wait. Abra localhost:8000 para comprar e localhost:15672 para observar as filas.

## Mensageria e falhas

Se o professor pedir a lógica do sistema, acompanhe a tarefa por estes pontos.

### Quem recebe a tarefa?

vendas/tasks.py:29 · @shared_task / processar

O decorador registra a função no Celery com o nome vendas.processar. O worker recebe o ID, verifica a etapa e chama executar (linha 73).

### Onde o pagamento aprova ou recusa?

vendas/tasks.py:89 · processar_pagamento

Grava o resultado. Na aprovação cria uma mensagem de emissão. Na recusa chama liberar_reserva, em vendas/services.py:28, e encerra esse fluxo.

### Onde são criados os ingressos e a confirmação?

vendas/tasks.py:105 · emitir   |   vendas/tasks.py:115 · notificar

emitir cria um ingresso por unidade e agenda a notificação. notificar registra o envio simulado e marca a compra como concluída. Os tempos padrão de 8 s e 4 s estão em config/settings.py:76.

### Se o RabbitMQ ficar fora do ar, o que acontece?

vendas/services.py:24 · Mensagem.objects.create

A tarefa pendente fica gravada junto com a compra. O publicador procura as pendências em vendas/management/commands/publicar.py:18 e registra a publicação na linha 29, após a confirmação do broker.

### Se o worker cair, quem recupera a entrega?

config/settings.py:68 · ACKS_LATE   |   linha 69 · REJECT_ON_WORKER_LOST

O ACK confirma o processamento. Com ACK tardio, a queda pode deixar uma entrega sem confirmação e o RabbitMQ pode entregá-la novamente.

### Como evita cobrar ou emitir duas vezes?

vendas/tasks.py:49 · bloquear   |   linha 73 · executar

Bloqueia a compra e verifica se a mensagem já foi processada e se a etapa ainda é válida. A etapa e a marca de processamento são gravadas na mesma transação.

### Onde estão o erro controlado e as tentativas?

vendas/tasks.py:89 · processar_pagamento   |   linha 125 · registrar_falha

O cenário escolhido pode provocar erro no pagamento. A falha é registrada e outra mensagem é agendada após 3, 6 ou 9 s. Esgotadas as tentativas, a compra passa a ERRO.

## Dados, interface e demonstração

Use a pergunta como índice. Os números apontam para a versão do projeto no ZIP.

### Quais tabelas representam a venda?

vendas/models.py:8 · Evento   |   linha 34 · Compra

Pagamento começa na linha 70, Ingresso na 76, Notificacao na 93 e Mensagem na 104. Compra guarda o estado e o vínculo com o evento. Mensagem guarda fila, tentativa e datas.

### Onde impede vender o último ingresso duas vezes?

vendas/services.py:13 · select_for_update

A segunda compra espera pelo bloqueio do evento. Depois lê o saldo atualizado. A linha 16 rejeita o pedido se faltar estoque. O teste de dez compradores para um ingresso está em vendas/tests.py:119.

### Onde estão o formulário e a edição de eventos?

vendas/forms.py:6 · CompraForm   |   vendas/admin.py:22 · EventoAdmin

O formulário declara nome, e-mail, quantidade e cenário. Na administração, clean_total (linha 13) verifica o total; save_model (linha 40) recalcula a disponibilidade preservando as reservas.

### Como a página atualiza sozinha?

vendas/views.py:55 · estado   |   static/bilheteria.js:27 · consultar

O endpoint devolve JSON. O navegador consulta o andamento, exibe os ingressos e interrompe as consultas quando chega ao estado final. O painel usa os indicadores de vendas/views.py:78.

### Como gera várias compras ao mesmo tempo?

vendas/views.py:102 · simular   |   vendas/demanda.py:11 · simular_demanda

O painel aceita lotes de 10, 50 ou 100. Um grupo de threads faz solicitações concorrentes passando pela mesma função reservar da compra individual.

### Onde está o teste com mais workers?

scripts/benchmark.sh:11 · for workers in 1 2 3

O script muda o número de workers de pagamento. vendas/management/commands/medir_demanda.py:33 mede o lote. Em docs/RESULTADOS.md estão os tempos de pagamento: 80,53 s, 40,45 s e 32,32 s para 10 compras.

### Onde abre cada serviço? Como provo a reentrega?

compose.yaml:25 · db   |   linha 40 · rabbitmq   |   linha 69 · web

O publicador começa na linha 79 e os workers nas linhas 83, 88 e 93. Para republicar uma compra concluída ou recusada, veja vendas/management/commands/reentregar_demo.py:15.

## Se ele apontar para um símbolo

Leia o trecho e diga o efeito dele naquela linha.

### “Para que servem os dois pontos em /..?”

scripts/benchmark.sh:3 · cd "$(dirname "$0")/.."

São dois pontos finais consecutivos. $0 identifica o script, dirname extrai a pasta e $(...) usa o resultado do comando. A barra separa o caminho e .. sobe de scripts para a raiz do projeto.

### “E essa barra na rota? Por que a função está sem ()?”

config/urls.py:11 · eventos/<int:evento_id>/comprar/

Em /eventos/7/comprar/, a barra separa segmentos e <int:evento_id> captura o 7 como inteiro. views.comprar passa a função para o Django chamar quando chegar a requisição.

### “O que esse ponto de interrogação faz?”

static/bilheteria.js:38 · status === "EMITIDO" ? "Emitido" : status

=== compara valor e tipo. Se a comparação der verdadeiro, o ? escolhe “Emitido”; após os dois-pontos vem a alternativa. Isso só muda o texto exibido.

### “O que fazem @, = e pk nessa reserva?”

vendas/services.py:11 · @transaction.atomic   |   linha 13 · get(pk=evento_id)

@ aplica o decorador que envolve a reserva em uma transação. Em evento = ..., o sinal atribui o resultado. Dentro de get(...), pk= passa um argumento pelo nome. pk é a chave primária.

### “Por que > e não >=? O que muda com -=?”

vendas/services.py:16 · quantidade > evento.disponiveis

Se há dois ingressos, pedir dois deve funcionar. Usar >= rejeitaria essa compra. Na linha 18, -= subtrai do saldo em memória. Na linha 19, save grava o novo saldo no banco.

### “O que significam ** e os dois sublinhados?”

vendas/views.py:33 · **form.cleaned_data

** distribui os campos validados como argumentos nomeados de reservar. Já em publicar.py, linha 18, publicada_em__isnull=True seleciona mensagens cuja data de publicação está vazia.

### “O que fazem -Q, -c, -d e --scale?”

compose.yaml:85 · comando Celery   |   scripts/benchmark.sh:12 · Compose

No Celery, -Q pagamentos escolhe a fila e -c 1 limita a concorrência a uma tarefa por vez naquele worker. No Compose, -d roda em segundo plano e --scale altera o número de contêineres do serviço.
