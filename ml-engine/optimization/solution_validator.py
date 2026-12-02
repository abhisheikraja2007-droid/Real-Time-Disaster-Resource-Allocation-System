from dataclasses import dataclass
from optimization.problem_builder import OptimizationProblem, RESOURCE_TYPES
from optimization.solver import SolverAssignment


@dataclass
class ValidationResult:
    feasible: bool
    violation_count: int
    violations: list[str]


def validate_solution(
    problem: OptimizationProblem,
    assignments: list[SolverAssignment],
    expected_graph_version: int | None = None,
) -> ValidationResult:
    violations: list[str] = []

    if expected_graph_version is not None and problem.graph_version != expected_graph_version:
        violations.append(f"Graph version mismatch: problem={problem.graph_version} vs expected={expected_graph_version}")

    veh_map = {v.vehicle_id: v for v in problem.vehicles}
    depot_map = {d.depot_id: d for d in problem.depots}
    vn_map = {vn.node_key: (idx + len(problem.depots), vn) for idx, vn in enumerate(problem.virtual_nodes)}

    dispatched_by_depot_res: dict[tuple[str, str], int] = {}
    payload_by_veh: dict[str, int] = {}
    assigned_by_zone_res: dict[tuple[str, str], int] = {}
    seen_chunks: set[str] = set()

    for a in assignments:
        if a.node_key in seen_chunks:
            violations.append(f"Duplicate assignment for chunk {a.node_key}")
        seen_chunks.add(a.node_key)

        veh = veh_map.get(a.vehicle_id)
        if veh is None:
            violations.append(f"Unknown or ineligible vehicle {a.vehicle_id}")
            continue

        if a.resource_type not in veh.capabilities:
            violations.append(f"Vehicle {a.vehicle_id} incompatible with {a.resource_type}")

        if a.depot_id != veh.depot_id:
            violations.append(f"Vehicle {a.vehicle_id} assigned to wrong depot {a.depot_id}")

        if a.eta_sec > veh.max_route_time_sec:
            violations.append(f"Vehicle {a.vehicle_id} ETA {a.eta_sec}s exceeds max_route_time {veh.max_route_time_sec}s")

        if a.node_key in vn_map:
            mat_node, _ = vn_map[a.node_key]
            d_idx = problem.depot_index.get(a.depot_id)
            if d_idx is not None and not problem.reachability_matrix[d_idx][mat_node]:
                violations.append(f"Unreachable arc from {a.depot_id} to {a.node_key}")

        dispatched_by_depot_res[(a.depot_id, a.resource_type)] = (
            dispatched_by_depot_res.get((a.depot_id, a.resource_type), 0) + a.assigned_quantity
        )
        payload_by_veh[a.vehicle_id] = payload_by_veh.get(a.vehicle_id, 0) + a.assigned_quantity
        assigned_by_zone_res[(a.zone_id, a.resource_type)] = (
            assigned_by_zone_res.get((a.zone_id, a.resource_type), 0) + a.assigned_quantity
        )

    for (did, res), qty in dispatched_by_depot_res.items():
        stock = depot_map[did].available_stock.get(res, 0) if did in depot_map else 0
        if qty > stock:
            violations.append(f"Depot {did} over-dispatched {res}: {qty} > {stock}")

    for vid, load in payload_by_veh.items():
        cap = veh_map[vid].capacity
        if load > cap:
            violations.append(f"Vehicle {vid} over capacity: {load} > {cap}")

    for (zid, res), qty in assigned_by_zone_res.items():
        orig = problem.zone_original_demand.get(zid, {}).get(res, 0)
        if qty > orig:
            violations.append(f"Zone {zid} over-allocated {res}: {qty} > {orig}")

    return ValidationResult(
        feasible=(len(violations) == 0),
        violation_count=len(violations),
        violations=violations,
    )
