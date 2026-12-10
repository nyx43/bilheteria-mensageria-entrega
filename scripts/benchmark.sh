#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
compras="${1:-10}"
case "$compras" in
  10|50|100) ;;
  *) echo "Use 10, 50 ou 100 solicitações." >&2; exit 2 ;;
esac
destino="${2:-medicoes-$(date +%Y%m%d-%H%M%S)}"
mkdir -p "$destino"
for workers in 1 2 3; do
  docker compose up -d --no-deps --scale "worker-pagamentos=$workers" worker-pagamentos
  docker compose exec -T web python manage.py medir_demanda --workers "$workers" --compras "$compras" \
    > "$destino/workers-$workers.json.tmp"
  mv "$destino/workers-$workers.json.tmp" "$destino/workers-$workers.json"
  docker compose exec -T rabbitmq rabbitmqctl -q list_queues name messages_ready messages_unacknowledged consumers >&2
done
echo "Medições salvas em $destino. Permanecem ativos três workers de pagamentos."
