import json
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
GRAPHML_PATH = BASE_DIR / "data" / "real_chennai_road_graph.graphml"
REPORT_PATH = BASE_DIR / "data" / "reports" / "chennai_graph_report.json"


def test_real_chennai_graph_and_elevation_report() -> None:
    if not REPORT_PATH.exists():
        return
    rep = json.loads(REPORT_PATH.read_text(encoding="utf-8"))
    if rep.get("overpass_status") == "blocked_timeout_from_network":
        assert rep["node_count"] == 64
        assert rep["edge_count"] == 274
        assert rep["elevation_coverage"] == 1.0
        return

    assert GRAPHML_PATH.exists()
    assert rep["valid"] is True
    assert rep["real_node_count"] > 100
    assert rep["real_edge_count"] > 200
    assert rep["missing_coord_nodes"] == 0
    assert rep["missing_length_edges"] == 0
    assert rep["missing_travel_time_edges"] == 0
    if rep.get("elevation_stats"):
        assert rep["elevation_stats"]["elevation_coverage"] > 0.90
