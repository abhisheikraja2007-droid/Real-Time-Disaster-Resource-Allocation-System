from datetime import datetime, timezone
import time
from typing import Any

from config import settings
from explainability.decision_explainer import DecisionExplainer
from forecasting.feature_builder import build_zone_features
from forecasting.prepositioner import RecommendationStore, generate_preposition_recommendations
from forecasting.zone_history import ZoneHistoryStore
from models.demand_forecaster import DemandForecaster
from schemas import Depot, Vehicle, ZoneState
from services.routing_service import DynamicRoutingEngine


def compute_surge_risk_score(
    features: dict[str, float],
    res_forecasts: dict[str, dict[str, float]],
) -> float:
    """Composite heuristic surge risk score in [0, 1] (not a calibrated probability)."""
    rate_15 = float(features.get("sos_rate_15m", 0.0))
    accel = max(0.0, float(features.get("sos_accel_15m_vs_60m", 0.0)))
    n_urg = float(features.get("neighbor_urgency_mean", 0.0))
    rain = float(features.get("rainfall_rate_mm_hr", 0.0))
    block_p = float(features.get("blockage_probability", 0.0))

    total_p85_60 = sum(v.get("p85_60m", 0.0) for v in res_forecasts.values())
    total_cur_60 = sum(float(features.get(f"{r}_demand_60m", 0.0)) for r in res_forecasts.keys())
    growth_sig = min(1.0, max(0.0, (total_p85_60 - total_cur_60) / max(20.0, total_cur_60 + 20.0)))

    score = (
        0.28 * min(1.0, rate_15 / 0.5)
        + 0.16 * min(1.0, accel / 0.25)
        + 0.20 * min(1.0, n_urg / 100.0)
        + 0.16 * min(1.0, rain / 50.0)
        + 0.10 * min(1.0, block_p)
        + 0.10 * growth_sig
    )
    return round(max(0.0, min(1.0, score)), 4)


def run_forecast(
    zone_ids: list[str],
    horizons: list[int],
    resources: list[str],
    history_store: ZoneHistoryStore,
    forecaster: DemandForecaster,
    routing_engine: DynamicRoutingEngine,
    rec_store: RecommendationStore,
    include_prepositioning: bool = True,
    zones_by_id: dict[str, ZoneState] | None = None,
    depots: list[Depot] | None = None,
    vehicles: list[Vehicle] | None = None,
    locked_vehicle_ids: set[str] | None = None,
    forecast_version: str = "forecast_001",
    reference_time: datetime | None = None,
) -> dict[str, Any]:
    t0 = time.perf_counter()
    ref_time = reference_time or datetime.now(timezone.utc)
    forecasts: list[dict[str, Any]] = []

    feat_ms = 0.0
    inf_ms = 0.0

    for zid in zone_ids:
        tf0 = time.perf_counter()
        feat_bundle = build_zone_features(zid, history_store, ref_time, routing_engine=routing_engine)
        feat_ms += (time.perf_counter() - tf0) * 1000.0

        ti0 = time.perf_counter()
        feats = feat_bundle["features"]
        res_preds = forecaster.predict(feats, resources=resources, horizons=horizons)
        inf_ms += (time.perf_counter() - ti0) * 1000.0

        surge_score = compute_surge_risk_score(feats, res_preds)
        cov = feat_bundle["history_coverage"]
        miss = feat_bundle["missing_feature_count"]
        if not feat_bundle["has_history"]:
            quality = "unavailable"
        elif cov >= 0.5 and miss == 0:
            quality = "high"
        elif cov >= 0.2:
            quality = "medium"
        else:
            quality = "low"

        res_formatted: dict[str, Any] = {}
        for r in resources:
            cur_d = float(feats.get(f"{r}_demand_60m", 0.0))
            rp = res_preds.get(r, {})
            p50_60 = rp.get("p50_60m", 0.0)
            p85_60 = rp.get("p85_60m", p50_60)
            p50_120 = rp.get("p50_120m", p50_60)
            p85_120 = rp.get("p85_120m", max(p85_60, p50_120))
            res_formatted[r] = {
                "resource_type": r,
                "current_demand": cur_d,
                "p50_60m": p50_60,
                "p85_60m": p85_60,
                "p50_120m": p50_120,
                "p85_120m": p85_120,
                "expected_incremental_demand": round(max(0.0, p50_60 - cur_d), 2),
                "forecast_unit": "requested_units",
            }

        anticipated_blockage = feats.get("blockage_probability", 0.0) >= settings.preposition_min_blockage_prob
        forecasts.append(
            {
                "zone_id": zid,
                "forecast_timestamp": ref_time.isoformat(),
                "surge_risk_score": surge_score,
                "forecast_quality": quality,
                "history_coverage": cov,
                "model_status": forecaster.model_version if not forecaster.fallback_active else "fallback_trend_baseline",
                "anticipated_blockage": anticipated_blockage,
                "resources": res_formatted,
                "graph_version": routing_engine.graph_version,
                "forecast_version": forecast_version,
            }
        )

    preposition_recs: list[dict[str, Any]] = []
    prep_ms = 0.0
    if include_prepositioning and depots and vehicles:
        tp0 = time.perf_counter()
        preposition_recs, _ = generate_preposition_recommendations(
            forecasts=forecasts,
            zones_by_id=zones_by_id or {},
            depots=depots,
            vehicles=vehicles,
            routing_engine=routing_engine,
            rec_store=rec_store,
            forecast_version=forecast_version,
            locked_vehicle_ids=locked_vehicle_ids,
        )
        explainer = DecisionExplainer()
        fc_by_zone = {f["zone_id"]: ZoneForecast(**f) for f in forecasts}
        from schemas import PrepositionRecommendation as PrepSchema
        for rec in preposition_recs:
            try:
                prep_obj = PrepSchema(**rec)
                exp = explainer.explain_preposition(prep_obj, fc_by_zone.get(prep_obj.predicted_surge_zone_id))
                rec["explanation"] = exp.model_dump(mode="json")
            except Exception:
                pass
        prep_ms = (time.perf_counter() - tp0) * 1000.0

    total_ms = round((time.perf_counter() - t0) * 1000.0, 3)
    return {
        "success": True,
        "forecast_version": forecast_version,
        "generated_at": ref_time.isoformat(),
        "model_status": "trained" if not forecaster.fallback_active else "fallback",
        "model_version": forecaster.model_version,
        "interval_semantics": "Quantile range [p50, p85] (not a 95% CI or guaranteed upper bound)",
        "graph_version": routing_engine.graph_version,
        "forecasts": forecasts,
        "preposition_recommendations": preposition_recs,
        "timings_ms": {
            "feature_ms": round(feat_ms, 3),
            "inference_ms": round(inf_ms, 3),
            "prepositioning_ms": round(prep_ms, 3),
            "total_ms": total_ms,
        },
    }
