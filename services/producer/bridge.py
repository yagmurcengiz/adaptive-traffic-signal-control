import json
import os
import queue
import threading
import time
import yaml
import traci
from confluent_kafka import Consumer, Producer


def load_yaml(path):
    with open(path, "r", encoding="utf-8") as f:
        return yaml.safe_load(f)


def start_command_listener(bootstrap, topic_commands, run_id, cmd_queue):
    conf = {
        "bootstrap.servers": bootstrap,
        "group.id": f"sumo-bridge-{run_id}-{int(time.time())}",
        "auto.offset.reset": "latest",
    }
    consumer = Consumer(conf)
    consumer.subscribe([topic_commands])
    while True:
        msg = consumer.poll(0.2)
        if msg is None or msg.error():
            continue
        try:
            data = json.loads(msg.value().decode("utf-8"))
            if data.get("run_id") == run_id:
                cmd_queue.put(data)
        except Exception as exc:
            print(f"[sumo_bridge] Komut okuma hatasi: {exc}")


def main():
    bootstrap = os.getenv("KAFKA_INTERNAL_BOOTSTRAP", "kafka:9092")
    topic_raw = os.getenv("TOPIC_RAW", "traffic.raw")
    topic_commands = os.getenv("TOPIC_COMMANDS", "control.commands")
    topic_applied = os.getenv("TOPIC_APPLIED", "control.applied")
    topic_run_events = os.getenv("TOPIC_RUN_EVENTS", "run.events")

    scenario = os.getenv("SCENARIO", "S1")
    controller = os.getenv("CONTROLLER", "fixed")
    seed = int(os.getenv("SEED", "11"))
    sample_every = int(os.getenv("SAMPLE_EVERY_STEPS", "1"))
    sim_pace = float(os.getenv("SIM_PACE", "0.2"))

    scenarios_cfg = load_yaml("/app/config/scenarios.yaml")
    duration = int(scenarios_cfg.get("run_duration_sec", 1800))
    intersections = scenarios_cfg["intersections"]
    route_file = scenarios_cfg["scenarios"][scenario]["route_file"]
    seed_route_file = route_file.replace(".rou.xml", f"_seed{seed}.rou.xml")
    if os.path.exists(f"/app/{seed_route_file}"):
        route_file = seed_route_file

    run_id = f"{scenario}_{controller}_seed{seed}"
    producer = Producer({"bootstrap.servers": bootstrap})

    def send_json(topic, payload, key=None):
        producer.produce(
            topic,
            key=key.encode("utf-8") if key else None,
            value=json.dumps(payload).encode("utf-8"),
        )

    cmd_queue = queue.Queue()
    if controller == "adaptive":
        t = threading.Thread(
            target=start_command_listener,
            args=(bootstrap, topic_commands, run_id, cmd_queue),
            daemon=True,
        )
        t.start()

    os.makedirs("/app/experiments/sumo_out", exist_ok=True)
    tripinfo_path = f"/app/experiments/sumo_out/{run_id}_tripinfo.xml"
    sumo_cmd = [
        "sumo",
        "-n", "/app/simulation/maps/network.net.xml",
        "-r", f"/app/{route_file}",
        "-a", "/app/simulation/maps/tls_plans.add.xml",
        "--seed", str(seed),
        "--no-step-log", "true",
        "--waiting-time-memory", "1000",
        "--tripinfo-output", tripinfo_path,
        "--device.emissions.probability", "1",
    ]
    print(f"[sumo_bridge] Baslatiliyor: {run_id}")
    traci.start(sumo_cmd)

    # Tum kavsaklari baslangicta A (baz) planina al
    for tls_label, sumo_id in intersections.items():
        traci.trafficlight.setProgram(sumo_id, "A")

    # Kavsak giris seritlerini hazirla
    tls_lanes = {
        tls_label: sorted(set(traci.trafficlight.getControlledLanes(sumo_id)))
        for tls_label, sumo_id in intersections.items()
    }

    send_json(
        topic_run_events,
        {"run_id": run_id, "event": "start", "sim_time": 0.0, "event_ts": time.time()},
        key=run_id,
    )
    producer.flush()

    step = 0
    while step < duration:
        loop_start = time.time()
        traci.simulationStep()
        step += 1
        sim_time = float(traci.simulation.getTime())

        # Gelen plan degisikligi komutlarini uygula
        while not cmd_queue.empty():
            cmd = cmd_queue.get_nowait()
            tls_label = cmd.get("tls_id")
            new_plan = cmd.get("new_plan")
            if tls_label in intersections and new_plan in ("A", "B", "C"):
                traci.trafficlight.setProgram(intersections[tls_label], new_plan)
                applied_ts = time.time()
                send_json(
                    topic_applied,
                    {
                        "run_id": run_id,
                        "tls_id": tls_label,
                        "new_plan": new_plan,
                        "sim_time": sim_time,
                        "applied_ts": applied_ts,
                        "decision_ts": cmd.get("decision_ts", applied_ts),
                    },
                    key=tls_label,
                )
                print(f"[sumo_bridge] Plan uygulandi: {tls_label} -> {new_plan} (t={sim_time})")

        # Her ornekleme adiminda serit verilerini Kafka'ya bas
        if step % sample_every == 0:
            produced_ts = time.time()
            for tls_label, lanes in tls_lanes.items():
                for lane_id in lanes:
                    payload = {
                        "run_id": run_id,
                        "scenario": scenario,
                        "controller": controller,
                        "seed": seed,
                        "sim_time": sim_time,
                        "tls_id": tls_label,
                        "lane_id": lane_id,
                        "queue_length": int(traci.lane.getLastStepHaltingNumber(lane_id)),
                        "waiting_time": round(float(traci.lane.getWaitingTime(lane_id)), 3),
                        "mean_speed": round(float(traci.lane.getLastStepMeanSpeed(lane_id)), 3) if traci.lane.getLastStepVehicleNumber(lane_id) > 0 else None,
                        "occupancy": round(float(traci.lane.getLastStepOccupancy(lane_id)) / 100.0, 4),
                        "produced_ts": produced_ts,
                    }
                    send_json(topic_raw, payload, key=tls_label)
            producer.poll(0)

        if step % 100 == 0:
            print(f"[sumo_bridge] {run_id} ilerliyor: sim_time={sim_time}/{duration}s")

        elapsed = time.time() - loop_start
        if sim_pace > elapsed:
            time.sleep(sim_pace - elapsed)

    send_json(
        topic_run_events,
        {"run_id": run_id, "event": "end", "sim_time": float(duration), "event_ts": time.time()},
        key=run_id,
    )
    producer.flush()
    traci.close()
    print(f"[sumo_bridge] Tamamlandi: {run_id}")


if __name__ == "__main__":
    main()


