import json
import math
from pathlib import Path
import time
from typing import Any

import networkx as nx
import numpy as np
from pyproj import Transformer
import rasterio

from config import settings
from road_graph import haversine_meters

BASE_DIR = Path(__file__).resolve().parent.parent
DEM_DIR = BASE_DIR / "data" / "raw" / "geospatial" / "chennai_dem"
REPORT_PATH = BASE_DIR / "data" / "reports" / "terrain_enrichment_report.json"

ROAD_CLASS_WEIGHTS: dict[str, float] = {
    "motorway": 0.25,
    "motorway_link": 0.30,
    "trunk": 0.35,
    "trunk_link": 0.40,
    "primary": 0.45,
    "primary_link": 0.50,
    "secondary": 0.55,
    "secondary_link": 0.60,
    "tertiary": 0.65,
    "tertiary_link": 0.70,
    "residential": 0.80,
    "living_street": 0.80,
    "unclassified": 0.75,
    "service": 0.85,
}

SRTM_NODATA = -32768.0


def tile_name_for_coord(lat: float, lng: float) -> str:
    ns = "N" if lat >= 0 else "S"
    ew = "E" if lng >= 0 else "W"
    lat_deg = int(math.floor(lat))
    lng_deg = int(math.floor(lng))
    return f"{ns}{abs(lat_deg):02d}{ew}{abs(lng_deg):03d}.hgt"


class SRTMElevationSampler:
    def __init__(self, dem_dir: Path | None = None) -> None:
        self.dem_dir = dem_dir or DEM_DIR
        self._datasets: dict[str, rasterio.DatasetReader] = {}
        self.tile_metadata: dict[str, dict[str, Any]] = {}
        self._discover_tiles()

    def _discover_tiles(self) -> None:
        if not self.dem_dir.exists():
            return
        for hgt in sorted(self.dem_dir.glob("*.hgt")):
            try:
                ds = rasterio.open(hgt)
                if ds.width not in (1201, 3601) or ds.height not in (1201, 3601):
                    ds.close()
                    continue
                self._datasets[hgt.name] = ds
                self.tile_metadata[hgt.name] = {
                    "width": ds.width,
                    "height": ds.height,
                    "crs": str(ds.crs),
                    "bounds": list(ds.bounds),
                }
            except Exception:
                continue

    def sample_point(self, lat: float, lng: float) -> float | None:
        tname = tile_name_for_coord(lat, lng)
        ds = self._datasets.get(tname)
        if ds is None:
            return None
        try:
            val = float(list(ds.sample([(lng, lat)]))[0][0])
            if not math.isfinite(val) or val <= SRTM_NODATA + 1.0:
                return None
            return val
        except Exception:
            return None

    def sample_segment(
        self,
        u_lat: float,
        u_lng: float,
        v_lat: float,
        v_lng: float,
        interval_m: float | None = None,
    ) -> tuple[list[float], bool]:
        step_m = interval_m if interval_m is not None else settings.dem_sampling_interval_m
        dist_m = max(1.0, haversine_meters(u_lat, u_lng, v_lat, v_lng))
        n_steps = max(2, min(100, int(math.ceil(dist_m / step_m)) + 1))

        samples: list[float] = []
        tiles_seen: set[str] = set()
        for i in range(n_steps):
            frac = i / (n_steps - 1)
            lat = u_lat + frac * (v_lat - u_lat)
            lng = u_lng + frac * (v_lng - u_lng)
            tiles_seen.add(tile_name_for_coord(lat, lng))
            val = self.sample_point(lat, lng)
            if val is not None:
                samples.append(val)

        crossed_boundary = len(tiles_seen) > 1
        return samples, crossed_boundary

    def close(self) -> None:
        for ds in self._datasets.values():
            ds.close()
        self._datasets.clear()


