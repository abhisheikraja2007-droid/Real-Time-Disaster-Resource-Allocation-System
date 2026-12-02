from dataclasses import dataclass
from typing import Any


@dataclass
class ConstraintAuditResult:
    vehicle_capacity_violations: int = 0
    depot_inventory_violations: int = 0
    unreachable_route_violations: int = 0
    duplicate_vehicle_assignments: int = 0
    invalid_locked_assignments: int = 0
    resource_compatibility_violations: int = 0

    @property
    def total_violations(self) -> int:
        return (
            self.vehicle_capacity_violations
            + self.depot_inventory_violations
            + self.unreachable_route_violations
            + self.duplicate_vehicle_assignments
            + self.invalid_locked_assignments
            + self.resource_compatibility_violations
        )

    def to_dict(self) -> dict[str, int]:
        return {
            "vehicle_capacity_violations": self.vehicle_capacity_violations,
            "depot_inventory_violations": self.depot_inventory_violations,
            "unreachable_route_violations": self.unreachable_route_violations,
            "duplicate_vehicle_assignments": self.duplicate_vehicle_assignments,
            "invalid_locked_assignments": self.invalid_locked_assignments,
            "resource_compatibility_violations": self.resource_compatibility_violations,
            "total_violations": self.total_violations,
        }


def audit_tick_decisions(
    decisions: list[Any],
    vehicles_by_id: dict[str, dict[str, Any]],
    depots_by_id: dict[str, dict[str, Any]],
    audit: ConstraintAuditResult,
) -> None:
    vehicle_load: dict[str, int] = {}
    depot_drawn: dict[str, dict[str, int]] = {}

    for dec in decisions:
        vid = dec.vehicle_id
        did = dec.from_depot
        vehicle_load[vid] = vehicle_load.get(vid, 0) + dec.payload.total_units()

        veh = vehicles_by_id.get(vid)
        if veh is not None:
            caps = veh.get("resource_capabilities")
            if caps:
                for res_name in ("medical", "food_water", "rescue", "shelter"):
                    if getattr(dec.payload, res_name, 0) > 0 and res_name not in caps:
                        audit.resource_compatibility_violations += 1

        d_drawn = depot_drawn.setdefault(did, {"medical": 0, "food_water": 0, "rescue": 0})
        d_drawn["medical"] += dec.payload.medical
        d_drawn["food_water"] += dec.payload.food_water
        d_drawn["rescue"] += dec.payload.rescue

        if dec.eta_sec < 0 or (not dec.route_coords and not dec.is_handoff):
            audit.unreachable_route_violations += 1

    for vid, load in vehicle_load.items():
        veh = vehicles_by_id.get(vid)
        if veh is not None and load > int(veh["capacity"]):
            audit.vehicle_capacity_violations += 1

    for did, drawn in depot_drawn.items():
        depot = depots_by_id.get(did)
        if depot is not None:
            inv = depot["inventory"]
            for res_name in ("medical", "food_water", "rescue"):
                if drawn[res_name] > int(inv.get(res_name, 0)):
                    audit.depot_inventory_violations += 1
