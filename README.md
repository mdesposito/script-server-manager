# ScriptMario — Indice dei subproject

Ogni subproject è una cartella autonoma con il proprio `credenziali.env` e `avvia.sh`.
Tutti girano su macOS.

## Primi passi per i colleghi

```bash
git clone https://github.com/mdesposito/script-server-manager.git
cd script-server-manager
```

Per ogni subproject che vuoi usare, entra nella cartella, copia il file di esempio e compila le credenziali reali:

```bash
cd <subproject>
cp credenziali.env.example credenziali.env
# apri credenziali.env e sostituisci i segnaposto con i valori reali
```

> `credenziali.env` è escluso da Git: le credenziali non vengono mai committate.

## Indice

1. [MqttDrain](#mqttdrain) — svuota le code MQTT dei client offline

---

## MqttDrain

**Scopo:** svuota la coda messaggi in sospeso dei client MQTT offline (sessioni persistenti MQTTv5).
Per ogni client ID elencato in `clienti.txt` lo script si connette al broker simulando quella identità
(`clean_start=False`), fa drenare tutti i messaggi accodati, li conferma con ACK e li scarica
opzionalmente in `drained.jsonl`. Operazione distruttiva: i messaggi sono persi sul broker dopo il drain.

**Stack:** Python 3, `paho-mqtt >= 2.0`, connessione TLS a HiveMQ Cloud.

### Primo avvio

```bash
cd MqttDrain
python3 -m venv .venv
.venv/bin/pip install "paho-mqtt>=2.0,<3"
```

Compilare `credenziali.env` con le credenziali del broker:

```
MQTT_HOST='<broker>.hivemq.cloud'
MQTT_PORT='8883'
MQTT_USERNAME='<utente>'
MQTT_PASSWORD='<password>'
```

Aggiungere/modificare i client ID in `clienti.txt` (separati da virgola, spazio o a capo).

### Avvio tramite Claude Code

Apri Claude Code nella cartella del progetto e scrivi in chat, ad esempio:

> svuota questi client morato-01b75b36-8bb0-49d8-8578-acbe1ecb10e9, morato-dd76345e-4bca-46fd-bb66-da39c7363a38

Claude estrae gli ID e chiama `avvia.sh` automaticamente.

### Esecuzione

```bash
# Usa i client da clienti.txt
./avvia.sh

# Specifica i client direttamente (clienti.txt ignorato)
./avvia.sh "id1, id2, id3"

# Con opzioni aggiuntive (es. idle timeout ridotto)
./avvia.sh "id1" --idle 5
```

### Opzioni principali di `drain_mqtt_queue.py`

| Opzione | Default | Descrizione |
|---|---|---|
| `--host` | — | Hostname del broker (obbligatorio) |
| `--port` | 8883 | Porta TCP |
| `--tls` | off | Abilita TLS (sempre raccomandato) |
| `--clients "id1,id2"` | — | Lista client inline; prevale su `--clients-file` |
| `--clients-file FILE` | `clienti.txt` | File con la lista dei client |
| `--dump FILE` | — | Salva i messaggi drenati in formato JSONL |
| `--idle N` | 10 s | Secondi senza messaggi prima di chiudere la connessione |
| `--max-seconds N` | 900 s | Tetto massimo per client |
| `--creds FILE.json` | — | Credenziali per-client `{"id": {"username":…,"password":…}}` |

### File generati

| File | Contenuto |
|---|---|
| `drained.jsonl` | Messaggi drenati (un JSON per riga): `client`, `topic`, `qos`, `retain`, `payload_b64`, `ts` |

### Avvertenze

- **Session takeover:** se il client reale si riconnette mentre lo script è attivo, il broker disconnette uno dei due.
- Il drain non elimina la sessione persistente: il client reale può riconnettersi normalmente dopo.
- `avvia.sh` imposta `umask 077` per proteggere i file creati dalla sessione.