def enrich_graph_edges(
    graph: nx.MultiDiGraph,
    sampler: SRTMElevationSampler | None = None,
    waterways_geojson: Path | None = None,
) -> dict[str, Any]:
    t0 = time.perf_counter()
    own_sampler = sampler is None
    dem = sampler or SRTMElevationSampler()

    for _, ndata in graph.nodes(data=True):
        lat = float(ndata.get("lat", ndata.get("y")))
        lng = float(ndata.get("lng", ndata.get("x")))
        el = dem.sample_point(lat, lng)
        if el is not None:
            ndata["elevation_m"] = round(el, 2)

    sampled_edges = 0
    missing_edges = 0
    boundary_edges = 0
    invalid_geom = 0

    for u, v, _, edata in graph.edges(keys=True, data=True):
        u_data = graph.nodes[u]
        v_data = graph.nodes[v]
        if "lat" not in u_data or "lng" not in u_data or "lat" not in v_data or "lng" not in v_data:
            invalid_geom += 1
            continue

        u_lat, u_lng = float(u_data["lat"]), float(u_data["lng"])
        v_lat, v_lng = float(v_data["lat"]), float(v_data["lng"])
        dist_m = max(1.0, float(edata.get("length_m", haversine_meters(u_lat, u_lng, v_lat, v_lng))))

        samples, crossed = dem.sample_segment(u_lat, u_lng, v_lat, v_lng)
        if crossed:
            boundary_edges += 1

        hw = str(edata.get("highway", "unclassified"))
        is_bridge = bool(edata.get("bridge", False))
        is_tunnel = bool(edata.get("tunnel", False))
        is_underpass = bool(edata.get("is_underpass", False))
        edata["is_bridge"] = is_bridge
        edata["is_tunnel"] = is_tunnel
        edata["is_underpass"] = is_underpass
        edata["road_class_weight"] = ROAD_CLASS_WEIGHTS.get(hw, 0.70)

        if samples:
            sampled_edges += 1
            start_el = samples[0]
            end_el = samples[-1]
            slope = (end_el - start_el) / dist_m
            edata["min_elevation_m"] = round(min(samples), 2)
            edata["max_elevation_m"] = round(max(samples), 2)
            edata["mean_elevation_m"] = round(float(np.mean(samples)), 2)
            edata["start_elevation_m"] = round(start_el, 2)
            edata["end_elevation_m"] = round(end_el, 2)
            edata["elevation_drop_m"] = round(max(0.0, start_el - end_el), 2)
            edata["elevation_gain_m"] = round(max(0.0, end_el - start_el), 2)
            edata["road_slope"] = round(slope, 5)
            edata["absolute_slope"] = round(abs(slope), 5)
            edata["elevation_variance_m"] = round(float(np.var(samples)), 4)
            edata["terrain_confidence"] = "srtm_30m_uncertain_structure" if (is_bridge or is_tunnel) else "srtm_30m"
        else:
            missing_edges += 1
            edata["terrain_confidence"] = settings.missing_elevation_policy

        edata.setdefault("water_proximity_m", None)
        edata.setdefault("coast_proximity_m", None)

    water_cov = 0.0
    if waterways_geojson is not None and waterways_geojson.exists():
        import geopandas as gpd
        from shapely.geometry import Point

        water_gdf = gpd.read_file(waterways_geojson).to_crs("EPSG:32644")
        transformer = Transformer.from_crs("EPSG:4326", "EPSG:32644", always_xy=True)
        water_union = water_gdf.geometry.unary_union
        for u, v, _, edata in graph.edges(keys=True, data=True):
            mid_lat = (float(graph.nodes[u]["lat"]) + float(graph.nodes[v]["lat"])) / 2.0
            mid_lng = (float(graph.nodes[u]["lng"]) + float(graph.nodes[v]["lng"])) / 2.0
            mx, my = transformer.transform(mid_lng, mid_lat)
            edata["water_proximity_m"] = round(float(Point(mx, my).distance(water_union)), 2)
        water_cov = 1.0

    if own_sampler:
        dem.close()

    duration_ms = round((time.perf_counter() - t0) * 1000.0, 2)
    report = {
        "total_edges": graph.number_of_edges(),
        "sampled_edges": sampled_edges,
        "missing_elevation_edges": missing_edges,
        "boundary_crossing_edges": boundary_edges,
        "invalid_geometry_edges": invalid_geom,
        "water_proximity_coverage": water_cov,
        "enrichment_duration_ms": duration_ms,
        "dem_tiles": dem.tile_metadata,
    }
    REPORT_PATH.parent.mkdir(parents=True, exist_ok=True)
    REPORT_PATH.write_text(json.dumps(report, indent=2), encoding="utf-8")
    return report
