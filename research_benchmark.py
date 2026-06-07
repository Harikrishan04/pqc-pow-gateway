import argparse
import csv
import os
from pathlib import Path
import re
import subprocess
import sys
import time
from typing import Iterable

import requests

from gateway.config import settings


METRIC_PATTERN = re.compile(r"^(?P<name>[a-zA-Z_:][a-zA-Z0-9_:]*)\s+(?P<value>[-+eE0-9\.]+)$")


def parse_metrics(text: str) -> dict[str, float]:
    metrics: dict[str, float] = {}
    for line in text.splitlines():
        if not line or line.startswith("#"):
            continue
        match = METRIC_PATTERN.match(line.strip())
        if match:
            metrics[match.group("name")] = float(match.group("value"))
    return metrics


def wait_for_gateway(base_url: str, timeout_seconds: int = 30) -> None:
    deadline = time.time() + timeout_seconds
    while time.time() < deadline:
        try:
            response = requests.get(f"{base_url}/metrics", timeout=1)
            if response.status_code == 200:
                return
        except requests.RequestException:
            pass
        time.sleep(1.0)
    raise RuntimeError("Gateway metrics endpoint did not become ready in time.")


def sample_metrics(base_url: str, duration_seconds: int, request_timeout: float) -> list[dict[str, float]]:
    samples: list[dict[str, float]] = []
    last_sample: dict[str, float] = {}
    deadline = time.time() + duration_seconds
    while time.time() < deadline:
        try:
            response = requests.get(f"{base_url}/metrics", timeout=request_timeout)
            response.raise_for_status()
            sample = parse_metrics(response.text)
            sample["metrics_timeout"] = 0.0
            last_sample = sample
        except requests.RequestException:
            # Preserve the most recent successful sample so brief metrics outages
            # don't discard the full benchmark stage under heavier attack load.
            sample = dict(last_sample)
            sample["metrics_timeout"] = 1.0
        sample["timestamp"] = time.time()
        samples.append(sample)
        time.sleep(1.0)
    return samples


def summarize_stage(attack_rate: int, samples: list[dict[str, float]]) -> dict[str, float]:
    if not samples:
        raise ValueError("No samples captured for benchmark stage.")

    avg_cpu = sum(sample.get("gateway_cpu_percent", 0.0) for sample in samples) / len(samples)
    max_cpu = max(sample.get("gateway_cpu_percent", 0.0) for sample in samples)
    avg_diff = sum(sample.get("gateway_difficulty_bits", 0.0) for sample in samples) / len(samples)
    avg_backend_p95 = sum(sample.get("gateway_backend_p95_latency_ms", 0.0) for sample in samples) / len(samples)
    metrics_timeout_ratio = sum(sample.get("metrics_timeout", 0.0) for sample in samples) / len(samples)
    final_rejected = samples[-1].get("gateway_rejected_total", 0.0)
    first_rejected = samples[0].get("gateway_rejected_total", 0.0)
    rejected_per_second = max(0.0, (final_rejected - first_rejected) / max(1, len(samples) - 1))

    return {
        "attack_rate": attack_rate,
        "avg_cpu_percent": round(avg_cpu, 3),
        "max_cpu_percent": round(max_cpu, 3),
        "avg_diff_bits": round(avg_diff, 3),
        "avg_backend_p95_latency_ms": round(avg_backend_p95, 3),
        "metrics_timeout_ratio": round(metrics_timeout_ratio, 3),
        "rejected_per_second": round(rejected_per_second, 3),
    }


def write_csv(path: Path, rows: Iterable[dict[str, float]]) -> None:
    rows = list(rows)
    if not rows:
        return
    with path.open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)


def run_attack(rate: int, duration_seconds: int, gateway_host: str, gateway_port: int) -> subprocess.Popen:
    env = os.environ.copy()
    env["GATEWAY_HOST"] = gateway_host
    env["GATEWAY_PORT"] = str(gateway_port)
    return subprocess.Popen(
        [sys.executable, "attacker.py", str(rate), str(duration_seconds)],
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
    )


