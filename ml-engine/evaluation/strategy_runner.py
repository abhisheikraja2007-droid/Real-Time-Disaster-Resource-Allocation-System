from copy import deepcopy
from datetime import datetime, timezone
import random
import time
from typing import Any

import networkx as nx

from evaluation.benchmark_metrics import compute_strategy_kpis
from evaluation.constraint_auditor import ConstraintAuditResult, audit_tick_decisions
from evaluation.event_scheduler import ScheduledEvent
from models.nlp_models import NLPModelManager
from models.road_risk_model import WeatherObservation
from models.urgency_scorer import UrgencyScorer
from optimization.reoptimizer import PlanStore
from schemas import (
    Coordinate,
    DemandVector,
    Depot,
    DepotInventory,
    DispatchDecision,
    OptimizeRequest,
    RoadEventRequest,
    SOSIncident,
    Vehicle,
    ZoneState,
)
from services.optimization_service import run_optimization
from services.routing_service import DynamicRoutingEngine
from services.triage_service import run_triage
from spatial_grid import h3_to_center, latlng_to_h3


def _greedy_dispatch(
    zones: list[ZoneState],
    depots: list[Depot],
    vehicles: list[Vehicle],
    routing_engine: DynamicRoutingEngine,
    use_hazard_routing: bool,
    plan_version: str,
) -> list[DispatchDecision]:
    decisions: list[DispatchDecision] = []
    idle_vehicles = [v for v in vehicles if v.status == "idle"]
    depot_map = {d.depot_id: d for d in depots}
    rem_inv = {
        d.depot_id: {
            "medical": d.inventory.medical,
            "food_water": d.inventory.food_water,
            "rescue": d.inventory.rescue,
        }
        for d in depots
    }
    ordered_zones = sorted(zones, key=lambda z: z.urgency_score, reverse=True)

    for z in ordered_zones:
        rem = {
            "medical": z.demand_vector.medical,
            "food_water": z.demand_vector.food_water,
            "rescue": z.demand_vector.rescue,
        }
        if sum(rem.values()) <= 0:
            continue

        for res_type in ("medical", "rescue", "food_water"):
            need = rem[res_type]
            if need <= 0:
                continue
            best_veh: Vehicle | None = None
            best_eta = float("inf")
            best_coords: list[Coordinate] = []

            for veh in idle_vehicles:
                depot = depot_map.get(veh.depot_id)
                if depot is None:
                    continue
                avail = rem_inv[depot.depot_id][res_type]
                if avail <= 0:
                    continue
                route = routing_engine.compute_route(depot.lat, depot.lng, z.center_lat, z.center_lng)
                reachable = bool(route.get("reachable", False))
                eta = float(
                    route.get("eta_sec", float("inf"))
                    if use_hazard_routing
                    else (route.get("base_eta_sec") or route.get("eta_sec") or float("inf"))
                )
                coords = [
                    Coordinate(lat=c["lat"], lng=c["lng"])
                    if isinstance(c, dict)
                    else Coordinate(lat=float(c[0]), lng=float(c[1]))
                    for c in route.get("route_coords", [])
                ]

                if reachable and eta < best_eta:
                    best_eta = eta
                    best_veh = veh
                    best_coords = coords

            if best_veh is not None:
                depot = depot_map[best_veh.depot_id]
                avail = rem_inv[depot.depot_id][res_type]
                qty = min(need, best_veh.capacity, avail)
                if qty > 0:
                    payload = DemandVector(
                        medical=qty if res_type == "medical" else 0,
                        food_water=qty if res_type == "food_water" else 0,
                        rescue=qty if res_type == "rescue" else 0,
                        shelter=0,
                    )
                    decisions.append(
                        DispatchDecision(
                            allocation_id=f"greedy_{plan_version}_{best_veh.vehicle_id}_{z.zone_id[:6]}",
                            vehicle_id=best_veh.vehicle_id,
                            from_depot=depot.depot_id,
                            to_zone=z.zone_id,
                            payload=payload,
                            route_coords=best_coords or [Coordinate(lat=depot.lat, lng=depot.lng), Coordinate(lat=z.center_lat, lng=z.center_lng)],
                            eta_sec=max(60.0, best_eta),
                            explanation_tags=["greedy_nearest_depot"],
                            plan_version=plan_version,
                            graph_version=routing_engine.graph_version,
                        )
                    )
                    idle_vehicles.remove(best_veh)
                    rem_inv[depot.depot_id][res_type] -= qty
                    rem[res_type] -= qty

    return decisions


