from datetime import datetime, timezone
import math
from typing import Any

import h3

from config import settings
from forecasting.zone_history import ZoneHistoryStore
from road_graph import haversine_meters
from services.routing_service import DynamicRoutingEngine
from spatial_grid import h3_to_center

FORECAST_FEATURE_COLUMNS = [
    "sos_count_15m",
    "sos_count_30m",
    "sos_count_60m",
    "sos_rate_15m",
    "sos_rate_30m",
    "sos_rate_60m",
    "sos_accel_15m_vs_60m",
    "medical_demand_15m",
    "medical_demand_30m",
    "medical_demand_60m",
    "food_water_demand_15m",
    "food_water_demand_30m",
    "food_water_demand_60m",
    "rescue_demand_15m",
    "rescue_demand_30m",
    "rescue_demand_60m",
    "shelter_demand_15m",
    "shelter_demand_30m",
    "shelter_demand_60m",
    "neighbor_urgency_mean",
    "neighbor_urgency_max",
    "neighbor_sos_rate_15m",
    "neighbor_active_zone_count",
    "mean_elevation_m",
    "min_elevation_m",
    "rainfall_rate_mm_hr",
    "rainfall_3h_mm",
    "blockage_probability",
    "risk_multiplier",
    "degraded_edge_count",
    "nearby_blocked_edge_count",
    "hour_sin",
    "hour_cos",
    "time_since_last_sos_mins",
]


def _safe_float(val: Any, default: float = 0.0) -> float:
    try:
        f = float(val)
        return f if math.isfinite(f) else default
    except (TypeError, ValueError):
        return default


def build_zone_features(
    zone_id: str,
    history_store: ZoneHistoryStore,
    reference_time: datetime,
    routing_engine: DynamicRoutingEngine | None = None,
) -> dict[str, Any]:
    ref_utc = reference_time.astimezone(timezone.utc)
    w15 = history_store.query_window(zone_id, ref_utc, 15)
    w30 = history_store.query_window(zone_id, ref_utc, 30)
    w60 = history_store.query_window(zone_id, ref_utc, 60)
    w120 = history_store.query_window(zone_id, ref_utc, 120)

    sos_15 = float(w15["sos_count"])
    sos_30 = float(w30["sos_count"])
    sos_60 = float(w60["sos_count"])
    rate_15 = sos_15 / 15.0
    rate_30 = sos_30 / 30.0
    rate_60 = sos_60 / 60.0
    accel = rate_15 - rate_60

    neighbors = [n for n in h3.grid_disk(zone_id, 1) if n != zone_id]
    n_urgs: list[float] = []
    n_sos_rates: list[float] = []
    n_active = 0
    for n_id in neighbors:
        nw15 = history_store.query_window(n_id, ref_utc, 15)
        if nw15["sos_count"] > 0:
            n_active += 1
            n_urgs.append(float(nw15["urgency_mean"]))
            n_sos_rates.append(float(nw15["sos_count"]) / 15.0)

    n_urg_mean = sum(n_urgs) / len(n_urgs) if n_urgs else 0.0
    n_urg_max = max(n_urgs) if n_urgs else 0.0
    n_sos_rate = sum(n_sos_rates) / len(n_sos_rates) if n_sos_rates else 0.0

    mean_el = 8.0
    min_el = 8.0
    rain_rate = 0.0
    rain_3h = 0.0
    max_block_prob = 0.0
    max_risk_mult = 1.0
    degraded_cnt = 0
    blocked_cnt = 0
    missing_count = 0

    if routing_engine is not None:
        clat, clng = h3_to_center(zone_id)
        tel = routing_engine.weather_provider.get_telemetry(ref_utc)
        rain_rate = _safe_float(tel.get("rainfall_rate_mm_hr", 0.0))
        rain_3h = _safe_float(tel.get("rainfall_3h_mm", 0.0))
        if not tel.get("available"):
            missing_count += 1

        edge_elevs: list[float] = []
        for eid, (u, v, k) in routing_engine.edge_index.items():
            mlat, mlng = routing_engine._edge_midpoint(u, v)
            if haversine_meters(clat, clng, mlat, mlng) <= 1500.0:
                attrs = routing_engine.graph.edges[u, v, k]
                if attrs.get("min_elevation_m") is not None:
                    edge_elevs.append(float(attrs["min_elevation_m"]))
                dyn = routing_engine.edge_states.get(eid)
                if dyn is not None:
                    max_block_prob = max(max_block_prob, dyn.blockage_probability)
                    max_risk_mult = max(max_risk_mult, dyn.risk_multiplier)
                    if dyn.status == "degraded":
                        degraded_cnt += 1
                    elif dyn.status == "blocked":
                        blocked_cnt += 1
        if edge_elevs:
            mean_el = sum(edge_elevs) / len(edge_elevs)
            min_el = min(edge_elevs)
        else:
            missing_count += 1
    else:
        missing_count += 2

    hour_frac = (ref_utc.hour + ref_utc.minute / 60.0) / 24.0
    hour_sin = math.sin(2.0 * math.pi * hour_frac)
    hour_cos = math.cos(2.0 * math.pi * hour_frac)

    last_sos, _ = history_store.get_zone_timestamps(zone_id)
    time_since_sos = (
        max(0.0, (ref_utc - last_sos).total_seconds() / 60.0) if last_sos is not None else 120.0
    )

    expected_buckets = max(1, settings.forecast_lookback_minutes // settings.forecast_bucket_minutes)
    history_coverage = round(min(1.0, w120["buckets_present"] / expected_buckets), 3)

    features = {
        "sos_count_15m": sos_15,
        "sos_count_30m": sos_30,
        "sos_count_60m": sos_60,
        "sos_rate_15m": round(rate_15, 4),
        "sos_rate_30m": round(rate_30, 4),
        "sos_rate_60m": round(rate_60, 4),
        "sos_accel_15m_vs_60m": round(accel, 4),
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
        "neighbor_urgency_mean": round(n_urg_mean, 2),
        "neighbor_urgency_max": round(n_urg_max, 2),
        "neighbor_sos_rate_15m": round(n_sos_rate, 4),
        "neighbor_active_zone_count": float(n_active),
        "mean_elevation_m": round(mean_el, 2),
        "min_elevation_m": round(min_el, 2),
        "rainfall_rate_mm_hr": round(rain_rate, 2),
        "rainfall_3h_mm": round(rain_3h, 2),
        "blockage_probability": round(max_block_prob, 4),
        "risk_multiplier": round(max_risk_mult, 3),
        "degraded_edge_count": float(degraded_cnt),
        "nearby_blocked_edge_count": float(blocked_cnt),
        "hour_sin": round(hour_sin, 4),
        "hour_cos": round(hour_cos, 4),
        "time_since_last_sos_mins": round(time_since_sos, 2),
    }

    return {
        "zone_id": zone_id,
        "feature_timestamp": ref_utc.isoformat(),
        "history_coverage": history_coverage,
        "has_history": w120["has_history"],
        "missing_feature_count": missing_count,
        "feature_version": "phase4_v1",
        "features": features,
    }
