import time
from typing import Any, Optional

from explainability.decision_explainer import DecisionExplainer
from optimization.equity_metrics import compute_equity_metrics
from optimization.problem_builder import OptimizationProblem, RESOURCE_TYPES, build_optimization_problem
from optimization.reoptimizer import (
    PlanStore,
    StoredPlan,
    compute_state_diff,
    solve_with_warm_start_and_fallback,
)
from schemas import (
    Coordinate,
    DemandVector,
    DispatchDecision,
    OptimizationMetadata,
    OptimizeRequest,
    OptimizeResponse,
)
from services.routing_service import DynamicRoutingEngine


def _build_payload(resource_type: str, qty: int) -> DemandVector:
    return DemandVector(
        medical=qty if resource_type == "medical" else 0,
        food_water=qty if resource_type == "food_water" else 0,
        rescue=qty if resource_type == "rescue" else 0,
        shelter=0,
    )


def run_optimization(
    request: OptimizeRequest,
    routing_engine: DynamicRoutingEngine,
    plan_store: PlanStore,
) -> tuple[OptimizeResponse, dict[str, list[str]]]:
    t0 = time.perf_counter()
    prev_plan = plan_store.get(request.previous_plan_version)
    locked_vids = prev_plan.locked_vehicle_ids if prev_plan else set()
    locked_assignments = (
        [a for a in prev_plan.assignments if a.get("node_key") in prev_plan.locked_node_keys]
        if prev_plan
        else []
    )

    if not request.zones or not request.depots or not request.vehicles:
        elapsed = round((time.perf_counter() - t0) * 1000.0, 3)
        plan_ver = plan_store.next_version()
        return (
            OptimizeResponse(
                success=True,
                decisions=[],
                unassigned_zones=[z.zone_id for z in request.zones],
                optimization_metadata=OptimizationMetadata(
                    algorithm="ortools_md_cvrp_phase3",
                    processing_time_ms=elapsed,
                ),
                plan_version=plan_ver,
                previous_plan_version=prev_plan.plan_version if prev_plan else None,
                graph_version=routing_engine.graph_version,
                solver_status="EMPTY_INPUT",
                solver_metrics={"solve_time_ms": 0.0, "constraint_violation_count": 0},
                assignments=[],
                diffs={"added": [], "rerouted": [], "cancelled": [], "unchanged": []},
                unfulfilled_demand=[],
            ),
            {},
        )

    problem: OptimizationProblem = build_optimization_problem(
        zones=request.zones,
        depots=request.depots,
        vehicles=request.vehicles,
        routing_engine=routing_engine,
        problem_version=request.problem_version or "problem_001",
        locked_vehicle_ids=locked_vids,
    )

    solver_res, violation_count = solve_with_warm_start_and_fallback(
        problem,
        prev_plan=prev_plan,
        use_equity=True,
    )

    zone_map = {z.zone_id: z for z in request.zones}
    depot_map = {d.depot_id: d for d in request.depots}
    chunk_counts_by_zone_res: dict[tuple[str, str], int] = {}
    for vn in problem.virtual_nodes:
        chunk_counts_by_zone_res[(vn.zone_id, vn.resource_type)] = (
            chunk_counts_by_zone_res.get((vn.zone_id, vn.resource_type), 0) + 1
        )

    decisions: list[DispatchDecision] = []
    rich_assignments: list[dict[str, Any]] = list(locked_assignments)
    decision_edges: dict[str, list[str]] = {}
    plan_ver = plan_store.next_version()
    zone_assigned_totals: dict[tuple[str, str], int] = {}

    for la in locked_assignments:
        zone_assigned_totals[(la["zone_id"], la["resource_type"])] = (
            zone_assigned_totals.get((la["zone_id"], la["resource_type"]), 0) + la["assigned_quantity"]
        )

    for idx, sa in enumerate(solver_res.assignments, start=1):
        depot = depot_map[sa.depot_id]
        zone = zone_map[sa.zone_id]
        target_lat = float(sa.handoff_location["latitude"]) if sa.is_handoff and sa.handoff_location else zone.center_lat
        target_lng = float(sa.handoff_location["longitude"]) if sa.is_handoff and sa.handoff_location else zone.center_lng

        route_info = routing_engine.compute_route(depot.lat, depot.lng, target_lat, target_lng)
        coords_list = route_info.get("route_coords", [])
        route_coords = [Coordinate(lat=c[0], lng=c[1]) for c in coords_list]

        tags = [f"urgency_{round(zone.urgency_score, 1)}"]
        if zone.unfulfilled_time_mins >= 20.0:
            tags.append("high_unfulfilled_wait")
        if any(f.detected for f in zone.vulnerability_flags.values()):
            tags.append("vulnerability_priority")
        total_chunks = chunk_counts_by_zone_res.get((sa.zone_id, sa.resource_type), 1)
        if total_chunks > 1:
            tags.append(f"split_load_{total_chunks}_chunks")
        if route_info.get("risk_multiplier", 1.0) > 1.05:
            tags.append("rerouted_flood_risk")
        if sa.is_handoff:
            tags.append("handoff_required")

        alloc_id = f"alloc_{plan_ver}_{idx:04d}"
        payload = _build_payload(sa.resource_type, sa.assigned_quantity)

        decision = DispatchDecision(
            allocation_id=alloc_id,
            vehicle_id=sa.vehicle_id,
            from_depot=sa.depot_id,
            to_zone=sa.zone_id,
            payload=payload,
            route_coords=route_coords,
            eta_sec=float(route_info.get("eta_sec", sa.eta_sec)),
            explanation_tags=tags,
            plan_version=plan_ver,
            is_handoff=sa.is_handoff,
            graph_version=problem.graph_version,
        )
        decisions.append(decision)
        zone_assigned_totals[(sa.zone_id, sa.resource_type)] = (
            zone_assigned_totals.get((sa.zone_id, sa.resource_type), 0) + sa.assigned_quantity
        )

        rich_assignments.append(
            {
                "assignment_id": alloc_id,
                "node_key": sa.node_key,
                "plan_version": plan_ver,
                "vehicle_id": sa.vehicle_id,
                "depot_id": sa.depot_id,
                "zone_id": sa.zone_id,
                "resource_type": sa.resource_type,
                "assigned_quantity": sa.assigned_quantity,
                "route_coords": coords_list,
                "eta_sec": float(route_info.get("eta_sec", sa.eta_sec)),
                "base_eta_sec": route_info.get("base_eta_sec"),
                "payload": payload.model_dump(),
                "is_handoff": sa.is_handoff,
                "handoff_location": sa.handoff_location,
                "explanation_tags": tags,
                "locked": False,
                "graph_version": problem.graph_version,
            }
        )

    diffs = compute_state_diff(prev_plan, rich_assignments)
    diff_status_by_id = {}
    for bucket in ("added", "rerouted", "unchanged"):
        for item in diffs[bucket]:
            if "assignment_id" in item:
                diff_status_by_id[item["assignment_id"]] = bucket
    for dec in decisions:
        dec.diff_status = diff_status_by_id.get(dec.allocation_id, "added")

    unfulfilled_summary: list[dict[str, Any]] = []
    unassigned_zones: list[str] = list(problem.unreachable_zones)

    for zid, dem_map in problem.zone_original_demand.items():
        z_fully_unserved = True
        for res in RESOURCE_TYPES:
            orig = dem_map.get(res, 0)
            if orig <= 0:
                continue
            ass = zone_assigned_totals.get((zid, res), 0)
            if ass > 0:
                z_fully_unserved = False
            unf = max(0, orig - ass)
            if unf > 0:
                meta = problem.zone_metadata.get(zid, {})
                reason = "route_unreachable" if not meta.get("reachable", True) and not meta.get("is_handoff", False) else "capacity_or_inventory_limit"
                unfulfilled_summary.append(
                    {
                        "zone_id": zid,
                        "resource_type": res,
                        "original_demand": orig,
                        "assigned_demand": ass,
                        "delivered_demand": 0,
                        "unfulfilled_demand": unf,
                        "reason": reason,
                        "reachable": meta.get("reachable", True),
                    }
                )
        if z_fully_unserved and zid not in unassigned_zones:
            unassigned_zones.append(zid)

    eq_metrics = compute_equity_metrics(problem, solver_res.assignments)
    total_ms = round((time.perf_counter() - t0) * 1000.0, 3)

    solver_metrics = {
        "solve_time_ms": solver_res.solve_time_ms,
        "problem_build_time_ms": problem.build_time_ms,
        "warm_start_used": solver_res.warm_start_used,
        "solver_status": solver_res.solver_status,
        "objective_value": solver_res.objective_value,
        "total_travel_time_sec": solver_res.total_travel_time_sec,
        "constraint_violation_count": violation_count,
        "unfulfilled_demand_count": len(unfulfilled_summary),
        **eq_metrics,
    }

    explainer = DecisionExplainer()
    for dec in decisions:
        dec.explanation = explainer.explain_dispatch_decision(
            decision=dec,
            zone=zone_map.get(dec.to_zone),
            routing_engine=routing_engine,
            solver_metrics=solver_metrics,
            is_locked=(dec.vehicle_id in locked_vids),
        )

    plan_store.save(
        StoredPlan(
            plan_version=plan_ver,
            problem_version=problem.problem_version,
            graph_version=problem.graph_version,
            assignments=rich_assignments,
            locked_node_keys=prev_plan.locked_node_keys.copy() if prev_plan else set(),
            locked_vehicle_ids=prev_plan.locked_vehicle_ids.copy() if prev_plan else set(),
            solver_metrics=solver_metrics,
        )
    )

    return (
        OptimizeResponse(
            success=(violation_count == 0),
            decisions=decisions,
            unassigned_zones=unassigned_zones,
            optimization_metadata=OptimizationMetadata(
                algorithm=solver_res.solver_name,
                processing_time_ms=total_ms,
            ),
            plan_version=plan_ver,
            previous_plan_version=prev_plan.plan_version if prev_plan else None,
            graph_version=problem.graph_version,
            solver_status=solver_res.solver_status,
            solver_metrics=solver_metrics,
            assignments=rich_assignments,
            diffs=diffs,
            unfulfilled_demand=unfulfilled_summary,
        ),
        decision_edges,
    )
