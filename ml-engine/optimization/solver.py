from dataclasses import dataclass, field
import time
from typing import Any, Optional

from ortools.constraint_solver import pywrapcp, routing_enums_pb2

from config import settings
from optimization.problem_builder import OptimizationProblem, RESOURCE_TYPES, VirtualDemandNode


@dataclass
class SolverAssignment:
    vehicle_id: str
    depot_id: str
    zone_id: str
    resource_type: str
    assigned_quantity: int
    node_key: str
    eta_sec: float
    is_handoff: bool = False
    handoff_location: Optional[dict[str, Any]] = None
    route_node_indices: list[int] = field(default_factory=list)


@dataclass
class SolverResult:
    solver_name: str
    solver_status: str
    objective_value: Optional[float]
    solve_time_ms: float
    warm_start_used: bool
    assignments: list[SolverAssignment]
    total_travel_time_sec: float
    vehicle_routes_matrix_indices: dict[str, list[int]] = field(default_factory=dict)


def compute_drop_penalty(
    vn: VirtualDemandNode,
    use_equity: bool = True,
    alpha: float | None = None,
    lam: float | None = None,
) -> int:
    a = alpha if alpha is not None else settings.equity_alpha
    l_val = lam if lam is not None else settings.equity_lambda
    if not use_equity:
        return int(max(100, round(l_val * 25.0)))

    norm_urgency = max(0.5, vn.urgency_score / 10.0)
    wait_factor = 1.0 + (vn.unfulfilled_time_mins / max(1.0, settings.waiting_time_interval_mins))
    penalty = l_val * (norm_urgency ** a) * wait_factor * vn.vulnerability_multiplier
    return int(max(500, min(50_000_000, round(penalty))))


