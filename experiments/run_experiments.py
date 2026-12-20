import argparse
import os
import subprocess
import sys
import time
from pathlib import Path

SCENARIOS = ["S1", "S2", "S3"]
CONTROLLERS = ["fixed", "adaptive"]
SEEDS = [11, 22, 33]


def update_env(env_path: Path, scenario: str, controller: str, seed: int):
    lines = env_path.read_text(encoding="utf-8").splitlines()
    updates = {
        "SCENARIO": scenario,
        "CONTROLLER": controller,
        "SEED": str(seed),
    }
    seen = set()
    new_lines = []
    for line in lines:
        stripped = line.strip()
        if not stripped or stripped.startswith("#") or "=" not in line:
            new_lines.append(line)
            continue
        key = line.split("=", 1)[0].strip()
        if key in updates:
            new_lines.append(f"{key}={updates[key]}")
            seen.add(key)
        else:
            new_lines.append(line)
    for key, val in updates.items():
        if key not in seen:
            new_lines.append(f"{key}={val}")
    env_path.write_text("\n".join(new_lines) + "\n", encoding="utf-8")


def wait_for_sumo_bridge(poll_sec: int = 5):
    while True:
        res = subprocess.run(
            ["docker", "inspect", "-f", "{{.State.Running}}", "sumo_bridge"],
            capture_output=True,
            text=True,
        )
        if res.stdout.strip().lower() != "true":
            break
        time.sleep(poll_sec)


def main():
    parser = argparse.ArgumentParser(description="SUMO + Kafka deney otomasyonu")
    parser.add_argument("--scenarios", nargs="+", default=SCENARIOS)
    parser.add_argument("--controllers", nargs="+", default=CONTROLLERS)
    parser.add_argument("--seeds", nargs="+", type=int, default=SEEDS)
    parser.add_argument("--cooldown", type=int, default=10, help="Kosular arasi bekleme (sn)")
    args = parser.parse_args()

    repo_root = Path(__file__).resolve().parent.parent
    env_path = repo_root / ".env"

    runs = [
        (s, c, seed)
        for s in args.scenarios
        for c in args.controllers
        for seed in args.seeds
    ]
    total = len(runs)
    print(f"[experiments] Toplam {total} deney kosusu baslatilacak.")

    for idx, (scenario, controller, seed) in enumerate(runs, start=1):
        run_id = f"{scenario}_{controller}_seed{seed}"
        print(f"\n[experiments] ({idx}/{total}) Baslatiliyor: {run_id}")
        update_env(env_path, scenario, controller, seed)

        run_env = os.environ.copy()
        run_env["SCENARIO"] = scenario
        run_env["CONTROLLER"] = controller
        run_env["SEED"] = str(seed)

        subprocess.run(
            ["docker", "compose", "--profile", "sim", "up", "-d", "--force-recreate", "sumo_bridge"],
            cwd=repo_root,
            env=run_env,
            check=True,
        )
        wait_for_sumo_bridge()
        log_dir = repo_root / "experiments" / "sumo_out"
        log_dir.mkdir(parents=True, exist_ok=True)
        log_res = subprocess.run(
            ["docker", "logs", "sumo_bridge"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
        log_text = (log_res.stdout or "") + "\n" + (log_res.stderr or "")
        (log_dir / f"{run_id}.log").write_text(log_text, encoding="utf-8")
        tp_count = log_text.count("Teleporting vehicle")
        print(f"[experiments] Log kaydedildi: experiments/sumo_out/{run_id}.log (teleport={tp_count})")
        print(f"[experiments] ({idx}/{total}) Tamamlandi: {run_id}")

        # Spark son pencereyi ClickHouse'a yazsin diye kisa bekleme ve ozet kaydi
        time.sleep(args.cooldown)
        tripinfo = repo_root / "experiments" / "sumo_out" / f"{run_id}_tripinfo.xml"
        sum_cmd = [sys.executable, "experiments/summarize_run.py", run_id, "--force"]
        if tripinfo.exists():
            sum_cmd.extend(["--tripinfo", str(tripinfo)])
        subprocess.run(sum_cmd, cwd=repo_root, check=False)

    print("\n[experiments] Tum deneyler basariyla tamamlandi.")


if __name__ == "__main__":
    main()
