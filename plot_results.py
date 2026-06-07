import argparse
import csv
from pathlib import Path

import matplotlib.pyplot as plt


def load_rows(path: Path) -> list[dict[str, str]]:
    with path.open("r", newline="") as handle:
        return list(csv.DictReader(handle))


def main() -> None:
    parser = argparse.ArgumentParser(description="Plot benchmark CPU/difficulty graphs from benchmark CSV output.")
    parser.add_argument("summary_csv", nargs="?", default="benchmark_summary.csv")
    parser.add_argument("--output", default="benchmark_cpu_graphs.png")
    args = parser.parse_args()

    rows = load_rows(Path(args.summary_csv))
    if not rows:
        raise SystemExit("No benchmark rows found.")

    attack_rates = [float(row["attack_rate"]) for row in rows]
    avg_cpu = [float(row["avg_cpu_percent"]) for row in rows]
    max_cpu = [float(row["max_cpu_percent"]) for row in rows]
    avg_diff = [float(row["avg_diff_bits"]) for row in rows]
    rejected_per_s = [float(row["rejected_per_second"]) for row in rows]

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(13, 5))

    ax1.plot(attack_rates, avg_cpu, "o-", linewidth=2, label="Average CPU %")
    ax1.plot(attack_rates, max_cpu, "s--", linewidth=2, label="Peak CPU %")
    ax1.set_xlabel("Attack requests / second")
    ax1.set_ylabel("Gateway CPU %")
    ax1.set_title("CPU Utilization vs Attack Intensity")
    ax1.grid(alpha=0.3)
    ax1.legend()

    ax2.plot(attack_rates, avg_diff, "o-", linewidth=2, label="Average difficulty bits")
    ax2.plot(attack_rates, rejected_per_s, "s--", linewidth=2, label="Rejected req/s")
    ax2.set_xlabel("Attack requests / second")
    ax2.set_ylabel("Difficulty / rejected req/s")
    ax2.set_title("Difficulty Response vs Attack Intensity")
    ax2.grid(alpha=0.3)
    ax2.legend()

    plt.tight_layout()
    plt.savefig(args.output, dpi=150, bbox_inches="tight")
    print(f"Saved {args.output}")


if __name__ == "__main__":
    main()
