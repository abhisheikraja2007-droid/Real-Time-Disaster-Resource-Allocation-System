import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import time
from typing import Any
import zipfile

import pandas as pd
import requests

BASE_DIR = Path(__file__).resolve().parent.parent
RAW_TEL_DIR = BASE_DIR / "data" / "raw" / "real_telemetry"
RAW_OSM_DIR = BASE_DIR / "data" / "raw" / "geospatial" / "chennai_osm"
PROC_IFI_DIR = BASE_DIR / "data" / "processed" / "india_flood_inventory"
MANIFEST_PATH = BASE_DIR / "data" / "reports" / "real_dataset_manifest.json"

URLS = {
    "dfsi": "https://zenodo.org/records/16994648/files/DFSI.csv?download=1",
    "flood_inventory": "https://zenodo.org/records/4742143/files/India-Flood-Inventory-v1.zip?download=1",
    "weather": "https://archive-api.open-meteo.com/v1/archive",
    "glofas": "https://flood-api.open-meteo.com/v1/flood",
    "madras_osm": "https://download.bbbike.org/osm/bbbike/Madras/Madras.osm.pbf",
}


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def download_with_retry(
    url: str,
    dest: Path,
    params: dict[str, Any] | None = None,
    timeout: int = 90,
    max_retries: int = 3,
) -> Path:
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = dest.with_suffix(dest.suffix + ".tmp")
    last_exc: Exception | None = None

    for attempt in range(1, max_retries + 1):
        try:
            with requests.get(url, params=params, timeout=timeout, stream=True) as resp:
                resp.raise_for_status()
                with tmp_path.open("wb") as f:
                    for chunk in resp.iter_content(chunk_size=262_144):
                        if chunk:
                            f.write(chunk)
            if tmp_path.stat().st_size == 0:
                raise ValueError(f"Empty download from {url}")
            tmp_path.replace(dest)
            return dest
        except Exception as exc:
            last_exc = exc
            tmp_path.unlink(missing_ok=True)
            if attempt < max_retries:
                time.sleep(2 ** attempt)

    raise RuntimeError(f"Failed downloading {url}: {last_exc}")


def ingest_dfsi(force: bool = False, prev_manifest: dict[str, Any] | None = None) -> dict[str, Any]:
    dest = RAW_TEL_DIR / "DFSI.csv"
    try:
        if not dest.exists() or force:
            download_with_retry(URLS["dfsi"], dest)
        df = pd.read_csv(dest)
        return {
            "dataset_name": "DFSI",
            "source_url": URLS["dfsi"],
            "retrieved_at_utc": datetime.now(timezone.utc).isoformat(),
            "sha256": sha256_file(dest),
            "file_size_bytes": dest.stat().st_size,
            "format": "csv",
            "schema": list(df.columns),
            "record_count": len(df),
            "null_counts": {c: int(df[c].isna().sum()) for c in df.columns},
            "duplicate_rows": int(df.duplicated().sum()),
            "provenance": "verified_real_historical_zenodo_16994648",
            "validation_status": "valid",
            "limitations": [],
        }
    except Exception as exc:
        return {
            "dataset_name": "DFSI",
            "source_url": URLS["dfsi"],
            "retrieved_at_utc": datetime.now(timezone.utc).isoformat(),
            "validation_status": "failed",
            "error": str(exc),
        }


