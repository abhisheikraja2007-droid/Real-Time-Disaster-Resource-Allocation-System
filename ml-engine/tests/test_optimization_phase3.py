import json
from pathlib import Path
import time

from fastapi.testclient import TestClient
import h3
import networkx as nx

from geospatial.edge_features import enrich_graph_edges
from main import app
from optimization.baseline_greedy import solve_greedy_baseline
from optimization.equity_metrics import compute_equity_metrics
from optimization.problem_builder import build_optimization_problem
from optimization.reoptimizer import PlanStore
from optimization.solution_validator import validate_solution
from optimization.solver import solve_md_cvrp
from road_graph import build_synthetic_road_graph
from schemas import DemandVector, Depot, DepotInventory, OptimizeRequest, Vehicle, ZoneState
from services.optimization_service import run_optimization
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
    return DynamicRoutingEngine(mg, graph_source="test_phase3", is_synthetic=True, terrain_enriched=True)


def _zone(lat: float, lng: float, urg: float, med: int = 0, fw: int = 0, res: int = 0, wait: float = 10.0) -> ZoneState:
    zid = h3.latlng_to_cell(lat, lng, 8)
    clat, clng = h3.cell_to_latlng(zid)
    return ZoneState(
        zone_id=zid,
        center_lat=clat,
        center_lng=clng,
        urgency_score=urg,
        demand_vector=DemandVector(medical=med, food_water=fw, rescue=res, shelter=0),
        unfulfilled_time_mins=wait,
        incident_count=3,
    )


def test_multi_resource_split_delivery_and_zero_violations() -> None:
    engine = _make_engine()
    depots = [
        Depot(depot_id="d1", lat=13.085, lng=80.260, inventory=DepotInventory(medical=40, food_water=120, rescue=20)),
        Depot(depot_id="d2", lat=13.035, lng=80.230, inventory=DepotInventory(medical=30, food_water=120, rescue=20)),
    ]
    vehicles = [
        Vehicle(vehicle_id="v1", depot_id="d1", lat=13.085, lng=80.260, capacity=80, status="idle", resource_capabilities=["food_water", "medical"]),
        Vehicle(vehicle_id="v2", depot_id="d1", lat=13.085, lng=80.260, capacity=80, status="idle", resource_capabilities=["food_water", "rescue"]),
        Vehicle(vehicle_id="v3", depot_id="d2", lat=13.035, lng=80.230, capacity=80, status="idle", resource_capabilities=["food_water", "medical", "rescue"]),
    ]
    zones = [
        _zone(13.0827, 80.2707, urg=88.0, med=15, fw=200, res=10, wait=25.0),
        _zone(13.0068, 80.2574, urg=72.0, med=10, fw=0, res=10, wait=15.0),
    ]

    problem = build_optimization_problem(zones, depots, vehicles, engine)
    res = solve_md_cvrp(problem, use_equity=True)
    val = validate_solution(problem, res.assignments, expected_graph_version=problem.graph_version)

    assert val.feasible is True
    assert val.violation_count == 0
    fw_assigned = sum(a.assigned_quantity for a in res.assignments if a.resource_type == "food_water")
    fw_vehicles = {a.vehicle_id for a in res.assignments if a.resource_type == "food_water"}
    assert fw_assigned <= 200
    assert fw_assigned >= 150
    assert len(fw_vehicles) >= 2


def test_scarce_supply_equity_and_greedy_comparison() -> None:
    engine = _make_engine()
    depots = [
        Depot(depot_id="d1", lat=13.085, lng=80.260, inventory=DepotInventory(medical=30, food_water=60, rescue=20)),
    ]
    vehicles = [
        Vehicle(vehicle_id="v1", depot_id="d1", lat=13.085, lng=80.260, capacity=40, status="idle"),
        Vehicle(vehicle_id="v2", depot_id="d1", lat=13.085, lng=80.260, capacity=40, status="idle"),
    ]
    zones = [
        _zone(13.086, 80.262, urg=25.0, med=0, fw=50, res=0, wait=2.0),
        _zone(13.005, 80.255, urg=92.0, med=20, fw=40, res=10, wait=45.0),
        _zone(12.990, 80.175, urg=85.0, med=10, fw=40, res=10, wait=50.0),
    ]

    problem = build_optimization_problem(zones, depots, vehicles, engine)
    eq_res = solve_md_cvrp(problem, use_equity=True)
    tt_res = solve_md_cvrp(problem, use_equity=False)
    gr_res = solve_greedy_baseline(problem)

    eq_val = validate_solution(problem, eq_res.assignments)
    gr_val = validate_solution(problem, gr_res.assignments)
    assert eq_val.violation_count == 0
    assert gr_val.violation_count == 0

    eq_m = compute_equity_metrics(problem, eq_res.assignments)
    tt_m = compute_equity_metrics(problem, tt_res.assignments)
    gr_m = compute_equity_metrics(problem, gr_res.assignments)

    assert eq_m["critical_fulfillment_rate"] >= tt_m["critical_fulfillment_rate"] - 0.05

    REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    (REPORTS_DIR / "equity_comparison.json").write_text(
        json.dumps({"equity_ortools": eq_m, "travel_only_ortools": tt_m, "greedy_baseline": gr_m}, indent=2),
        encoding="utf-8",
    )
    (REPORTS_DIR / "optimization_benchmark.json").write_text(
        json.dumps({
            "ortools": {"solve_time_ms": eq_res.solve_time_ms, "travel_time_sec": eq_res.total_travel_time_sec, **eq_m, "violations": eq_val.violation_count},
            "greedy": {"solve_time_ms": gr_res.solve_time_ms, "travel_time_sec": gr_res.total_travel_time_sec, **gr_m, "violations": gr_val.violation_count},
        }, indent=2),
        encoding="utf-8",
    )


