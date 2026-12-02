from dataclasses import dataclass
from pathlib import Path
import pickle
from typing import Any

import networkx as nx
import osmnx as ox

from config import settings
from road_graph import build_synthetic_road_graph, load_road_graph, validate_road_graph

BASE_DIR = Path(__file__).resolve().parent.parent
ENRICHED_GRAPHML = BASE_DIR / "data" / "processed" / "real_chennai_road_graph_enriched.graphml"
REAL_GRAPHML = BASE_DIR / "data" / "processed" / "real_chennai_road_graph.graphml"
REAL_PKL = BASE_DIR / "data" / "processed" / "real_chennai_road_graph.pkl"


@dataclass
class GraphLoadResult:
    graph: nx.DiGraph | nx.MultiDiGraph
    graph_source: str
    is_synthetic: bool
    terrain_enriched: bool
    node_count: int
    edge_count: int


def _normalize_loaded_graph(graph: nx.DiGraph | nx.MultiDiGraph) -> nx.MultiDiGraph:
    if isinstance(graph, nx.MultiDiGraph):
        mg = graph
    else:
        mg = nx.MultiDiGraph()
        mg.graph.update(graph.graph)
        for nid, data in graph.nodes(data=True):
            nd = dict(data)
            nd.setdefault("x", nd.get("lng"))
            nd.setdefault("y", nd.get("lat"))
            nd.setdefault("lng", nd.get("x"))
            nd.setdefault("lat", nd.get("y"))
            mg.add_node(nid, **nd)
        for u, v, data in graph.edges(data=True):
            ed = dict(data)
            ed.setdefault("length_m", ed.get("length", 100.0))
            ed.setdefault("length", ed.get("length_m", 100.0))
            mg.add_edge(u, v, **ed)

    for _, data in mg.nodes(data=True):
        if "lat" not in data and "y" in data:
            data["lat"] = float(data["y"])
        if "lng" not in data and "x" in data:
            data["lng"] = float(data["x"])
        if "y" not in data and "lat" in data:
            data["y"] = float(data["lat"])
        if "x" not in data and "lng" in data:
            data["x"] = float(data["lng"])

    for u, v, k, data in mg.edges(keys=True, data=True):
        data.setdefault("edge_id", f"edge_{u}_{v}_{k}")
        data.setdefault("u", str(u))
        data.setdefault("v", str(v))
        data.setdefault("status", "open")
        data["risk_multiplier"] = float(data.get("risk_multiplier", 1.0))
        data["base_travel_time_sec"] = float(data.get("base_travel_time_sec", 30.0))
        data["length_m"] = float(data.get("length_m", data.get("length", 100.0)))

    return mg


def _check_terrain_enriched(graph: nx.MultiDiGraph) -> bool:
    for _, _, _, d in graph.edges(keys=True, data=True):
        if "mean_elevation_m" in d or "min_elevation_m" in d:
            return True
    for _, d in graph.nodes(data=True):
        if "elevation_m" in d or "elevation" in d:
            return True
    return False


def load_best_road_graph() -> GraphLoadResult:
    if ENRICHED_GRAPHML.exists():
        g = _normalize_loaded_graph(ox.load_graphml(ENRICHED_GRAPHML))
        return GraphLoadResult(
            graph=g,
            graph_source="real_chennai_osm_enriched",
            is_synthetic=False,
            terrain_enriched=True,
            node_count=g.number_of_nodes(),
            edge_count=g.number_of_edges(),
        )

    if REAL_GRAPHML.exists():
        g = _normalize_loaded_graph(ox.load_graphml(REAL_GRAPHML))
        return GraphLoadResult(
            graph=g,
            graph_source="real_chennai_osm",
            is_synthetic=False,
            terrain_enriched=_check_terrain_enriched(g),
            node_count=g.number_of_nodes(),
            edge_count=g.number_of_edges(),
        )

    if REAL_PKL.exists():
        with REAL_PKL.open("rb") as f:
            g = _normalize_loaded_graph(pickle.load(f))
        return GraphLoadResult(
            graph=g,
            graph_source="real_chennai_osm_pkl",
            is_synthetic=False,
            terrain_enriched=_check_terrain_enriched(g),
            node_count=g.number_of_nodes(),
            edge_count=g.number_of_edges(),
        )

    syn_path = settings.resolved_road_graph_path
    if syn_path.exists():
        raw_g = load_road_graph(syn_path)
        g = _normalize_loaded_graph(raw_g)
        enriched = _check_terrain_enriched(g)
        src = "synthetic_chennai_srtm_enriched" if enriched else "synthetic_chennai_grid"
        return GraphLoadResult(
            graph=g,
            graph_source=src,
            is_synthetic=True,
            terrain_enriched=enriched,
            node_count=g.number_of_nodes(),
            edge_count=g.number_of_edges(),
        )

    if not settings.fallback_enabled:
        raise FileNotFoundError("No road graph artifact available and fallback_enabled=False")

    g = _normalize_loaded_graph(build_synthetic_road_graph())
    return GraphLoadResult(
        graph=g,
        graph_source="synthetic_development_fallback",
        is_synthetic=True,
        terrain_enriched=False,
        node_count=g.number_of_nodes(),
        edge_count=g.number_of_edges(),
    )
