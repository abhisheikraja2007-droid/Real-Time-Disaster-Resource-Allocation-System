from typing import Any

from schemas import DispatchDecision, PrepositionRecommendation, ZoneForecast, ZoneState


def format_zone_summary(zone: ZoneState, top_factors: list[dict[str, Any]]) -> str:
    vulns = [k.replace("_", " ") for k, v in zone.vulnerability_flags.items() if v.detected]
    vuln_txt = f" Detected vulnerabilities: {', '.join(vulns)}." if vulns else ""
    top_desc = (
        f" Top driver: {top_factors[0]['description']} ({top_factors[0]['value']})."
        if top_factors
        else ""
    )
    return (
        f"Zone {zone.zone_id} scored urgency {zone.urgency_score:.1f}/100 across "
        f"{zone.incident_count} SOS report(s) ({zone.corroboration_count} corroboration(s), "
        f"{zone.unfulfilled_time_mins:.1f} min unfulfilled wait).{vuln_txt}{top_desc}"
    )


def format_dispatch_summary(
    decision: DispatchDecision,
    zone: ZoneState | None,
    is_locked: bool,
) -> str:
    payload_units = decision.payload.total_units()
    eta_mins = round(decision.eta_sec / 60.0, 1)
    urg_txt = f" (zone urgency {zone.urgency_score:.1f}/100)" if zone is not None else ""
    lock_txt = " [MANUALLY LOCKED]" if is_locked else ""
    handoff_txt = " via emergency handoff point" if decision.is_handoff else ""
    return (
        f"Vehicle {decision.vehicle_id} dispatched from {decision.from_depot} to {decision.to_zone}{urg_txt} "
        f"with {payload_units} resource unit(s){handoff_txt} (ETA {eta_mins} min).{lock_txt}"
    )


def format_preposition_summary(
    rec: PrepositionRecommendation,
    forecast: ZoneForecast | None,
) -> str:
    surge_txt = (
        f"surge risk {forecast.surge_risk_score:.2f} (quality: {forecast.forecast_quality})"
        if forecast is not None
        else "projected surge outlook"
    )
    return (
        f"Advisory staging of {rec.vehicle_id} from {rec.source_depot_id} to node {rec.target_staging_node_id} "
        f"(SRTM {rec.staging_elevation_m:.1f}m, ETA {round(rec.eta_sec / 60.0, 1)} min) for {rec.predicted_surge_zone_id} "
        f"based on {surge_txt}. Coordinator approval required."
    )
