import time

from optimization.problem_builder import OptimizationProblem
from optimization.solver import SolverAssignment, SolverResult


def solve_greedy_baseline(problem: OptimizationProblem) -> SolverResult:
    t0 = time.perf_counter()
    if not problem.vehicles or not problem.virtual_nodes or not problem.depots:
        return SolverResult(
            solver_name="nearest_depot_greedy",
            solver_status="EMPTY_PROBLEM",
            objective_value=None,
            solve_time_ms=round((time.perf_counter() - t0) * 1000.0, 3),
            warm_start_used=False,
            assignments=[],
            total_travel_time_sec=0.0,
        )

    num_depots = len(problem.depots)
    rem_stock = {d.depot_id: dict(d.available_stock) for d in problem.depots}
    rem_cap = {v.vehicle_id: v.capacity for v in problem.vehicles}
    rem_time = {v.vehicle_id: v.max_route_time_sec for v in problem.vehicles}
    veh_pos = {v.vehicle_id: problem.depot_index[v.depot_id] for v in problem.vehicles}

    ordered_nodes = sorted(
        enumerate(problem.virtual_nodes),
        key=lambda item: (item[1].urgency_score, item[1].unfulfilled_time_mins),
        reverse=True,
    )

    assignments: list[SolverAssignment] = []
    total_travel_sec = 0.0

    for vn_offset, vn in ordered_nodes:
        mat_node = num_depots + vn_offset
        best_veh = None
        best_dur = float("inf")

        for veh in problem.vehicles:
            if vn.resource_type not in veh.capabilities:
                continue
            if rem_stock[veh.depot_id].get(vn.resource_type, 0) < vn.quantity:
                continue
            if rem_cap[veh.vehicle_id] < vn.quantity:
                continue
            cur_node = veh_pos[veh.vehicle_id]
            d_idx = problem.depot_index[veh.depot_id]
            if not problem.reachability_matrix[cur_node][mat_node]:
                continue
            if not problem.reachability_matrix[mat_node][d_idx]:
                continue
            leg_dur = float(problem.duration_matrix[cur_node][mat_node])
            ret_dur = float(problem.duration_matrix[mat_node][d_idx])
            if leg_dur + ret_dur > rem_time[veh.vehicle_id]:
                continue
            if leg_dur < best_dur:
                best_dur = leg_dur
                best_veh = veh

        if best_veh is None:
            continue

        rem_stock[best_veh.depot_id][vn.resource_type] -= vn.quantity
        rem_cap[best_veh.vehicle_id] -= vn.quantity
        rem_time[best_veh.vehicle_id] -= best_dur
        veh_pos[best_veh.vehicle_id] = mat_node
        total_travel_sec += best_dur

        assignments.append(
            SolverAssignment(
                vehicle_id=best_veh.vehicle_id,
                depot_id=best_veh.depot_id,
                zone_id=vn.zone_id,
                resource_type=vn.resource_type,
                assigned_quantity=vn.quantity,
                node_key=vn.node_key,
                eta_sec=round(best_dur, 2),
                is_handoff=vn.is_handoff,
                handoff_location=vn.handoff_location,
                route_node_indices=[problem.depot_index[best_veh.depot_id], mat_node],
            )
        )

    return SolverResult(
        solver_name="nearest_depot_greedy",
        solver_status="GREEDY_SUCCESS",
        objective_value=None,
        solve_time_ms=round((time.perf_counter() - t0) * 1000.0, 3),
        warm_start_used=False,
        assignments=assignments,
        total_travel_time_sec=round(total_travel_sec, 2),
    )
