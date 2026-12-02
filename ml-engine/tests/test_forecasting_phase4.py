from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import statistics
import time

from fastapi.testclient import TestClient
import h3
import networkx as nx
import pandas as pd

from forecasting.dataset_builder import validate_forecast_dataset
from forecasting.feature_builder import build_zone_features
from forecasting.prepositioner import RecommendationStore, generate_preposition_recommendations
from forecasting.zone_history import ZoneHistoryStore, ZoneObservation
from geospatial.edge_features import enrich_graph_edges
from main import app
from models.demand_forecaster import DemandForecaster
from models.road_risk_model import WeatherObservation
from road_graph import build_synthetic_road_graph
from schemas import DemandVector, Depot, DepotInventory, Vehicle, ZoneState
from services.routing_service import DynamicRoutingEngine

REPORTS_DIR = Path(__file__).resolve().parent.parent / "data" / "reports"


def _make_engine() -> DynamicRoutingEngine:
    g = build_synthetic_road_graph()
    mg = nx.MultiDiGraph()
    mg.graph.update(g.graph)
    for nid, d in g.nodes(data=True):
        mg.add_node(nid, x=d["lng"], y=d["lat"], lng=d["lng"], lat=d["lat"])
    for u, v, d in g.edges(data=True):
        mg.add_edge(u, v, **d)
    enrich_graph_edges(mg)
    return DynamicRoutingEngine(mg, graph_source="test_phase4", is_synthetic=True, terrain_enriched=True)


def test_zone_history_store_and_feature_builder() -> None:
    store = ZoneHistoryStore(bucket_minutes=5, retention_minutes=120)
    z1 = h3.latlng_to_cell(13.0827, 80.2707, 8)
    z_nb = [n for n in h3.grid_disk(z1, 1) if n != z1][0]
    t0 = datetime(2026, 12, 2, 5, 0, tzinfo=timezone.utc)

    assert store.add_observation(
        ZoneObservation(z1, t0, "i1", 75.0, 0.9, DemandVector(medical=5, food_water=10, rescue=4, shelter=0), 13.0827, 80.2707)
    ) is True
    assert store.add_observation(
        ZoneObservation(z1, t0, "i1", 75.0, 0.9, DemandVector(medical=5, food_water=10, rescue=4, shelter=0), 13.0827, 80.2707)
    ) is False
    assert store.add_observation(
        ZoneObservation(z1, t0 - timedelta(minutes=10), "i2", 60.0, 0.85, DemandVector(food_water=20), 13.0827, 80.2707)
    ) is True
    assert store.add_observation(
        ZoneObservation(z_nb, t0, "i3", 82.0, 0.9, DemandVector(rescue=6), 13.085, 80.275)
    ) is True

    w15 = store.query_window(z1, t0, 15)
    assert w15["sos_count"] == 2
    assert w15["food_water"] == 30

    engine = _make_engine()
    feat = build_zone_features(z1, store, t0, routing_engine=engine)
    assert feat["features"]["sos_count_15m"] == 2.0
    assert feat["features"]["neighbor_active_zone_count"] >= 1.0
    assert feat["history_coverage"] > 0.0

    store.cleanup(t0 + timedelta(minutes=130))
    assert store.query_window(z1, t0 + timedelta(minutes=130), 120)["sos_count"] == 0


