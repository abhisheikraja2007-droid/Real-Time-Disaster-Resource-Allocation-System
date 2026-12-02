from dataclasses import dataclass, field
from datetime import datetime, timezone
import math
from typing import Any, Optional

from config import settings
from road_graph import haversine_meters
from schemas import Depot, Vehicle, ZoneState
from services.routing_service import DynamicRoutingEngine
from spatial_grid import h3_to_center, latlng_to_h3


@dataclass
class StagingCandidate:
    node_id: str
    lat: float
    lng: float
    elevation_m: float
    distance_to_surge_m: float
    eta_sec: float


class RecommendationStore:
    def __init__(self) -> None:
        self._recs: dict[str, dict[str, Any]] = {}
        self._dedup_keys: set[tuple[str, str, str]] = set()
        self._counter = 0

    def create_or_get(self, rec: dict[str, Any]) -> dict[str, Any] | None:
        key = (rec["vehicle_id"], rec["predicted_surge_zone_id"], rec["target_staging_node_id"])
        if key in self._dedup_keys:
            return None
        self._counter += 1
        rec_id = f"prep_{self._counter:04d}"
        rec["recommendation_id"] = rec_id
        self._dedup_keys.add(key)
        self._recs[rec_id] = rec
        return rec

    def update_status(self, recommendation_id: str, new_status: str) -> dict[str, Any] | None:
        rec = self._recs.get(recommendation_id)
        if rec is None:
            return None
        if new_status in ("approved", "rejected", "in_progress", "completed", "expired", "superseded"):
            rec["status"] = new_status
            rec["updated_at"] = datetime.now(timezone.utc).isoformat()
        return rec

    def list_all(self) -> list[dict[str, Any]]:
        return list(self._recs.values())


def _find_safe_staging_nodes(
    routing_engine: DynamicRoutingEngine,
    surge_lat: float,
    surge_lng: float,
    min_elevation_m: float,
) -> list[StagingCandidate]:
    candidates: list[StagingCandidate] = []
    for nid, ndata in routing_engine.graph.nodes(data=True):
        el = ndata.get("elevation_m")
        if el is None or not math.isfinite(float(el)):
            continue
        el_val = float(el)
        if el_val < min_elevation_m:
            continue

        n_lat = float(ndata.get("lat", ndata.get("y")))
        n_lng = float(ndata.get("lng", ndata.get("x")))
        dist_m = haversine_meters(n_lat, n_lng, surge_lat, surge_lng)
        if dist_m > 8000.0:
            continue

        near_blocked = False
        for eid, (u, v, _) in routing_engine.edge_index.items():
            if u == nid or v == nid:
                dyn = routing_engine.edge_states.get(eid)
                if dyn is not None and dyn.status == "blocked":
                    near_blocked = True
                    break
        if near_blocked:
            continue

        candidates.append(
            StagingCandidate(
                node_id=str(nid),
                lat=n_lat,
                lng=n_lng,
                elevation_m=round(el_val, 2),
                distance_to_surge_m=round(dist_m, 1),
                eta_sec=0.0,
            )
        )

    candidates.sort(key=lambda c: (c.distance_to_surge_m, -c.elevation_m))
    return candidates[:8]


def generate_preposition_recommendations(
    forecasts: list[dict[str, Any]],
    zones_by_id: dict[str, ZoneState],
    depots: list[Depot],
    vehicles: list[Vehicle],
    routing_engine: DynamicRoutingEngine,
    rec_store: RecommendationStore,
    forecast_version: str,
    locked_vehicle_ids: set[str] | None = None,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    if not settings.preposition_enabled:
        return [], []

    locked_vids = locked_vehicle_ids or set()
    idle_vehicles = [
        v for v in vehicles
        if v.status == "idle" and v.vehicle_id not in locked_vids
    ]
    if not idle_vehicles or not depots:
        return [], []

    depot_map = {d.depot_id: d for d in depots}
    safe_depots: set[str] = set()
    rejected_log: list[dict[str, Any]] = []

    for d in depots:
        d_zone = latlng_to_h3(d.lat, d.lng)
        z_state = zones_by_id.get(d_zone)
        z_urg = z_state.urgency_score if z_state is not None else 0.0
        if z_urg < settings.preposition_source_urgency_max:
            safe_depots.add(d.depot_id)
        else:
            rejected_log.append({"depot_id": d.depot_id, "reason": f"source_zone_urgency_high:{z_urg}"})

    recommendations: list[dict[str, Any]] = []
    used_vehicles: set[str] = set()

    surge_forecasts = [
        f for f in forecasts
        if f["surge_risk_score"] >= 0.40 or f.get("anticipated_blockage", False)
    ]
    surge_forecasts.sort(key=lambda f: f["surge_risk_score"], reverse=True)

    for fc in surge_forecasts:
        zid = fc["zone_id"]
        z_lat, z_lng = h3_to_center(zid)
        candidates = _find_safe_staging_nodes(
            routing_engine,
            z_lat,
            z_lng,
            min_elevation_m=settings.preposition_min_staging_elevation_m,
        )
        if not candidates:
            rejected_log.append({"zone_id": zid, "reason": "no_safe_elevated_staging_node"})
            continue

        for veh in idle_vehicles:
            if veh.vehicle_id in used_vehicles or veh.depot_id not in safe_depots:
                continue
            depot = depot_map.get(veh.depot_id)
            if depot is None:
                continue

            best_cand = None
            best_route = None
            for cand in candidates:
                rt = routing_engine.compute_route(depot.lat, depot.lng, cand.lat, cand.lng)
                if rt.get("reachable"):
                    best_cand = cand
                    best_route = rt
                    break

            if best_cand is None or best_route is None:
                rejected_log.append({"vehicle_id": veh.vehicle_id, "zone_id": zid, "reason": "no_reachable_staging_route"})
                continue

            tags = ["advisory_preposition", "high_elevation_staging"]
            if fc["surge_risk_score"] >= 0.55:
                tags.append("predicted_demand_surge")
            if fc.get("anticipated_blockage"):
                tags.append("road_closure_anticipated")

            rec = {
                "vehicle_id": veh.vehicle_id,
                "source_depot_id": depot.depot_id,
                "target_staging_node_id": best_cand.node_id,
                "target_latitude": best_cand.lat,
                "target_longitude": best_cand.lng,
                "predicted_surge_zone_id": zid,
                "eta_sec": float(best_route["eta_sec"]),
                "staging_elevation_m": best_cand.elevation_m,
                "priority": "advisory_preposition",
                "status": "recommended",
                "requires_coordinator_approval": True,
                "explanation_tags": tags,
                "forecast_version": forecast_version,
                "graph_version": routing_engine.graph_version,
                "created_at": datetime.now(timezone.utc).isoformat(),
            }
            saved = rec_store.create_or_get(rec)
            if saved is not None:
                recommendations.append(saved)
                used_vehicles.add(veh.vehicle_id)
                break

    return recommendations, rejected_log
