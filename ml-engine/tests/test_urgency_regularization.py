from pathlib import Path
import lightgbm as lgb
import numpy as np

from models.urgency_scorer import FEATURE_COLUMNS, UrgencyScorer, compute_waiting_penalty

REG_MODEL = Path(__file__).resolve().parent.parent / "data" / "urgency_lgbm_regularized.txt"


def test_regularized_urgency_monotonic_constraints() -> None:
    if not REG_MODEL.exists():
        return
    scorer = UrgencyScorer(model_path=REG_MODEL)
    scorer.load()

    base = {
        "total_corroboration_count": 2,
        "responder_verified_flag": 0,
        "trapped_victims_count": 1,
        "medical_trauma_count": 1,
        "children_elderly_count": 0,
        "rising_water_flag": 1,
        "infrastructure_collapse_flag": 0,
        "medical_demand": 5,
        "rescue_demand": 8,
        "food_water_demand": 10,
        "shelter_demand": 0,
        "unfulfilled_time_mins": 10.0,
        "incident_count": 2,
        "unique_source_count": 2,
        "severity_score": 60.0,
    }
    longer_wait = dict(base, unfulfilled_time_mins=45.0)
    more_trapped = dict(base, trapped_victims_count=5)

    s_base = scorer.predict_urgency(base)["urgency_score"]
    s_wait = scorer.predict_urgency(longer_wait)["urgency_score"]
    s_trap = scorer.predict_urgency(more_trapped)["urgency_score"]

    assert s_wait >= s_base
    assert s_trap >= s_base
    assert compute_waiting_penalty(45.0) > compute_waiting_penalty(10.0)
