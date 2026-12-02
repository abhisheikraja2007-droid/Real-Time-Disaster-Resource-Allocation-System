from typing import Any

from optimization.problem_builder import OptimizationProblem, RESOURCE_TYPES
from optimization.solver import SolverAssignment


def compute_equity_metrics(
    problem: OptimizationProblem,
    assignments: list[SolverAssignment],
    critical_urgency_threshold: float = 65.0,
) -> dict[str, Any]:
    assigned_by_zone_res: dict[tuple[str, str], int] = {}
    for a in assignments:
        key = (a.zone_id, a.resource_type)
        assigned_by_zone_res[key] = assigned_by_zone_res.get(key, 0) + a.assigned_quantity

    zone_rates: list[float] = []
    crit_rates: list[float] = []
    weighted_num = 0.0
    weighted_den = 0.0
    total_demand = 0
    total_assigned = 0

    for zid, dem_map in problem.zone_original_demand.items():
        z_dem = sum(dem_map.get(r, 0) for r in RESOURCE_TYPES)
        if z_dem <= 0:
            continue
        z_ass = sum(assigned_by_zone_res.get((zid, r), 0) for r in RESOURCE_TYPES)
        rate = min(1.0, z_ass / z_dem)
        zone_rates.append(rate)

        total_demand += z_dem
        total_assigned += min(z_dem, z_ass)

        meta = problem.zone_metadata.get(zid, {})
        urg = float(meta.get("urgency_score", 50.0))
        weighted_num += urg * rate
        weighted_den += urg
        if urg >= critical_urgency_threshold:
            crit_rates.append(rate)

    overall_rate = (total_assigned / total_demand) if total_demand > 0 else 1.0
    critical_rate = (sum(crit_rates) / len(crit_rates)) if crit_rates else overall_rate
    urg_weighted_rate = (weighted_num / weighted_den) if weighted_den > 0 else overall_rate

    if zone_rates and sum(zone_rates) > 0:
        n = len(zone_rates)
        s1 = sum(zone_rates)
        s2 = sum(r * r for r in zone_rates)
        jains_fairness = (s1 * s1) / (n * s2)
    else:
        jains_fairness = 1.0

    used_vehicles = len({a.vehicle_id for a in assignments})
    veh_util = used_vehicles / len(problem.vehicles) if problem.vehicles else 0.0

    total_stock = sum(sum(d.available_stock.values()) for d in problem.depots)
    depot_util = (total_assigned / total_stock) if total_stock > 0 else 0.0

    return {
        "critical_fulfillment_rate": round(critical_rate, 4),
        "overall_fulfillment_rate": round(overall_rate, 4),
        "urgency_weighted_fulfillment_rate": round(urg_weighted_rate, 4),
        "equity_score": round(jains_fairness, 4),
        "vehicle_utilization": round(veh_util, 4),
        "depot_stock_utilization": round(min(1.0, depot_util), 4),
    }
