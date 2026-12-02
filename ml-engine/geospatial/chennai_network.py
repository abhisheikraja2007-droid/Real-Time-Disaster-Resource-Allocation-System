from pathlib import Path
from typing import Any
import osmnx as ox
import networkx as nx

from config import settings

BASE_DIR = Path(__file__).resolve().parent.parent
GRAPHML_PATH = BASE_DIR / "data" / "real_chennai_road_graph.graphml"

HIGHWAY_DEFAULT_SPEED_KPH: dict[str, float] = {
    "motorway": 65.0,
    "trunk": 55.0,
    "primary": 45.0,
    "secondary": 35.0,
    "tertiary": 30.0,
    "residential": 22.0,
    "unclassified": 25.0,
    "service": 15.0,
}


def _parse_maxspeed_kph(val: Any, highway: str) -> tuple[float, str]:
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
    return HIGHWAY_DEFAULT_SPEED_KPH.get(hw, 25.0), f"highway_fallback:{hw}"


def acquire_chennai_network(
    min_lat: float | None = None,
    max_lat: float | None = None,
    min_lng: float | None = None,
    max_lng: float | None = None,
    force_download: bool = False,
) -> nx.MultiDiGraph:
    if GRAPHML_PATH.exists() and not force_download:
        return ox.load_graphml(GRAPHML_PATH)

    lat_lo = min_lat if min_lat is not None else settings.geo_min_lat
    lat_hi = max_lat if max_lat is not None else settings.geo_max_lat
    lng_lo = min_lng if min_lng is not None else settings.geo_min_lng
    lng_hi = max_lng if max_lng is not None else settings.geo_max_lng

    bbox = (lng_lo, lat_lo, lng_hi, lat_hi)
    ox.settings.requests_timeout = 30
    mirrors = [
        "https://overpass-api.de/api",
        "https://overpass.kumi.systems/api",
        "https://overpass.private.coffee/api",
    ]
    graph = None
    last_exc: Exception | None = None
    for url in mirrors:
        try:
            ox.settings.overpass_url = url
            graph = ox.graph_from_point(
                (settings.geo_center_lat, settings.geo_center_lng),
                dist=3500,
                network_type="drive",
                simplify=True,
            )
            break
        except Exception as exc:
            last_exc = exc
    if graph is None:
        raise RuntimeError(f"All Overpass mirrors failed: {last_exc}")

    for idx, (u, v, k, data) in enumerate(graph.edges(keys=True, data=True), start=1):
        hw = data.get("highway", "unclassified")
        speed_kph, speed_src = _parse_maxspeed_kph(data.get("maxspeed"), hw)
        length_m = float(data.get("length", 50.0))
        travel_sec = round(max(1.0, length_m / (speed_kph / 3.6)), 2)

        data["edge_id"] = f"osm_{u}_{v}_{k}"
        data["speed_kph"] = speed_kph
        data["speed_source"] = speed_src
        data["base_travel_time_sec"] = travel_sec
        data["status"] = "open"
        data["risk_multiplier"] = 1.0

    GRAPHML_PATH.parent.mkdir(parents=True, exist_ok=True)
    ox.save_graphml(graph, GRAPHML_PATH)
    return graph
