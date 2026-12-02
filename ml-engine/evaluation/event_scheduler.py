from dataclasses import dataclass
import json
from pathlib import Path
from typing import Any

from config import settings


@dataclass(frozen=True)
class ScheduledEvent:
    event_id: str
    simulation_tick: int
    event_type: str
    payload: dict[str, Any]
    source: str


def load_scenario_and_schedule(
    scenario_id: str = "sim_scenario_01",
    duration_seconds: int = 3600,
    tick_interval_seconds: int = 60,
) -> tuple[dict[str, Any], list[ScheduledEvent], int]:
    scenario_path = settings.base_dir / "data" / f"{scenario_id}.json"
    if not scenario_path.exists():
        raise FileNotFoundError(f"Scenario file not found: {scenario_path}")

    raw = json.loads(scenario_path.read_text(encoding="utf-8"))
    tick_count = max(1, min(len(raw.get("timeline", [])), duration_seconds // tick_interval_seconds))
    schedule: list[ScheduledEvent] = []

    for ev in raw.get("events", []):
        schedule.append(
            ScheduledEvent(
                event_id=str(ev["event_id"]),
                simulation_tick=int(ev["tick"]),
                event_type=str(ev["event_type"]),
                payload=dict(ev),
                source=str(scenario_id),
            )
        )

    schedule.sort(key=lambda item: (item.simulation_tick, item.event_id))
    return raw, schedule, tick_count