def test_warm_start_closure_reoptimization_and_locked_protection() -> None:
    engine = _make_engine()
    store = PlanStore()
    depots = [
        Depot(depot_id="d1", lat=13.085, lng=80.260, inventory=DepotInventory(medical=40, food_water=150, rescue=30)),
        Depot(depot_id="d2", lat=13.035, lng=80.230, inventory=DepotInventory(medical=40, food_water=150, rescue=30)),
    ]
    vehicles = [
        Vehicle(vehicle_id="v1", depot_id="d1", lat=13.085, lng=80.260, capacity=60, status="idle"),
        Vehicle(vehicle_id="v2", depot_id="d1", lat=13.085, lng=80.260, capacity=60, status="idle"),
        Vehicle(vehicle_id="v3", depot_id="d2", lat=13.035, lng=80.230, capacity=60, status="idle"),
    ]
    z1 = _zone(13.0827, 80.2707, urg=75.0, med=10, fw=40, res=5, wait=15.0)
    z2 = _zone(13.0068, 80.2574, urg=88.0, med=10, fw=40, res=10, wait=25.0)

    req1 = OptimizeRequest(zones=[z1, z2], depots=depots, vehicles=vehicles, problem_version="p1")
    res1, _ = run_optimization(req1, engine, store)
    assert res1.success is True
    assert res1.plan_version == "plan_001"
    assert len(res1.decisions) >= 2

    first_assign = res1.assignments[0]
    store.lock_assignment(first_assign["node_key"], first_assign["vehicle_id"], res1.plan_version)

    # t=24 road closure
    engine.apply_spatial_event("closure_t24", "road_closure", 13.04, 80.24, 0.95, "responder", "blocked", edge_id="edge_015")

    t0 = time.perf_counter()
    req2 = OptimizeRequest(
        zones=[z1, z2],
        depots=depots,
        vehicles=vehicles,
        previous_plan_version=res1.plan_version,
        problem_version="p2",
        trigger={"type": "road_closure", "event_id": "closure_t24"},
    )
    res2, _ = run_optimization(req2, engine, store)
    total_ms = round((time.perf_counter() - t0) * 1000.0, 3)

    assert res2.success is True
    assert res2.plan_version == "plan_002"
    assert res2.previous_plan_version == "plan_001"
    assert res2.diffs is not None
    assert len(res2.diffs["cancelled"]) == 0 or all(
        c["node_key"] != first_assign["node_key"] for c in res2.diffs["cancelled"]
    )
    assert total_ms < 3000.0

    (REPORTS_DIR / "solver_performance.json").write_text(
        json.dumps({
            "warm_start_total_api_ms": total_ms,
            "solver_metrics": res2.solver_metrics,
            "plan_version": res2.plan_version,
            "graph_version": res2.graph_version,
        }, indent=2),
        encoding="utf-8",
    )


def test_disconnected_zone_handoff_and_fastapi_endpoint() -> None:
    engine = _make_engine()
    for u, v, k, d in list(engine.graph.edges(keys=True, data=True)):
        if v == "n_7_7":
            engine.apply_spatial_event(f"iso_{u}_{k}", "road_closure", 13.18, 80.32, 1.0, "responder", "blocked", edge_id=d["edge_id"])

    depots = [Depot(depot_id="d1", lat=12.98, lng=80.16, inventory=DepotInventory(medical=20, food_water=50, rescue=20))]
    vehicles = [Vehicle(vehicle_id="v1", depot_id="d1", lat=12.98, lng=80.16, capacity=50, status="idle")]
    z_iso = _zone(13.18, 80.32, urg=90.0, med=10, fw=20, res=10, wait=30.0)

    store = PlanStore()
    res, _ = run_optimization(OptimizeRequest(zones=[z_iso], depots=depots, vehicles=vehicles), engine, store)
    assert res.success is True
    assert any(d.is_handoff for d in res.decisions)

    with TestClient(app) as client:
        api_res = client.post(
            "/api/ml/optimize",
            json={
                "zones": [z_iso.model_dump(mode="json")],
                "depots": [d.model_dump(mode="json") for d in depots],
                "vehicles": [v.model_dump(mode="json") for v in vehicles],
            },
        )
        assert api_res.status_code == 200
        body = api_res.json()
        assert body["success"] is True
        assert body["plan_version"] is not None
        assert body["solver_metrics"]["constraint_violation_count"] == 0