def spawn_gateway(gateway_host: str, gateway_port: int, ui_port: int) -> subprocess.Popen:
    env = os.environ.copy()
    env["PYTHONPATH"] = env.get("PYTHONPATH", "") + os.pathsep + "."
    env["PQC_LISTEN_HOST"] = gateway_host
    env["PQC_LISTEN_PORT"] = str(gateway_port)
    env["PQC_UI_PORT"] = str(ui_port)
    return subprocess.Popen(
        [sys.executable, "gateway.py"],
        env=env,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.STDOUT,
    )


def main() -> None:
    parser = argparse.ArgumentParser(description="Run attack-rate benchmark stages and generate CPU correlation CSV files.")
    parser.add_argument(
        "--rates",
        default=",".join(str(rate) for rate in settings.benchmark_attack_rates),
        help="Comma-separated attack rates in req/s.",
    )
    parser.add_argument(
        "--stage-seconds",
        type=int,
        default=settings.benchmark_stage_seconds,
        help="Seconds per attack-rate stage.",
    )
    parser.add_argument(
        "--base-url",
        default=f"http://127.0.0.1:{settings.ui_port}",
        help="Gateway UI/metrics base URL.",
    )
    parser.add_argument("--gateway-host", default="127.0.0.1")
    parser.add_argument("--gateway-port", type=int, default=settings.listen_port)
    parser.add_argument("--ui-port", type=int, default=settings.ui_port)
    parser.add_argument(
        "--metrics-timeout",
        type=float,
        default=5.0,
        help="Seconds to wait for each metrics scrape before recording a timeout sample.",
    )
    parser.add_argument(
        "--spawn-gateway",
        action="store_true",
        help="Start gateway.py automatically for the benchmark run.",
    )
    parser.add_argument("--summary-csv", default="benchmark_summary.csv")
    parser.add_argument("--samples-csv", default="benchmark_samples.csv")
    args = parser.parse_args()

    gateway_proc: subprocess.Popen | None = None
    try:
        if args.spawn_gateway:
            gateway_proc = spawn_gateway(args.gateway_host, args.gateway_port, args.ui_port)

        base_url = args.base_url
        if args.spawn_gateway:
            base_url = f"http://{args.gateway_host}:{args.ui_port}"

        wait_for_gateway(base_url)

        summary_rows: list[dict[str, float]] = []
        sample_rows: list[dict[str, float]] = []

        for rate_text in args.rates.split(","):
            attack_rate = int(rate_text.strip())
            print(f"Running benchmark stage at {attack_rate} req/s for {args.stage_seconds}s")

            attack_proc = run_attack(attack_rate, args.stage_seconds, args.gateway_host, args.gateway_port)
            samples = sample_metrics(base_url, args.stage_seconds, args.metrics_timeout)
            try:
                attack_stdout, _ = attack_proc.communicate(timeout=max(5, args.stage_seconds + 5))
            except subprocess.TimeoutExpired:
                attack_proc.kill()
                attack_stdout, _ = attack_proc.communicate()
                attack_stdout = (attack_stdout or "").strip()
                if attack_stdout:
                    attack_stdout += "\n"
                attack_stdout += "[attacker timed out during shutdown]"
            print(attack_stdout.strip())

            for sample in samples:
                sample_rows.append(
                    {
                        "attack_rate": attack_rate,
                        "timestamp": round(sample["timestamp"], 3),
                        "cpu_percent": round(sample.get("gateway_cpu_percent", 0.0), 3),
                        "diff_bits": round(sample.get("gateway_difficulty_bits", 0.0), 3),
                        "backend_p95_latency_ms": round(sample.get("gateway_backend_p95_latency_ms", 0.0), 3),
                        "rejected_total": round(sample.get("gateway_rejected_total", 0.0), 3),
                        "resume_replay_total": round(sample.get("gateway_resume_replayed_total", 0.0), 3),
                        "metrics_timeout": round(sample.get("metrics_timeout", 0.0), 3),
                    }
                )

            summary_rows.append(summarize_stage(attack_rate, samples))
            time.sleep(2.0)

        write_csv(Path(args.summary_csv), summary_rows)
        write_csv(Path(args.samples_csv), sample_rows)
        print(f"Saved {args.summary_csv} and {args.samples_csv}")
    finally:
        if gateway_proc:
            gateway_proc.terminate()
            try:
                gateway_proc.wait(timeout=10)
            except subprocess.TimeoutExpired:
                gateway_proc.kill()


if __name__ == "__main__":
    main()
