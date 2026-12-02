from dependencies import EngineState
from road_graph import shortest_path_route, update_edge_status
from schemas import AffectedRoute, RoadEventRequest, RoadEventResponse
from spatial_grid import h3_to_center


def process_road_event(
    event: RoadEventRequest,
    state: EngineState,
) -> RoadEventResponse:
    graph = state.road_graph
    edge_found = update_edge_status(
        graph,
        edge_id=event.edge_id,
        status=event.status,
        risk_multiplier=event.risk_multiplier,
    )
    version = int(graph.graph.get("graph_version", 1))

    if not edge_found:
        return RoadEventResponse(
            success=False,
            event_id=event.event_id,
            edge_id=event.edge_id,
            edge_found=False,
            affected_routes=[],
            rerouting_required=False,
            updated_graph_version=version,
            message=f"Edge '{event.edge_id}' not found in road graph",
        )

    affected_routes: list[AffectedRoute] = []
    rerouting_required = False

    for decision in state.active_decisions:
        used_edges = state.decision_edges.get(decision.allocation_id, [])
        if event.edge_id not in used_edges:
            continue

        rerouting_required = True
        if not decision.route_coords:
            affected_routes.append(
                AffectedRoute(
                    vehicle_id=decision.vehicle_id,
                    from_depot=decision.from_depot,
                    to_zone=decision.to_zone,
                    rerouted=False,
                    reason="Original decision has no start coordinates",
                )
            )
            continue

        start_coord = decision.route_coords[0]
        end_lat, end_lng = h3_to_center(decision.to_zone)
        new_route = shortest_path_route(
            graph,
            start_coord.lat,
            start_coord.lng,
            end_lat,
            end_lng,
        )
        if not new_route.reachable:
            affected_routes.append(
                AffectedRoute(
                    vehicle_id=decision.vehicle_id,
                    from_depot=decision.from_depot,
                    to_zone=decision.to_zone,
                    rerouted=False,
                    reason="No valid alternative route available after road event",
                )
            )
        else:
            decision.route_coords = new_route.route_coords
            decision.eta_sec = new_route.eta_sec
            state.decision_edges[decision.allocation_id] = new_route.edge_ids
            affected_routes.append(
                AffectedRoute(
                    vehicle_id=decision.vehicle_id,
                    from_depot=decision.from_depot,
                    to_zone=decision.to_zone,
                    rerouted=True,
                    new_route_coords=new_route.route_coords,
                    new_eta_sec=new_route.eta_sec,
                    reason=f"Rerouted due to {event.event_type} on {event.edge_id}",
                )
            )

    return RoadEventResponse(
        success=True,
        event_id=event.event_id,
        edge_id=event.edge_id,
        edge_found=True,
        affected_routes=affected_routes,
        rerouting_required=rerouting_required,
        updated_graph_version=version,
        message=f"Updated {event.edge_id} to status '{event.status}'",
    )
