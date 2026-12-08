"""event_sink: karar ve uygulama olaylarını birleştirip ClickHouse control_events tablosuna yazar.

Girdi:
  control.commands  -> karar servisi (decision_ts, trigger_produced_ts, old_plan, new_plan)
  control.applied   -> SUMO köprüsü (applied_ts)
Çıktı:
  traffic.control_events satırı:
    run_id, tls_id, old_plan, new_plan, trigger_produced_ts, decision_ts, applied_ts

Eşleştirme: aynı run_id ve tls_id içinde decision_ts değeri aynı olan iki mesaj.
applied mesajında decision_ts yoksa, aynı new_plan'a sahip en eski bekleyen komutla eşleşir.
"""
import json
import os
import signal
import sys
import time
from collections import defaultdict

import clickhouse_connect
from confluent_kafka import Consumer

BOOTSTRAP = os.environ["KAFKA_INTERNAL_BOOTSTRAP"]
TOPIC_COMMANDS = os.environ["TOPIC_COMMANDS"]
TOPIC_APPLIED = os.environ["TOPIC_APPLIED"]
GROUP_ID = os.environ.get("EVENT_SINK_GROUP", "event-sink")
PENDING_TTL = float(os.environ.get("EVENT_SINK_PENDING_TTL", "60"))

CH_HOST = os.environ["CLICKHOUSE_HOST"]
CH_PORT = int(os.environ["CLICKHOUSE_HTTP_PORT_INTERNAL"])
CH_USER = os.environ["CLICKHOUSE_USER"]
CH_PASS = os.environ["CLICKHOUSE_PASSWORD"]
CH_DB = os.environ["CLICKHOUSE_DB"]

COLS = ["run_id", "tls_id", "old_plan", "new_plan",
        "trigger_produced_ts", "decision_ts", "applied_ts"]

running = True


def log(msg):
    print(f"[event_sink] {msg}", flush=True)


def stop(*_):
    global running
    running = False


def connect_clickhouse():
    """ClickHouse henüz hazır değilse bekleyerek yeniden dener."""
    while running:
        try:
            client = clickhouse_connect.get_client(
                host=CH_HOST, port=CH_PORT, username=CH_USER,
                password=CH_PASS, database=CH_DB)
            log("ClickHouse bağlantısı kuruldu")
            return client
        except Exception as exc:
            log(f"ClickHouse'a bağlanılamadı, 3 sn sonra tekrar: {exc}")
            time.sleep(3)
    sys.exit(0)


# (run_id, tls_id) -> [(alınma_zamanı, komut_mesajı), ...]
pending = defaultdict(list)


def find_command(applied):
    key = (applied.get("run_id"), applied.get("tls_id"))
    candidates = pending.get(key, [])
    decision_ts = applied.get("decision_ts")
    for i, (_, cmd) in enumerate(candidates):
        if decision_ts is not None:
            if abs(float(cmd["decision_ts"]) - float(decision_ts)) < 1e-3:
                return candidates.pop(i)[1]
        elif cmd.get("new_plan") == applied.get("new_plan"):
            return candidates.pop(i)[1]
    return None


def drop_expired():
    now = time.time()
    for key in list(pending):
        keep = []
        for received, cmd in pending[key]:
            if now - received > PENDING_TTL:
                log(f"UYARI: uygulanmamış komut atıldı: {cmd}")
            else:
                keep.append((received, cmd))
        if keep:
            pending[key] = keep
        else:
            del pending[key]


def main():
    signal.signal(signal.SIGTERM, stop)
    signal.signal(signal.SIGINT, stop)

    client = connect_clickhouse()
    consumer = Consumer({
        "bootstrap.servers": BOOTSTRAP,
        "group.id": GROUP_ID,
        "auto.offset.reset": "earliest",
        "enable.auto.commit": True,
    })
    consumer.subscribe([TOPIC_COMMANDS, TOPIC_APPLIED])
    log(f"dinleniyor: {TOPIC_COMMANDS}, {TOPIC_APPLIED}")

    while running:
        drop_expired()
        msg = consumer.poll(1.0)
        if msg is None:
            continue
        if msg.error():
            log(f"Kafka hatası: {msg.error()}")
            continue
        try:
            data = json.loads(msg.value().decode("utf-8"))
        except (ValueError, UnicodeDecodeError):
            log(f"JSON okunamadı, atlandı: {msg.value()[:100]!r}")
            continue

        try:
            if msg.topic() == TOPIC_COMMANDS:
                key = (data["run_id"], data["tls_id"])
                pending[key].append((time.time(), data))
            elif msg.topic() == TOPIC_APPLIED:
                cmd = find_command(data)
                if cmd is None:
                    log(f"UYARI: eşleşen komut yok: {data}")
                    continue
                row = [
                    cmd["run_id"], cmd["tls_id"],
                    str(cmd.get("old_plan", "")), str(cmd["new_plan"]),
                    float(cmd["trigger_produced_ts"]),
                    float(cmd["decision_ts"]),
                    float(data["applied_ts"]),
                ]
                client.insert("control_events", [row], column_names=COLS)
                latency_ms = (row[6] - row[4]) * 1000
                log(f"{row[0]} {row[1]}: {row[2]} -> {row[3]}  gecikme={latency_ms:.0f} ms")
        except KeyError as exc:
            log(f"UYARI: mesajda eksik alan {exc}, mesaj: {data}")
        except Exception as exc:
            log(f"HATA: {exc}")

    consumer.close()
    log("kapandı")


if __name__ == "__main__":
    main()