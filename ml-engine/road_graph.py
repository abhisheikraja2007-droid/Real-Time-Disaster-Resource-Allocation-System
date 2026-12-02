from dataclasses import dataclass
import math
from pathlib import Path
import pickle
from typing import Any, Optional

import networkx as nx

from config import settings
from schemas import Coordinate, RoadSegment


@dataclass(frozen=True)
class RouteResult:
    reachable: bool
    route_coords: list[Coordinate]
    eta_sec: float
    edge_ids: list[str]
    node_ids: list[str]


def haversine_meters(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    r = 6_371_000.0
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    d_phi = math.radians(lat2 - lat1)
    d_lam = math.radians(lng2 - lng1)
    a = (
        math.sin(d_phi / 2.0) ** 2
        + math.cos(phi1) * math.cos(phi2) * math.sin(d_lam / 2.0) ** 2
    )
    return 2.0 * r * math.atan2(math.sqrt(a), math.sqrt(1.0 - a))


def build_synthetic_road_graph(
    min_lat: float | None = None,
    max_lat: float | None = None,
    min_lng: float | None = None,
    max_lng: float | None = None,
    grid_size: int = 8,
) -> nx.DiGraph:
    lat_lo = min_lat if min_lat is not None else settings.geo_min_lat
    lat_hi = max_lat if max_lat is not None else settings.geo_max_lat
    lng_lo = min_lng if min_lng is not None else settings.geo_min_lng
    lng_hi = max_lng if max_lng is not None else settings.geo_max_lng

    graph = nx.DiGraph(graph_version=1, region="chennai_urban_periurban")

    lat_step = (lat_hi - lat_lo) / (grid_size - 1)
    lng_step = (lng_hi - lng_lo) / (grid_size - 1)

    for r in range(grid_size):
        for c in range(grid_size):
            node_id = f"n_{r}_{c}"
            lat = round(lat_lo + r * lat_step, 6)
            lng = round(lng_lo + c * lng_step, 6)
            graph.add_node(node_id, node_id=node_id, lat=lat, lng=lng)

    edge_counter = 1

    def add_bidirectional_edge(u: str, v: str, speed_mps: float) -> None:
        nonlocal edge_counter
        u_data = graph.nodes[u]
        v_data = graph.nodes[v]
        length_m = round(
            haversine_meters(u_data["lat"], u_data["lng"], v_data["lat"], v_data["lng"]),
            2,
        )
        travel_sec = round(max(10.0, length_m / speed_mps), 2)
        for src, dst in ((u, v), (v, u)):
            eid = f"edge_{edge_counter:03d}"
            edge_counter += 1
            graph.add_edge(
                src,
                dst,
                edge_id=eid,
                u=src,
                v=dst,
                length_m=length_m,
                base_travel_time_sec=travel_sec,
                status="open",
                risk_multiplier=1.0,
            )

    for r in range(grid_size):
        for c in range(grid_size):
            u = f"n_{r}_{c}"
            if c + 1 < grid_size:
                add_bidirectional_edge(u, f"n_{r}_{c + 1}", speed_mps=11.11)
            if r + 1 < grid_size:
                add_bidirectional_edge(u, f"n_{r + 1}_{c}", speed_mps=11.11)
            if r + 1 < grid_size and c + 1 < grid_size and (r + c) % 2 == 0:
                add_bidirectional_edge(u, f"n_{r + 1}_{c + 1}", speed_mps=12.5)

    validate_road_graph(graph)
    return graph


def validate_road_graph(graph: nx.DiGraph) -> None:
    if graph.number_of_nodes() == 0 or graph.number_of_edges() == 0:
        raise ValueError("Road graph must not be empty")
    for node_id, data in graph.nodes(data=True):
        if "lat" not in data or "lng" not in data:
            raise ValueError(f"Node {node_id} missing lat/lng coordinates")
    for u, v, data in graph.edges(data=True):
        for key in ("edge_id", "length_m", "base_travel_time_sec", "status", "risk_multiplier"):
            if key not in data:
                raise ValueError(f"Edge ({u}, {v}) missing attribute '{key}'")
        if data["base_travel_time_sec"] <= 0 or data["risk_multiplier"] <= 0:
            raise ValueError(f"Edge {data['edge_id']} has non-positive weight")


def save_road_graph(graph: nx.DiGraph, path: Path) -> None:
    """Persist trusted locally generated road graph using pickle."""
    validate_road_graph(graph)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("wb") as f:
        pickle.dump(graph, f, protocol=pickle.HIGHEST_PROTOCOL)


def load_road_graph(path: Path) -> nx.DiGraph:
    """Load trusted locally generated road graph. Never load untrusted pickle files."""
    if not path.exists():
        raise FileNotFoundError(f"Road graph artifact not found at {path}")
    with path.open("rb") as f:
        graph = pickle.load(f)
    if not isinstance(graph, nx.DiGraph):
        raise TypeError("Loaded artifact is not a networkx.DiGraph")
    validate_road_graph(graph)
    return graph


def load_or_create_road_graph(path: Path) -> nx.DiGraph:
    if path.exists():
        return load_road_graph(path)
    graph = build_synthetic_road_graph()
    save_road_graph(graph, path)
    return graph


def nearest_node(graph: nx.DiGraph, lat: float, lng: float) -> str:
    best_node: Optional[str] = None
    best_dist = float("inf")
    for node_id, data in graph.nodes(data=True):
        dist = haversine_meters(lat, lng, data["lat"], data["lng"])
        if dist < best_dist:
            best_dist = dist
            best_node = str(node_id)
    if best_node is None:
        raise ValueError("Road graph contains no nodes")
    return best_node


def effective_travel_time(attrs: dict[str, Any]) -> Optional[float]:
    if attrs.get("status") == "blocked":
        return None
    base = float(attrs["base_travel_time_sec"])
    risk = float(attrs.get("risk_multiplier", 1.0))
    degraded_penalty = 1.6 if attrs.get("status") == "degraded" else 1.0
    return base * risk * degraded_penalty


def _edge_weight(_u: str, _v: str, attrs: dict[str, Any]) -> Optional[float]:
    return effective_travel_time(attrs)


def shortest_path_route(
    graph: nx.DiGraph,
    start_lat: float,
    start_lng: float,
    end_lat: float,
    end_lng: float,
) -> RouteResult:
    src_node = nearest_node(graph, start_lat, start_lng)
    dst_node = nearest_node(graph, end_lat, end_lng)

    if src_node == dst_node:
        node_data = graph.nodes[src_node]
        return RouteResult(
            reachable=True,
            route_coords=[
                Coordinate(lat=round(start_lat, 6), lng=round(start_lng, 6)),
                Coordinate(lat=node_data["lat"], lng=node_data["lng"]),
                Coordinate(lat=round(end_lat, 6), lng=round(end_lng, 6)),
            ],
            eta_sec=round(haversine_meters(start_lat, start_lng, end_lat, end_lng) / 10.0, 2),
            edge_ids=[],
            node_ids=[src_node],
        )

    try:
        node_path = nx.shortest_path(graph, source=src_node, target=dst_node, weight=_edge_weight)
    except nx.NetworkXNoPath:
        return RouteResult(
            reachable=False,
            route_coords=[],
            eta_sec=0.0,
            edge_ids=[],
            node_ids=[],
        )

    total_eta = 0.0
    edge_ids: list[str] = []
    coords: list[Coordinate] = []

    for idx, node_id in enumerate(node_path):
        ndata = graph.nodes[node_id]
        coords.append(Coordinate(lat=ndata["lat"], lng=ndata["lng"]))
        if idx + 1 < len(node_path):
            edata = graph.edges[node_id, node_path[idx + 1]]
            weight = effective_travel_time(edata)
            if weight is None:
                return RouteResult(
                    reachable=False,
                    route_coords=[],
                    eta_sec=0.0,
                    edge_ids=[],
                    node_ids=[],
                )
            total_eta += weight
            edge_ids.append(str(edata["edge_id"]))

    return RouteResult(
        reachable=True,
        route_coords=coords,
        eta_sec=round(total_eta, 2),
        edge_ids=edge_ids,
        node_ids=[str(n) for n in node_path],
    )


def find_edge_by_id(graph: nx.DiGraph, edge_id: str) -> Optional[tuple[str, str]]:
    for u, v, data in graph.edges(data=True):
        if data.get("edge_id") == edge_id:
            return str(u), str(v)
    return None


def update_edge_status(
    graph: nx.DiGraph,
    edge_id: str,
    status: str,
    risk_multiplier: float | None = None,
) -> bool:
    pair = find_edge_by_id(graph, edge_id)
    if pair is None:
        return False
    u, v = pair
    graph.edges[u, v]["status"] = status
    if risk_multiplier is not None:
        graph.edges[u, v]["risk_multiplier"] = risk_multiplier
    graph.graph["graph_version"] = int(graph.graph.get("graph_version", 1)) + 1
    return True


def export_road_segments(graph: nx.DiGraph) -> list[RoadSegment]:
    segments: list[RoadSegment] = []
    for u, v, data in graph.edges(data=True):
        segments.append(
            RoadSegment(
                edge_id=str(data["edge_id"]),
                u=str(u),
                v=str(v),
                base_travel_time_sec=float(data["base_travel_time_sec"]),
                status=data["status"],
                risk_multiplier=float(data["risk_multiplier"]),
            )
        )
    return segments
