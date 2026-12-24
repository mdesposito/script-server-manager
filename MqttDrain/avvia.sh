#!/bin/bash
# Avvia drain_mqtt_queue.py con le credenziali di credenziali.env.
# ATTENZIONE: svuota le code dei client sul broker; resta solo la copia in drained.jsonl.
# Uso: ./avvia.sh                    -> client letti da clienti.txt
#      ./avvia.sh "id1, id2, id3"    -> client passati qui (clienti.txt ignorato)
#      Dopo la lista si possono aggiungere altre opzioni di drain_mqtt_queue.py.
set -euo pipefail
umask 077
cd "$(dirname "$0")"

if [ ! -f credenziali.env ]; then
  echo "Manca credenziali.env in $(pwd)" >&2
  exit 1
fi
if [ ! -x .venv/bin/python ]; then
  echo "Manca l'ambiente Python. Crealo con:" >&2
  echo "  python3 -m venv .venv && .venv/bin/pip install 'paho-mqtt>=2.0,<3'" >&2
  exit 1
fi

set -a
. ./credenziali.env
set +a

for v in MQTT_HOST MQTT_PORT MQTT_USERNAME MQTT_PASSWORD; do
  if [ -z "${!v:-}" ] || [ "${!v}" = "DA_COMPILARE" ]; then
    echo "Compila $v in credenziali.env" >&2
    exit 1
  fi
done

clients=()
while [ $# -gt 0 ] && [ "${1#-}" = "$1" ]; do
  clients+=("$1")
  shift
done
if [ ${#clients[@]} -gt 0 ]; then
  set -- --clients "${clients[@]}" "$@"
fi

# Il Python di python.org non ha certificati radice propri: usa quelli di macOS.
export SSL_CERT_FILE="${SSL_CERT_FILE:-/etc/ssl/cert.pem}"

exec .venv/bin/python drain_mqtt_queue.py \
  --host "$MQTT_HOST" --port "$MQTT_PORT" --tls --dump drained.jsonl "$@"
