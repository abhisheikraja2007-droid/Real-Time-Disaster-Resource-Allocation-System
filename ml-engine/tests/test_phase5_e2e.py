from datetime import datetime, timezone
import math
from pathlib import Path
import time

from fastapi.testclient import TestClient

from dependencies import get_engine_state
from evaluation.kpi_benchmark import run_kpi_benchmark
from explainability.decision_explainer import DecisionExplainer
from explainability.reason_codes import REASON_CODES
from feedback.calibrator import FeedbackCalibrator
from feedback.override_executor import OverrideExecutor
from feedback.override_store import OverrideStore
from main import app
from models.urgency_scorer import UrgencyScorer
from optimization.reoptimizer import PlanStore, StoredPlan
from schemas import (
    CoordinatorOverrideRequest,
    DemandVector,
    Depot,
    DepotInventory,
    OptimizeRequest,
    PrepositionRecommendation,
    Vehicle,
    ZoneState,
)
from services.optimization_service import run_optimization
from spatial_grid import latlng_to_h3


def test_explainability_treeshap_and_warm_latency() -> None:
    scorer = UrgencyScorer()
    scorer.load()
    explainer = DecisionExplainer()
    zid = latlng_to_h3(13.0827, 80.2707)
    zone = ZoneState(
        zone_id=zid,
        center_lat=13.0827,
        center_lng=80.2707,
        urgency_score=84.5,
        demand_vector=DemandVector(medical=8, food_water=12, rescue=6, shelter=0),
        unfulfilled_time_mins=32.0,
        incident_count=4,
        corroboration_count=5,
        urgency_drivers=["trapped_victims", "medical_trauma"],
    )

    # Warm-up
    first = explainer.explain_zone_triage(zone, scorer=scorer)
    assert all(rc in REASON_CODES for rc in first.reason_codes)
    assert any(e.get("value") == "lightgbm_treeshap" for e in first.evidence)
    for f in first.contributing_factors:
        assert math.isfinite(float(f["contribution"]))

    latencies_ms: list[float] = []
    for _ in range(25):
        t0 = time.perf_counter()
        explainer.explain_zone_triage(zone, scorer=scorer)
        latencies_ms.append((time.perf_counter() - t0) * 1000.0)
    latencies_ms.sort()
    p50 = latencies_ms[len(latencies_ms) // 2]
    p95 = latencies_ms[int(0.95 * len(latencies_ms)) - 1]
    assert p50 < 20.0, f"Expected warm P50 < 20ms, got {p50:.2f}ms"
    assert p95 < 20.0, f"Expected warm P95 < 20ms, got {p95:.2f}ms"

    prep = PrepositionRecommendation(
        recommendation_id="prep_0001",
        vehicle_id="veh_01",
        source_depot_id="depot_01",
        target_staging_node_id="n_2_2",
        target_latitude=13.08,
        target_longitude=80.27,
        predicted_surge_zone_id=zid,
        eta_sec=240.0,
        staging_elevation_m=12.4,
        status="recommended",
        explanation_tags=["early_staging"],
        forecast_version="fc_1",
        graph_version=1,
    )
    prep_exp = explainer.explain_preposition(prep, forecast=None)
    assert all(rc in REASON_CODES for rc in prep_exp.reason_codes)


def test_override_persistence_idempotency_locks_and_reoptimization(tmp_path: Path) -> None:
    state = get_engine_state()
    audit_path = tmp_path / "overrides.jsonl"
    locks_path = tmp_path / "locks.json"
    store = OverrideStore(audit_path=audit_path, locks_path=locks_path)
    plan_store = PlanStore()
    zid1 = latlng_to_h3(13.0827, 80.2707)
    zid2 = latlng_to_h3(13.035, 80.23)

    plan_store.save(
        StoredPlan(
            plan_version="plan_001",
            problem_version="prob_001",
            graph_version=state.routing_engine.graph_version,
            assignments=[
                {
                    "assignment_id": "a1",
                    "node_key": f"{zid1}::medical::0",
                    "plan_version": "plan_001",
                    "vehicle_id": "veh_01",
                    "depot_id": "depot_01",
                    "zone_id": zid1,
                    "resource_type": "medical",
                    "assigned_quantity": 5,
                    "route_coords": [{"lat": 13.085, "lng": 80.26}, {"lat": 13.0827, "lng": 80.2707}],
                    "eta_sec": 300.0,
                    "payload": {"medical": 5, "food_water": 0, "rescue": 0, "shelter": 0},
                    "locked": False,
                }
            ],
        )
    )
    executor = OverrideExecutor(store=store, plan_store=plan_store, routing_engine=state.routing_engine)

    # 1. Unauthorized role rejected & persisted
    unauth = CoordinatorOverrideRequest(
        override_id="ovr_unauth",
        action_type="reprioritize_zone",
        plan_version="plan_001",
        entity_id=zid1,
        entity_type="zone",
        coordinator_choice={"coordinator_priority": 95},
        reason_category="field_intel",
        idempotency_key="idem_unauth",
        operator_id="guest_01",
    )
    res_unauth = executor.execute(unauth, operator_role="viewer")
    assert res_unauth["success"] is False

    # 2. Valid reassign_vehicle creates lock & persists across reload
    req = CoordinatorOverrideRequest(
        override_id="ovr_lock_1",
        action_type="reassign_vehicle",
        plan_version="plan_001",
        entity_id="veh_01",
        entity_type="vehicle",
        coordinator_choice={"vehicle_id": "veh_01", "to_zone": zid1, "node_key": f"{zid1}::medical::0"},
        reason_category="manual_dispatch",
        idempotency_key="idem_lock_1",
        operator_id="coord_01",
    )
    res_ok = executor.execute(req, operator_role="coordinator")
    assert res_ok["success"] is True
    assert len(res_ok["active_locks"]) == 1

    # Duplicate submission
    res_dup = executor.execute(req, operator_role="coordinator")
    assert res_dup["duplicate"] is True

    # Reload from JSONL survives restart
    reloaded = OverrideStore(audit_path=audit_path, locks_path=locks_path)
    assert len(reloaded.list_records()) == 2
    assert len(reloaded.get_active_locks()) == 1

    # Phase 3 reoptimization preserves locked vehicle and still optimizes unaffected veh_02
    opt_req = OptimizeRequest(
        zones=[
            ZoneState(
                zone_id=zid1,
                center_lat=13.0827,
                center_lng=80.2707,
                urgency_score=80.0,
                demand_vector=DemandVector(medical=5, food_water=0, rescue=0, shelter=0),
                unfulfilled_time_mins=20.0,
                incident_count=2,
            ),
            ZoneState(
                zone_id=zid2,
                center_lat=13.035,
                center_lng=80.23,
                urgency_score=75.0,
                demand_vector=DemandVector(medical=4, food_water=0, rescue=0, shelter=0),
                unfulfilled_time_mins=15.0,
                incident_count=2,
            ),
        ],
        depots=[
            Depot(depot_id="depot_01", lat=13.085, lng=80.26, inventory=DepotInventory(medical=30, food_water=30, rescue=20)),
        ],
        vehicles=[
            Vehicle(vehicle_id="veh_01", depot_id="depot_01", lat=13.085, lng=80.26, capacity=12, status="idle"),
            Vehicle(vehicle_id="veh_02", depot_id="depot_01", lat=13.085, lng=80.26, capacity=12, status="idle"),
        ],
        previous_plan_version="plan_001",
    )
    opt_res, _ = run_optimization(opt_req, state.routing_engine, plan_store)
    assert all(d.vehicle_id != "veh_01" for d in opt_res.decisions)
    assert any(d.vehicle_id == "veh_02" for d in opt_res.decisions)

    # Calibrator respects minimum sample size
    cal = FeedbackCalibrator(min_sample_size=10).analyze(reloaded)
    assert cal["auto_applied_to_production"] is False
    assert all(s["confidence"] == "insufficient_evidence" for s in cal["suggestions"])


def test_deterministic_60min_kpi_benchmark() -> None:
    state = get_engine_state()
    report = run_kpi_benchmark(
        base_graph=state.routing_engine.graph,
        nlp_manager=state.nlp_manager,
        urgency_scorer=state.urgency_scorer,
        scenario_id="sim_scenario_01",
        seed=42,
        duration_seconds=3600,
        tick_interval_seconds=60,
        write_reports=True,
    )
    assert report.tick_count == 60
    assert report.duration_seconds == 3600
    assert report.constraint_violations == 0
    by_id = {s.strategy_id: s.metrics for s in report.strategies}
    a = by_id["STRATEGY_A_NAIVE_GREEDY"]
    c = by_id["STRATEGY_C_FULL_PIPELINE"]
    assert c["hard_constraint_violations"] == 0.0
    assert c["critical_demand_fulfillment_pct"] >= a["critical_demand_fulfillment_pct"]
    assert c["jains_equity_index"] >= a["jains_equity_index"]


def test_phase5_fastapi_endpoints() -> None:
    with TestClient(app) as client:
        r_sum = client.get("/api/ml/overrides/summary")
        assert r_sum.status_code == 200
        assert "calibration" in r_sum.json()

        r_bench = client.get("/api/ml/benchmark/latest")
        assert r_bench.status_code == 200
        assert r_bench.json()["tick_count"] == 60
