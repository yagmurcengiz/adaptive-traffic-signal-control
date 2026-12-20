import json
import os
import time
import yaml
from confluent_kafka import Consumer, Producer


def load_yaml(path):
    with open(path, "r", encoding="utf-8") as f:
        return yaml.safe_load(f)


def classify_level(avg_queue, avg_waiting, levels):
    high = levels["high"]
    low = levels["low"]
    if avg_queue >= high["min_queue"] or avg_waiting >= high["min_waiting_sec"]:
        return "high", "B", "high_congestion_3_windows"
    if avg_queue > low["max_queue"] or avg_waiting > low["max_waiting_sec"]:
        return "medium", "C", "medium_congestion_3_windows"
    return "low", "A", "normal_traffic_3_windows"


def main():
    bootstrap = os.getenv("KAFKA_INTERNAL_BOOTSTRAP") or "kafka:9092"
    topic_metrics = os.getenv("TOPIC_METRICS") or "traffic.metrics"
    topic_commands = os.getenv("TOPIC_COMMANDS") or "control.commands"
    sim_pace = float(os.getenv("SIM_PACE") or "0.2")
    max_metric_age_sec = float(os.getenv("MAX_METRIC_AGE_SEC") or "60")

    thresholds = load_yaml("/app/config/thresholds.yaml")
    req_windows = int(thresholds.get("consecutive_windows", 3))
    min_interval_sim = float(thresholds.get("min_control_interval_sec", 30))
    cooldown_wall_sec = min_interval_sim * sim_pace
    levels = thresholds["levels"]

    print(
        f"[decision_service] Baglaniyor -> broker={bootstrap}, topic={topic_metrics}, "
        f"max_age={max_metric_age_sec}s, cooldown={cooldown_wall_sec}s ({min_interval_sim} sim s)"
    )
    consumer = Consumer(
        {
            "bootstrap.servers": bootstrap,
            "group.id": f"decision-service-{int(time.time())}",
            "auto.offset.reset": "latest",
        }
    )
    producer = Producer({"bootstrap.servers": bootstrap})
    consumer.subscribe([topic_metrics])

    states = {}
    active_run_id = None
    active_run_ts = 0.0
    msg_count = 0

    while True:
        msg = consumer.poll(0.5)
        if msg is None:
            continue
        if msg.error():
            print(f"[decision_service] Kafka hata: {msg.error()}")
            continue

        try:
            data = json.loads(msg.value().decode("utf-8"))
        except Exception as exc:
            print(f"[decision_service] JSON hatasi: {exc}")
            continue

        now_ts = time.time()
        produced_ts = float(data.get("max_produced_ts") or 0.0)
        if produced_ts > 0.0 and (now_ts - produced_ts) > max_metric_age_sec:
            continue

        run_id = data.get("run_id")
        tls_id = data.get("tls_id")
        if not run_id or not tls_id:
            continue

        if active_run_id is None or run_id == active_run_id:
            active_run_id = run_id
            active_run_ts = max(active_run_ts, produced_ts or now_ts)
        elif (produced_ts or now_ts) >= active_run_ts:
            print(f"[decision_service] Aktif kosu degisti: {active_run_id} -> {run_id}")
            active_run_id = run_id
            active_run_ts = produced_ts or now_ts
        else:
            continue

        msg_count += 1
        if msg_count % 5 == 1:
            print(
                f"[decision_service] Metrik alindi: run={run_id} "
                f"ctrl={data.get('controller')} tls={tls_id} "
                f"q={data.get('avg_queue')} w={data.get('avg_waiting')}"
            )

        if data.get("controller") != "adaptive":
            continue

        window_end = str(data.get("window_end", ""))
        key = (run_id, tls_id)
        st = states.setdefault(
            key,
            {
                "current_plan": "A",
                "last_window_end": "",
                "candidate_plan": "A",
                "candidate_reason": "",
                "streak": 0,
                "last_switch_ts": 0.0,
            },
        )

        if window_end and window_end <= st["last_window_end"]:
            continue
        st["last_window_end"] = window_end

        avg_queue = float(data.get("avg_queue", 0.0))
        avg_waiting = float(data.get("avg_waiting", 0.0))
        _, target_plan, reason = classify_level(avg_queue, avg_waiting, levels)

        if target_plan == st["candidate_plan"]:
            st["streak"] += 1
        else:
            st["candidate_plan"] = target_plan
            st["candidate_reason"] = reason
            st["streak"] = 1

        if (
            st["streak"] >= req_windows
            and target_plan != st["current_plan"]
            and (now_ts - st["last_switch_ts"]) >= cooldown_wall_sec
        ):
            cmd = {
                "run_id": run_id,
                "tls_id": tls_id,
                "old_plan": st["current_plan"],
                "new_plan": target_plan,
                "reason": reason,
                "trigger_produced_ts": produced_ts or now_ts,
                "decision_ts": now_ts,
            }
            producer.produce(
                topic_commands,
                key=tls_id.encode("utf-8"),
                value=json.dumps(cmd).encode("utf-8"),
            )
            producer.flush()
            print(
                f"[decision_service] KARAR VERILDI: {run_id} | {tls_id}: "
                f"{st['current_plan']} -> {target_plan} ({reason})"
            )
            st["current_plan"] = target_plan
            st["last_switch_ts"] = now_ts
            st["streak"] = 0


if __name__ == "__main__":
    main()
