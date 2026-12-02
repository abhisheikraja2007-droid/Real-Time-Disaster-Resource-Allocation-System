from datetime import datetime, timezone
from pathlib import Path
from fastapi.testclient import TestClient

from main import app
from road_graph import (
    build_synthetic_road_graph,
    load_road_graph,
    save_road_graph,
    shortest_path_route,
    update_edge_status,
)


def test_road_network_operations(tmp_path: Path) -> None:
    graph = build_synthetic_road_graph()
    pkl_path = tmp_path / "road_graph.pkl"
    save_road_graph(graph, pkl_path)
    loaded = load_road_graph(pkl_path)

    base_route = shortest_path_route(loaded, 12.98, 80.16, 13.18, 80.32)
    assert base_route.reachable is True
    assert len(base_route.route_coords) >= 2
    assert base_route.eta_sec > 0

    first_edge = base_route.edge_ids[0]
    assert update_edge_status(loaded, first_edge, "degraded", risk_multiplier=2.0) is True
    degraded_route = shortest_path_route(loaded, 12.98, 80.16, 13.18, 80.32)
    assert degraded_route.reachable is True

    for _, _, data in list(loaded.edges(data=True)):
        if data["v"] == "n_7_7":
            update_edge_status(loaded, data["edge_id"], "blocked")
    unreachable = shortest_path_route(loaded, 12.98, 80.16, 13.18, 80.32)
    assert unreachable.reachable is False


def test_api_triage_optimize_and_road_event() -> None:
    now = datetime(2026, 12, 2, 4, 30, tzinfo=timezone.utc).isoformat()
    with TestClient(app) as client:
        empty_triage = client.post(
            "/api/ml/triage",
            json={"incidents": [], "timestamp": now, "simulation_mode": True},
        )
        assert empty_triage.status_code == 200
        assert empty_triage.json()["processed_count"] == 0

        triage_resp = client.post(
            "/api/ml/triage",
            json={
                "incidents": [
                    {
                        "id": "sos_1",
                        "lat": 13.0827,
                        "lng": 80.2707,
                        "raw_text": "Need medical help urgently.",
                        "timestamp": now,
                        "source": "citizen",
                        "status": "received",
                    },
                    {
                        "id": "sos_2",
                        "lat": 13.0827,
                        "lng": 80.2707,
                        "raw_text": "Need medical help urgently.",
                        "timestamp": now,
                        "source": "citizen",
                        "status": "received",
                    },
                ],
                "timestamp": now,
                "simulation_mode": True,
            },
        )
        assert triage_resp.status_code == 200
        triage_data = triage_resp.json()
        assert triage_data["processed_count"] == 2
        assert triage_data["duplicate_count"] == 1
        assert len(triage_data["zones"]) == 1

        opt_resp = client.post(
            "/api/ml/optimize",
            json={
                "zones": triage_data["zones"],
                "depots": [
                    {
                        "depot_id": "depot_01",
                        "lat": 13.085,
                        "lng": 80.26,
                        "inventory": {"medical": 10, "food_water": 20, "rescue": 10},
                    }
                ],
                "vehicles": [
                    {
                        "vehicle_id": "veh_01",
                        "depot_id": "depot_01",
                        "lat": 13.085,
                        "lng": 80.26,
                        "capacity": 12,
                        "status": "idle",
                        "assigned_route": [],
                    }
                ],
                "road_segments": [],
                "simulation_mode": True,
            },
        )
        assert opt_resp.status_code == 200
        opt_data = opt_resp.json()
        assert opt_data["optimization_metadata"]["algorithm"] == "ortools_md_cvrp"
        assert len(opt_data["decisions"]) >= 1

        unknown_edge = client.post(
            "/api/ml/road-event",
            json={
                "event_id": "re_unknown",
                "edge_id": "edge_does_not_exist",
                "event_type": "road_closure",
                "severity": "high",
                "status": "blocked",
            },
        )
        assert unknown_edge.status_code == 200
        assert unknown_edge.json()["edge_found"] is False

        valid_edge = client.post(
            "/api/ml/road-event",
            json={
                "event_id": "re_001",
                "edge_id": "edge_001",
                "event_type": "road_closure",
                "severity": "high",
                "status": "blocked",
            },
        )
        assert valid_edge.status_code == 200
        assert valid_edge.json()["edge_found"] is True

        bad_payload = client.post("/api/ml/triage", json={"incidents": "invalid"})
        assert bad_payload.status_code == 422
