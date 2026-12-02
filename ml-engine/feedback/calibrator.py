from datetime import datetime, timezone
import json
from pathlib import Path
from typing import Any, Optional

from config import settings
from feedback.override_store import OverrideStore
from schemas import CalibrationSuggestion

ACTION_TO_PARAMETER: dict[str, dict[str, Any]] = {
    "verify_or_clear_roadblock": {
        "parameter": "blockage_threshold",
        "current_value": 0.45,
        "expected_effect": "Adjusts probability threshold at which degraded roads are treated as blocked.",
        "risk_of_change": "Lowering increases detours; raising risks routing vehicles onto flooded segments.",
    },
    "reject_preposition": {
        "parameter": "preposition_surge_threshold",
        "current_value": 0.35,
        "expected_effect": "Adjusts surge-risk cutoff triggering advisory pre-positioning.",
        "risk_of_change": "Raising reduces false-positive staging alerts but may delay early positioning.",
    },
    "reprioritize_zone": {
        "parameter": "waiting_time_exponent",
        "current_value": 1.35,
        "expected_effect": "Modulates starvation-resistance growth rate for unfulfilled zones.",
        "risk_of_change": "Changing exponent shifts balance between acute trauma and long-waiting zones.",
    },
    "reassign_vehicle": {
        "parameter": "alpha_fairness_weight",
        "current_value": 0.5,
        "expected_effect": "Adjusts equity vs travel-time trade-off in OR-Tools allocation.",
        "risk_of_change": "Higher fairness weight increases remote coverage at potential travel-time cost.",
    },
}


class FeedbackCalibrator:
    def __init__(self, min_sample_size: int = 10, min_override_count: int = 3) -> None:
        self.min_sample_size = min_sample_size
        self.min_override_count = min_override_count

    def analyze(self, store: OverrideStore) -> dict[str, Any]:
        records = store.list_records()
        applied = [r for r in records if r.execution_status == "applied"]
        total_decisions = max(len(applied), store.total_relevant_decisions)

        by_action: dict[str, list[Any]] = {}
        by_reason: dict[str, int] = {}
        for rec in applied:
            by_action.setdefault(rec.action_type, []).append(rec)
            by_reason[rec.reason_category] = by_reason.get(rec.reason_category, 0) + 1

        suggestions: list[CalibrationSuggestion] = []
        for action_type, meta in ACTION_TO_PARAMETER.items():
            recs = by_action.get(action_type, [])
            count = len(recs)
            denom = max(count, total_decisions)
            rate = round(count / denom, 4) if denom > 0 else 0.0

            if denom < self.min_sample_size or count < self.min_override_count:
                conf = "insufficient_evidence"
                suggested_val = None
                reason = (
                    f"Sample size insufficient for statistical calibration "
                    f"(overrides={count}, decisions={denom}, min_sample={self.min_sample_size})."
                )
            elif rate >= 0.30:
                conf = "moderate_evidence"
                suggested_val = round(float(meta["current_value"]) * 1.05, 4)
                reason = f"Systematic coordinator disagreement observed ({count}/{denom}, rate={rate:.2%})."
            else:
                conf = "no_change_warranted"
                suggested_val = None
                reason = f"Override rate ({rate:.2%}) within normal operational tolerance."

            suggestions.append(
                CalibrationSuggestion(
                    parameter=meta["parameter"],
                    current_value=meta["current_value"],
                    suggested_value=suggested_val,
                    override_count=count,
                    total_relevant_decisions=denom,
                    override_rate=rate,
                    confidence=conf,
                    reason=reason,
                    uncertainty=f"n={denom}, binomial_window=all_recorded",
                    expected_effect=meta["expected_effect"],
                    risk_of_change=meta["risk_of_change"],
                    requires_human_approval=True,
                )
            )

        top_drivers = [
            {"reason_category": k, "count": v}
            for k, v in sorted(by_reason.items(), key=lambda kv: kv[1], reverse=True)
        ]

        return {
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "total_overrides_analyzed": len(applied),
            "total_relevant_decisions": total_decisions,
            "min_sample_size": self.min_sample_size,
            "auto_applied_to_production": False,
            "top_disagreement_drivers": top_drivers,
            "suggestions": [s.model_dump(mode="json") for s in suggestions],
        }

    def write_report(self, store: OverrideStore, out_path: Optional[Path] = None) -> dict[str, Any]:
        report = self.analyze(store)
        target = out_path or (settings.base_dir / "data" / "reports" / "calibration_suggestions.json")
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(json.dumps(report, indent=2), encoding="utf-8")
        return report
