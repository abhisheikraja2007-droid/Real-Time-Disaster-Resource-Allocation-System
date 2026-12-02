from datetime import datetime, timezone
import json
from pathlib import Path
import statistics
import time

from fastapi.testclient import TestClient

from main import app
from schemas import SOSIncident
from spatial_grid import latlng_to_h3


def test_phase1_benchmark_and_latency() -> None:
    scenario_path = Path(__file__).resolve().parent.parent / "data" / "sim_scenario_01.json"
    scenario = json.loads(scenario_path.read_text(encoding="utf-8"))

    t25_incidents_raw = []
    for tick in scenario["timeline"][:26]:
        t25_incidents_raw.extend(tick["new_incidents"])

    t25_ref = scenario["timeline"][25]["timestamp"]
    t25_h3s = {
        latlng_to_h3(inc["lat"], inc["lng"])
        for inc in scenario["timeline"][25]["new_incidents"]
    }

    with TestClient(app) as client:
        spike_resp = client.post(
            "/api/ml/triage",
            json={
                "incidents": t25_incidents_raw,
                "timestamp": t25_ref,
                "simulation_mode": True,
            },
        )
        assert spike_resp.status_code == 200
        spike_data = spike_resp.json()
        assert len(spike_data["zones"]) > 0
        top_zone = spike_data["zones"][0]
        assert top_zone["zone_id"] in t25_h3s

        full_incidents = scenario["incidents"]
        full_ref = scenario["timeline"][-1]["timestamp"]
        full_resp = client.post(
            "/api/ml/triage",
            json={
                "incidents": full_incidents,
                "timestamp": full_ref,
                "simulation_mode": True,
            },
        )
        assert full_resp.status_code == 200
        full_data = full_resp.json()
        assert full_data["processed_count"] == 101
        assert full_data["duplicate_count"] >= 6
        assert full_data["cluster_count"] < full_data["processed_count"]

        noise_test = client.post(
            "/api/ml/triage",
            json={
                "incidents": [
                    {
                        "id": "noise_1",
                        "lat": 13.0827,
                        "lng": 80.2707,
                        "raw_text": "test 123 hello",
                        "timestamp": datetime.now(timezone.utc).isoformat(),
                        "source": "citizen",
                        "status": "received",
                    }
                ],
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "simulation_mode": False,
            },
        )
        assert noise_test.status_code == 200
        assert noise_test.json()["filtered_count"] == 1
        assert noise_test.json()["zones"] == []

        normal_batch = scenario["timeline"][25]["new_incidents"]
        latencies: list[float] = []
        for _ in range(10):
            t0 = time.perf_counter()
            r = client.post(
                "/api/ml/triage",
                json={"incidents": normal_batch, "timestamp": t25_ref, "simulation_mode": True},
            )
            assert r.status_code == 200
            latencies.append((time.perf_counter() - t0) * 1000.0)

        avg_ms = statistics.mean(latencies)
        assert avg_ms < 250.0
