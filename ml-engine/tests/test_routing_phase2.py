from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import statistics
import time

from fastapi.testclient import TestClient
import networkx as nx

from geospatial.edge_features import SRTMElevationSampler, enrich_graph_edges, tile_name_for_coord
from geospatial.road_graph import load_best_road_graph
from main import app
from models.road_risk_model import DynamicIncidentSignal, RoadRiskModel, WeatherObservation, WeatherProvider
from road_graph import build_synthetic_road_graph
from services.routing_service import DynamicRoutingEngine, ortools_cost_matrix


def _make_multigraph() -> nx.MultiDiGraph:
    g = build_synthetic_road_graph()
    mg = nx.MultiDiGraph()
    mg.graph.update(g.graph)
    for nid, d in g.nodes(data=True):
        mg.add_node(nid, x=d["lng"], y=d["lat"], lng=d["lng"], lat=d["lat"])
    for u, v, d in g.edges(data=True):
        mg.add_edge(u, v, **d)
    return mg


def test_srtm_dem_sampling_and_edge_enrichment() -> None:
    assert tile_name_for_coord(13.0827, 80.2707) == "N13E080.hgt"
    assert tile_name_for_coord(12.9850, 80.2200) == "N12E080.hgt"

    sampler = SRTMElevationSampler()
    if sampler.tile_metadata:
        el = sampler.sample_point(13.0827, 80.2707)
        assert el is not None
        samples, crossed = sampler.sample_segment(12.99, 80.22, 13.02, 80.22)
        assert len(samples) >= 2
        assert crossed is True
    sampler.close()

    mg = _make_multigraph()
    report = enrich_graph_edges(mg)
    assert report["total_edges"] == mg.number_of_edges()
    if sampler.tile_metadata:
        assert report["sampled_edges"] > 0


def test_graph_loader_and_fallback_reporting() -> None:
    res = load_best_road_graph()
    assert res.node_count > 0
    assert res.edge_count > 0
    assert res.graph_source != ""


def test_terrain_risk_low_vs_elevated_and_overrides() -> None:
    model = RoadRiskModel()
    wp = WeatherProvider()
    now = datetime(2026, 12, 2, 5, 0, tzinfo=timezone.utc)
    wp.update(WeatherObservation(timestamp=now, lat=13.08, lng=80.27, rainfall_rate_mm_hr=40.0, rainfall_3h_mm=80.0))
    tel = wp.get_telemetry(now)

    low_edge = {"min_elevation_m": 1.8, "road_class_weight": 0.70, "is_bridge": False}
    high_edge = {"min_elevation_m": 15.0, "road_class_weight": 0.45, "is_bridge": False}

    r_low = model.estimate_edge_risk("e_low", low_edge, 13.05, 80.25, tel, [], 1, now)
    r_high = model.estimate_edge_risk("e_high", high_edge, 13.05, 80.25, tel, [], 1, now)
    assert r_low.blockage_probability > r_high.blockage_probability
    assert 1.0 <= r_low.risk_multiplier <= 5.0

    # Stale weather fallback
    stale_tel = wp.get_telemetry(now + timedelta(hours=2))
    assert stale_tel["stale"] is True
    assert stale_tel["available"] is False

    # Responder confirmed blockage overrides everything
    confirmed = [
        DynamicIncidentSignal("ev1", 13.05, 80.25, "road_closure", 0.99, "responder", now, confirmed_blocked=True)
    ]
    r_blk = model.estimate_edge_risk("e_high", high_edge, 13.05, 80.25, tel, confirmed, 2, now)
    assert r_blk.status == "blocked"
    assert r_blk.blockage_probability == 1.0
    assert r_blk.risk_multiplier == 5.0

    # Severe flood corroboration (>= 2 independent sources)
    flood_sigs = [
        DynamicIncidentSignal("f1", 13.05, 80.25, "rising_water", 0.95, "citizen", now, cluster_id="c1"),
        DynamicIncidentSignal("f2", 13.05, 80.25, "rising_water", 0.95, "sensor", now, cluster_id="c2"),
        DynamicIncidentSignal("f3", 13.05, 80.25, "infrastructure_collapse", 0.95, "responder", now, cluster_id="c3"),
    ]
    r_sev = model.estimate_edge_risk("e_low", low_edge, 13.05, 80.25, tel, flood_sigs, 3, now)
    assert r_sev.blockage_probability >= 0.85
    assert r_sev.status == "degraded"
    assert r_sev.risk_multiplier >= 3.5
    assert "high_flood_risk" in r_sev.warning_tags


