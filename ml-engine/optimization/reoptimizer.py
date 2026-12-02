from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Optional

from optimization.baseline_greedy import solve_greedy_baseline
from optimization.problem_builder import OptimizationProblem
from optimization.solution_validator import validate_solution
from optimization.solver import SolverAssignment, SolverResult, solve_md_cvrp


@dataclass
class StoredPlan:
    plan_version: str
    problem_version: str
    graph_version: int
    assignments: list[dict[str, Any]]
    locked_node_keys: set[str] = field(default_factory=set)
    locked_vehicle_ids: set[str] = field(default_factory=set)
    solver_metrics: dict[str, Any] = field(default_factory=dict)
    created_at: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())


class PlanStore:
    def __init__(self) -> None:
        self._plans: dict[str, StoredPlan] = {}
        self.latest_version: Optional[str] = None
        self._counter = 0

    def next_version(self) -> str:
        self._counter += 1
        return f"plan_{self._counter:03d}"

    def save(self, plan: StoredPlan) -> None:
        self._plans[plan.plan_version] = plan
        self.latest_version = plan.plan_version

    def get(self, version: Optional[str] = None) -> Optional[StoredPlan]:
        key = version or self.latest_version
        return self._plans.get(key) if key else None

    def lock_assignment(self, node_key: str, vehicle_id: str, plan_version: Optional[str] = None) -> None:
        plan = self.get(plan_version)
        if plan is not None:
            plan.locked_node_keys.add(node_key)
            plan.locked_vehicle_ids.add(vehicle_id)


def compute_state_diff(
    prev_plan: Optional[StoredPlan],
    new_assignments: list[dict[str, Any]],
) -> dict[str, list[dict[str, Any]]]:
    if prev_plan is None:
        return {
            "added": new_assignments,
            "rerouted": [],
            "cancelled": [],
            "unchanged": [],
        }

    prev_by_key = {a["node_key"]: a for a in prev_plan.assignments if "node_key" in a}
    new_by_key = {a["node_key"]: a for a in new_assignments if "node_key" in a}

    added: list[dict[str, Any]] = []
    rerouted: list[dict[str, Any]] = []
    cancelled: list[dict[str, Any]] = []
    unchanged: list[dict[str, Any]] = []

    for nk, new_a in new_by_key.items():
        if nk not in prev_by_key:
            added.append({**new_a, "diff_status": "added"})
            continue
        old_a = prev_by_key[nk]
        same_veh = old_a.get("vehicle_id") == new_a.get("vehicle_id")
        same_route = old_a.get("route_coords") == new_a.get("route_coords")
        if same_veh and same_route:
            unchanged.append({**new_a, "diff_status": "unchanged"})
        else:
            rerouted.append({**new_a, "diff_status": "rerouted"})

    for nk, old_a in prev_by_key.items():
        if nk not in new_by_key:
            if nk in prev_plan.locked_node_keys:
                unchanged.append({**old_a, "diff_status": "unchanged", "locked": True})
            else:
                cancelled.append({**old_a, "diff_status": "cancelled"})

    return {
        "added": added,
        "rerouted": rerouted,
        "cancelled": cancelled,
        "unchanged": unchanged,
    }


def build_warm_start_routes(
    prev_plan: Optional[StoredPlan],
    problem: OptimizationProblem,
) -> list[list[int]] | None:
    if prev_plan is None or not problem.vehicles or not problem.virtual_nodes:
        return None

    num_depots = len(problem.depots)
    vn_idx_by_key = {vn.node_key: num_depots + idx for idx, vn in enumerate(problem.virtual_nodes)}
    routes_by_vid: dict[str, list[int]] = {v.vehicle_id: [] for v in problem.vehicles}
    used_nodes: set[int] = set()

    for old_a in prev_plan.assignments:
        vid = old_a.get("vehicle_id")
        nk = old_a.get("node_key")
        if vid not in routes_by_vid or nk not in vn_idx_by_key:
            continue
        mat_node = vn_idx_by_key[nk]
        if mat_node in used_nodes:
            continue
        veh = next(v for v in problem.vehicles if v.vehicle_id == vid)
        d_idx = problem.depot_index[veh.depot_id]
        if problem.reachability_matrix[d_idx][mat_node]:
            routes_by_vid[vid].append(mat_node)
            used_nodes.add(mat_node)

    routes = [routes_by_vid[v.vehicle_id] for v in problem.vehicles]
    return routes if any(routes) else None


def solve_with_warm_start_and_fallback(
    problem: OptimizationProblem,
    prev_plan: Optional[StoredPlan] = None,
    use_equity: bool = True,
    time_limit_sec: int | None = None,
) -> tuple[SolverResult, int]:
    warm_routes = build_warm_start_routes(prev_plan, problem)
    result = solve_md_cvrp(
        problem,
        use_equity=use_equity,
        time_limit_sec=time_limit_sec,
        initial_routes=warm_routes,
    )
    val = validate_solution(problem, result.assignments, expected_graph_version=problem.graph_version)
    if val.feasible and result.solver_status not in ("NO_SOLUTION", "ROUTING_FAIL", "ROUTING_INVALID"):
        return result, val.violation_count

    greedy_res = solve_greedy_baseline(problem)
    greedy_val = validate_solution(problem, greedy_res.assignments, expected_graph_version=problem.graph_version)
    return greedy_res, greedy_val.violation_count