def test_forecast_dataset_leakage_and_quantile_model() -> None:
    csv_path = Path(__file__).resolve().parent.parent / "data" / "forecast_train.csv"
    df = pd.read_csv(csv_path)
    assert validate_forecast_dataset(df) is True

    forecaster = DemandForecaster()
    forecaster.load()
    assert forecaster.loaded is True
    assert forecaster.fallback_active is False

    steady = {
        "sos_count_15m": 1.0, "sos_count_30m": 2.0, "sos_count_60m": 4.0,
        "sos_rate_15m": 0.06, "sos_rate_30m": 0.06, "sos_rate_60m": 0.06,
        "sos_accel_15m_vs_60m": 0.0,
        "medical_demand_15m": 0.0, "medical_demand_30m": 1.0, "medical_demand_60m": 2.0,
        "food_water_demand_15m": 2.0, "food_water_demand_30m": 5.0, "food_water_demand_60m": 10.0,
        "rescue_demand_15m": 0.0, "rescue_demand_30m": 1.0, "rescue_demand_60m": 2.0,
        "shelter_demand_15m": 0.0, "shelter_demand_30m": 1.0, "shelter_demand_60m": 2.0,
        "neighbor_urgency_mean": 20.0, "neighbor_urgency_max": 25.0,
        "neighbor_sos_rate_15m": 0.05, "neighbor_active_zone_count": 1.0,
        "mean_elevation_m": 10.0, "min_elevation_m": 8.0,
        "rainfall_rate_mm_hr": 2.0, "rainfall_3h_mm": 5.0,
        "blockage_probability": 0.05, "risk_multiplier": 1.05,
        "degraded_edge_count": 0.0, "nearby_blocked_edge_count": 0.0,
        "hour_sin": 0.0, "hour_cos": 1.0, "time_since_last_sos_mins": 10.0,
    }
    surge = {
        "sos_count_15m": 14.0, "sos_count_30m": 22.0, "sos_count_60m": 30.0,
        "sos_rate_15m": 0.93, "sos_rate_30m": 0.73, "sos_rate_60m": 0.50,
        "sos_accel_15m_vs_60m": 0.43,
        "medical_demand_15m": 18.0, "medical_demand_30m": 28.0, "medical_demand_60m": 38.0,
        "food_water_demand_15m": 60.0, "food_water_demand_30m": 95.0, "food_water_demand_60m": 130.0,
        "rescue_demand_15m": 20.0, "rescue_demand_30m": 32.0, "rescue_demand_60m": 42.0,
        "shelter_demand_15m": 30.0, "shelter_demand_30m": 45.0, "shelter_demand_60m": 60.0,
        "neighbor_urgency_mean": 78.0, "neighbor_urgency_max": 92.0,
        "neighbor_sos_rate_15m": 0.65, "neighbor_active_zone_count": 4.0,
        "mean_elevation_m": 2.5, "min_elevation_m": 1.5,
        "rainfall_rate_mm_hr": 45.0, "rainfall_3h_mm": 95.0,
        "blockage_probability": 0.74, "risk_multiplier": 2.35,
        "degraded_edge_count": 2.0, "nearby_blocked_edge_count": 1.0,
        "hour_sin": 0.5, "hour_cos": 0.86, "time_since_last_sos_mins": 0.0,
    }

    p_steady = forecaster.predict(steady)
    p_surge = forecaster.predict(surge)
    for res in ("medical", "food_water", "rescue", "shelter"):
        for h in (60, 120):
            assert p_surge[res][f"p85_{h}m"] >= p_surge[res][f"p50_{h}m"] >= 0.0
    assert sum(p_surge[r]["p50_60m"] for r in ("medical", "food_water", "rescue", "shelter")) > sum(
        p_steady[r]["p50_60m"] for r in ("medical", "food_water", "rescue", "shelter")
    )

    fb = DemandForecaster(artifacts_dir=Path("non_existent_dir"))
    fb.load()
    assert fb.fallback_active is True
    assert fb.predict(surge)["food_water"]["p85_60m"] >= fb.predict(surge)["food_water"]["p50_60m"]


