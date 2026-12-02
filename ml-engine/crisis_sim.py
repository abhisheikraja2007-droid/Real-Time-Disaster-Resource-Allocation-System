from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import random
from typing import Any

import networkx as nx

from config import settings
from road_graph import build_synthetic_road_graph, load_or_create_road_graph
from schemas import Depot, DepotInventory, SOSIncident, Shelter, Vehicle

SCHEMA_VERSION = "1.0.0"
BASE_START_TIME = datetime(2026, 12, 2, 4, 0, 0, tzinfo=timezone.utc)

URBAN_CLUSTERS = [
    (13.0827, 80.2707, "Central Chennai"),
    (13.0418, 80.2341, "T. Nagar"),
    (13.1143, 80.2898, "North Harbour"),
    (13.0068, 80.2574, "Adyar Basin"),
]

REMOTE_CLUSTERS = [
    (12.9900, 80.1750, "Outer West Corridor"),
    (13.1650, 80.1800, "North-West Periurban"),
]

SOS_TEMPLATES: list[tuple[str, list[str]]] = [
    ("medical", [
        "Need medical help urgently.",
        "plz send ambulance fast injured person bleeding",
        "elderly patient heart trouble need doctor asap",
        "multiple casualties near junction need medical kit",
    ]),
    ("rescue", [
        "people trapped in water",
        "3 ppl stuck near bridge help",
        "building collasped 4 people under rubble",
        "urgent helpppp water rising fast trapped on roof",
    ]),
    ("food_water", [
        "need food and water for 25 people",
        "no drinking water since morning plz send rations",
        "infants need milk and clean water urgently",
        "stranded family starving need food packets",
    ]),
    ("shelter", [
        "house flooded need shelter evacuation",
        "20 displaced residents need emergency shelter beds",
        "roof blown off seeking safe shelter camp",
        "evacuate our street water entered ground floor",
    ]),
]

SPIKE_TEMPLATES: list[str] = [
    "CRITICAL embankment breach! 15 ppl trapped in water urgent helpppp",
    "building collasped near Adyar bridge need rescue and ambulance NOW",
    "flash flood surge! people trapped on terrace plz send boat and medical",
    "SOS!! 30 people stranded without food water or shelter urgent!!",
]


def _clamp(val: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, val))


def generate_baseline_infrastructure(rng: random.Random) -> dict[str, Any]:
    depot_coords = [
        ("depot_01", 13.0850, 80.2600),
        ("depot_02", 13.0350, 80.2300),
        ("depot_03", 13.1300, 80.2800),
        ("depot_04", 13.0100, 80.1900),
    ]
    depots = [
        Depot(
            depot_id=did,
            lat=lat,
            lng=lng,
            inventory=DepotInventory(
                medical=rng.randint(35, 60),
                food_water=rng.randint(80, 140),
                rescue=rng.randint(25, 45),
            ),
        ).model_dump(mode="json")
        for did, lat, lng in depot_coords
    ]

    vehicles: list[dict[str, Any]] = []
    veh_idx = 1
    for did, lat, lng in depot_coords:
        for _ in range(3):
            vehicles.append(
                Vehicle(
                    vehicle_id=f"veh_{veh_idx:02d}",
                    depot_id=did,
                    lat=round(lat + rng.uniform(-0.002, 0.002), 6),
                    lng=round(lng + rng.uniform(-0.002, 0.002), 6),
                    capacity=rng.choice([12, 16, 20]),
                    status="idle",
                    assigned_route=[],
                ).model_dump(mode="json")
            )
            veh_idx += 1

    shelter_specs = [
        ("shelter_01", 13.0720, 80.2450, 180, 45),
        ("shelter_02", 13.0220, 80.2480, 150, 60),
        ("shelter_03", 13.1200, 80.2200, 120, 20),
    ]
    shelters = [
        Shelter(
            shelter_id=sid,
            lat=lat,
            lng=lng,
            total_bed_capacity=cap,
            occupied_beds=occ,
            available_beds=cap - occ,
            operational_status="open",
        ).model_dump(mode="json")
        for sid, lat, lng, cap, occ in shelter_specs
    ]

    return {"depots": depots, "vehicles": vehicles, "shelters": shelters}


