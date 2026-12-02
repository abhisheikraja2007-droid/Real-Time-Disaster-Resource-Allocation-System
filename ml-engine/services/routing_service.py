from collections import OrderedDict
from dataclasses import dataclass
from datetime import datetime, timezone
import math
import threading
import time
from typing import Any, Optional

import networkx as nx

from config import settings
from models.road_risk_model import (
    DynamicIncidentSignal,
    EdgeRiskEstimate,
    RoadRiskModel,
    WeatherObservation,
    WeatherProvider,
)
from road_graph import haversine_meters, shortest_path_route, update_edge_status
from schemas import AffectedRoute, RoadEventRequest, RoadEventResponse
from spatial_grid import h3_to_center


@dataclass(frozen=True)
class SnapResult:
    valid: bool
    node_id: Optional[str]
    lat: float
    lng: float
    distance_m: float
    reason: Optional[str] = None


class DynamicRoutingEngine:
    def __init__(
        self,
        graph: nx.MultiDiGraph,
        graph_source: str = "unknown",
        is_synthetic: bool = True,
        terrain_enriched: bool = False,
    ) -> None:
        self.graph = graph
        self.graph_source = graph_source
        self.is_synthetic = is_synthetic
        self.terrain_enriched = terrain_enriched
        self.graph_version = int(graph.graph.get("graph_version", 1))
        self.last_updated_at = datetime.now(timezone.utc)

        self.risk_model = RoadRiskModel()
        self.weather_provider = WeatherProvider()
        self.active_signals: list[DynamicIncidentSignal] = []
        self.edge_states: dict[str, EdgeRiskEstimate] = {}
        self.edge_index: dict[str, tuple[Any, Any, Any]] = {}
        self.processed_event_ids: set[str] = set()
        self.dirty_edges: set[str] = set()

        self._matrix_cache: OrderedDict[tuple[Any, ...], dict[str, Any]] = OrderedDict()
        self._cache_hits = 0
        self._cache_misses = 0
        self._lock = threading.RLock()

        self._build_edge_index()

    def _build_edge_index(self) -> None:
        self.edge_index.clear()
        for u, v, k, data in self.graph.edges(keys=True, data=True):
            eid = str(data.get("edge_id", f"edge_{u}_{v}_{k}"))
            data["edge_id"] = eid
            self.edge_index[eid] = (u, v, k)

    def _edge_midpoint(self, u: Any, v: Any) -> tuple[float, float]:
        u_d, v_d = self.graph.nodes[u], self.graph.nodes[v]
        return (
            (float(u_d["lat"]) + float(v_d["lat"])) / 2.0,
            (float(u_d["lng"]) + float(v_d["lng"])) / 2.0,
        )

    def _effective_weight(self, u: Any, v: Any, edge_dict: dict[Any, dict[str, Any]]) -> Optional[float]:
        best: Optional[float] = None
        for _, attrs in edge_dict.items():
            eid = str(attrs.get("edge_id"))
            dyn = self.edge_states.get(eid)
            status = dyn.status if dyn is not None else attrs.get("status", "open")
            if status == "blocked":
                continue
            base = float(attrs.get("base_travel_time_sec", 30.0))
            mult = dyn.risk_multiplier if dyn is not None else float(attrs.get("risk_multiplier", 1.0))
            if status == "degraded" and dyn is None:
                mult = max(mult, 1.6)
            cost = base * max(1.0, mult)
            if best is None or cost < best:
                best = cost
        return best

    def _base_weight(self, _u: Any, _v: Any, edge_dict: dict[Any, dict[str, Any]]) -> float:
        return min(float(attrs.get("base_travel_time_sec", 30.0)) for attrs in edge_dict.values())

    def snap_to_nearest_node(self, lat: float, lng: float, max_distance_m: float | None = None) -> SnapResult:
        if not (-90.0 <= lat <= 90.0 and -180.0 <= lng <= 180.0):
            return SnapResult(False, None, lat, lng, float("inf"), "Coordinates out of geographic bounds")

        limit = max_distance_m if max_distance_m is not None else settings.max_snap_distance_m
        best_nid: Optional[Any] = None
        best_dist = float("inf")
        for nid, data in self.graph.nodes(data=True):
            d = haversine_meters(lat, lng, float(data["lat"]), float(data["lng"]))
            if d < best_dist:
                best_dist = d
                best_nid = nid

        if best_nid is None:
            return SnapResult(False, None, lat, lng, float("inf"), "Graph has no nodes")
        if best_dist > limit:
            return SnapResult(
                False,
                str(best_nid),
                lat,
                lng,
                round(best_dist, 2),
                f"Nearest road node is {round(best_dist, 1)}m away (exceeds {limit}m limit)",
            )
        return SnapResult(True, str(best_nid), lat, lng, round(best_dist, 2))

    def _resolve_node_key(self, node_id_str: str) -> Any:
        if node_id_str in self.graph:
            return node_id_str
        try:
            int_id = int(node_id_str)
            if int_id in self.graph:
                return int_id
        except ValueError:
            pass
        return node_id_str

    def update_weather(self, obs: WeatherObservation) -> int:
        with self._lock:
            self.weather_provider.update(obs)
            telemetry = self.weather_provider.get_telemetry()
            self.graph_version += 1
            self.last_updated_at = datetime.now(timezone.utc)
            for eid, (u, v, k) in self.edge_index.items():
                mlat, mlng = self._edge_midpoint(u, v)
                attrs = self.graph.edges[u, v, k]
                self.edge_states[eid] = self.risk_model.estimate_edge_risk(
                    eid, attrs, mlat, mlng, telemetry, self.active_signals, self.graph_version, self.last_updated_at
                )
            self._matrix_cache.clear()
            return self.graph_version

    def apply_spatial_event(
        self,
        event_id: str,
        event_type: str,
        lat: float,
        lng: float,
        confidence: float = 0.9,
        source: str = "responder",
        status: str = "active",
        timestamp: datetime | None = None,
        edge_id: str | None = None,
    ) -> dict[str, Any]:
        with self._lock:
            if event_id in self.processed_event_ids:
                return {
                    "success": True,
                    "duplicate_event": True,
                    "event_id": event_id,
                    "affected_edges": [],
                    "graph_version": self.graph_version,
                }
            self.processed_event_ids.add(event_id)
            now = timestamp or datetime.now(timezone.utc)

            if status in ("cleared", "open") or event_type == "road_cleared":
                cleared_edges: list[str] = []
                if edge_id and edge_id in self.edge_index:
                    self.edge_states.pop(edge_id, None)
                    u, v, k = self.edge_index[edge_id]
                    self.graph.edges[u, v, k]["status"] = "open"
                    self.graph.edges[u, v, k]["risk_multiplier"] = 1.0
                    cleared_edges.append(edge_id)
                self.active_signals = [
                    s for s in self.active_signals
                    if haversine_meters(lat, lng, s.lat, s.lng) > settings.incident_radius_m
                ]
                self.graph_version += 1
                self.last_updated_at = now
                self._matrix_cache.clear()
                return {
                    "success": True,
                    "duplicate_event": False,
                    "event_id": event_id,
                    "affected_edges": cleared_edges,
                    "graph_version": self.graph_version,
                }

            confirmed_blocked = (source == "responder" and status == "blocked") or (
                event_type == "road_closure" and source == "responder"
            )
            sig = DynamicIncidentSignal(
                event_id=event_id,
                lat=lat,
                lng=lng,
                category=event_type,
                confidence=confidence,
                source=source,
                timestamp=now,
                confirmed_blocked=confirmed_blocked,
            )
            self.active_signals.append(sig)

            telemetry = self.weather_provider.get_telemetry(now)
            self.graph_version += 1
            self.last_updated_at = now
            affected: list[dict[str, Any]] = []

            for eid, (u, v, k) in self.edge_index.items():
                mlat, mlng = self._edge_midpoint(u, v)
                if eid == edge_id or haversine_meters(lat, lng, mlat, mlng) <= settings.incident_radius_m:
                    attrs = self.graph.edges[u, v, k]
                    if eid == edge_id and confirmed_blocked:
                        est = EdgeRiskEstimate(
                            edge_id=eid,
                            blockage_probability=1.0,
                            risk_multiplier=settings.maximum_risk_multiplier,
                            status="blocked",
                            risk_level="critical",
                            warning_tags=["responder_confirmed_blocked"],
                            model_confidence=1.0,
                            feature_timestamp=now.isoformat(),
                            graph_version=self.graph_version,
                            mode=self.risk_model.mode,
                            explanation={"responder_override": True, "main_signals": ["responder_confirmed_closure"]},
                        )
                    else:
                        est = self.risk_model.estimate_edge_risk(
                            eid, attrs, mlat, mlng, telemetry, self.active_signals, self.graph_version, now
                        )
                    self.edge_states[eid] = est
                    self.dirty_edges.add(eid)
                    affected.append({
                        "edge_id": eid,
                        "status": est.status,
                        "blockage_probability": est.blockage_probability,
                        "risk_multiplier": est.risk_multiplier,
                        "risk_level": est.risk_level,
                        "warning_tags": est.warning_tags,
                    })

            self._matrix_cache.clear()
            return {
                "success": True,
                "duplicate_event": False,
                "event_id": event_id,
                "affected_edges": affected,
                "graph_version": self.graph_version,
                "timestamp": now.isoformat(),
            }

    def compute_route(
        self,
        origin_lat: float,
        origin_lng: float,
        dest_lat: float,
        dest_lng: float,
    ) -> dict[str, Any]:
        with self._lock:
            snap_o = self.snap_to_nearest_node(origin_lat, origin_lng)
            snap_d = self.snap_to_nearest_node(dest_lat, dest_lng)
            if not snap_o.valid or not snap_d.valid or snap_o.node_id is None or snap_d.node_id is None:
                return {
                    "reachable": False,
                    "reason": snap_o.reason or snap_d.reason or "Invalid origin/destination coordinates",
                    "nearest_reachable_handoff": None,
                    "recommended_transfer": "manual_location_verification",
                    "graph_version": self.graph_version,
                }

            src = self._resolve_node_key(snap_o.node_id)
            dst = self._resolve_node_key(snap_d.node_id)

            try:
                node_path = nx.shortest_path(self.graph, source=src, target=dst, weight=self._effective_weight)
            except nx.NetworkXNoPath:
                handoff = self._find_reachable_handoff(src, dest_lat, dest_lng)
                return {
                    "reachable": False,
                    "reason": "No safe road route exists",
                    "nearest_reachable_handoff": handoff,
                    "recommended_transfer": "boat_or_airlift_assessment" if handoff else "no_reachable_handoff",
                    "graph_version": self.graph_version,
                }

            eta_sec = 0.0
            base_eta_sec = 0.0
            route_coords: list[list[float]] = []
            max_risk = 0.0
            warnings: list[str] = []

            for idx, nid in enumerate(node_path):
                nd = self.graph.nodes[nid]
                route_coords.append([round(float(nd["lat"]), 6), round(float(nd["lng"]), 6)])
                if idx + 1 < len(node_path):
                    edge_dict = self.graph.get_edge_data(nid, node_path[idx + 1])
                    w = self._effective_weight(nid, node_path[idx + 1], edge_dict)
                    bw = self._base_weight(nid, node_path[idx + 1], edge_dict)
                    if w is None:
                        handoff = self._find_reachable_handoff(src, dest_lat, dest_lng)
                        return {
                            "reachable": False,
                            "reason": "No safe road route exists",
                            "nearest_reachable_handoff": handoff,
                            "recommended_transfer": "boat_or_airlift_assessment",
                            "graph_version": self.graph_version,
                        }
                    eta_sec += w
                    base_eta_sec += bw
                    for _, attrs in edge_dict.items():
                        dyn = self.edge_states.get(str(attrs.get("edge_id")))
                        if dyn is not None:
                            max_risk = max(max_risk, dyn.blockage_probability)
                            warnings.extend(dyn.warning_tags)

            mult = round(eta_sec / max(1.0, base_eta_sec), 3) if base_eta_sec > 0 else 1.0
            detour_reason = "Optimal baseline route"
            if any(w == "responder_confirmed_blocked" for w in warnings) or mult > 1.05:
                detour_reason = "Hazard-adjusted route accounting for road degradation or confirmed closures"

            return {
                "reachable": True,
                "route_coords": route_coords,
                "eta_sec": round(eta_sec, 2),
                "base_eta_sec": round(base_eta_sec, 2),
                "risk_score": round(max_risk, 4),
                "risk_multiplier": max(1.0, mult),
                "graph_version": self.graph_version,
                "detour_reason": detour_reason,
                "warning_tags": list(dict.fromkeys(warnings)),
            }

    def _find_reachable_handoff(self, src_node: Any, dest_lat: float, dest_lng: float) -> dict[str, Any] | None:
        lengths = nx.single_source_dijkstra_path_length(self.graph, src_node, weight=self._effective_weight)
        best_nid = None
        best_dist = float("inf")
        for nid in lengths.keys():
            nd = self.graph.nodes[nid]
            d = haversine_meters(dest_lat, dest_lng, float(nd["lat"]), float(nd["lng"]))
            if d < best_dist:
                best_dist = d
                best_nid = nid
        if best_nid is None:
            return None
        nd = self.graph.nodes[best_nid]
        return {
            "node_id": str(best_nid),
            "latitude": float(nd["lat"]),
            "longitude": float(nd["lng"]),
            "distance_m": round(best_dist, 2),
        }

    def compute_travel_matrix(
        self,
        origins: list[dict[str, Any]],
        destinations: list[dict[str, Any]],
        vehicle_profile: str = "emergency_vehicle",
        include_base_times: bool = True,
    ) -> dict[str, Any]:
        t0 = time.perf_counter()
        with self._lock:
            cache_key = (
                tuple((o["id"], o["latitude"], o["longitude"]) for o in origins),
                tuple((d["id"], d["latitude"], d["longitude"]) for d in destinations),
                vehicle_profile,
                include_base_times,
                self.graph_version,
            )
            if settings.matrix_cache_enabled and cache_key in self._matrix_cache:
                self._cache_hits += 1
                cached = dict(self._matrix_cache[cache_key])
                self._matrix_cache.move_to_end(cache_key)
                cached["cache_hit"] = True
                cached["computation_ms"] = round((time.perf_counter() - t0) * 1000.0, 3)
                return cached

            self._cache_misses += 1
            dest_snaps = [self.snap_to_nearest_node(d["latitude"], d["longitude"]) for d in destinations]
            durations: list[list[Optional[float]]] = []
            base_durations: list[list[Optional[float]]] = []
            reachable: list[list[bool]] = []

            for orig in origins:
                snap_o = self.snap_to_nearest_node(orig["latitude"], orig["longitude"])
                if not snap_o.valid or snap_o.node_id is None:
                    durations.append([None] * len(destinations))
                    base_durations.append([None] * len(destinations))
                    reachable.append([False] * len(destinations))
                    continue

                src_key = self._resolve_node_key(snap_o.node_id)
                eff_dists = nx.single_source_dijkstra_path_length(self.graph, src_key, weight=self._effective_weight)
                base_dists = (
                    nx.single_source_dijkstra_path_length(self.graph, src_key, weight=self._base_weight)
                    if include_base_times
                    else {}
                )

                row_dur: list[Optional[float]] = []
                row_base: list[Optional[float]] = []
                row_reach: list[bool] = []
                for ds in dest_snaps:
                    if not ds.valid or ds.node_id is None:
                        row_dur.append(None)
                        row_base.append(None)
                        row_reach.append(False)
                        continue
                    dst_key = self._resolve_node_key(ds.node_id)
                    if dst_key in eff_dists:
                        row_dur.append(round(float(eff_dists[dst_key]), 2))
                        row_base.append(round(float(base_dists.get(dst_key, eff_dists[dst_key])), 2) if include_base_times else None)
                        row_reach.append(True)
                    else:
                        row_dur.append(None)
                        row_base.append(None)
                        row_reach.append(False)

                durations.append(row_dur)
                base_durations.append(row_base)
                reachable.append(row_reach)

            result = {
                "graph_version": self.graph_version,
                "origins": [o["id"] for o in origins],
                "destinations": [d["id"] for d in destinations],
                "durations_sec": durations,
                "base_durations_sec": base_durations if include_base_times else None,
                "reachable": reachable,
                "generated_at": datetime.now(timezone.utc).isoformat(),
                "cache_hit": False,
                "computation_ms": round((time.perf_counter() - t0) * 1000.0, 3),
            }

            if settings.matrix_cache_enabled:
                self._matrix_cache[cache_key] = result
                while len(self._matrix_cache) > settings.matrix_cache_max_entries:
                    self._matrix_cache.popitem(last=False)

            return result

    def get_status(self) -> dict[str, Any]:
        weather = self.weather_provider.get_telemetry()
        return {
            "graph_loaded": True,
            "graph_source": self.graph_source,
            "is_synthetic": self.is_synthetic,
            "terrain_enriched": self.terrain_enriched,
            "graph_version": self.graph_version,
            "node_count": self.graph.number_of_nodes(),
            "edge_count": self.graph.number_of_edges(),
            "risk_model_mode": self.risk_model.mode,
            "weather_feed_available": weather["available"],
            "last_updated_at": self.last_updated_at.isoformat(),
            "matrix_cache_entries": len(self._matrix_cache),
            "matrix_cache_hits": self._cache_hits,
            "matrix_cache_misses": self._cache_misses,
        }


