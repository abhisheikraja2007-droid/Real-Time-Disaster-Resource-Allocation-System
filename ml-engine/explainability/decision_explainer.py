from datetime import datetime, timezone
from typing import Any, Optional
import uuid

from explainability.attribution_service import (
    build_zone_evidence,
    compute_urgency_attribution,
    extract_forecast_attribution,
    extract_route_attribution,
)
from explainability.explanation_formatter import (
    format_dispatch_summary,
    format_preposition_summary,
    format_zone_summary,
)
from explainability.explanation_validator import validate_explanation
from models.urgency_scorer import UrgencyScorer
from schemas import (
    DecisionExplanation,
    DispatchDecision,
    PrepositionRecommendation,
    ZoneForecast,
    ZoneState,
)
from services.routing_service import DynamicRoutingEngine


class DecisionExplainer:
    EXPLANATION_VERSION = "phase5_v1"

    def explain_zone_triage(
        self,
        zone: ZoneState,
        features: Optional[dict[str, float]] = None,
        scorer: Optional[UrgencyScorer] = None,
        model_version: Optional[str] = None,
    ) -> DecisionExplanation:
        feat_dict = features or {
            "incident_count": float(zone.incident_count),
            "total_corroboration_count": float(zone.corroboration_count),
            "unfulfilled_time_mins": float(zone.unfulfilled_time_mins),
            "medical_demand": float(zone.demand_vector.medical),
            "rescue_demand": float(zone.demand_vector.rescue),
            "food_water_demand": float(zone.demand_vector.food_water),
            "shelter_demand": float(zone.demand_vector.shelter),
            "severity_score": float(zone.urgency_score),
        }
        attr = compute_urgency_attribution(scorer, feat_dict)

        reason_codes: list[str] = []
        if zone.urgency_score >= 65.0:
            reason_codes.append("TRIAGE_HIGH_URGENCY")
        if zone.incident_count >= 2:
            reason_codes.append("TRIAGE_SOS_CLUSTER")
        if zone.corroboration_count >= 2:
            reason_codes.append("TRIAGE_CORROBORATED_REPORTS")
            if zone.corroboration_count > zone.incident_count:
                reason_codes.append("TRIAGE_DUPLICATE_SUPPRESSED")
        if any(v.detected for v in zone.vulnerability_flags.values()):
            reason_codes.append("TRIAGE_VULNERABILITY_EVIDENCE")
        if zone.unfulfilled_time_mins >= 15.0:
            reason_codes.append("TRIAGE_LONG_UNFULFILLED_WAIT")
        if not reason_codes:
            reason_codes.append("TRIAGE_SOS_CLUSTER")

        top_factors = attr["factors"][:6]
        summary = format_zone_summary(zone, attr["top_positive"])
        confidence = round(min(0.98, 0.55 + 0.08 * min(5, max(1, zone.corroboration_count))), 3)

        explanation = DecisionExplanation(
            explanation_id=f"exp_zone_{zone.zone_id}_{uuid.uuid4().hex[:8]}",
            explanation_version=self.EXPLANATION_VERSION,
            entity_type="zone_state",
            entity_id=zone.zone_id,
            decision_type="triage_urgency_scoring",
            summary=summary,
            reason_codes=reason_codes,
            contributing_factors=top_factors,
            confidence=confidence,
            evidence=build_zone_evidence(zone) + [{"type": "attribution_method", "value": attr["method"]}],
            alternatives_considered=[],
            constraints_applied=["non_actionable_spam_filtered", "spatio_temporal_deduplication"],
            trade_offs=["Starvation waiting-time penalty increases priority for older unresolved zones."],
            source_phase=["phase_1"],
            model_version=model_version or (scorer.model_version if scorer else "phase_1_v1"),
            graph_version=None,
            plan_version=None,
            generated_at=datetime.now(timezone.utc),
        )
        return validate_explanation(explanation)

    def explain_dispatch_decision(
        self,
        decision: DispatchDecision,
        zone: Optional[ZoneState] = None,
        routing_engine: Optional[DynamicRoutingEngine] = None,
        solver_metrics: Optional[dict[str, Any]] = None,
        is_locked: bool = False,
        is_manual_override: bool = False,
    ) -> DecisionExplanation:
        route_attr = extract_route_attribution(decision, routing_engine)
        reason_codes: list[str] = []
        if zone is not None and zone.urgency_score >= 60.0:
            reason_codes.append("ALLOC_URGENCY_PRIORITY")
        if zone is not None and zone.unfulfilled_time_mins >= 15.0:
            reason_codes.append("ALLOC_STARVATION_PREVENTION")
        if "split_delivery" in decision.explanation_tags:
            reason_codes.append("ALLOC_SPLIT_DELIVERY")
        if "alpha_fairness" in decision.explanation_tags or "equity_weighted" in decision.explanation_tags:
            reason_codes.append("ALLOC_REMOTE_ZONE_FAIRNESS")
        if decision.is_handoff:
            reason_codes.append("ROUTE_HANDOFF_NODE_REQUIRED")
        elif route_attr.get("max_risk_multiplier") and route_attr["max_risk_multiplier"] > 1.2:
            reason_codes.append("ROUTE_FLOOD_RISK_AVOIDANCE")
        else:
            reason_codes.append("ROUTE_LOW_RISK_ALTERNATIVE")
        if is_locked:
            reason_codes.append("ALLOC_LOCKED_ASSIGNMENT")
        if is_manual_override:
            reason_codes.append("HITL_COORDINATOR_OVERRIDE")
        if not reason_codes:
            reason_codes.append("ALLOC_URGENCY_PRIORITY")

        factors = list(route_attr["factors"])
        if zone is not None:
            factors.insert(
                0,
                {
                    "feature": "zone_urgency_score",
                    "description": "Phase 1 zone urgency score",
                    "value": zone.urgency_score,
                    "contribution": zone.urgency_score,
                    "direction": "increases_priority",
                    "source_phase": "phase_1",
                },
            )
        factors.append(
            {
                "feature": "payload_total_units",
                "description": "Allocated payload units",
                "value": decision.payload.total_units(),
                "contribution": decision.payload.total_units(),
                "direction": "allocated_supply",
                "source_phase": "phase_3",
            }
        )

        constraints = [
            "vehicle_capacity_bound",
            "depot_inventory_conservation",
            "blocked_edge_exclusion",
        ]
        if is_locked:
            constraints.append("manual_assignment_lock_preserved")

        trade_offs = [
            "Explanation derived from observed solver inputs, constraints, and objective metadata (not a causal counterfactual)."
        ]
        if decision.is_handoff:
            trade_offs.append("Primary zone unreachable; dispatched to nearest accessible handoff staging point.")

        evidence: list[dict[str, Any]] = [
            {"type": "allocation_id", "value": decision.allocation_id},
            {"type": "eta_sec", "value": decision.eta_sec},
            {"type": "payload", "value": decision.payload.model_dump()},
        ]
        if solver_metrics:
            evidence.append({"type": "solver_status", "value": solver_metrics.get("solver_status", "ok")})

        explanation = DecisionExplanation(
            explanation_id=f"exp_disp_{decision.allocation_id}_{uuid.uuid4().hex[:8]}",
            explanation_version=self.EXPLANATION_VERSION,
            entity_type="dispatch_decision",
            entity_id=decision.allocation_id,
            decision_type="resource_dispatch_allocation",
            summary=format_dispatch_summary(decision, zone, is_locked),
            reason_codes=list(dict.fromkeys(reason_codes)),
            contributing_factors=factors,
            confidence=0.9 if not decision.is_handoff else 0.78,
            evidence=evidence,
            alternatives_considered=[],
            constraints_applied=constraints,
            trade_offs=trade_offs,
            source_phase=["phase_1", "phase_2", "phase_3"] + (["phase_5"] if is_manual_override else []),
            model_version="ortools_md_cvrp_phase3",
            graph_version=str(decision.graph_version) if decision.graph_version is not None else None,
            plan_version=decision.plan_version,
            generated_at=datetime.now(timezone.utc),
        )
        return validate_explanation(explanation)

    def explain_preposition(
        self,
        rec: PrepositionRecommendation,
        forecast: Optional[ZoneForecast] = None,
    ) -> DecisionExplanation:
        attr = extract_forecast_attribution(rec, forecast)
        reason_codes = [
            "PREPOSITION_EARLY_STAGING",
            "PREPOSITION_SAFE_ELEVATION",
            "PREPOSITION_APPROVAL_REQUIRED",
        ]
        if forecast is not None:
            if forecast.surge_risk_score >= 0.45:
                reason_codes.append("FORECAST_DEMAND_SURGE")
            reason_codes.append("FORECAST_P85_UPPER_ESTIMATE")
        if rec.status == "rejected":
            reason_codes.append("HITL_PREPOSITION_REJECTION")

        evidence: list[dict[str, Any]] = [
            {"type": "target_staging_node_id", "value": rec.target_staging_node_id},
            {"type": "staging_elevation_m", "value": rec.staging_elevation_m},
            {"type": "eta_sec", "value": rec.eta_sec},
            {"type": "status", "value": rec.status},
        ]
        if forecast is not None:
            evidence.append(
                {
                    "type": "quantile_note",
                    "value": "p85 is the 85th percentile upper demand estimate, not an 85% event probability.",
                }
            )

        explanation = DecisionExplanation(
            explanation_id=f"exp_prep_{rec.recommendation_id}_{uuid.uuid4().hex[:8]}",
            explanation_version=self.EXPLANATION_VERSION,
            entity_type="preposition_recommendation",
            entity_id=rec.recommendation_id,
            decision_type="advisory_prepositioning",
            summary=format_preposition_summary(rec, forecast),
            reason_codes=list(dict.fromkeys(reason_codes)),
            contributing_factors=attr["factors"],
            confidence=0.72 if forecast and forecast.forecast_quality == "high" else 0.55,
            evidence=evidence,
            alternatives_considered=[],
            constraints_applied=["advisory_only_requires_approval", "active_dispatch_vehicles_excluded"],
            trade_offs=["Staging moves idle vehicle closer to projected surge while preserving active dispatch readiness."],
            source_phase=["phase_4"] + (["phase_5"] if rec.status == "rejected" else []),
            model_version=forecast.model_status if forecast else "phase_4_quantile",
            graph_version=str(rec.graph_version),
            plan_version=None,
            generated_at=datetime.now(timezone.utc),
        )
        return validate_explanation(explanation)