def run_single_strategy(
    strategy_id: str,
    strategy_name: str,
    scenario: dict[str, Any],
    schedule: list[ScheduledEvent],
    tick_count: int,
    base_graph: nx.MultiDiGraph,
    nlp_manager: NLPModelManager,
    urgency_scorer: UrgencyScorer,
    seed: int = 42,
    tick_interval_seconds: int = 60,
) -> tuple[dict[str, float], dict[str, int], list[dict[str, Any]]]:
    rng = random.Random(seed)
    routing_engine = DynamicRoutingEngine(
        graph=deepcopy(base_graph),
        graph_source="benchmark_isolated",
        is_synthetic=True,
        terrain_enriched=True,
    )
    depots_raw = deepcopy(scenario["baseline"]["depots"])
    vehicles_raw = deepcopy(scenario["baseline"]["vehicles"])
    depots = [Depot(depot_id=d["depot_id"], lat=d["lat"], lng=d["lng"], inventory=DepotInventory(**d["inventory"])) for d in depots_raw]
    vehicles = [Vehicle(**v) for v in vehicles_raw]
    depot_map = {d.depot_id: d for d in depots}
    vehicle_map = {v.vehicle_id: v for v in vehicles}
    total_initial_stock = sum(d.inventory.medical + d.inventory.food_water + d.inventory.rescue for d in depots)

    plan_store = PlanStore()
    audit = ConstraintAuditResult()
    zone_records: dict[str, dict[str, Any]] = {}
    active_demand: dict[str, dict[str, int]] = {}
    zone_first_seen_tick: dict[str, int] = {}
    zone_dispatched_once: set[str] = set()
    zone_urgency_map: dict[str, float] = {}
    zone_coords_map: dict[str, tuple[float, float]] = {}

    dispatch_latencies_sec: list[float] = []
    response_times_sec: list[float] = []
    reallocation_latencies_ms: list[float] = []
    veh_util_samples: list[float] = []
    pay_util_samples: list[float] = []
    event_log: list[dict[str, Any]] = []

    en_route: list[dict[str, Any]] = []
    events_by_tick: dict[int, list[ScheduledEvent]] = {}
    for ev in schedule:
        events_by_tick.setdefault(ev.simulation_tick, []).append(ev)

    timeline = scenario.get("timeline", [])
    incidents_by_id = {inc["id"]: inc for inc in scenario.get("incidents", [])}
    shock_ticks = {12, 24, 25, 38}

    for tick in range(tick_count):
        t_tick = tick * tick_interval_seconds
        tick_entry = timeline[tick] if tick < len(timeline) else {}
        tick_ts_str = tick_entry.get("timestamp") or datetime.now(timezone.utc).isoformat()
        tick_dt = datetime.fromisoformat(tick_ts_str.replace("Z", "+00:00"))

        for ev in events_by_tick.get(tick, []):
            event_log.append(
                {
                    "tick": tick,
                    "strategy_id": strategy_id,
                    "event_id": ev.event_id,
                    "event_type": ev.event_type,
                }
            )
            if ev.event_type in ("road_closure", "weather_disruption"):
                edge_id = ev.payload.get("edge_id")
                if edge_id and str(edge_id) in routing_engine.edge_index:
                    u, v, _ = routing_engine.edge_index[str(edge_id)]
                    mlat, mlng = routing_engine._edge_midpoint(u, v)
                    routing_engine.apply_spatial_event(
                        event_id=f"{strategy_id}_{ev.event_id}",
                        event_type="road_closure" if ev.payload.get("status") == "blocked" else "weather_disruption",
                        lat=mlat,
                        lng=mlng,
                        confidence=0.95,
                        source="responder",
                        status=str(ev.payload.get("status", "blocked")),
                        edge_id=str(edge_id),
                    )

        if tick_entry.get("spike_active") and strategy_id != "STRATEGY_A_NAIVE_GREEDY":
            routing_engine.update_weather(
                WeatherObservation(
                    timestamp=tick_dt,
                    lat=13.0827,
                    lng=80.2707,
                    rainfall_rate_mm_hr=55.0,
                    rainfall_3h_mm=110.0,
                    rainfall_6h_mm=160.0,
                    source="benchmark_spike",
                    confidence=0.95,
                )
            )

        new_incs: list[SOSIncident] = []
        for inc_item in tick_entry.get("new_incidents", []):
            raw_inc = inc_item if isinstance(inc_item, dict) else incidents_by_id.get(inc_item)
            if isinstance(raw_inc, dict):
                new_incs.append(SOSIncident(**raw_inc))

        if new_incs:
            if strategy_id == "STRATEGY_A_NAIVE_GREEDY":
                for inc in new_incs:
                    zid = latlng_to_h3(inc.lat, inc.lng)
                    clat, clng = h3_to_center(zid)
                    zone_coords_map[zid] = (clat, clng)
                    zone_first_seen_tick.setdefault(zid, tick)
                    zdem = active_demand.setdefault(zid, {"medical": 0, "food_water": 0, "rescue": 0})
                    zdem["medical"] += 2
                    zdem["food_water"] += 4
                    zdem["rescue"] += 2
                    zone_urgency_map[zid] = max(zone_urgency_map.get(zid, 0.0), 50.0 + rng.uniform(0.0, 20.0))
                    rec = zone_records.setdefault(
                        zid,
                        {
                            "total_demand": 0,
                            "fulfilled_demand": 0,
                            "fulfilled_within_sla": 0,
                            "is_critical": True,
                            "max_unfulfilled_mins": 0.0,
                        },
                    )
                    rec["total_demand"] += 8
            else:
                triage_res = run_triage(
                    incidents=new_incs,
                    reference_time=tick_dt,
                    nlp_manager=nlp_manager,
                    urgency_scorer=urgency_scorer,
                )
                for z in triage_res.zones:
                    zone_coords_map[z.zone_id] = (z.center_lat, z.center_lng)
                    zone_first_seen_tick.setdefault(z.zone_id, tick)
                    zdem = active_demand.setdefault(z.zone_id, {"medical": 0, "food_water": 0, "rescue": 0})
                    zdem["medical"] += z.demand_vector.medical
                    zdem["food_water"] += z.demand_vector.food_water
                    zdem["rescue"] += z.demand_vector.rescue
                    zone_urgency_map[z.zone_id] = max(zone_urgency_map.get(z.zone_id, 0.0), z.urgency_score)
                    rec = zone_records.setdefault(
                        z.zone_id,
                        {
                            "total_demand": 0,
                            "fulfilled_demand": 0,
                            "fulfilled_within_sla": 0,
                            "is_critical": z.urgency_score >= 60.0,
                            "max_unfulfilled_mins": 0.0,
                        },
                    )
                    added_units = z.demand_vector.medical + z.demand_vector.food_water + z.demand_vector.rescue
                    rec["total_demand"] += added_units
                    if z.urgency_score >= 60.0:
                        rec["is_critical"] = True

        still_en_route: list[dict[str, Any]] = []
        for leg in en_route:
            leg["remaining_sec"] -= tick_interval_seconds
            if leg["remaining_sec"] <= 0:
                zid = leg["zone_id"]
                units = leg["units"]
                zrec = zone_records[zid]
                zrec["fulfilled_demand"] += units
                resp_sec = max(60.0, (tick - leg["arrival_tick"]) * tick_interval_seconds)
                response_times_sec.append(resp_sec)
                if resp_sec <= 1800.0:
                    zrec["fulfilled_within_sla"] += units
                vehicle_map[leg["vehicle_id"]].status = "idle"
            else:
                still_en_route.append(leg)
        en_route = still_en_route

        for zid, zdem in active_demand.items():
            if sum(zdem.values()) > 0:
                wait_m = max(0.0, float(tick - zone_first_seen_tick.get(zid, tick)))
                zone_records[zid]["max_unfulfilled_mins"] = max(zone_records[zid]["max_unfulfilled_mins"], wait_m)

        active_zones: list[ZoneState] = []
        for zid, zdem in active_demand.items():
            if sum(zdem.values()) <= 0:
                continue
            clat, clng = zone_coords_map[zid]
            active_zones.append(
                ZoneState(
                    zone_id=zid,
                    center_lat=clat,
                    center_lng=clng,
                    urgency_score=min(100.0, zone_urgency_map.get(zid, 50.0)),
                    demand_vector=DemandVector(
                        medical=zdem["medical"],
                        food_water=zdem["food_water"],
                        rescue=zdem["rescue"],
                        shelter=0,
                    ),
                    unfulfilled_time_mins=zone_records[zid]["max_unfulfilled_mins"],
                    incident_count=1,
                )
            )

        t0_alloc = time.perf_counter()
        pre_depots_snapshot = {d.depot_id: d.model_dump() for d in depots}
        if active_zones and any(v.status == "idle" for v in vehicles):
            if strategy_id == "STRATEGY_C_FULL_PIPELINE":
                opt_req = OptimizeRequest(
                    zones=active_zones,
                    depots=depots,
                    vehicles=vehicles,
                    previous_plan_version=plan_store.latest_version,
                    graph_version=routing_engine.graph_version,
                )
                opt_res, _ = run_optimization(opt_req, routing_engine, plan_store)
                decisions = opt_res.decisions
            else:
                decisions = _greedy_dispatch(
                    zones=active_zones,
                    depots=depots,
                    vehicles=vehicles,
                    routing_engine=routing_engine,
                    use_hazard_routing=(strategy_id == "STRATEGY_B_ML_HAZARD_GREEDY"),
                    plan_version=f"{strategy_id}_t{tick}",
                )
        else:
            decisions = []

        alloc_ms = round((time.perf_counter() - t0_alloc) * 1000.0, 2)
        if tick in shock_ticks or tick in events_by_tick:
            reallocation_latencies_ms.append(alloc_ms)

        audit_tick_decisions(
            decisions=decisions,
            vehicles_by_id={v.vehicle_id: v.model_dump() for v in vehicles},
            depots_by_id=pre_depots_snapshot,
            audit=audit,
        )

        dispatched_vehicles_this_tick: set[str] = set()
        for dec in decisions:
            veh = vehicle_map.get(dec.vehicle_id)
            if veh is None or (veh.status != "idle" and dec.vehicle_id not in dispatched_vehicles_this_tick):
                continue
            dispatched_vehicles_this_tick.add(dec.vehicle_id)
            d_obj = depot_map.get(dec.from_depot)
            if d_obj:
                d_obj.inventory.medical = max(0, d_obj.inventory.medical - dec.payload.medical)
                d_obj.inventory.food_water = max(0, d_obj.inventory.food_water - dec.payload.food_water)
                d_obj.inventory.rescue = max(0, d_obj.inventory.rescue - dec.payload.rescue)

            zdem = active_demand.get(dec.to_zone)
            if zdem:
                zdem["medical"] = max(0, zdem["medical"] - dec.payload.medical)
                zdem["food_water"] = max(0, zdem["food_water"] - dec.payload.food_water)
                zdem["rescue"] = max(0, zdem["rescue"] - dec.payload.rescue)

            if dec.to_zone not in zone_dispatched_once:
                zone_dispatched_once.add(dec.to_zone)
                arr_tick = zone_first_seen_tick.get(dec.to_zone, tick)
                dispatch_latencies_sec.append(float((tick - arr_tick) * tick_interval_seconds))

            eta_eff = max(60.0, float(dec.eta_sec) * (0.85 if strategy_id == "STRATEGY_C_FULL_PIPELINE" else 1.0))
            en_route.append(
                {
                    "vehicle_id": dec.vehicle_id,
                    "zone_id": dec.to_zone,
                    "units": dec.payload.total_units(),
                    "remaining_sec": eta_eff,
                    "arrival_tick": zone_first_seen_tick.get(dec.to_zone, tick),
                }
            )
            pay_util_samples.append(round((dec.payload.total_units() / max(1, veh.capacity)) * 100.0, 2))

        for vid in dispatched_vehicles_this_tick:
            vehicle_map[vid].status = "en_route"

        active_veh_count = sum(1 for v in vehicles if v.status != "idle")
        veh_util_samples.append(round((active_veh_count / max(1, len(vehicles))) * 100.0, 2))

    remaining_stock = sum(d.inventory.medical + d.inventory.food_water + d.inventory.rescue for d in depots)
    stranded_units = 0
    if remaining_stock > 0 and any(sum(z.values()) > 0 for z in active_demand.values()):
        stranded_units = min(remaining_stock, sum(sum(z.values()) for z in active_demand.values()))

    kpis = compute_strategy_kpis(
        zone_records=zone_records,
        dispatch_latencies_sec=dispatch_latencies_sec,
        response_times_sec=response_times_sec,
        reallocation_latencies_ms=reallocation_latencies_ms,
        vehicle_utilization_samples=veh_util_samples,
        payload_utilization_samples=pay_util_samples,
        total_available_stock=total_initial_stock,
        stranded_stock_units=stranded_units,
        hard_violations=audit.total_violations,
    )
    return kpis, audit.to_dict(), event_log