def test_advisory_prepositioning_and_active_dispatch_protection() -> None:
    engine = _make_engine()
    for _, nd in engine.graph.nodes(data=True):
        nd["elevation_m"] = 12.0 if nd["lat"] > 13.05 else 3.0

    rec_store = RecommendationStore()
    z_surge = h3.latlng_to_cell(13.0827, 80.2707, 8)
    z_depot = h3.latlng_to_cell(13.035, 80.230, 8)
    zones = {
        z_surge: ZoneState(zone_id=z_surge, center_lat=13.0827, center_lng=80.2707, urgency_score=85.0, demand_vector=DemandVector(food_water=60), unfulfilled_time_mins=20.0, incident_count=5),
        z_depot: ZoneState(zone_id=z_depot, center_lat=13.035, center_lng=80.230, urgency_score=15.0, demand_vector=DemandVector(), unfulfilled_time_mins=0.0, incident_count=0),
    }
    depots = [Depot(depot_id="d1", lat=13.035, lng=80.230, inventory=DepotInventory(medical=30, food_water=100, rescue=20))]
    vehicles = [
        Vehicle(vehicle_id="v_idle", depot_id="d1", lat=13.035, lng=80.230, capacity=50, status="idle"),
        Vehicle(vehicle_id="v_busy", depot_id="d1", lat=13.035, lng=80.230, capacity=50, status="en_route"),
    ]
    forecasts = [
        {"zone_id": z_surge, "surge_risk_score": 0.78, "anticipated_blockage": True},
    ]

    recs, _ = generate_preposition_recommendations(
        forecasts=forecasts,
        zones_by_id=zones,
        depots=depots,
        vehicles=vehicles,
        routing_engine=engine,
        rec_store=rec_store,
        forecast_version="f_001",
    )
    assert len(recs) == 1
    assert recs[0]["vehicle_id"] == "v_idle"
    assert recs[0]["priority"] == "advisory_preposition"
    assert recs[0]["requires_coordinator_approval"] is True
    assert recs[0]["staging_elevation_m"] >= 8.0

    # Duplicate suppressed
    recs2, _ = generate_preposition_recommendations(
        forecasts=forecasts, zones_by_id=zones, depots=depots, vehicles=vehicles,
        routing_engine=engine, rec_store=rec_store, forecast_version="f_002",
    )
    assert len(recs2) == 0


def test_forecast_api_and_latency_benchmark() -> None:
    z1 = h3.latlng_to_cell(13.0827, 80.2707, 8)
    z2 = h3.latlng_to_cell(13.0068, 80.2574, 8)
    now = datetime.now(timezone.utc).isoformat()

    with TestClient(app) as client:
        client.post(
            "/api/ml/triage",
            json={
                "incidents": [
                    {"id": "fc_i1", "lat": 13.0827, "lng": 80.2707, "raw_text": "15 people trapped in water", "timestamp": now, "source": "citizen", "status": "received"},
                    {"id": "fc_i2", "lat": 13.0068, "lng": 80.2574, "raw_text": "need food and water urgently", "timestamp": now, "source": "responder", "status": "received"},
                ],
                "timestamp": now,
                "simulation_mode": True,
            },
        )

        # Warm benchmark (forecast-only)
        lats: list[float] = []
        for _ in range(12):
            t0 = time.perf_counter()
            r = client.post("/api/ml/forecast", json={"zone_ids": [z1, z2], "include_prepositioning": False})
            assert r.status_code == 200
            lats.append((time.perf_counter() - t0) * 1000.0)

        # Bad H3 ID
        bad = client.post("/api/ml/forecast", json={"zone_ids": ["bad_id"]})
        assert bad.status_code == 422

        # Stale graph version
        stale = client.post("/api/ml/forecast", json={"zone_ids": [z1], "graph_version": 0})
        assert stale.status_code == 409

        bench = {
            "zones_count": 2,
            "resources_count": 4,
            "warm_avg_ms": round(statistics.mean(lats), 3),
            "warm_median_ms": round(statistics.median(lats), 3),
            "warm_p95_ms": round(sorted(lats)[int(0.95 * (len(lats) - 1))], 3),
        }
        REPORTS_DIR.mkdir(parents=True, exist_ok=True)
        (REPORTS_DIR / "prepositioning_benchmark.json").write_text(json.dumps(bench, indent=2), encoding="utf-8")
        assert bench["warm_avg_ms"] < 150.0
