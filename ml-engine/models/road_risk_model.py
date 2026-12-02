from dataclasses import dataclass, field
from datetime import datetime, timezone
import math
from typing import Any

from config import settings
from road_graph import haversine_meters


@dataclass
class WeatherObservation:
    timestamp: datetime
    lat: float
    lng: float
    rainfall_rate_mm_hr: float
    rainfall_3h_mm: float = 0.0
    rainfall_6h_mm: float = 0.0
    rainfall_24h_mm: float = 0.0
    source: str = "simulation"
    confidence: float = 0.85


class WeatherProvider:
    def __init__(self, stale_after_sec: int | None = None) -> None:
        self.stale_after_sec = stale_after_sec or settings.weather_stale_after_sec
        self.current_observation: WeatherObservation | None = None

    def update(self, obs: WeatherObservation) -> None:
        self.current_observation = obs

    def clear(self) -> None:
        self.current_observation = None

    def get_telemetry(self, now: datetime | None = None) -> dict[str, Any]:
        ref = now or datetime.now(timezone.utc)
        if self.current_observation is None:
            return {
                "available": False,
                "stale": True,
                "rainfall_rate_mm_hr": 0.0,
                "rainfall_3h_mm": 0.0,
                "rainfall_6h_mm": 0.0,
                "rainfall_data_age_sec": None,
                "weather_confidence": 0.0,
                "source": "unavailable",
            }
        age_sec = max(0.0, (ref - self.current_observation.timestamp).total_seconds())
        stale = age_sec > self.stale_after_sec
        if stale:
            return {
                "available": False,
                "stale": True,
                "rainfall_rate_mm_hr": 0.0,
                "rainfall_3h_mm": 0.0,
                "rainfall_6h_mm": 0.0,
                "rainfall_data_age_sec": round(age_sec, 1),
                "weather_confidence": 0.1,
                "source": f"stale:{self.current_observation.source}",
            }
        return {
            "available": True,
            "stale": False,
            "rainfall_rate_mm_hr": max(0.0, float(self.current_observation.rainfall_rate_mm_hr)),
            "rainfall_3h_mm": max(0.0, float(self.current_observation.rainfall_3h_mm)),
            "rainfall_6h_mm": max(0.0, float(self.current_observation.rainfall_6h_mm)),
            "rainfall_data_age_sec": round(age_sec, 1),
            "weather_confidence": float(self.current_observation.confidence),
            "source": self.current_observation.source,
        }


@dataclass
class DynamicIncidentSignal:
    event_id: str
    lat: float
    lng: float
    category: str
    confidence: float
    source: str
    timestamp: datetime
    cluster_id: str | None = None
    confirmed_blocked: bool = False


@dataclass
class EdgeRiskEstimate:
    edge_id: str
    blockage_probability: float
    risk_multiplier: float
    status: str
    risk_level: str
    warning_tags: list[str]
    model_confidence: float
    feature_timestamp: str
    graph_version: int
    mode: str
    explanation: dict[str, Any] = field(default_factory=dict)


def _clamp(val: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, val))


def aggregate_edge_incidents(
    edge_lat: float,
    edge_lng: float,
    signals: list[DynamicIncidentSignal],
    now: datetime,
    radius_m: float | None = None,
) -> dict[str, Any]:
    rad = radius_m if radius_m is not None else settings.incident_radius_m
    rising_water = 0
    infra_collapse = 0
    flood_reports = 0
    confirmed_blockage = 0
    weighted_score = 0.0
    confs: list[float] = []
    min_age = float("inf")
    seen_clusters: set[str] = set()
    confirmed_record: dict[str, Any] | None = None

    for sig in signals:
        dist = haversine_meters(edge_lat, edge_lng, sig.lat, sig.lng)
        if dist > rad:
            continue

        age_sec = max(0.0, (now - sig.timestamp).total_seconds())
        min_age = min(min_age, age_sec)
        recency_w = math.exp(-age_sec / 1800.0)
        dist_w = math.exp(-dist / 220.0)

        if sig.confirmed_blocked and sig.source == "responder":
            confirmed_blockage += 1
            confirmed_record = {
                "event_id": sig.event_id,
                "timestamp": sig.timestamp.isoformat(),
                "source": sig.source,
                "distance_m": round(dist, 1),
            }

        dedup_key = sig.cluster_id or f"{sig.source}:{sig.event_id}"
        if dedup_key in seen_clusters:
            continue
        seen_clusters.add(dedup_key)

        confs.append(sig.confidence)
        if sig.category == "rising_water":
            rising_water += 1
            flood_reports += 1
            weighted_score += 0.40 * sig.confidence * dist_w * recency_w
        elif sig.category == "infrastructure_collapse":
            infra_collapse += 1
            weighted_score += 0.45 * sig.confidence * dist_w * recency_w
        elif sig.category in ("road_closure", "flood"):
            flood_reports += 1
            weighted_score += 0.38 * sig.confidence * dist_w * recency_w

    return {
        "rising_water_count_500m": rising_water,
        "infrastructure_collapse_count_500m": infra_collapse,
        "flood_report_count_500m": flood_reports,
        "confirmed_blockage_count_500m": confirmed_blockage,
        "confirmed_record": confirmed_record,
        "mean_incident_confidence": round(sum(confs) / len(confs), 3) if confs else 0.0,
        "max_incident_confidence": round(max(confs), 3) if confs else 0.0,
        "independent_source_count": len(seen_clusters),
        "incident_recency_sec": round(min_age, 1) if math.isfinite(min_age) else None,
        "weighted_incident_score": round(weighted_score, 4),
    }