def generate_road_disruptions(graph: nx.DiGraph, rng: random.Random) -> list[dict[str, Any]]:
    edges = list(graph.edges(data=True))
    chosen = rng.sample(edges, k=3)
    specs = [
        ("road_event_001", 12, "road_closure", "high", "blocked", "Waterlogging submerged arterial road"),
        ("road_event_002", 24, "road_closure", "critical", "blocked", "Bridge structural damage halted traffic"),
        ("road_event_003", 38, "weather_disruption", "medium", "degraded", "Heavy squall reduced visibility and lane speed"),
    ]
    events: list[dict[str, Any]] = []
    for (u, v, data), (eid, tick_min, etype, sev, status, impact) in zip(chosen, specs):
        ts = (BASE_START_TIME + timedelta(minutes=tick_min)).isoformat()
        events.append(
            {
                "event_id": eid,
                "tick": tick_min,
                "timestamp": ts,
                "edge_id": str(data["edge_id"]),
                "u": str(u),
                "v": str(v),
                "event_type": etype,
                "severity": sev,
                "status": status,
                "affected_area": f"Corridor {u} -> {v}",
                "operational_impact": impact,
            }
        )
    return events


def generate_scenario(
    seed: int = 42,
    duration_minutes: int = 60,
    graph: nx.DiGraph | None = None,
) -> dict[str, Any]:
    rng = random.Random(seed)
    road_graph = graph if graph is not None else build_synthetic_road_graph()
    baseline = generate_baseline_infrastructure(rng)
    road_events = generate_road_disruptions(road_graph, rng)

    spike_tick = 25
    spike_event = {
        "event_id": "severity_spike_025",
        "tick": spike_tick,
        "timestamp": (BASE_START_TIME + timedelta(minutes=spike_tick)).isoformat(),
        "event_type": "severity_spike",
        "severity": "critical",
        "affected_area": "Adyar Basin & Central Chennai",
        "operational_impact": "Embankment breach causing surge in trapped-civilian and medical SOS reports",
    }

    all_incidents: list[dict[str, Any]] = []
    timeline: list[dict[str, Any]] = []
    inc_counter = 1

    road_events_by_tick: dict[int, list[dict[str, Any]]] = {}
    for re_ev in road_events:
        road_events_by_tick.setdefault(re_ev["tick"], []).append(re_ev)

    for tick in range(duration_minutes):
        tick_time = BASE_START_TIME + timedelta(minutes=tick)
        spike_active = 25 <= tick <= 34
        if tick == 25:
            count = 7
        elif spike_active:
            count = 3
        elif tick % 3 == 0:
            count = 2
        else:
            count = 1

        tick_incidents: list[dict[str, Any]] = []
        for idx in range(count):
            is_remote = (tick % 7 == 0 and idx == 0) and not spike_active
            if spike_active and idx < 4:
                clat, clng, _ = URBAN_CLUSTERS[3]
                spread = 0.008
            elif is_remote:
                clat, clng, _ = rng.choice(REMOTE_CLUSTERS)
                spread = 0.006
            else:
                clat, clng, _ = rng.choice(URBAN_CLUSTERS)
                spread = 0.014

            lat = round(_clamp(clat + rng.uniform(-spread, spread), settings.geo_min_lat, settings.geo_max_lat), 6)
            lng = round(_clamp(clng + rng.uniform(-spread, spread), settings.geo_min_lng, settings.geo_max_lng), 6)

            duplicate_of = None
            related_id = None
            if all_incidents and rng.random() < 0.18:
                target = rng.choice(all_incidents[-min(8, len(all_incidents)):])
                lat = target["lat"]
                lng = target["lng"]
                if rng.random() < 0.55:
                    raw_text = target["raw_text"]
                    duplicate_of = target["id"]
                else:
                    _, variants = rng.choice(SOS_TEMPLATES)
                    raw_text = rng.choice(variants)
                    related_id = target["id"]
            elif spike_active and idx < 2:
                raw_text = rng.choice(SPIKE_TEMPLATES)
            else:
                _, variants = rng.choice(SOS_TEMPLATES)
                raw_text = rng.choice(variants)

            source_roll = rng.random()
            source = "citizen" if source_roll < 0.72 else ("sensor" if source_roll < 0.88 else "responder")

            inc_time = tick_time + timedelta(seconds=rng.randint(0, 55))
            inc = SOSIncident(
                id=f"sos_{inc_counter:04d}",
                lat=lat,
                lng=lng,
                raw_text=raw_text,
                timestamp=inc_time,
                source=source,
                status="received",
                duplicate_of=duplicate_of,
                related_incident_id=related_id,
            ).model_dump(mode="json")
            inc_counter += 1
            all_incidents.append(inc)
            tick_incidents.append(inc)

        tick_road_events = road_events_by_tick.get(tick, [])
        timeline.append(
            {
                "tick": tick,
                "timestamp": tick_time.isoformat(),
                "spike_active": spike_active,
                "zone_pressure_multiplier": 2.2 if tick == 25 else (1.5 if spike_active else 1.0),
                "new_incidents": tick_incidents,
                "road_events": tick_road_events,
                "special_events": [spike_event] if tick == 25 else [],
            }
        )

    scenario = {
        "schema_version": SCHEMA_VERSION,
        "scenario_id": "sim_scenario_01",
        "seed": seed,
        "duration_minutes": duration_minutes,
        "tick_interval_seconds": 60,
        "geographic_bounds": {
            "region": "Chennai Urban & Peri-Urban",
            "center_lat": settings.geo_center_lat,
            "center_lng": settings.geo_center_lng,
            "min_lat": settings.geo_min_lat,
            "max_lat": settings.geo_max_lat,
            "min_lng": settings.geo_min_lng,
            "max_lng": settings.geo_max_lng,
        },
        "baseline": baseline,
        "events": road_events + [spike_event],
        "incidents": all_incidents,
        "timeline": timeline,
    }
    validate_scenario(scenario, road_graph)
    return scenario