def ingest_flood_inventory(force: bool = False) -> dict[str, Any]:
    dest = RAW_TEL_DIR / "India-Flood-Inventory-v1.zip"
    try:
        if not dest.exists() or force:
            download_with_retry(URLS["flood_inventory"], dest)

        PROC_IFI_DIR.mkdir(parents=True, exist_ok=True)
        extracted_files: list[str] = []
        with zipfile.ZipFile(dest, "r") as zf:
            bad = zf.testzip()
            if bad is not None:
                raise ValueError(f"Corrupt ZIP entry: {bad}")
            for member in zf.infolist():
                target_path = (PROC_IFI_DIR / member.filename).resolve()
                if not str(target_path).startswith(str(PROC_IFI_DIR.resolve())):
                    raise ValueError(f"Unsafe ZIP path traversal: {member.filename}")
            zf.extractall(PROC_IFI_DIR)
            extracted_files = zf.namelist()

        csv_files = list(PROC_IFI_DIR.rglob("*.csv"))
        schema: list[str] = []
        record_count = 0
        temporal: dict[str, str] = {"start": "", "end": ""}
        if csv_files:
            df = pd.read_csv(csv_files[0], low_memory=False)
            schema = list(df.columns)
            record_count = len(df)
            for col in ("Start Date", "start_date", "Date", "Year", "year"):
                if col in df.columns:
                    s = df[col].dropna().astype(str)
                    if len(s) > 0:
                        temporal = {"start": str(s.min()), "end": str(s.max())}
                        break

        return {
            "dataset_name": "India Flood Inventory v1",
            "source_url": URLS["flood_inventory"],
            "retrieved_at_utc": datetime.now(timezone.utc).isoformat(),
            "sha256": sha256_file(dest),
            "file_size_bytes": dest.stat().st_size,
            "format": "zip/csv",
            "extracted_files": extracted_files[:20],
            "schema": schema,
            "record_count": record_count,
            "temporal_coverage": temporal,
            "provenance": "verified_real_historical_zenodo_4742143",
            "validation_status": "valid",
            "limitations": [],
        }
    except Exception as exc:
        return {
            "dataset_name": "India Flood Inventory v1",
            "source_url": URLS["flood_inventory"],
            "retrieved_at_utc": datetime.now(timezone.utc).isoformat(),
            "validation_status": "failed",
            "error": str(exc),
        }


def ingest_open_meteo_weather(force: bool = False) -> dict[str, Any]:
    dest = RAW_TEL_DIR / "chennai_hourly_weather_2015_2023.json"
    params = {
        "latitude": 13.0827,
        "longitude": 80.2707,
        "start_date": "2015-11-01",
        "end_date": "2023-12-31",
        "hourly": "precipitation,rain,soil_moisture_0_to_7cm",
        "timezone": "Asia/Kolkata",
    }
    try:
        if not dest.exists() or force:
            download_with_retry(URLS["weather"], dest, params=params, timeout=120)
        data = json.loads(dest.read_text(encoding="utf-8"))
        if data.get("error"):
            raise ValueError(data.get("reason", "Open-Meteo API error"))
        hourly = data.get("hourly", {})
        times = hourly.get("time", [])
        prec = hourly.get("precipitation", [])
        rain = hourly.get("rain", [])
        soil = hourly.get("soil_moisture_0_to_7cm", [])
        if not (len(times) == len(prec) == len(rain)):
            raise ValueError("Mismatched Open-Meteo hourly array lengths")
        soil_nulls = sum(1 for x in soil if x is None) if soil else len(times)
        return {
            "dataset_name": "Open-Meteo Historical Weather (Chennai)",
            "source_url": URLS["weather"],
            "retrieved_at_utc": datetime.now(timezone.utc).isoformat(),
            "sha256": sha256_file(dest),
            "file_size_bytes": dest.stat().st_size,
            "format": "json",
            "schema": list(hourly.keys()),
            "record_count": len(times),
            "temporal_coverage": {"start": times[0] if times else "", "end": times[-1] if times else ""},
            "geographic_coverage": "Chennai (13.0827, 80.2707)",
            "units": data.get("hourly_units", {}),
            "soil_moisture_missing_count": soil_nulls,
            "provenance": "era5_reanalysis_open_meteo_archive",
            "validation_status": "valid",
            "limitations": ["ERA5 reanalysis gridded data (not point rain-gauge measurement)"],
        }
    except Exception as exc:
        return {
            "dataset_name": "Open-Meteo Historical Weather (Chennai)",
            "source_url": URLS["weather"],
            "retrieved_at_utc": datetime.now(timezone.utc).isoformat(),
            "validation_status": "failed",
            "error": str(exc),
        }


