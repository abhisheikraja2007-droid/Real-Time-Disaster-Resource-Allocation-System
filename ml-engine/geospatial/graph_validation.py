from collections import Counter
import json
from pathlib import Path
from typing import Any

import networkx as nx
import numpy as np

from road_graph import load_road_graph

BASE_DIR = Path(__file__).resolve().parent.parent
REPORT_PATH = BASE_DIR / "data" / "reports" / "chennai_graph_report.json"


def validate_real_graph(
    real_graph: nx.MultiDiGraph,
    synthetic_path: Path | None = None,
    elevation_stats: dict[str, Any] | None = None,
) -> dict[str, Any]:
    n_nodes = real_graph.number_of_nodes()
    n_edges = real_graph.number_of_edges()

    isolated = list(nx.isolates(real_graph))
    weak_comps = nx.number_weakly_connected_components(real_graph)
    strong_comps = nx.number_strongly_connected_components(real_graph)

    missing_coords = sum(
        1 for _, d in real_graph.nodes(data=True)
        if "y" not in d or "x" not in d
    )
    lengths = [float(d.get("length", 0.0)) for _, _, _, d in real_graph.edges(keys=True, data=True)]
    missing_lengths = sum(1 for l in lengths if l <= 0)
    missing_travel = sum(
        1 for _, _, _, d in real_graph.edges(keys=True, data=True)
        if float(d.get("base_travel_time_sec", 0.0)) <= 0
    )

    oneway_count = sum(
        1 for _, _, _, d in real_graph.edges(keys=True, data=True)
        if str(d.get("oneway", "")).lower() == "true" or d.get("oneway") is True
    )

    hw_counts: Counter[str] = Counter()
    for _, _, _, d in real_graph.edges(keys=True, data=True):
        hw = d.get("highway", "unknown")
        hw_key = str(hw[0] if isinstance(hw, list) else hw)
        hw_counts[hw_key] += 1

    lats = [float(d["y"]) for _, d in real_graph.nodes(data=True) if "y" in d]
    lngs = [float(d["x"]) for _, d in real_graph.nodes(data=True) if "x" in d]

    syn_stats: dict[str, Any] = {}
    syn_p = synthetic_path or (BASE_DIR / "artifacts" / "phase1_synthetic_backup" / "road_graph.pkl")
    if syn_p.exists():
        sg = load_road_graph(syn_p)
        syn_stats = {
            "synthetic_node_count": sg.number_of_nodes(),
            "synthetic_edge_count": sg.number_of_edges(),
        }

    report = {
        "real_node_count": n_nodes,
        "real_edge_count": n_edges,
        **syn_stats,
        "weakly_connected_components": weak_comps,
        "strongly_connected_components": strong_comps,
        "isolated_node_count": len(isolated),
        "missing_coord_nodes": missing_coords,
        "missing_length_edges": missing_lengths,
        "missing_travel_time_edges": missing_travel,
        "oneway_edges": oneway_count,
        "avg_edge_length_m": round(float(np.mean(lengths)), 2) if lengths else 0.0,
        "geographic_bounds": {
            "min_lat": round(min(lats), 6) if lats else None,
            "max_lat": round(max(lats), 6) if lats else None,
            "min_lng": round(min(lngs), 6) if lngs else None,
            "max_lng": round(max(lngs), 6) if lngs else None,
        },
        "road_class_distribution": dict(hw_counts.most_common(12)),
        "elevation_stats": elevation_stats or {},
        "valid": (n_nodes > 0 and n_edges > 0 and missing_coords == 0 and missing_lengths == 0 and missing_travel == 0),
    }

    REPORT_PATH.parent.mkdir(parents=True, exist_ok=True)
    REPORT_PATH.write_text(json.dumps(report, indent=2), encoding="utf-8")
    return report
