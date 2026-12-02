from dataclasses import dataclass
from typing import Any, Optional

from schemas import CoordinatorOverrideRequest

AUTHORIZED_ROLES = {"coordinator", "commander", "admin"}


@dataclass
class ValidationOutcome:
    valid: bool
    reason: Optional[str] = None


def validate_override_request(
    req: CoordinatorOverrideRequest,
    operator_role: str = "coordinator",
    current_plan_version: Optional[str] = None,
    available_vehicles: Optional[dict[str, dict[str, Any]]] = None,
    available_zones: Optional[dict[str, dict[str, Any]]] = None,
    edge_exists: bool = True,
) -> ValidationOutcome:
    if operator_role.lower() not in AUTHORIZED_ROLES:
        return ValidationOutcome(False, f"Unauthorized role '{operator_role}' for coordinator override")

    if not req.operator_id or not req.operator_id.strip():
        return ValidationOutcome(False, "Missing authenticated operator_id")

    if current_plan_version and req.plan_version != current_plan_version and req.plan_version != "latest":
        return ValidationOutcome(
            False,
            f"Stale plan_version '{req.plan_version}' (current is '{current_plan_version}')",
        )

    choice = req.coordinator_choice

    if req.action_type == "reprioritize_zone":
        prio = choice.get("coordinator_priority")
        if not isinstance(prio, (int, float)) or not (0.0 <= float(prio) <= 100.0):
            return ValidationOutcome(False, "coordinator_priority must be a number in [0, 100]")
        if available_zones is not None and req.entity_id not in available_zones:
            return ValidationOutcome(False, f"Unknown zone_id '{req.entity_id}'")

    elif req.action_type in ("reassign_vehicle", "force_dispatch"):
        veh_id = str(choice.get("vehicle_id") or req.entity_id)
        zone_id = str(choice.get("to_zone") or choice.get("zone_id") or "")
        if not zone_id:
            return ValidationOutcome(False, "Target zone_id/to_zone is required")
        if available_vehicles is not None:
            veh = available_vehicles.get(veh_id)
            if veh is None:
                return ValidationOutcome(False, f"Vehicle '{veh_id}' not found")
            if veh.get("status") == "unavailable" and not req.emergency_constraint_bypass:
                return ValidationOutcome(False, f"Vehicle '{veh_id}' is unavailable")
            payload_units = int(choice.get("payload_units", 0))
            cap = int(veh.get("capacity", 0))
            if payload_units > cap and not req.emergency_constraint_bypass:
                return ValidationOutcome(
                    False,
                    f"Requested payload {payload_units} exceeds vehicle capacity {cap}",
                )
        if req.emergency_constraint_bypass and not (req.bypass_justification and req.bypass_justification.strip()):
            return ValidationOutcome(False, "emergency_constraint_bypass requires bypass_justification")

    elif req.action_type == "reject_preposition":
        if not (choice.get("recommendation_id") or req.entity_id):
            return ValidationOutcome(False, "recommendation_id is required")

    elif req.action_type == "verify_or_clear_roadblock":
        new_status = choice.get("status")
        if new_status not in ("open", "degraded", "blocked"):
            return ValidationOutcome(False, "Roadblock verification status must be open, degraded, or blocked")
        if not edge_exists:
            return ValidationOutcome(False, f"Road edge '{req.entity_id}' not found in graph")

    return ValidationOutcome(True, None)