def solve_md_cvrp(
    problem: OptimizationProblem,
    use_equity: bool = True,
    time_limit_sec: int | None = None,
    initial_routes: list[list[int]] | None = None,
    alpha: float | None = None,
    lam: float | None = None,
) -> SolverResult:
    t0 = time.perf_counter()
    if not problem.vehicles or not problem.virtual_nodes or not problem.depots:
        return SolverResult(
            solver_name="ortools_md_cvrp",
            solver_status="EMPTY_PROBLEM",
            objective_value=0.0,
            solve_time_ms=round((time.perf_counter() - t0) * 1000.0, 3),
            warm_start_used=False,
            assignments=[],
            total_travel_time_sec=0.0,
        )

    num_depots = len(problem.depots)
    num_locations = len(problem.location_ids)
    num_vehicles = len(problem.vehicles)

    starts = [problem.depot_index[v.depot_id] for v in problem.vehicles]
    ends = list(starts)

    manager = pywrapcp.RoutingIndexManager(num_locations, num_vehicles, starts, ends)
    routing = pywrapcp.RoutingModel(manager)
    cp_solver = routing.solver()

    def transit_callback(from_index: int, to_index: int) -> int:
        u = manager.IndexToNode(from_index)
        v = manager.IndexToNode(to_index)
        if not problem.reachability_matrix[u][v]:
            return settings.unreachable_cost
        return int(problem.duration_matrix[u][v])

    transit_cb_idx = routing.RegisterTransitCallback(transit_callback)
    routing.SetArcCostEvaluatorOfAllVehicles(transit_cb_idx)

    max_route_times = [v.max_route_time_sec for v in problem.vehicles]
    routing.AddDimensionWithVehicleCapacity(
        transit_cb_idx,
        0,
        max_route_times,
        True,
        "Time",
    )
    time_dim = routing.GetDimensionOrDie("Time")

    for u in range(num_locations):
        for v in range(num_locations):
            if u != v and not problem.reachability_matrix[u][v]:
                if u >= num_depots and v >= num_depots:
                    u_idx = manager.NodeToIndex(u)
                    v_idx = manager.NodeToIndex(v)
                    cp_solver.Add(routing.NextVar(u_idx) != v_idx)

    def demand_callback(from_index: int) -> int:
        node = manager.IndexToNode(from_index)
        if node < num_depots:
            return 0
        return int(problem.virtual_nodes[node - num_depots].quantity)

    demand_cb_idx = routing.RegisterUnaryTransitCallback(demand_callback)
    vehicle_caps = [v.capacity for v in problem.vehicles]
    routing.AddDimensionWithVehicleCapacity(
        demand_cb_idx,
        0,
        vehicle_caps,
        True,
        "Capacity",
    )

    for vn_offset, vn in enumerate(problem.virtual_nodes):
        mat_node = num_depots + vn_offset
        r_idx = manager.NodeToIndex(mat_node)
        allowed_vehs: list[int] = []
        for v_idx, veh in enumerate(problem.vehicles):
            d_idx = problem.depot_index[veh.depot_id]
            d_stock = problem.depots[d_idx].available_stock.get(vn.resource_type, 0)
            if (
                vn.resource_type in veh.capabilities
                and d_stock >= vn.quantity
                and veh.capacity >= vn.quantity
                and problem.reachability_matrix[d_idx][mat_node]
            ):
                allowed_vehs.append(v_idx)

        if not allowed_vehs:
            routing.AddDisjunction([r_idx], 0)
            cp_solver.Add(routing.ActiveVar(r_idx) == 0)
        else:
            for v_idx in range(num_vehicles):
                if v_idx not in allowed_vehs:
                    routing.VehicleVar(r_idx).RemoveValue(v_idx)
            penalty = compute_drop_penalty(vn, use_equity=use_equity, alpha=alpha, lam=lam)
            routing.AddDisjunction([r_idx], penalty)

    for d_idx, depot in enumerate(problem.depots):
        depot_veh_indices = [vi for vi, v in enumerate(problem.vehicles) if v.depot_id == depot.depot_id]
        if not depot_veh_indices:
            continue
        for res in RESOURCE_TYPES:
            stock = depot.available_stock.get(res, 0)
            terms = []
            for vn_offset, vn in enumerate(problem.virtual_nodes):
                if vn.resource_type != res:
                    continue
                r_idx = manager.NodeToIndex(num_depots + vn_offset)
                for vi in depot_veh_indices:
                    terms.append((routing.VehicleVar(r_idx) == vi) * vn.quantity)
            if terms:
                cp_solver.Add(cp_solver.Sum(terms) <= stock)

    search_params = pywrapcp.DefaultRoutingSearchParameters()
    search_params.first_solution_strategy = routing_enums_pb2.FirstSolutionStrategy.PARALLEL_CHEAPEST_INSERTION
    search_params.local_search_metaheuristic = routing_enums_pb2.LocalSearchMetaheuristic.GUIDED_LOCAL_SEARCH
    limit = time_limit_sec if time_limit_sec is not None else settings.solver_time_limit_sec
    search_params.time_limit.seconds = max(1, int(limit))

    warm_used = False
    solution = None
    if initial_routes:
        try:
            init_assignment = routing.ReadAssignmentFromRoutes(initial_routes, True)
            if init_assignment is not None:
                solution = routing.SolveFromAssignmentWithParameters(init_assignment, search_params)
                warm_used = True
        except Exception:
            solution = None
            warm_used = False

    if solution is None:
        solution = routing.SolveWithParameters(search_params)

    solve_ms = round((time.perf_counter() - t0) * 1000.0, 3)

    if solution is None:
        return SolverResult(
            solver_name="ortools_md_cvrp",
            solver_status="NO_SOLUTION",
            objective_value=None,
            solve_time_ms=solve_ms,
            warm_start_used=warm_used,
            assignments=[],
            total_travel_time_sec=0.0,
        )

    assignments: list[SolverAssignment] = []
    total_travel_sec = 0.0
    routes_map: dict[str, list[int]] = {}

    for v_idx, veh in enumerate(problem.vehicles):
        index = routing.Start(v_idx)
        route_nodes: list[int] = []
        veh_route_indices: list[int] = []

        while not routing.IsEnd(index):
            node = manager.IndexToNode(index)
            route_nodes.append(node)
            if node >= num_depots:
                vn = problem.virtual_nodes[node - num_depots]
                eta = float(solution.Value(time_dim.CumulVar(index)))
                assignments.append(
                    SolverAssignment(
                        vehicle_id=veh.vehicle_id,
                        depot_id=veh.depot_id,
                        zone_id=vn.zone_id,
                        resource_type=vn.resource_type,
                        assigned_quantity=vn.quantity,
                        node_key=vn.node_key,
                        eta_sec=round(eta, 2),
                        is_handoff=vn.is_handoff,
                        handoff_location=vn.handoff_location,
                    )
                )
                veh_route_indices.append(node)
            prev_idx = index
            index = solution.Value(routing.NextVar(index))
            if not routing.IsEnd(index):
                total_travel_sec += float(routing.GetArcCostForVehicle(prev_idx, index, v_idx))
            elif len(route_nodes) > 1:
                total_travel_sec += float(routing.GetArcCostForVehicle(prev_idx, index, v_idx))

        end_node = manager.IndexToNode(index)
        route_nodes.append(end_node)
        routes_map[veh.vehicle_id] = veh_route_indices
        for a in assignments:
            if a.vehicle_id == veh.vehicle_id and not a.route_node_indices:
                a.route_node_indices = route_nodes

    status_map = {
        0: "ROUTING_NOT_SOLVED",
        1: "ROUTING_SUCCESS",
        2: "ROUTING_PARTIAL_SUCCESS_LOCAL_OPTIMUM_NOT_REACHED",
        3: "ROUTING_FAIL",
        4: "ROUTING_FAIL_TIMEOUT",
        5: "ROUTING_INVALID",
    }
    status_str = status_map.get(routing.status(), f"STATUS_{routing.status()}")

    return SolverResult(
        solver_name="ortools_md_cvrp",
        solver_status=status_str,
        objective_value=float(solution.ObjectiveValue()),
        solve_time_ms=solve_ms,
        warm_start_used=warm_used,
        assignments=assignments,
        total_travel_time_sec=round(total_travel_sec, 2),
        vehicle_routes_matrix_indices=routes_map,
    )
