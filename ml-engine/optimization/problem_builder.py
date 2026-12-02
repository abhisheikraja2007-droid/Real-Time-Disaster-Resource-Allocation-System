from dataclasses import dataclass, field
import math
import time
from typing import Any, Optional

from config import settings
from schemas import Depot, Vehicle, ZoneState
from services.routing_service import DynamicRoutingEngine

RESOURCE_TYPES = ("medical", "food_water", "rescue")


@dataclass
class VirtualDemandNode:
    node_key: str
    zone_id: str
    resource_type: str
    chunk_index: int
    quantity: int
    lat: float
    lng: float
    urgency_score: float
    unfulfilled_time_mins: float
    vulnerability_multiplier: float
    is_handoff: bool = False
    handoff_location: Optional[dict[str, Any]] = None


@dataclass
class NormalizedDepot:
    depot_id: str
    lat: float
    lng: float
    available_stock: dict[str, int]
    operational_status: str = "active"


@dataclass
class NormalizedVehicle:
    vehicle_id: str
    depot_id: str
    lat: float
    lng: float
    capacity: int
    status: str
    capabilities: set[str]
    max_route_time_sec: int


@dataclass
class OptimizationProblem:
    problem_version: str
    graph_version: int
    depots: list[NormalizedDepot]
    depot_index: dict[str, int]
    vehicles: list[NormalizedVehicle]
    virtual_nodes: list[VirtualDemandNode]
    zone_original_demand: dict[str, dict[str, int]]
    zone_metadata: dict[str, dict[str, Any]]
    location_ids: list[str]
    duration_matrix: list[list[int]]
    reachability_matrix: list[list[bool]]
    build_time_ms: float
    unreachable_zones: list[str] = field(default_factory=list)


def _chunk_size_for(resource: str) -> int:
    if resource == "medical":
        return settings.chunk_size_medical
    if resource == "food_water":
        return settings.chunk_size_food_water
    return settings.chunk_size_rescue


def _vulnerability_multiplier(zone: ZoneState) -> float:
    mult = 1.0
    for fname, flag in zone.vulnerability_flags.items():
        if flag.detected:
            if fname in ("trapped_victims", "medical_trauma"):
                mult += 0.25 * settings.vulnerability_weight
            else:
                mult += 0.12 * settings.vulnerability_weight
    return round(min(2.0, mult), 3)


