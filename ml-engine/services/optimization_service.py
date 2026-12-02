import time
import networkx as nx

from road_graph import shortest_path_route, update_edge_status
from schemas import (
    DemandVector,
    Depot,
    DispatchDecision,
    OptimizationMetadata,
    OptimizeRequest,
    OptimizeResponse,
    ZoneState,
)


def _allocate_payload(zone: ZoneState, depot: Depot, capacity: int) -> DemandVector | None:
    rem = capacity
    med = min(zone.demand_vector.medical, depot.inventory.medical, rem)
    rem -= med
    fw = min(zone.demand_vector.food_water, depot.inventory.food_water, rem)
    rem -= fw
    res = min(zone.demand_vector.rescue, depot.inventory.rescue, rem)

    if med + fw + res == 0:
        return None

    depot.inventory.medical -= med
    depot.inventory.food_water -= fw
    depot.inventory.rescue -= res

    return DemandVector(medical=med, food_water=fw, rescue=res, shelter=0)


def run_optimization(
    request: OptimizeRequest,
    base_graph: nx.DiGraph,
) -> tuple[OptimizeResponse, dict[str, list[str]]]:
    start = time.perf_counter()

    if not request.zones or not request.depots or not request.vehicles:
        elapsed = round((time.perf_counter() - start) * 1000.0, 3)
        return (
            OptimizeResponse(
                success=True,
                decisions=[],
                unassigned_zones=[z.zone_id for z in request.zones],
                optimization_metadata=OptimizationMetadata(
                    algorithm="phase_0_mock",
                    processing_time_ms=elapsed,
                ),
            ),
            {},
        )

    working_graph = base_graph.copy()
    for seg in request.road_segments:
        update_edge_status(
            working_graph,
            seg.edge_id,
            seg.status,
            risk_multiplier=seg.risk_multiplier,
        )

    depots_by_id = {d.depot_id: d.model_copy(deep=True) for d in request.depots}
    idle_vehicles = [
        v for v in request.vehicles
        if v.status == "idle" and v.depot_id in depots_by_id
    ]
    sorted_zones = sorted(request.zones, key=lambda z: z.urgency_score, reverse=True)

    decisions: list[DispatchDecision] = []
    decision_edges: dict[str, list[str]] = {}
    unassigned_zones: list[str] = []
    alloc_idx = 1

    for zone in sorted_zones:
        best_candidate = None
        best_route = None

        for veh in idle_vehicles:
            depot = depots_by_id[veh.depot_id]
            if (
                min(zone.demand_vector.medical, depot.inventory.medical)
                + min(zone.demand_vector.food_water, depot.inventory.food_water)
                + min(zone.demand_vector.rescue, depot.inventory.rescue)
            ) == 0:
                continue

            route = shortest_path_route(
                working_graph,
                veh.lat,
                veh.lng,
                zone.center_lat,
                zone.center_lng,
            )
            if not route.reachable:
                continue

            if best_route is None or route.eta_sec < best_route.eta_sec:
                best_candidate = veh
                best_route = route

        if best_candidate is None or best_route is None:
            unassigned_zones.append(zone.zone_id)
            continue

        depot = depots_by_id[best_candidate.depot_id]
        payload = _allocate_payload(zone, depot, best_candidate.capacity)
        if payload is None:
            unassigned_zones.append(zone.zone_id)
            continue

        idle_vehicles.remove(best_candidate)
        tags = [
            "phase_0_greedy_mock",
            f"urgency_{int(zone.urgency_score)}",
            f"depot_{depot.depot_id}",
        ]
        if payload.medical > 0:
            tags.append("medical_dispatch")
        if payload.rescue > 0:
            tags.append("rescue_dispatch")
        if payload.food_water > 0:
            tags.append("supply_dispatch")

        decision = DispatchDecision(
            allocation_id=f"alloc_{alloc_idx:04d}",
            vehicle_id=best_candidate.vehicle_id,
            from_depot=depot.depot_id,
            to_zone=zone.zone_id,
            payload=payload,
            route_coords=best_route.route_coords,
            eta_sec=best_route.eta_sec,
            explanation_tags=tags,
        )
        decisions.append(decision)
        decision_edges[decision.allocation_id] = best_route.edge_ids
        alloc_idx += 1

    elapsed = round((time.perf_counter() - start) * 1000.0, 3)
    return (
        OptimizeResponse(
            success=True,
            decisions=decisions,
            unassigned_zones=unassigned_zones,
            optimization_metadata=OptimizationMetadata(
                algorithm="phase_0_mock",
                processing_time_ms=elapsed,
            ),
        ),
        decision_edges,
    )