def test_closure_simulation_disconnected_zone_and_matrix_cache() -> None:
    mg = _make_multigraph()
    enrich_graph_edges(mg)
    engine = DynamicRoutingEngine(mg, graph_source="test_multigraph", is_synthetic=True, terrain_enriched=True)

    # Normal route
    r0 = engine.compute_route(12.98, 80.16, 13.18, 80.32)
    assert r0["reachable"] is True
    assert len(r0["route_coords"]) >= 2

    # Matrix cold vs warm
    origins = [
        {"id": "d1", "latitude": 13.085, "longitude": 80.260},
        {"id": "d2", "latitude": 13.035, "longitude": 80.230},
        {"id": "d3", "latitude": 13.130, "longitude": 80.280},
    ]
    dests = [
        {"id": "z1", "latitude": 13.0827, "longitude": 80.2707},
        {"id": "z2", "latitude": 13.0068, "longitude": 80.2574},
        {"id": "s1", "latitude": 13.0720, "longitude": 80.2450},
    ]
    m_cold = engine.compute_travel_matrix(origins, dests)
    assert m_cold["cache_hit"] is False
    assert len(m_cold["durations_sec"]) == 3
    assert len(m_cold["durations_sec"][0]) == 3

    warm_lats: list[float] = []
    for _ in range(15):
        t0 = time.perf_counter()
        m_warm = engine.compute_travel_matrix(origins, dests)
        warm_lats.append((time.perf_counter() - t0) * 1000.0)
        assert m_warm["cache_hit"] is True

    # Scripted closures at t=12, 24, 38
    v_before = engine.graph_version
    for idx, tick in enumerate((12, 24, 38), start=1):
        eid = f"edge_{idx:03d}"
        res = engine.apply_spatial_event(
            event_id=f"sim_closure_{tick}",
            event_type="road_closure",
            lat=13.05,
            lng=80.25,
            confidence=0.95,
            source="responder",
            status="blocked",
            edge_id=eid,
        )
        assert res["duplicate_event"] is False
    assert engine.graph_version == v_before + 3

    # Duplicate event ignored
    dup = engine.apply_spatial_event("sim_closure_12", "road_closure", 13.05, 80.25, edge_id="edge_001")
    assert dup["duplicate_event"] is True

    # Matrix cache invalidated after version bump
    m_after = engine.compute_travel_matrix(origins, dests)
    assert m_after["cache_hit"] is False
    assert m_after["graph_version"] == engine.graph_version

    # Disconnected zone test: block all incoming edges to n_7_7
    for u, v, k, d in list(engine.graph.edges(keys=True, data=True)):
        if v == "n_7_7":
            engine.apply_spatial_event(
                event_id=f"iso_{u}_{k}",
                event_type="road_closure",
                lat=13.18,
                lng=80.32,
                confidence=1.0,
                source="responder",
                status="blocked",
                edge_id=d["edge_id"],
            )
    iso_route = engine.compute_route(12.98, 80.16, 13.18, 80.32)
    assert iso_route["reachable"] is False
    assert iso_route["nearest_reachable_handoff"] is not None
    assert iso_route["recommended_transfer"] == "boat_or_airlift_assessment"

    m_iso = engine.compute_travel_matrix([{"id": "d1", "latitude": 12.98, "longitude": 80.16}], [{"id": "z_iso", "latitude": 13.18, "longitude": 80.32}])
    assert m_iso["reachable"][0][0] is False
    assert m_iso["durations_sec"][0][0] is None
    cost_mat = ortools_cost_matrix(m_iso)
    assert cost_mat[0][0] == 999_999

    bench = {
        "node_count": mg.number_of_nodes(),
        "edge_count": mg.number_of_edges(),
        "matrix_dims": "3x3",
        "cold_ms": m_cold["computation_ms"],
        "warm_avg_ms": round(statistics.mean(warm_lats), 4),
        "warm_p95_ms": round(sorted(warm_lats)[int(0.95 * (len(warm_lats) - 1))], 4),
    }
    rep_path = Path(__file__).resolve().parent.parent / "data" / "reports" / "routing_benchmark_report.json"
    rep_path.parent.mkdir(parents=True, exist_ok=True)
    rep_path.write_text(json.dumps(bench, indent=2), encoding="utf-8")


def test_phase2_fastapi_endpoints() -> None:
    with TestClient(app) as client:
        gs = client.get("/api/ml/graph-status")
        assert gs.status_code == 200
        assert gs.json()["graph_loaded"] is True

        wx = client.post("/api/ml/weather", json={"rainfall_rate_mm_hr": 35.0, "rainfall_3h_mm": 60.0})
        assert wx.status_code == 200

        mat = client.post(
            "/api/ml/travel-matrix",
            json={
                "origins": [{"id": "d1", "latitude": 13.085, "longitude": 80.260}],
                "destinations": [{"id": "z1", "latitude": 13.0827, "longitude": 80.2707}],
            },
        )
        assert mat.status_code == 200
        assert mat.json()["reachable"] == [[True]]

        rt = client.post(
            "/api/ml/route",
            json={"origin_lat": 13.085, "origin_lng": 80.260, "dest_lat": 13.0068, "dest_lng": 80.2574},
        )
        assert rt.status_code == 200
        assert rt.json()["reachable"] is True

        sp_ev = client.post(
            "/api/ml/road-event",
            json={
                "event_id": "api_sp_1",
                "event_type": "rising_water",
                "latitude": 13.05,
                "longitude": 80.25,
                "confidence": 0.94,
                "source": "responder",
                "status": "active",
            },
        )
        assert sp_ev.status_code == 200
        assert sp_ev.json()["success"] is True
