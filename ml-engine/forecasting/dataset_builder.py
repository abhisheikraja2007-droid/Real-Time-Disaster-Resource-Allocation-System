from datetime import datetime, timedelta, timezone
import json
import math
from pathlib import Path
from typing import Any

import h3
import numpy as np
import pandas as pd

from config import settings
from forecasting.feature_builder import FORECAST_FEATURE_COLUMNS
from forecasting.zone_history import ZoneHistoryStore, ZoneObservation
from schemas import DemandVector

BASE_DIR = Path(__file__).resolve().parent.parent
DATASET_PATH = BASE_DIR / "data" / "forecast_train.csv"
REPORT_PATH = BASE_DIR / "data" / "reports" / "forecast_dataset_report.json"

DISASTER_TYPES = [
    "urban_flood_propagation",
    "cyclone_landfall",
    "heavy_rainfall",
    "aftershock_cascade",
    "infrastructure_failure",
    "localized_cluster",
]
RESOURCES = ["medical", "food_water", "rescue", "shelter"]
HORIZONS = [60, 120]


def generate_forecast_dataset(
    n_scenarios: int = 20,
    seed: int = 42,
    output_csv: Path | None = None,
) -> tuple[pd.DataFrame, dict[str, Any]]:
    rng = np.random.default_rng(seed)
    base_time = datetime(2026, 12, 1, 0, 0, 0, tzinfo=timezone.utc)
    rows: list[dict[str, Any]] = []

    center_cells = [
        h3.latlng_to_cell(13.0827, 80.2707, 8),
        h3.latlng_to_cell(13.0068, 80.2574, 8),
        h3.latlng_to_cell(13.0418, 80.2341, 8),
        h3.latlng_to_cell(13.1143, 80.2898, 8),
    ]

    for s_idx in range(n_scenarios):
        scenario_id = f"scen_{s_idx + 1:03d}"
        dtype = DISASTER_TYPES[s_idx % len(DISASTER_TYPES)]
        if s_idx < int(0.70 * n_scenarios):
            split = "train"
        elif s_idx < int(0.85 * n_scenarios):
            split = "val"
        else:
            split = "test"

        root_cell = center_cells[s_idx % len(center_cells)]
        zone_ring = list(h3.grid_disk(root_cell, 1))[:5]
        intensity = float(rng.uniform(0.7, 1.5))
        peak_min = int(rng.integers(90, 150))
        base_rain = float(rng.uniform(5.0, 55.0)) if "flood" in dtype or "rain" in dtype or "cyclone" in dtype else float(rng.uniform(0.0, 15.0))
        scenario_start = base_time + timedelta(days=s_idx)

        store = ZoneHistoryStore()
        per_zone_timeline: dict[str, list[tuple[datetime, DemandVector]]] = {z: [] for z in zone_ring}
        inc_seq = 1

        for minute in range(0, 300, 5):
            cur_ts = scenario_start + timedelta(minutes=minute)
            wave = math.exp(-((minute - peak_min) ** 2) / (2.0 * 42.0 ** 2))
            rain_now = max(0.0, base_rain * (0.4 + 0.9 * wave) + float(rng.normal(0.0, 2.0)))

            for z_pos, zid in enumerate(zone_ring):
                clat, clng = h3.cell_to_latlng(zid)
                spatial_decay = 1.0 if z_pos == 0 else 0.55
                lam_sos = max(0.1, intensity * spatial_decay * (0.6 + 3.8 * wave) + 0.02 * rain_now)
                n_sos = int(rng.poisson(lam_sos))

                for _ in range(n_sos):
                    urg = float(np.clip(30.0 + 45.0 * wave * spatial_decay + 0.35 * rain_now + rng.normal(0.0, 6.0), 10.0, 100.0))
                    med = int(rng.poisson(max(0.2, 1.8 * wave * intensity + (1.2 if "aftershock" in dtype else 0.2))))
                    fw = int(rng.poisson(max(0.5, 6.5 * wave * intensity + 0.08 * rain_now)))
                    res = int(rng.poisson(max(0.2, 2.2 * wave * intensity + 0.05 * rain_now)))
                    sh = int(rng.poisson(max(0.2, 4.0 * wave * intensity)))
                    dv = DemandVector(medical=med, food_water=fw, rescue=res, shelter=sh)

                    obs = ZoneObservation(
                        zone_id=zid,
                        timestamp=cur_ts,
                        incident_id=f"{scenario_id}_inc_{inc_seq:05d}",
                        urgency_score=urg,
                        confidence=0.88,
                        demand_vector=dv,
                        latitude=clat,
                        longitude=clng,
                    )
                    inc_seq += 1
                    store.add_observation(obs)
                    per_zone_timeline[zid].append((cur_ts, dv))

            if 60 <= minute <= 165 and minute % 15 == 0:
                for z_pos, zid in enumerate(zone_ring[:3]):
                    w15 = store.query_window(zid, cur_ts, 15)
                    w30 = store.query_window(zid, cur_ts, 30)
                    w60 = store.query_window(zid, cur_ts, 60)

                    sos_15 = float(w15["sos_count"])
                    sos_30 = float(w30["sos_count"])
                    sos_60 = float(w60["sos_count"])
                    rate_15 = sos_15 / 15.0
                    rate_30 = sos_30 / 30.0
                    rate_60 = sos_60 / 60.0

                    n_urgs = []
                    n_rates = []
                    n_act = 0
                    for nz in zone_ring:
                        if nz == zid:
                            continue
                        nw = store.query_window(nz, cur_ts, 15)
                        if nw["sos_count"] > 0:
                            n_act += 1
                            n_urgs.append(float(nw["urgency_mean"]))
                            n_rates.append(float(nw["sos_count"]) / 15.0)

                    mean_el = 3.2 if z_pos == 0 else 8.5
                    min_el = 2.0 if z_pos == 0 else 6.0
                    hour_frac = (cur_ts.hour + cur_ts.minute / 60.0) / 24.0

                    feat_row = {
                        "sos_count_15m": sos_15,
                        "sos_count_30m": sos_30,
                        "sos_count_60m": sos_60,
                        "sos_rate_15m": round(rate_15, 4),
                        "sos_rate_30m": round(rate_30, 4),
                        "sos_rate_60m": round(rate_60, 4),
                        "sos_accel_15m_vs_60m": round(rate_15 - rate_60, 4),
                        "medical_demand_15m": float(w15["medical"]),
                        "medical_demand_30m": float(w30["medical"]),
                        "medical_demand_60m": float(w60["medical"]),
                        "food_water_demand_15m": float(w15["food_water"]),
                        "food_water_demand_30m": float(w30["food_water"]),
                        "food_water_demand_60m": float(w60["food_water"]),
                        "rescue_demand_15m": float(w15["rescue"]),
                        "rescue_demand_30m": float(w30["rescue"]),
                        "rescue_demand_60m": float(w60["rescue"]),
                        "shelter_demand_15m": float(w15["shelter"]),
                        "shelter_demand_30m": float(w30["shelter"]),
                        "shelter_demand_60m": float(w60["shelter"]),
                        "neighbor_urgency_mean": round(sum(n_urgs) / len(n_urgs), 2) if n_urgs else 0.0,
                        "neighbor_urgency_max": round(max(n_urgs), 2) if n_urgs else 0.0,
                        "neighbor_sos_rate_15m": round(sum(n_rates) / len(n_rates), 4) if n_rates else 0.0,
                        "neighbor_active_zone_count": float(n_act),
                        "mean_elevation_m": mean_el,
                        "min_elevation_m": min_el,
                        "rainfall_rate_mm_hr": round(rain_now, 2),
                        "rainfall_3h_mm": round(rain_now * 2.2, 2),
                        "blockage_probability": round(min(0.95, 0.012 * rain_now + (0.2 if min_el < 4 else 0.0)), 4),
                        "risk_multiplier": round(1.0 + 0.03 * rain_now, 3),
                        "degraded_edge_count": float(2 if rain_now > 25 else 0),
                        "nearby_blocked_edge_count": float(1 if rain_now > 42 else 0),
                        "hour_sin": round(math.sin(2.0 * math.pi * hour_frac), 4),
                        "hour_cos": round(math.cos(2.0 * math.pi * hour_frac), 4),
                        "time_since_last_sos_mins": 0.0 if sos_15 > 0 else 15.0,
                    }

                    rows.append({
                        "scenario_id": scenario_id,
                        "disaster_type": dtype,
                        "split": split,
                        "zone_id": zid,
                        "feature_ts": cur_ts.isoformat(),
                        "provenance": "synthetic_simulation",
                        "_minute": minute,
                        "_timeline_ref": (s_idx, zid),
                        **feat_row,
                    })

        # Compute exact future incremental demand Y_60 and Y_120 without leakage
        for row in rows:
            if row["scenario_id"] != scenario_id:
                continue
            f_ts = datetime.fromisoformat(row["feature_ts"])
            zid = row["zone_id"]
            ev_list = per_zone_timeline[zid]
            for h_min in HORIZONS:
                end_ts = f_ts + timedelta(minutes=h_min)
                for res in RESOURCES:
                    val = sum(getattr(dv, res) for ts, dv in ev_list if f_ts < ts <= end_ts)
                    row[f"target_{res}_{h_min}m"] = float(val)

    for row in rows:
        row.pop("_minute", None)
        row.pop("_timeline_ref", None)

    df = pd.DataFrame(rows)
    leak_ok = validate_forecast_dataset(df)

    out_path = output_csv or DATASET_PATH
    out_path.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(out_path, index=False)

    report = {
        "total_samples": len(df),
        "unique_scenarios": int(df["scenario_id"].nunique()),
        "disaster_types": sorted(df["disaster_type"].unique().tolist()),
        "zone_coverage": int(df["zone_id"].nunique()),
        "split_counts": df["split"].value_counts().to_dict(),
        "scenario_splits": {
            sp: sorted(df[df["split"] == sp]["scenario_id"].unique().tolist())
            for sp in ("train", "val", "test")
        },
        "provenance": "synthetic_simulation",
        "missing_values": int(df[FORECAST_FEATURE_COLUMNS].isna().sum().sum()),
        "leakage_check_passed": leak_ok,
        "seed": seed,
    }
    REPORT_PATH.parent.mkdir(parents=True, exist_ok=True)
    REPORT_PATH.write_text(json.dumps(report, indent=2), encoding="utf-8")
    return df, report


def validate_forecast_dataset(df: pd.DataFrame) -> bool:
    tr = set(df[df["split"] == "train"]["scenario_id"])
    va = set(df[df["split"] == "val"]["scenario_id"])
    te = set(df[df["split"] == "test"]["scenario_id"])
    if (tr & va) or (tr & te) or (va & te):
        raise ValueError("Scenario overlap detected across train/val/test splits!")
    if df[FORECAST_FEATURE_COLUMNS].isna().any().any():
        raise ValueError("NaN values detected in forecast features!")
    return True


if __name__ == "__main__":
    _, rep = generate_forecast_dataset()
    print(json.dumps(rep, indent=2))
