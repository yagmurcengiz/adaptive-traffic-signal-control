"""event_sink'i test eder: control.commands ve control.applied topic'lerine
bir çift sahte mesaj gönderir. Satır control_events tablosuna düşmelidir.

Kullanım (depo ana klasöründen, sanal ortam aktifken):
    python experiments/test_event_sink.py
"""
import json
import os
import time

from confluent_kafka import Producer
from dotenv import load_dotenv

load_dotenv()

producer = Producer({"bootstrap.servers": "localhost:" + os.getenv("KAFKA_EXTERNAL_PORT", "29092")})
TOPIC_COMMANDS = os.getenv("TOPIC_COMMANDS", "control.commands")
TOPIC_APPLIED = os.getenv("TOPIC_APPLIED", "control.applied")

now = time.time()
trigger_ts = now - 2.0
decision_ts = now - 0.5

command = {
    "run_id": "sink_test", "tls_id": "K1", "old_plan": "A", "new_plan": "B",
    "reason": "test", "trigger_produced_ts": trigger_ts, "decision_ts": decision_ts,
}
applied = {
    "run_id": "sink_test", "tls_id": "K1", "new_plan": "B",
    "sim_time": 360.0, "applied_ts": time.time(), "decision_ts": decision_ts,
}

producer.produce(TOPIC_COMMANDS, json.dumps(command).encode("utf-8"))
producer.flush()
time.sleep(1)
applied["applied_ts"] = time.time()
producer.produce(TOPIC_APPLIED, json.dumps(applied).encode("utf-8"))
producer.flush()
print("Gönderildi. Birkaç saniye sonra control_events tablosunda run_id='sink_test' satırını ara.")