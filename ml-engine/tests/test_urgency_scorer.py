from models.urgency_scorer import UrgencyScorer, compute_waiting_penalty


def test_urgency_scorer_and_starvation_resistance() -> None:
    scorer = UrgencyScorer()
    scorer.load()

    recent_urban = scorer.predict_urgency({
        "total_corroboration_count": 3,
        "responder_verified_flag": 1,
        "trapped_victims_count": 1,
        "medical_trauma_count": 1,
        "children_elderly_count": 0,
        "rising_water_flag": 1,
        "infrastructure_collapse_flag": 0,
        "medical_demand": 6,
        "rescue_demand": 8,
        "food_water_demand": 10,
        "shelter_demand": 0,
        "unfulfilled_time_mins": 3.0,
        "incident_count": 3,
        "unique_source_count": 2,
        "severity_score": 68.0,
    })

    remote_fresh = scorer.predict_urgency({
        "total_corroboration_count": 1,
        "responder_verified_flag": 0,
        "trapped_victims_count": 1,
        "medical_trauma_count": 1,
        "children_elderly_count": 0,
        "rising_water_flag": 1,
        "infrastructure_collapse_flag": 0,
        "medical_demand": 4,
        "rescue_demand": 6,
        "food_water_demand": 6,
        "shelter_demand": 0,
        "unfulfilled_time_mins": 2.0,
        "incident_count": 1,
        "unique_source_count": 1,
        "severity_score": 65.0,
    })

    remote_starving = scorer.predict_urgency({
        "total_corroboration_count": 1,
        "responder_verified_flag": 0,
        "trapped_victims_count": 1,
        "medical_trauma_count": 1,
        "children_elderly_count": 0,
        "rising_water_flag": 1,
        "infrastructure_collapse_flag": 0,
        "medical_demand": 4,
        "rescue_demand": 6,
        "food_water_demand": 6,
        "shelter_demand": 0,
        "unfulfilled_time_mins": 55.0,
        "incident_count": 1,
        "unique_source_count": 1,
        "severity_score": 65.0,
    })

    assert 0.0 <= recent_urban["urgency_score"] <= 100.0
    assert remote_starving["urgency_score"] > remote_fresh["urgency_score"]
    assert any(d.startswith("wait_penalty_") for d in remote_starving["urgency_drivers"])
    assert compute_waiting_penalty(55.0) > compute_waiting_penalty(2.0)

    empty_zone = scorer.predict_urgency({
        "incident_count": 0,
        "unfulfilled_time_mins": 90.0,
        "severity_score": 0.0,
    })
    assert empty_zone["urgency_score"] == 0.0
