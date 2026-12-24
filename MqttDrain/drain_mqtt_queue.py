#!/usr/bin/env python3
"""
Svuota la coda messaggi dei client MQTT offline (sessioni persistenti).

Per ogni client ID: si connette con lo stesso client ID, sessione NON pulita
(clean_start=False), cosi' il broker consegna i messaggi accodati; li riceve,
li conferma (ACK) e li scarta. Si ferma dopo --idle secondi senza messaggi.

ATTENZIONE: operazione distruttiva. I messaggi consumati vengono persi
(a meno di --dump). Se il client reale si riconnette mentre lo script gira,
il broker disconnette uno dei due (session takeover).

Requisiti: pip install "paho-mqtt>=2.0"

Credenziali (mai nel codice):
  MQTT_USERNAME / MQTT_PASSWORD   -> usate per tutti i client
  oppure --creds file.json        -> {"<clientId>": {"username": "...", "password": "..."}}

Client da svuotare (separati da virgola, spazio o a capo):
  --clients "id1, id2, id3"       -> prevale sul file
  oppure --clients-file file.txt  -> default: clienti.txt accanto allo script

Esempi:
  export MQTT_USERNAME=... MQTT_PASSWORD=...
  python drain_mqtt_queue.py --host broker.example.com --port 8883 --tls \
      --dump drained.jsonl
"""
import argparse
import json
import os
import re
import ssl
import sys
import threading
import time

import paho.mqtt.client as mqtt
from paho.mqtt.packettypes import PacketTypes  # noqa: F401

DEFAULT_CLIENTS_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "clienti.txt")


def parse_clients(text):
    """Estrae i client ID da un testo separato da virgole, spazi o a capo, senza doppioni."""
    ids = list(dict.fromkeys(x for x in re.split(r"[\s,;]+", text) if x))
    bad = [x for x in ids if not re.fullmatch(r"[A-Za-z0-9_.:/-]+", x)]
    if bad:
        raise ValueError(f"client ID non validi: {', '.join(bad)}")
    if not ids:
        raise ValueError("lista client vuota")
    return ids


def drain(client_id, args, creds, dump_fh, dump_lock):
    user = creds.get("username") or os.environ.get("MQTT_USERNAME")
    pwd = creds.get("password") or os.environ.get("MQTT_PASSWORD")

    c = mqtt.Client(
        mqtt.CallbackAPIVersion.VERSION2,
        client_id=client_id,
        protocol=mqtt.MQTTv5,
    )
    if user:
        c.username_pw_set(user, pwd)
    if args.tls:
        c.tls_set(cert_reqs=ssl.CERT_REQUIRED)

    state = {"count": 0, "last": time.time(), "connected": False, "rc": None}

    def on_connect(cl, ud, flags, rc, props=None):
        state["rc"] = rc
        state["connected"] = (rc == 0)
        state["last"] = time.time()
        print(f"[{client_id}] connect rc={rc} session_present={flags.session_present}")

    def on_message(cl, ud, msg):
        state["count"] += 1
        state["last"] = time.time()
        if dump_fh:
            with dump_lock:
                dump_fh.write(json.dumps({
                    "client": client_id,
                    "topic": msg.topic,
                    "qos": msg.qos,
                    "retain": msg.retain,
                    "payload_b64": __import__("base64").b64encode(msg.payload).decode(),
                    "ts": time.time(),
                }) + "\n")
        # ACK automatico di paho al ritorno della callback (QoS1/2)

    c.on_connect = on_connect
    c.on_message = on_message

    try:
        # clean_start=False + session_expiry lungo: riprende la sessione esistente
        props = mqtt.Properties(PacketTypes.CONNECT)
        props.SessionExpiryInterval = args.session_expiry
        c.connect(args.host, args.port, keepalive=30,
                  clean_start=False, properties=props)
    except Exception as e:  # noqa: BLE001
        print(f"[{client_id}] ERRORE connessione: {e}", file=sys.stderr)
        return 0

    c.loop_start()
    start = time.time()
    while True:
        time.sleep(0.5)
        if state["rc"] not in (None, 0):
            print(f"[{client_id}] connessione rifiutata (rc={state['rc']})", file=sys.stderr)
            break
        if time.time() - state["last"] > args.idle:
            break
        if time.time() - start > args.max_seconds:
            print(f"[{client_id}] timeout massimo raggiunto", file=sys.stderr)
            break
    c.disconnect()  # sessione resta persistente (clean_start gia' False)
    c.loop_stop()
    print(f"[{client_id}] svuotati {state['count']} messaggi")
    return state["count"]


def main():
    p = argparse.ArgumentParser(description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--host", required=True)
    p.add_argument("--port", type=int, default=8883)
    p.add_argument("--tls", action="store_true", help="usa TLS (consigliato)")
    p.add_argument("--clients", nargs="+", help="client ID separati da virgola; prevale sul file")
    p.add_argument("--clients-file", default=DEFAULT_CLIENTS_FILE, help="file con la lista dei client")
    p.add_argument("--creds", help="JSON con credenziali per client")
    p.add_argument("--idle", type=float, default=10, help="secondi senza messaggi prima di fermarsi")
    p.add_argument("--max-seconds", type=float, default=900, help="tetto massimo per client")
    p.add_argument("--session-expiry", type=int, default=86400 * 7)
    p.add_argument("--dump", help="salva i messaggi scartati in questo file JSONL")
    args = p.parse_args()

    try:
        if args.clients is not None:
            source, text = "parametro", " ".join(args.clients)
        else:
            source = args.clients_file
            with open(source, encoding="utf-8-sig") as f:
                text = f.read()
        clients = parse_clients(text)
    except (OSError, ValueError) as e:
        p.error(f"lista client: {e}")
    print(f"Client da svuotare ({len(clients)}, da {source}):")
    for cid in clients:
        print(f"  {cid}")

    creds_map = {}
    if args.creds:
        with open(args.creds) as f:
            creds_map = json.load(f)

    dump_fh = open(args.dump, "a") if args.dump else None
    dump_lock = threading.Lock()
    results = {}
    threads = []

    def worker(cid):
        results[cid] = drain(cid, args, creds_map.get(cid, {}), dump_fh, dump_lock)

    for cid in clients:
        t = threading.Thread(target=worker, args=(cid,))
        t.start()
        threads.append(t)
    for t in threads:
        t.join()

    if dump_fh:
        dump_fh.close()
    print("\nRiepilogo:")
    for cid, n in results.items():
        print(f"  {cid}: {n}")
    print(f"Totale: {sum(results.values())}")


if __name__ == "__main__":
    main()
