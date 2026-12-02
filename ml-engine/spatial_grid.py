from collections import defaultdict
from datetime import datetime, timezone
import re
import h3

from config import settings
from schemas import DemandVector, SOSIncident, ZoneState

_MEDICAL_RE = re.compile(r"\b(medic|ambulance|injur|blood|doctor|hospital|bleed|heart|hurt|casualt)\w*", re.I)
_FOOD_WATER_RE = re.compile(r"\b(food|water|hungry|thirst|ration|drink|milk|starv)\w*", re.I)
_RESCUE_RE = re.compile(r"\b(trap|trapped|stuck|flood|water\s*ris|collapse|collasp|rubble|rescue|boat|drown|missing)\w*", re.I)
_SHELTER_RE = re.compile(r"\b(shelter|homeless|evacuat|camp|roof|bed|displac)\w*", re.I)
_URGENT_RE = re.compile(r"\b(urgent|urgently|plz|please|help+|asap|critical|emergency|sos|immediately)\b", re.I)


def validate_coordinates(lat: float, lng: float) -> None:
    if not (-90.0 <= lat <= 90.0):
        raise ValueError(f"Latitude {lat} out of bounds [-90, 90]")
    if not (-180.0 <= lng <= 180.0):
        raise ValueError(f"Longitude {lng} out of bounds [-180, 180]")


def latlng_to_h3(lat: float, lng: float, resolution: int | None = None) -> str:
    validate_coordinates(lat, lng)
    res = resolution if resolution is not None else settings.h3_resolution
    return h3.latlng_to_cell(lat, lng, res)


def h3_to_center(zone_id: str) -> tuple[float, float]:
    if not h3.is_valid_cell(zone_id):
        raise ValueError(f"Invalid H3 cell index: {zone_id}")
    lat, lng = h3.cell_to_latlng(zone_id)
    return float(lat), float(lng)


def classify_incident_demand(raw_text: str) -> DemandVector:
    medical = 2 if _MEDICAL_RE.search(raw_text) else 0
    food_water = 3 if _FOOD_WATER_RE.search(raw_text) else 0
    rescue = 2 if _RESCUE_RE.search(raw_text) else 0
    shelter = 2 if _SHELTER_RE.search(raw_text) else 0
    if medical + food_water + rescue + shelter == 0:
        rescue = 1
        food_water = 1
    return DemandVector(
        medical=medical,
        food_water=food_water,
        rescue=rescue,
        shelter=shelter,
    )


def map_incidents_to_zones(
    incidents: list[SOSIncident],
    resolution: int | None = None,
) -> dict[str, list[SOSIncident]]:
    grouped: dict[str, list[SOSIncident]] = defaultdict(list)
    for incident in incidents:
        cell = latlng_to_h3(incident.lat, incident.lng, resolution=resolution)
        grouped[cell].append(incident)
    return dict(grouped)


def aggregate_zone_demand(
    incidents: list[SOSIncident],
    reference_time: datetime | None = None,
    resolution: int | None = None,
) -> list[ZoneState]:
    if not incidents:
        return []

    ref_time = reference_time or datetime.now(timezone.utc)
    grouped = map_incidents_to_zones(incidents, resolution=resolution)
    zones: list[ZoneState] = []

    for zone_id, zone_incidents in grouped.items():
        center_lat, center_lng = h3_to_center(zone_id)
        med = fw = res = sh = 0
        urgent_hits = 0
        max_wait_mins = 0.0

        for inc in zone_incidents:
            if inc.duplicate_of is not None:
                continue
            dv = classify_incident_demand(inc.raw_text)
            med += dv.medical
            fw += dv.food_water
            res += dv.rescue
            sh += dv.shelter
            if _URGENT_RE.search(inc.raw_text):
                urgent_hits += 1
            if inc.status in ("received", "verified"):
                wait_mins = max(0.0, (ref_time - inc.timestamp).total_seconds() / 60.0)
                if wait_mins > max_wait_mins:
                    max_wait_mins = wait_mins

        unique_count = sum(1 for i in zone_incidents if i.duplicate_of is None)
        raw_urgency = min(
            100.0,
            18.0 * unique_count + 8.0 * urgent_hits + 2.5 * (med + res) + 0.5 * max_wait_mins,
        )
        zones.append(
            ZoneState(
                zone_id=zone_id,
                center_lat=round(center_lat, 6),
                center_lng=round(center_lng, 6),
                urgency_score=round(raw_urgency, 2),
                demand_vector=DemandVector(
                    medical=med,
                    food_water=fw,
                    rescue=res,
                    shelter=sh,
                ),
                unfulfilled_time_mins=round(max_wait_mins, 2),
                incident_count=len(zone_incidents),
            )
        )

    zones.sort(key=lambda z: z.urgency_score, reverse=True)
    return zones


def generate_zone_summary(zones: list[ZoneState]) -> dict[str, object]:
    if not zones:
        return {
            "total_zones": 0,
            "total_incidents": 0,
            "avg_urgency": 0.0,
            "max_urgency": 0.0,
            "total_demand": DemandVector().model_dump(),
        }

    total_med = sum(z.demand_vector.medical for z in zones)
    total_fw = sum(z.demand_vector.food_water for z in zones)
    total_res = sum(z.demand_vector.rescue for z in zones)
    total_sh = sum(z.demand_vector.shelter for z in zones)
    return {
        "total_zones": len(zones),
        "total_incidents": sum(z.incident_count for z in zones),
        "avg_urgency": round(sum(z.urgency_score for z in zones) / len(zones), 2),
        "max_urgency": max(z.urgency_score for z in zones),
        "total_demand": {
            "medical": total_med,
            "food_water": total_fw,
            "rescue": total_res,
            "shelter": total_sh,
        },
    }