def ortools_cost_matrix(matrix_response: dict[str, Any], unreachable_penalty_sec: int = 999_999) -> list[list[int]]:
    """Convert travel-matrix JSON (with null unreachable pairs) to finite integers for Phase 3 OR-Tools."""
    return [
        [int(round(val)) if val is not None else unreachable_penalty_sec for val in row]
        for row in matrix_response["durations_sec"]
    ]


def process_road_event(event: RoadEventRequest, state: Any) -> RoadEventResponse:
    """Phase 0/1 compatible handler for edge_id-based road events, synchronized with DynamicRoutingEngine."""
    graph = state.road_graph
    edge_found = update_edge_status(
        graph,
        edge_id=event.edge_id,
        status=event.status,
        risk_multiplier=event.risk_multiplier,
    )
    version = int(graph.graph.get("graph_version", 1))

    if hasattr(state, "routing_engine") and state.routing_engine is not None:
        if event.edge_id in state.routing_engine.edge_index:
            u, v, k = state.routing_engine.edge_index[event.edge_id]
            mlat, mlng = state.routing_engine._edge_midpoint(u, v)
            state.routing_engine.apply_spatial_event(
                event_id=event.event_id,
                event_type=event.event_type,
                lat=mlat,
                lng=mlng,
                confidence=1.0,
                source="responder",
                status=event.status,
                edge_id=event.edge_id,
            )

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
        new_route = shortest_path_route(graph, start_coord.lat, start_coord.lng, end_lat, end_lng)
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
