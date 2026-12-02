import json
from pathlib import Path
from typing import Any

from config import settings


def compute_improvements(
    strategy_a: dict[str, float],
    strategy_c: dict[str, float],
) -> dict[str, dict[str, float | None]]:
    higher_is_better = {
        "critical_demand_fulfillment_pct",
        "jains_equity_index",
        "vehicle_utilization_pct",
        "payload_utilization_pct",
    }
    lower_is_better = {
        "mean_time_to_dispatch_sec",
        "average_response_time_sec",
        "starvation_score",
        "reallocation_latency_p50_ms",
        "reallocation_latency_p95_ms",
        "stranded_stock_ratio_pct",
    }

    improvements: dict[str, dict[str, float | None]] = {}
    for metric in higher_is_better | lower_is_better:
        a_val = float(strategy_a.get(metric, 0.0))
        c_val = float(strategy_c.get(metric, 0.0))
        abs_diff = round(c_val - a_val, 4)
        if a_val == 0.0:
            pct = None
        elif metric in higher_is_better:
            pct = round(((c_val - a_val) / abs(a_val)) * 100.0, 2)
        else:
            pct = round(((a_val - c_val) / abs(a_val)) * 100.0, 2)
        improvements[metric] = {"abs_diff": abs_diff, "pct_improvement": pct}
    return improvements


def write_benchmark_reports(report: dict[str, Any], out_dir: Path | None = None) -> tuple[Path, Path]:
    target_dir = out_dir or (settings.base_dir / "data" / "reports")
    target_dir.mkdir(parents=True, exist_ok=True)
    json_path = target_dir / "final_kpi_benchmark.json"
    md_path = target_dir / "final_kpi_benchmark.md"

    json_path.write_text(json.dumps(report, indent=2), encoding="utf-8")

    by_id = {s["strategy_id"]: s["metrics"] for s in report["strategies"]}
    a = by_id.get("STRATEGY_A_NAIVE_GREEDY", {})
    b = by_id.get("STRATEGY_B_ML_HAZARD_GREEDY", {})
    c = by_id.get("STRATEGY_C_FULL_PIPELINE", {})

    rows = [
        ("Mean time to dispatch (s)", "mean_time_to_dispatch_sec"),
        ("Average response time (s)", "average_response_time_sec"),
        ("Critical demand fulfillment (%)", "critical_demand_fulfillment_pct"),
        ("Jain's equity index", "jains_equity_index"),
        ("Starvation score", "starvation_score"),
        ("Reallocation latency P50 (ms)", "reallocation_latency_p50_ms"),
        ("Reallocation latency P95 (ms)", "reallocation_latency_p95_ms"),
        ("Vehicle utilization (%)", "vehicle_utilization_pct"),
        ("Payload utilization (%)", "payload_utilization_pct"),
        ("Stranded stock ratio (%)", "stranded_stock_ratio_pct"),
        ("Hard constraint violations", "hard_constraint_violations"),
    ]

    lines = [
        "# Final 60-Minute KPI Benchmark Comparison (Simulation Only)",
        "",
        f"- **Benchmark ID:** `{report['benchmark_id']}`",
        f"- **Scenario:** `{report['scenario_id']}` (`{report['tick_count']}` ticks, `{report['duration_seconds']}s`, seed `{report['seed']}`)",
        f"- **Generated At:** `{report['generated_at']}`",
        "",
        "| KPI | Strategy A (Naive Greedy) | Strategy B (ML + Hazard + Greedy) | Strategy C (Full Pipeline) |",
        "|---|---:|---:|---:|",
    ]
    for label, key in rows:
        lines.append(f"| {label} | {a.get(key, 'N/A')} | {b.get(key, 'N/A')} | {c.get(key, 'N/A')} |")

    md_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return json_path, md_path