def validate_scenario(scenario: dict[str, Any], graph: nx.DiGraph | None = None) -> None:
    if scenario.get("duration_minutes") != 60 or len(scenario.get("timeline", [])) != 60:
        raise ValueError("Scenario must have exactly 60 minutes and 60 timeline ticks")

    baseline = scenario["baseline"]
    depots = baseline["depots"]
    vehicles = baseline["vehicles"]
    shelters = baseline["shelters"]

    if not (3 <= len(depots) <= 5):
        raise ValueError(f"Expected 3-5 depots, got {len(depots)}")
    if not (10 <= len(vehicles) <= 15):
        raise ValueError(f"Expected 10-15 vehicles, got {len(vehicles)}")
    if not (2 <= len(shelters) <= 3):
        raise ValueError(f"Expected 2-3 shelters, got {len(shelters)}")

    depot_ids = {d["depot_id"] for d in depots}
    for v in vehicles:
        if v["depot_id"] not in depot_ids:
            raise ValueError(f"Vehicle {v['vehicle_id']} references unknown depot {v['depot_id']}")

    incidents = scenario["incidents"]
    if len(incidents) < 100:
        raise ValueError(f"Expected at least 100 SOS incidents, got {len(incidents)}")

    bounds = scenario["geographic_bounds"]
    inc_ids = set()
    for inc in incidents:
        SOSIncident.model_validate(inc)
        inc_ids.add(inc["id"])
        if not (bounds["min_lat"] <= inc["lat"] <= bounds["max_lat"]):
            raise ValueError(f"Incident {inc['id']} lat out of bounds")
        if not (bounds["min_lng"] <= inc["lng"] <= bounds["max_lng"]):
            raise ValueError(f"Incident {inc['id']} lng out of bounds")

    for inc in incidents:
        if inc.get("duplicate_of") and inc["duplicate_of"] not in inc_ids:
            raise ValueError(f"Incident {inc['id']} duplicate_of unknown ID")
        if inc.get("related_incident_id") and inc["related_incident_id"] not in inc_ids:
            raise ValueError(f"Incident {inc['id']} related_incident_id unknown ID")

    road_events = [e for e in scenario["events"] if e.get("event_type") != "severity_spike"]
    if not (2 <= len(road_events) <= 3):
        raise ValueError(f"Expected 2-3 road events, got {len(road_events)}")

    if graph is not None:
        valid_edges = {str(d["edge_id"]) for _, _, d in graph.edges(data=True)}
        for re_ev in road_events:
            if re_ev["edge_id"] not in valid_edges:
                raise ValueError(f"Road event {re_ev['event_id']} references unknown edge {re_ev['edge_id']}")

    spike_tick = scenario["timeline"][25]
    if not spike_tick.get("spike_active") or not spike_tick.get("special_events"):
        raise ValueError("Severity spike must occur at t = 25 minutes")


def save_scenario(scenario: dict[str, Any], path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as f:
        json.dump(scenario, f, indent=2, sort_keys=False)


def generate_and_save_default_artifacts() -> tuple[Path, Path]:
    graph_path = settings.resolved_road_graph_path
    scenario_path = settings.resolved_scenario_path
    graph = load_or_create_road_graph(graph_path)
    scenario = generate_scenario(seed=settings.simulation_seed, graph=graph)
    save_scenario(scenario, scenario_path)
    return graph_path, scenario_path


if __name__ == "__main__":
    gp, sp = generate_and_save_default_artifacts()
    print(f"Generated road graph: {gp}")
    print(f"Generated scenario:   {sp}")
