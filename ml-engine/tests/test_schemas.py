from datetime import datetime, timezone
import h3
import pytest
from pydantic import ValidationError

from schemas import (
    Coordinate,
    DemandVector,
    Depot,
    DepotInventory,
    DispatchDecision,
    RoadSegment,
    SOSIncident,
    Vehicle,
    ZoneState,
)


def test_valid_sos_incident_and_serialization() -> None:
    inc = SOSIncident(
        id="sos_001",
        lat=13.0827,
        lng=80.2707,
        raw_text="Need medical help urgently.",
        timestamp=datetime(2026, 12, 2, 4, 0, tzinfo=timezone.utc),
        source="citizen",
        status="received",
    )
    data = inc.model_dump(mode="json")
    assert data["id"] == "sos_001"
    assert "T" in data["timestamp"]


def test_invalid_gps_coordinates_rejected() -> None:
    with pytest.raises(ValidationError):
        SOSIncident(
            id="sos_bad_lat",
            lat=95.0,
            lng=80.27,
            raw_text="help",
            timestamp=datetime.now(timezone.utc),
            source="citizen",
        )
    with pytest.raises(ValidationError):
        SOSIncident(
            id="sos_bad_lng",
            lat=13.08,
            lng=185.0,
            raw_text="help",
            timestamp=datetime.now(timezone.utc),
            source="citizen",
        )


def test_invalid_status_and_naive_timestamp_rejected() -> None:
    with pytest.raises(ValidationError):
        SOSIncident(
            id="sos_bad_status",
            lat=13.08,
            lng=80.27,
            raw_text="help",
            timestamp=datetime.now(timezone.utc),
            source="citizen",
            status="unknown",  # type: ignore[arg-type]
        )
    with pytest.raises(ValidationError):
        SOSIncident(
            id="sos_naive_ts",
            lat=13.08,
            lng=80.27,
            raw_text="help",
            timestamp=datetime(2026, 12, 2, 4, 0),
            source="citizen",
        )


def test_invalid_demand_and_inventory_rejected() -> None:
    with pytest.raises(ValidationError):
        DemandVector(medical=-1)
    with pytest.raises(ValidationError):
        DepotInventory(food_water=-5)
    with pytest.raises(ValidationError):
        Depot(depot_id="d1", lat=13.0, lng=80.2, inventory=DepotInventory(rescue=-1))


def test_valid_zone_and_dispatch_decision() -> None:
    zone_id = h3.latlng_to_cell(13.0827, 80.2707, 8)
    zone = ZoneState(
        zone_id=zone_id,
        center_lat=13.0827,
        center_lng=80.2707,
        urgency_score=82.5,
        demand_vector=DemandVector(medical=2, food_water=4, rescue=1, shelter=0),
        unfulfilled_time_mins=12.0,
        incident_count=3,
    )
    decision = DispatchDecision(
        allocation_id="alloc_0001",
        vehicle_id="veh_01",
        from_depot="depot_01",
        to_zone=zone.zone_id,
        payload=DemandVector(medical=2, food_water=4, rescue=1, shelter=0),
        route_coords=[Coordinate(lat=13.085, lng=80.26), Coordinate(lat=13.0827, lng=80.2707)],
        eta_sec=420.0,
        explanation_tags=["phase_0_greedy_mock"],
    )
    assert decision.model_dump(mode="json")["to_zone"] == zone_id


def test_vehicle_and_road_segment_constraints() -> None:
    with pytest.raises(ValidationError):
        Vehicle(
            vehicle_id="v1",
            depot_id="d1",
            lat=13.0,
            lng=80.2,
            capacity=0,
            status="idle",
        )
    with pytest.raises(ValidationError):
        RoadSegment(
            edge_id="e1",
            u="n1",
            v="n2",
            base_travel_time_sec=0.0,
            status="open",
            risk_multiplier=1.0,
        )
