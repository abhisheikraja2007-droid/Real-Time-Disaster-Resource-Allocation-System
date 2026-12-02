from datetime import datetime, timezone
import h3
import pytest

from schemas import SOSIncident
from spatial_grid import (
    aggregate_zone_demand,
    generate_zone_summary,
    h3_to_center,
    latlng_to_h3,
    map_incidents_to_zones,
)


def test_gps_h3_roundtrip() -> None:
    cell = latlng_to_h3(13.0827, 80.2707, resolution=8)
    assert h3.is_valid_cell(cell)
    clat, clng = h3_to_center(cell)
    assert abs(clat - 13.0827) < 0.02
    assert abs(clng - 80.2707) < 0.02


def test_invalid_coordinates_raise() -> None:
    with pytest.raises(ValueError):
        latlng_to_h3(91.0, 80.27)
    with pytest.raises(ValueError):
        h3_to_center("not_an_h3_cell")


def test_same_zone_and_distant_zone_grouping() -> None:
    now = datetime(2026, 12, 2, 4, 30, tzinfo=timezone.utc)
    incidents = [
        SOSIncident(
            id="s1",
            lat=13.0827,
            lng=80.2707,
            raw_text="Need medical help urgently.",
            timestamp=now,
            source="citizen",
        ),
        SOSIncident(
            id="s2",
            lat=13.0828,
            lng=80.2708,
            raw_text="people trapped in water",
            timestamp=now,
            source="citizen",
        ),
        SOSIncident(
            id="s3",
            lat=12.9900,
            lng=80.1750,
            raw_text="need food and water",
            timestamp=now,
            source="responder",
        ),
    ]
    grouped = map_incidents_to_zones(incidents)
    assert len(grouped) == 2

    zones = aggregate_zone_demand(incidents, reference_time=now)
    assert len(zones) == 2
    assert zones[0].incident_count == 2
    summary = generate_zone_summary(zones)
    assert summary["total_zones"] == 2
    assert summary["total_incidents"] == 3
