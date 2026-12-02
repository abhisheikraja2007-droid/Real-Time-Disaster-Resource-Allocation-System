import math
from typing import Any


def compute_jains_equity(ratios: list[float]) -> float:
    if not ratios:
        return 1.0
    n = len(ratios)
    s = sum(ratios)
    s_sq = sum(r * r for r in ratios)
    if s_sq <= 0.0:
        return 1.0 if s == 0.0 else 0.0
    return round((s * s) / (n * s_sq), 4)


def percentile(values: list[float], pct: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    idx = min(len(ordered) - 1, max(0, int(math.ceil((pct / 100.0) * len(ordered))) - 1))
    return round(float(ordered[idx]), 2)


def compute_strategy_kpis(
    zone_records: dict[str, dict[str, Any]],
    dispatch_latencies_sec: list[float],
    response_times_sec: list[float],
    reallocation_latencies_ms: list[float],
    vehicle_utilization_samples: list[float],
    payload_utilization_samples: list[float],
    total_available_stock: int,
    stranded_stock_units: int,
    hard_violations: int,
    sla_seconds: float = 1800.0,
) -> dict[str, float]:
    mttd = round(sum(dispatch_latencies_sec) / len(dispatch_latencies_sec), 2) if dispatch_latencies_sec else 0.0
    art = round(sum(response_times_sec) / len(response_times_sec), 2) if response_times_sec else 0.0
    median_rt = percentile(response_times_sec, 50.0)
    p90_rt = percentile(response_times_sec, 90.0)
    p95_rt = percentile(response_times_sec, 95.0)

    crit_eligible_units = 0
    crit_fulfilled_units = 0
    crit_zones_zero = 0
    max_unfulfilled_mins = 0.0
    equity_ratios: list[float] = []
    unserved_demand_units = 0

    for z in zone_records.values():
        dem = int(z.get("total_demand", 0))
        ful = min(dem, int(z.get("fulfilled_demand", 0)))
        if dem > 0:
            equity_ratios.append(ful / dem)
            unserved_demand_units += max(0, dem - ful)
        if z.get("is_critical", False) and dem > 0:
            crit_eligible_units += dem
            crit_fulfilled_units += min(dem, int(z.get("fulfilled_within_sla", 0)))
            if ful == 0:
                crit_zones_zero += 1
        wait_m = float(z.get("max_unfulfilled_mins", 0.0))
        if wait_m > max_unfulfilled_mins:
            max_unfulfilled_mins = wait_m

    cdfr = round((crit_fulfilled_units / crit_eligible_units) * 100.0, 2) if crit_eligible_units > 0 else 100.0
    jains = compute_jains_equity(equity_ratios)
    starvation_score = round(crit_zones_zero * 10.0 + (max_unfulfilled_mins / 60.0) * 10.0, 2)

    realloc_p50 = percentile(reallocation_latencies_ms, 50.0)
    realloc_p95 = percentile(reallocation_latencies_ms, 95.0)
    veh_util = round(sum(vehicle_utilization_samples) / len(vehicle_utilization_samples), 2) if vehicle_utilization_samples else 0.0
    pay_util = round(sum(payload_utilization_samples) / len(payload_utilization_samples), 2) if payload_utilization_samples else 0.0
    stranded_ratio = round((stranded_stock_units / total_available_stock) * 100.0, 2) if total_available_stock > 0 else 0.0

    return {
        "mean_time_to_dispatch_sec": mttd,
        "average_response_time_sec": art,
        "median_response_time_sec": median_rt,
        "p90_response_time_sec": p90_rt,
        "p95_response_time_sec": p95_rt,
        "unserved_demand_units": float(unserved_demand_units),
        "critical_demand_fulfillment_pct": cdfr,
        "jains_equity_index": jains,
        "starvation_score": starvation_score,
        "reallocation_latency_p50_ms": realloc_p50,
        "reallocation_latency_p95_ms": realloc_p95,
        "vehicle_utilization_pct": veh_util,
        "payload_utilization_pct": pay_util,
        "stranded_stock_ratio_pct": stranded_ratio,
        "hard_constraint_violations": float(hard_violations),
    }
