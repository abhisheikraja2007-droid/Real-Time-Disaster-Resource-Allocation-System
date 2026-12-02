import math
from typing import Any, Optional

import numpy as np

from models.urgency_scorer import FEATURE_COLUMNS, UrgencyScorer, compute_waiting_penalty
from schemas import DispatchDecision, PrepositionRecommendation, ZoneForecast, ZoneState
from services.routing_service import DynamicRoutingEngine

FEATURE_DESCRIPTIONS: dict[str, str] = {
    "total_corroboration_count": "Corroborated SOS report count",
    "responder_verified_flag": "Field responder verification",
    "trapped_victims_count": "Trapped victim mentions",
    "medical_trauma_count": "Acute medical trauma mentions",
    "children_elderly_count": "Children/elderly vulnerability mentions",
    "rising_water_flag": "Rising water hazard signal",
    "infrastructure_collapse_flag": "Infrastructure collapse signal",
    "medical_demand": "Requested medical units",
    "rescue_demand": "Requested rescue units",
    "food_water_demand": "Requested food & water units",
    "shelter_demand": "Requested shelter capacity",
    "unfulfilled_time_mins": "Unfulfilled waiting duration (mins)",
    "waiting_time_penalty": "Non-linear starvation waiting penalty",
    "incident_count": "Aggregated SOS incident count",
    "unique_source_count": "Distinct reporting sources",
    "severity_score": "NLP-extracted incident severity",
}


def compute_urgency_attribution(
    scorer: Optional[UrgencyScorer],
    features: dict[str, float],
) -> dict[str, Any]:
    wait_mins = float(features.get("unfulfilled_time_mins", 0.0))
    enriched = dict(features)
    if "waiting_time_penalty" not in enriched:
        enriched["waiting_time_penalty"] = compute_waiting_penalty(wait_mins)

    if scorer is not None and scorer.loaded and scorer._booster is not None:
        booster_feats = scorer._booster.feature_name()
        if len(booster_feats) == len(FEATURE_COLUMNS):
            row = np.array(
                [[float(enriched.get(col, 0.0)) if math.isfinite(float(enriched.get(col, 0.0))) else 0.0 for col in FEATURE_COLUMNS]],
                dtype=np.float32,
            )
            contrib_raw = np.asarray(scorer._booster.predict(row, pred_contrib=True))[0]
            if len(contrib_raw) == len(FEATURE_COLUMNS) + 1 and np.all(np.isfinite(contrib_raw)):
                base_value = float(contrib_raw[-1])
                shap_vals = contrib_raw[:-1]
                factors = []
                for idx, col in enumerate(FEATURE_COLUMNS):
                    val = float(shap_vals[idx])
                    feat_val = float(row[0, idx])
                    factors.append(
                        {
                            "feature": col,
                            "description": FEATURE_DESCRIPTIONS.get(col, col),
                            "value": round(feat_val, 4),
                            "contribution": round(val, 4),
                            "direction": "increases_urgency" if val > 0 else ("decreases_urgency" if val < 0 else "neutral"),
                            "attribution_method": "lightgbm_treeshap",
                            "source_phase": "phase_1",
                        }
                    )
                factors.sort(key=lambda item: abs(item["contribution"]), reverse=True)
                return {
                    "method": "lightgbm_treeshap",
                    "base_value": round(base_value, 4),
                    "prediction": round(float(np.clip(base_value + float(np.sum(shap_vals)), 0.0, 100.0)), 2),
                    "factors": factors,
                    "top_positive": [f for f in factors if f["contribution"] > 0][:3],
                    "top_negative": [f for f in factors if f["contribution"] < 0][:2],
                }

    fallback_factors: list[dict[str, Any]] = []
    for col in FEATURE_COLUMNS:
        raw_val = float(enriched.get(col, 0.0))
        if not math.isfinite(raw_val):
            raw_val = 0.0
        fallback_factors.append(
            {
                "feature": col,
                "description": FEATURE_DESCRIPTIONS.get(col, col),
                "value": round(raw_val, 4),
                "contribution": round(raw_val if col != "waiting_time_penalty" else raw_val * 0.05, 4),
                "direction": "increases_urgency" if raw_val > 0 else "neutral",
                "attribution_method": "feature_magnitude_fallback",
                "source_phase": "phase_1",
            }
        )
    fallback_factors.sort(key=lambda item: abs(item["contribution"]), reverse=True)
    return {
        "method": "feature_magnitude_fallback",
        "base_value": None,
        "prediction": None,
        "factors": fallback_factors,
        "top_positive": [f for f in fallback_factors if f["contribution"] > 0][:3],
        "top_negative": [],
    }


