import json

from crisis_sim import generate_scenario, validate_scenario
from road_graph import build_synthetic_road_graph


def test_crisis_simulation_structure_and_determinism() -> None:
    graph = build_synthetic_road_graph()
    scenario_a = generate_scenario(seed=42, duration_minutes=60, graph=graph)
    scenario_b = generate_scenario(seed=42, duration_minutes=60, graph=graph)

    validate_scenario(scenario_a, graph)

    assert scenario_a["duration_minutes"] == 60
    assert len(scenario_a["timeline"]) == 60
    assert 3 <= len(scenario_a["baseline"]["depots"]) <= 5
    assert 10 <= len(scenario_a["baseline"]["vehicles"]) <= 15
    assert 2 <= len(scenario_a["baseline"]["shelters"]) <= 3
    assert len(scenario_a["incidents"]) >= 100

    road_events = [e for e in scenario_a["events"] if e["event_type"] != "severity_spike"]
    assert 2 <= len(road_events) <= 3

    spike_tick = scenario_a["timeline"][25]
    assert spike_tick["spike_active"] is True
    assert len(spike_tick["new_incidents"]) >= 5

    canonical_a = json.dumps(scenario_a, sort_keys=True)
    canonical_b = json.dumps(scenario_b, sort_keys=True)
    assert canonical_a == canonical_b