class RoadRiskModel:
    def __init__(self, supervised_model_path: str | None = None) -> None:
        self.supervised_model_path = supervised_model_path
        self.mode = "rule_based_hazard_baseline"

    def estimate_edge_risk(
        self,
        edge_id: str,
        edge_attrs: dict[str, Any],
        edge_lat: float,
        edge_lng: float,
        weather_telemetry: dict[str, Any],
        signals: list[DynamicIncidentSignal],
        graph_version: int,
        now: datetime | None = None,
    ) -> EdgeRiskEstimate:
        ref = now or datetime.now(timezone.utc)
        inc_agg = aggregate_edge_incidents(edge_lat, edge_lng, signals, ref)

        if inc_agg["confirmed_blockage_count_500m"] > 0:
            return EdgeRiskEstimate(
                edge_id=edge_id,
                blockage_probability=1.0,
                risk_multiplier=settings.maximum_risk_multiplier,
                status="blocked",
                risk_level="critical",
                warning_tags=["responder_confirmed_blocked"],
                model_confidence=1.0,
                feature_timestamp=ref.isoformat(),
                graph_version=graph_version,
                mode=self.mode,
                explanation={
                    "responder_override": True,
                    "confirmed_record": inc_agg["confirmed_record"],
                    "main_signals": ["responder_confirmed_closure"],
                },
            )

        min_el = edge_attrs.get("min_elevation_m")
        road_class_w = float(edge_attrs.get("road_class_weight", 0.65))
        is_bridge = bool(edge_attrs.get("is_bridge", False))

        if min_el is not None and math.isfinite(float(min_el)):
            el_val = float(min_el)
            terrain_risk = _clamp((12.0 - el_val) / 12.0, 0.0, 1.0) * 0.65 + road_class_w * 0.25
            if is_bridge:
                terrain_risk *= 0.70
        else:
            terrain_risk = 0.25 + road_class_w * 0.15

        rain_rate = float(weather_telemetry.get("rainfall_rate_mm_hr", 0.0))
        rain_3h = float(weather_telemetry.get("rainfall_3h_mm", 0.0))
        rain_risk = _clamp(rain_rate / 60.0, 0.0, 1.0) * 0.65 + _clamp(rain_3h / 120.0, 0.0, 1.0) * 0.35

        inc_risk = _clamp(float(inc_agg["weighted_incident_score"]), 0.0, 1.0)

        if weather_telemetry.get("available"):
            raw_prob = 0.28 * terrain_risk + 0.38 * rain_risk + 0.34 * inc_risk
            if rain_rate >= 25.0 and min_el is not None and float(min_el) <= 4.0:
                raw_prob += 0.18
        else:
            raw_prob = 0.20 * terrain_risk + 0.55 * inc_risk

        prob = round(_clamp(raw_prob, 0.0, 1.0), 4)
        warning_tags: list[str] = []

        if not weather_telemetry.get("available"):
            warning_tags.append("weather_telemetry_unavailable")

        if prob >= settings.severe_blockage_threshold and inc_agg["independent_source_count"] >= 2:
            status = "degraded"
            mult = round(_clamp(3.5 + (prob - 0.85) * 10.0, 3.5, settings.maximum_risk_multiplier), 3)
            risk_level = "critical"
            warning_tags.extend(["high_flood_risk", "requires_coordinator_verification"])
        elif prob >= 0.60:
            status = "degraded"
            mult = round(_clamp(2.5 + (prob - 0.60) * 4.0, 2.5, 3.5), 3)
            risk_level = "high"
            warning_tags.append("elevated_hazard_risk")
        elif prob >= 0.35:
            status = "degraded"
            mult = round(_clamp(1.5 + (prob - 0.35) * 4.0, 1.5, 2.5), 3)
            risk_level = "moderate"
        elif prob >= 0.15:
            status = "open"
            mult = round(_clamp(1.0 + (prob - 0.15) * 2.5, 1.0, 1.5), 3)
            risk_level = "low"
        else:
            status = "open"
            mult = 1.0
            risk_level = "low"

        if min_el is not None and float(min_el) <= 3.0 and rain_rate >= 20.0:
            warning_tags.append("low_elevation_rain_exposure")

        main_signals: list[str] = []
        if inc_risk >= 0.25:
            main_signals.append(f"nearby_incidents_x{inc_agg['independent_source_count']}")
        if rain_risk >= 0.25:
            main_signals.append(f"rainfall_{int(rain_rate)}mm_hr")
        if terrain_risk >= 0.40:
            main_signals.append("low_elevation_terrain")
        if not main_signals:
            main_signals.append("baseline_normal")

        return EdgeRiskEstimate(
            edge_id=edge_id,
            blockage_probability=prob,
            risk_multiplier=mult,
            status=status,
            risk_level=risk_level,
            warning_tags=list(dict.fromkeys(warning_tags)),
            model_confidence=0.0 if not weather_telemetry.get("available") and inc_agg["independent_source_count"] == 0 else round(min(0.95, 0.45 + 0.3 * weather_telemetry.get("weather_confidence", 0.0) + 0.25 * inc_agg["max_incident_confidence"]), 3),
            feature_timestamp=ref.isoformat(),
            graph_version=graph_version,
            mode=self.mode,
            explanation={
                "responder_override": False,
                "terrain_contribution": round(terrain_risk, 4),
                "rainfall_contribution": round(rain_risk, 4),
                "incident_contribution": round(inc_risk, 4),
                "main_signals": main_signals,
            },
        )