def extract_route_attribution(
    decision: DispatchDecision,
    routing_engine: Optional[DynamicRoutingEngine],
) -> dict[str, Any]:
    if routing_engine is None:
        return {
            "selected_eta_sec": decision.eta_sec,
            "base_shortest_eta_sec": None,
            "detour_sec": None,
            "max_risk_multiplier": None,
            "max_blockage_probability": None,
            "min_elevation_m": None,
            "graph_version": decision.graph_version,
            "factors": [],
        }

    edge_risks: list[float] = []
    edge_block_probs: list[float] = []
    edge_elevs: list[float] = []
    base_sum = 0.0
    for _, _, _, data in routing_engine.graph.edges(keys=True, data=True):
        eid = str(data.get("edge_id", ""))
        dyn = routing_engine.edge_states.get(eid)
        if dyn is not None and dyn.risk_multiplier > 1.0:
            edge_risks.append(float(dyn.risk_multiplier))
            edge_block_probs.append(float(dyn.blockage_probability))
        if data.get("elevation_m") is not None:
            edge_elevs.append(float(data["elevation_m"]))
        if base_sum <= 0.0:
            base_sum = float(data.get("base_travel_time_sec", 0.0))

    max_risk = round(max(edge_risks), 2) if edge_risks else 1.0
    max_block = round(max(edge_block_probs), 3) if edge_block_probs else 0.0
    min_elev = round(min(edge_elevs), 2) if edge_elevs else None
    factors = [
        {
            "feature": "selected_eta_sec",
            "description": "Hazard-adjusted route ETA",
            "value": round(float(decision.eta_sec), 1),
            "contribution": round(float(decision.eta_sec), 1),
            "direction": "route_cost",
            "source_phase": "phase_2",
        }
    ]
    if max_risk > 1.0:
        factors.append(
            {
                "feature": "network_flood_risk_multiplier",
                "description": "Peak active flood-risk multiplier on degraded edges",
                "value": max_risk,
                "contribution": max_risk,
                "direction": "risk_avoidance",
                "source_phase": "phase_2",
            }
        )
    if min_elev is not None:
        factors.append(
            {
                "feature": "min_network_srtm_elevation_m",
                "description": "Minimum SRTM 30m elevation observed in graph",
                "value": min_elev,
                "contribution": min_elev,
                "direction": "terrain_context",
                "source_phase": "phase_2",
            }
        )

    return {
        "selected_eta_sec": round(float(decision.eta_sec), 1),
        "base_shortest_eta_sec": None,
        "detour_sec": None,
        "max_risk_multiplier": max_risk,
        "max_blockage_probability": max_block,
        "min_elevation_m": min_elev,
        "graph_version": routing_engine.graph_version,
        "factors": factors,
    }


def extract_forecast_attribution(
    rec: PrepositionRecommendation,
    forecast: Optional[ZoneForecast],
) -> dict[str, Any]:
    factors: list[dict[str, Any]] = [
        {
            "feature": "staging_elevation_m",
            "description": "SRTM elevation of recommended staging node",
            "value": round(float(rec.staging_elevation_m), 2),
            "contribution": round(float(rec.staging_elevation_m), 2),
            "direction": "safety_advantage",
            "source_phase": "phase_4",
        },
        {
            "feature": "eta_sec",
            "description": "Travel time from depot to staging node",
            "value": round(float(rec.eta_sec), 1),
            "contribution": -round(float(rec.eta_sec), 1),
            "direction": "travel_cost",
            "source_phase": "phase_4",
        },
    ]
    if forecast is not None:
        factors.insert(
            0,
            {
                "feature": "surge_risk_score",
                "description": "Heuristic composite surge risk index in [0, 1]",
                "value": round(float(forecast.surge_risk_score), 4),
                "contribution": round(float(forecast.surge_risk_score), 4),
                "direction": "increases_preposition_priority",
                "source_phase": "phase_4",
            },
        )
    return {
        "surge_risk_score": forecast.surge_risk_score if forecast else None,
        "forecast_quality": forecast.forecast_quality if forecast else "unknown",
        "model_status": forecast.model_status if forecast else "unknown",
        "factors": factors,
    }


def build_zone_evidence(zone: ZoneState) -> list[dict[str, Any]]:
    vulns = [k for k, v in zone.vulnerability_flags.items() if v.detected]
    return [
        {"type": "urgency_score", "value": zone.urgency_score},
        {"type": "incident_count", "value": zone.incident_count},
        {"type": "corroboration_count", "value": zone.corroboration_count},
        {"type": "unfulfilled_time_mins", "value": round(zone.unfulfilled_time_mins, 2)},
        {"type": "demand_total_units", "value": zone.demand_vector.total_units()},
        {"type": "vulnerabilities", "value": vulns},
    ]