def build_optimization_problem(
    zones: list[ZoneState],
    depots: list[Depot],
    vehicles: list[Vehicle],
    routing_engine: DynamicRoutingEngine,
    problem_version: str = "problem_001",
    locked_vehicle_ids: set[str] | None = None,
) -> OptimizationProblem:
    t0 = time.perf_counter()
    locked_vids = locked_vehicle_ids or set()

    norm_depots: list[NormalizedDepot] = []
    depot_index: dict[str, int] = {}
    for d in depots:
        depot_index[d.depot_id] = len(norm_depots)
        norm_depots.append(
            NormalizedDepot(
                depot_id=d.depot_id,
                lat=d.lat,
                lng=d.lng,
                available_stock={
                    "medical": max(0, int(d.inventory.medical)),
                    "food_water": max(0, int(d.inventory.food_water)),
                    "rescue": max(0, int(d.inventory.rescue)),
                },
            )
        )

    norm_vehicles: list[NormalizedVehicle] = []
    for v in vehicles:
        if v.status != "idle" or v.vehicle_id in locked_vids:
            continue
        if v.depot_id not in depot_index:
            continue
        caps = set(getattr(v, "resource_capabilities", None) or RESOURCE_TYPES)
        max_rt = int(getattr(v, "max_route_time_sec", None) or settings.default_max_route_time_sec)
        norm_vehicles.append(
            NormalizedVehicle(
                vehicle_id=v.vehicle_id,
                depot_id=v.depot_id,
                lat=v.lat,
                lng=v.lng,
                capacity=int(v.capacity),
                status=v.status,
                capabilities=caps,
                max_route_time_sec=max_rt,
            )
        )

    virtual_nodes: list[VirtualDemandNode] = []
    zone_original_demand: dict[str, dict[str, int]] = {}
    zone_metadata: dict[str, dict[str, Any]] = {}
    unreachable_zones: list[str] = []

    seen_zones: set[str] = set()
    for z in zones:
        if z.zone_id in seen_zones:
            continue
        seen_zones.add(z.zone_id)

        dem = {
            "medical": max(0, int(z.demand_vector.medical)),
            "food_water": max(0, int(z.demand_vector.food_water)),
            "rescue": max(0, int(z.demand_vector.rescue)),
        }
        zone_original_demand[z.zone_id] = dem
        vuln_mult = _vulnerability_multiplier(z)

        is_handoff = False
        handoff_loc: Optional[dict[str, Any]] = None
        target_lat, target_lng = z.center_lat, z.center_lng

        if norm_depots:
            probe = routing_engine.compute_route(norm_depots[0].lat, norm_depots[0].lng, z.center_lat, z.center_lng)
            if not probe.get("reachable", True):
                handoff = probe.get("nearest_reachable_handoff")
                if handoff:
                    is_handoff = True
                    handoff_loc = handoff
                    target_lat = float(handoff["latitude"])
                    target_lng = float(handoff["longitude"])
                else:
                    unreachable_zones.append(z.zone_id)
                    zone_metadata[z.zone_id] = {
                        "urgency_score": z.urgency_score,
                        "unfulfilled_time_mins": z.unfulfilled_time_mins,
                        "reachable": False,
                    }
                    continue

        zone_metadata[z.zone_id] = {
            "urgency_score": z.urgency_score,
            "unfulfilled_time_mins": z.unfulfilled_time_mins,
            "reachable": not is_handoff,
            "is_handoff": is_handoff,
            "handoff_location": handoff_loc,
        }

        for res in RESOURCE_TYPES:
            qty = dem[res]
            if qty <= 0:
                continue
            if not settings.split_delivery_enabled:
                virtual_nodes.append(
                    VirtualDemandNode(
                        node_key=f"{z.zone_id}__{res}__chunk_00",
                        zone_id=z.zone_id,
                        resource_type=res,
                        chunk_index=0,
                        quantity=qty,
                        lat=target_lat,
                        lng=target_lng,
                        urgency_score=z.urgency_score,
                        unfulfilled_time_mins=z.unfulfilled_time_mins,
                        vulnerability_multiplier=vuln_mult,
                        is_handoff=is_handoff,
                        handoff_location=handoff_loc,
                    )
                )
                continue

            csize = max(1, _chunk_size_for(res))
            n_chunks = min(settings.max_chunks_per_zone, max(1, math.ceil(qty / csize)))
            base_q = qty // n_chunks
            rem_q = qty % n_chunks
            for cidx in range(n_chunks):
                cq = base_q + (1 if cidx < rem_q else 0)
                if cq <= 0:
                    continue
                virtual_nodes.append(
                    VirtualDemandNode(
                        node_key=f"{z.zone_id}__{res}__chunk_{cidx:02d}",
                        zone_id=z.zone_id,
                        resource_type=res,
                        chunk_index=cidx,
                        quantity=cq,
                        lat=target_lat,
                        lng=target_lng,
                        urgency_score=z.urgency_score,
                        unfulfilled_time_mins=z.unfulfilled_time_mins,
                        vulnerability_multiplier=vuln_mult,
                        is_handoff=is_handoff,
                        handoff_location=handoff_loc,
                    )
                )

    all_points: list[dict[str, Any]] = [
        {"id": d.depot_id, "latitude": d.lat, "longitude": d.lng} for d in norm_depots
    ] + [
        {"id": vn.node_key, "latitude": vn.lat, "longitude": vn.lng} for vn in virtual_nodes
    ]

    if all_points:
        mat = routing_engine.compute_travel_matrix(all_points, all_points, include_base_times=False)
        raw_dur = mat["durations_sec"]
        reach_mat = mat["reachable"]
        dur_mat = [
            [int(round(val)) if val is not None else settings.unreachable_cost for val in row]
            for row in raw_dur
        ]
        graph_version = int(mat["graph_version"])
    else:
        dur_mat = []
        reach_mat = []
        graph_version = routing_engine.graph_version

    return OptimizationProblem(
        problem_version=problem_version,
        graph_version=graph_version,
        depots=norm_depots,
        depot_index=depot_index,
        vehicles=norm_vehicles,
        virtual_nodes=virtual_nodes,
        zone_original_demand=zone_original_demand,
        zone_metadata=zone_metadata,
        location_ids=[p["id"] for p in all_points],
        duration_matrix=dur_mat,
        reachability_matrix=reach_mat,
        build_time_ms=round((time.perf_counter() - t0) * 1000.0, 3),
        unreachable_zones=unreachable_zones,
    )
