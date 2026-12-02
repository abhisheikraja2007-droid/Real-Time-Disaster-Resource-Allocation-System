from datetime import datetime, timezone
import gzip
import json
from pathlib import Path
import shutil
from typing import Any

import networkx as nx
import numpy as np
import osmnx as ox
import rasterio
import requests

BASE_DIR = Path(__file__).resolve().parent.parent
DEM_DIR = BASE_DIR / "data" / "raw" / "geospatial" / "chennai_dem"
DEM_TIF = DEM_DIR / "N13E080.hgt"
DEM_META = DEM_DIR / "dem_provenance.json"

SKADI_URL = "https://s3.amazonaws.com/elevation-tiles-prod/skadi/N13/N13E080.hgt.gz"


def download_chennai_dem(force: bool = False) -> Path:
    DEM_DIR.mkdir(parents=True, exist_ok=True)
    if DEM_TIF.exists() and not force:
        return DEM_TIF

    gz_path = DEM_DIR / "N13E080.hgt.gz"
    resp = requests.get(SKADI_URL, timeout=60, stream=True)
    resp.raise_for_status()
    with gz_path.open("wb") as f:
        for chunk in resp.iter_content(chunk_size=1024 * 256):
            if chunk:
                f.write(chunk)

    with gzip.open(gz_path, "rb") as f_in, DEM_TIF.open("wb") as f_out:
        shutil.copyfileobj(f_in, f_out)
    gz_path.unlink(missing_ok=True)

    with rasterio.open(DEM_TIF) as src:
        meta = {
            "source": "AWS Open Data Elevation Tiles (SRTMGL1 / Skadi)",
            "url": SKADI_URL,
            "file": str(DEM_TIF.name),
            "crs": str(src.crs),
            "resolution_deg": src.res,
            "approx_resolution_m": 30,
            "bounds": list(src.bounds),
            "downloaded_at": datetime.now(timezone.utc).isoformat(),
        }
    DEM_META.write_text(json.dumps(meta, indent=2), encoding="utf-8")
    return DEM_TIF


def attach_elevation_and_flood_priors(graph: nx.MultiDiGraph, dem_path: Path | None = None) -> dict[str, Any]:
    raster_path = dem_path or download_chennai_dem()
    ox.elevation.add_node_elevations_raster(graph, str(raster_path))
    ox.elevation.add_edge_grades(graph, add_absolute=True)

    elevations = [
        float(d["elevation"])
        for _, d in graph.nodes(data=True)
        if d.get("elevation") is not None and np.isfinite(float(d["elevation"]))
    ]
    coverage = round(len(elevations) / max(1, graph.number_of_nodes()), 4)

    for _, _, _, data in graph.edges(keys=True, data=True):
        pass

    for u, v, k, data in graph.edges(keys=True, data=True):
        u_el = graph.nodes[u].get("elevation")
        v_el = graph.nodes[v].get("elevation")
        if u_el is not None and v_el is not None and np.isfinite(float(u_el)) and np.isfinite(float(v_el)):
            mean_el = (float(u_el) + float(v_el)) / 2.0
            if mean_el <= 4.0:
                sus = "high"
                prior = 0.75
            elif mean_el <= 10.0:
                sus = "moderate"
                prior = 0.45
            else:
                sus = "low"
                prior = 0.15
            data["mean_elevation_m"] = round(mean_el, 2)
            data["terrain_flood_susceptibility"] = sus
            data["terrain_flood_prior"] = prior
        else:
            data["terrain_flood_susceptibility"] = "unknown"
            data["terrain_flood_prior"] = 0.0

    return {
        "elevation_coverage": coverage,
        "min_elevation_m": round(min(elevations), 2) if elevations else None,
        "max_elevation_m": round(max(elevations), 2) if elevations else None,
        "mean_elevation_m": round(float(np.mean(elevations)), 2) if elevations else None,
    }
