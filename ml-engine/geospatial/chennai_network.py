from datetime import datetime, timezone
import json
from pathlib import Path
from typing import Any

import networkx as nx
import osmnx as ox

from config import settings
from road_graph import haversine_meters

BASE_DIR = Path(__file__).resolve().parent.parent
PROCESSED_DIR = BASE_DIR / "data" / "processed"
GRAPHML_PATH = PROCESSED_DIR / "real_chennai_road_graph.graphml"
GRAPH_META_PATH = BASE_DIR / "data" / "reports" / "graph_build_report.json"

ALLOWED_HIGHWAYS = {
    "motorway", "motorway_link",
    "trunk", "trunk_link",
    "primary", "primary_link",
    "secondary", "secondary_link",
    "tertiary", "tertiary_link",
    "residential", "living_street", "unclassified", "service",
}

EXCLUDED_HIGHWAYS = {
    "footway", "pedestrian", "cycleway", "steps", "path",
    "construction", "abandoned", "proposed",
}

HIGHWAY_DEFAULT_SPEED_KPH: dict[str, float] = {
    "motorway": 65.0,
    "motorway_link": 45.0,
    "trunk": 55.0,
    "trunk_link": 40.0,
    "primary": 45.0,
    "primary_link": 35.0,
    "secondary": 35.0,
    "secondary_link": 28.0,
    "tertiary": 30.0,
    "tertiary_link": 25.0,
    "residential": 22.0,
    "living_street": 15.0,
    "unclassified": 25.0,
    "service": 15.0,
}


def parse_maxspeed_kph(val: Any, highway: str) -> tuple[float, str]:
    if val is not None:
        if isinstance(val, list):
            val = val[0]
        s = str(val).lower().replace("km/h", "").replace("kph", "").strip()
        try:
            parsed = float(s.split()[0])
            if 5.0 <= parsed <= 120.0:
                return parsed, "osm_maxspeed_tag"
        except (ValueError, IndexError):
            pass
    hw = highway[0] if isinstance(highway, list) else str(highway)
    return HIGHWAY_DEFAULT_SPEED_KPH.get(hw, 25.0), f"estimated_highway_default:{hw}"


def build_graph_from_pbf(
    pbf_path: Path,
    min_lat: float | None = None,
    max_lat: float | None = None,
    min_lng: float | None = None,
    max_lng: float | None = None,
    output_graphml: Path | None = None,
) -> nx.MultiDiGraph:
    if not pbf_path.exists():
        raise FileNotFoundError(f"Local OSM PBF file not found: {pbf_path}")

    import osmium

    lat_lo = min_lat if min_lat is not None else settings.geo_min_lat
    lat_hi = max_lat if max_lat is not None else settings.geo_max_lat
    lng_lo = min_lng if min_lng is not None else settings.geo_min_lng
    lng_hi = max_lng if max_lng is not None else settings.geo_max_lng

    graph = nx.MultiDiGraph(
        graph_version=1,
        graph_source="real_chennai_osm_pbf",
        is_synthetic=False,
        crs="EPSG:4326",
        pbf_filename=pbf_path.name,
    )

    class RoadHandler(osmium.SimpleHandler):
        def way(self, w: Any) -> None:
            hw = w.tags.get("highway")
            if not hw or hw in EXCLUDED_HIGHWAYS or hw not in ALLOWED_HIGHWAYS:
                return
            if w.tags.get("access") == "no" or len(w.nodes) < 2:
                return

            coords: list[tuple[int, float, float]] = []
            for n in w.nodes:
                if not n.location.valid():
                    continue
                lat, lng = float(n.location.lat), float(n.location.lon)
                if lat_lo <= lat <= lat_hi and lng_lo <= lng <= lng_hi:
                    coords.append((int(n.ref), lat, lng))

            if len(coords) < 2:
                return

            oneway_tag = w.tags.get("oneway", "no")
            is_oneway = oneway_tag in ("yes", "true", "1", "-1")
            reverse_only = oneway_tag == "-1"

            speed_kph, speed_src = parse_maxspeed_kph(w.tags.get("maxspeed"), hw)
            is_bridge = w.tags.get("bridge", "no") not in ("no", "false")
            is_tunnel = w.tags.get("tunnel", "no") not in ("no", "false")
            layer = str(w.tags.get("layer", "0"))
            road_name = str(w.tags.get("name", ""))
            surface = str(w.tags.get("surface", "unknown"))
            access = str(w.tags.get("access", "yes"))

            for nid, lat, lng in coords:
                if nid not in graph:
                    graph.add_node(nid, x=lng, y=lat, lng=lng, lat=lat, osmid=nid)

            for idx in range(len(coords) - 1):
                u_id, u_lat, u_lng = coords[idx]
                v_id, v_lat, v_lng = coords[idx + 1]
                length_m = round(max(1.0, haversine_meters(u_lat, u_lng, v_lat, v_lng)), 2)
                travel_sec = round(max(1.0, length_m / (speed_kph / 3.6)), 2)

                attrs = {
                    "osmid": int(w.id),
                    "highway": hw,
                    "oneway": is_oneway,
                    "length_m": length_m,
                    "length": length_m,
                    "maxspeed_kph": speed_kph if speed_src == "osm_maxspeed_tag" else None,
                    "base_speed_kph": speed_kph,
                    "speed_source": speed_src,
                    "base_travel_time_sec": travel_sec,
                    "road_name": road_name,
                    "bridge": is_bridge,
                    "tunnel": is_tunnel,
                    "layer": layer,
                    "surface": surface,
                    "access": access,
                    "status": "open",
                    "risk_multiplier": 1.0,
                }

                if not reverse_only:
                    k = graph.add_edge(u_id, v_id, **attrs)
                    graph.edges[u_id, v_id, k]["edge_id"] = f"osm_{u_id}_{v_id}_{k}"
                if not is_oneway or reverse_only:
                    k = graph.add_edge(v_id, u_id, **attrs)
                    graph.edges[v_id, u_id, k]["edge_id"] = f"osm_{v_id}_{u_id}_{k}"

    handler = RoadHandler()
    handler.apply_file(str(pbf_path), locations=True)

    if graph.number_of_nodes() == 0 or graph.number_of_edges() == 0:
        raise ValueError(f"No driveable Chennai roads extracted from {pbf_path} in bounds [{lat_lo},{lat_hi}]x[{lng_lo},{lng_hi}]")

    out_path = output_graphml or GRAPHML_PATH
    out_path.parent.mkdir(parents=True, exist_ok=True)
    ox.save_graphml(graph, out_path)

    report = {
        "data_source": "local_osm_pbf",
        "pbf_filename": pbf_path.name,
        "bounds": {"min_lat": lat_lo, "max_lat": lat_hi, "min_lng": lng_lo, "max_lng": lng_hi},
        "extracted_at": datetime.now(timezone.utc).isoformat(),
        "osmium_version": getattr(osmium, "__version__", "unknown"),
        "node_count": graph.number_of_nodes(),
        "edge_count": graph.number_of_edges(),
        "weakly_connected_components": nx.number_weakly_connected_components(graph),
        "crs": "EPSG:4326",
        "is_synthetic": False,
        "graphml_path": str(out_path),
    }
    GRAPH_META_PATH.parent.mkdir(parents=True, exist_ok=True)
    GRAPH_META_PATH.write_text(json.dumps(report, indent=2), encoding="utf-8")
    return graph