def ingest_glofas(force: bool = False) -> dict[str, Any]:
    dest = RAW_TEL_DIR / "chennai_river_discharge_2015_2023.json"
    params = {
        "latitude": 13.0827,
        "longitude": 80.2707,
        "start_date": "2015-11-01",
        "end_date": "2023-12-31",
        "daily": "river_discharge,river_discharge_max",
    }
    try:
        if not dest.exists() or force:
            download_with_retry(URLS["glofas"], dest, params=params, timeout=90)
        data = json.loads(dest.read_text(encoding="utf-8"))
        if data.get("error"):
            raise ValueError(data.get("reason", "GloFAS API error"))
        daily = data.get("daily", {})
        times = daily.get("time", [])
        dis = daily.get("river_discharge", [])
        non_null = sum(1 for x in dis if x is not None)
        return {
            "dataset_name": "Open-Meteo GloFAS River Discharge (Chennai)",
            "source_url": URLS["glofas"],
            "retrieved_at_utc": datetime.now(timezone.utc).isoformat(),
            "sha256": sha256_file(dest),
            "file_size_bytes": dest.stat().st_size,
            "format": "json",
            "schema": list(daily.keys()),
            "record_count": len(times),
            "non_null_discharge_count": non_null,
            "temporal_coverage": {"start": times[0] if times else "", "end": times[-1] if times else ""},
            "units": data.get("daily_units", {}),
            "provenance": "glofas_modelled_reanalysis_not_observed_gauge",
            "validation_status": "valid" if non_null > 0 else "valid_with_empty_river_cell",
            "limitations": ["Modelled GloFAS reanalysis grid (not direct Chennai river-gauge observation)"],
        }
    except Exception as exc:
        return {
            "dataset_name": "Open-Meteo GloFAS River Discharge (Chennai)",
            "source_url": URLS["glofas"],
            "retrieved_at_utc": datetime.now(timezone.utc).isoformat(),
            "validation_status": "failed",
            "error": str(exc),
        }


def ingest_madras_osm(force: bool = False) -> dict[str, Any]:
    dest = RAW_OSM_DIR / "Madras.osm.pbf"
    try:
        if not dest.exists() or force:
            download_with_retry(URLS["madras_osm"], dest, timeout=180)
        return {
            "dataset_name": "BBBike Madras OSM PBF",
            "source_url": URLS["madras_osm"],
            "retrieved_at_utc": datetime.now(timezone.utc).isoformat(),
            "sha256": sha256_file(dest),
            "file_size_bytes": dest.stat().st_size,
            "format": "osm.pbf",
            "provenance": "openstreetmap_bbbike_extract",
            "validation_status": "valid",
            "limitations": [],
        }
    except Exception as exc:
        return {
            "dataset_name": "BBBike Madras OSM PBF",
            "source_url": URLS["madras_osm"],
            "retrieved_at_utc": datetime.now(timezone.utc).isoformat(),
            "validation_status": "failed",
            "error": str(exc),
        }


def main() -> None:
    parser = argparse.ArgumentParser(description="Fetch and verify real disaster datasets")
    parser.add_argument("--dataset", choices=["all", "dfsi", "flood-inventory", "weather", "glofas", "madras-osm"], default="all")
    parser.add_argument("--verify-only", action="store_true")
    parser.add_argument("--force-refresh", action="store_true")
    args = parser.parse_args()

    if args.verify_only:
        if not MANIFEST_PATH.exists():
            raise FileNotFoundError(f"Manifest not found: {MANIFEST_PATH}")
        print(MANIFEST_PATH.read_text(encoding="utf-8"))
        return

    manifest: dict[str, Any] = {}
    if MANIFEST_PATH.exists():
        manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))

    if args.dataset in ("all", "dfsi"):
        manifest["dfsi"] = ingest_dfsi(force=args.force_refresh)
    if args.dataset in ("all", "flood-inventory"):
        manifest["flood_inventory"] = ingest_flood_inventory(force=args.force_refresh)
    if args.dataset in ("all", "weather"):
        manifest["weather"] = ingest_open_meteo_weather(force=args.force_refresh)
    if args.dataset in ("all", "glofas"):
        manifest["glofas"] = ingest_glofas(force=args.force_refresh)
    if args.dataset in ("all", "madras-osm"):
        manifest["madras_osm"] = ingest_madras_osm(force=args.force_refresh)

    MANIFEST_PATH.parent.mkdir(parents=True, exist_ok=True)
    MANIFEST_PATH.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    print(json.dumps(manifest, indent=2))


if __name__ == "__main__":
    main()
