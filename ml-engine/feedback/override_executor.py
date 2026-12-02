from datetime import datetime, timedelta, timezone
from typing import Any, Optional
import uuid

from feedback.override_store import OverrideStore
from feedback.override_validator import validate_override_request
from forecasting.prepositioner import RecommendationStore
from optimization.reoptimizer import PlanStore
from schemas import (
    AssignmentLock,
    CoordinatorOverrideRequest,
    OverrideAuditRecord,
    RoadEventRequest,
)
from services.routing_service import DynamicRoutingEngine


class OverrideExecutor:
    def __init__(
        self,
        store: OverrideStore,
        plan_store: PlanStore,
        routing_engine: DynamicRoutingEngine,
        rec_store: Optional[RecommendationStore] = None,
    ) -> None:
        self.store = store
        self.plan_store = plan_store
        self.routing_engine = routing_engine
        self.rec_store = rec_store

    def execute(
        self,
        req: CoordinatorOverrideRequest,
        operator_role: str = "coordinator",
        correlation_id: Optional[str] = None,
        zones_context: Optional[dict[str, dict[str, Any]]] = None,
        vehicles_context: Optional[dict[str, dict[str, Any]]] = None,
    ) -> dict[str, Any]:
        existing = self.store.get_by_idempotency(req.idempotency_key)
        if existing is not None:
            return {
                "success": existing.execution_status == "applied",
                "duplicate": True,
                "audit_record": existing.model_dump(mode="json"),
                "active_locks": [lk.model_dump(mode="json") for lk in self.store.get_active_locks()],
                "reoptimization_triggered": False,
                "plan_version": existing.plan_version,
            }

        edge_exists = True
        if req.action_type == "verify_or_clear_roadblock":
            edge_exists = req.entity_id in self.routing_engine.edge_index

        current_plan = self.plan_store.get()
        current_ver = current_plan.plan_version if current_plan else None
        val = validate_override_request(
            req=req,
            operator_role=operator_role,
            current_plan_version=current_ver,
            available_vehicles=vehicles_context,
            available_zones=zones_context,
            edge_exists=edge_exists,
        )

        now_iso = datetime.now(timezone.utc).isoformat()
        operator_id = req.operator_id or "coordinator_unknown"
        corr_id = correlation_id or f"corr_{uuid.uuid4().hex[:10]}"

        if not val.valid:
            failed_rec = OverrideAuditRecord(
                override_id=req.override_id,
                timestamp_utc=now_iso,
                operator_id=operator_id,
                plan_version=req.plan_version,
                action_type=req.action_type,
                entity_type=req.entity_type,
                entity_id=req.entity_id,
                ai_recommendation={},
                coordinator_choice=req.coordinator_choice,
                reason_category=req.reason_category,
                operator_notes=req.operator_notes,
                validation_result="rejected",
                execution_status="rejected",
                execution_error=val.reason,
                correlation_id=corr_id,
                idempotency_key=req.idempotency_key,
            )
            self.store.append_record(failed_rec)
            return {
                "success": False,
                "duplicate": False,
                "error": val.reason,
                "audit_record": failed_rec.model_dump(mode="json"),
                "active_locks": [lk.model_dump(mode="json") for lk in self.store.get_active_locks()],
                "reoptimization_triggered": False,
                "plan_version": current_ver or req.plan_version,
            }

        affected_vehicles: list[str] = []
        affected_zones: list[str] = []
        prev_state: dict[str, Any] = {}
        new_state: dict[str, Any] = {}
        ai_rec: dict[str, Any] = {}
        reopt_id: Optional[str] = None
        reopt_triggered = False

        try:
            if req.action_type == "reprioritize_zone":
                new_prio = float(req.coordinator_choice["coordinator_priority"])
                affected_zones.append(req.entity_id)
                z_ctx = (zones_context or {}).get(req.entity_id, {})
                prev_urg = z_ctx.get("urgency_score")
                ai_rec = {"ai_urgency_score": prev_urg, "rank": z_ctx.get("rank")}
                prev_state = {"urgency_score": prev_urg}
                new_state = {
                    "ai_urgency_score": prev_urg,
                    "coordinator_priority": new_prio,
                    "effective_operational_priority": new_prio,
                }
                reopt_triggered = bool(req.coordinator_choice.get("trigger_reoptimization", False))

            elif req.action_type in ("reassign_vehicle", "force_dispatch"):
                veh_id = str(req.coordinator_choice.get("vehicle_id") or req.entity_id)
                zone_id = str(req.coordinator_choice.get("to_zone") or req.coordinator_choice.get("zone_id"))
                affected_vehicles.append(veh_id)
                affected_zones.append(zone_id)

                conflict = self.store.find_conflict(vehicle_id=veh_id)
                if conflict is not None:
                    if not req.coordinator_choice.get("supersede_existing_lock", False):
                        raise ValueError(
                            f"Conflict with active lock '{conflict.lock_id}' from override '{conflict.override_id}'. "
                            "Release or pass supersede_existing_lock=true."
                        )
                    self.store.supersede_lock(conflict.lock_id, req.override_id)

                expires_mins = int(req.coordinator_choice.get("lock_expiry_minutes", 120))
                lock = AssignmentLock(
                    lock_id=f"lock_{uuid.uuid4().hex[:10]}",
                    entity_type="vehicle_assignment",
                    entity_id=f"{zone_id}:{veh_id}",
                    vehicle_id=veh_id,
                    zone_id=zone_id,
                    override_id=req.override_id,
                    plan_version=current_ver or req.plan_version,
                    locked_at=datetime.now(timezone.utc),
                    locked_by=operator_id,
                    lock_reason=req.reason_category,
                    expires_at=datetime.now(timezone.utc) + timedelta(minutes=expires_mins),
                    lock_status="active",
                )
                self.store.create_lock(lock)

                if current_plan is not None:
                    node_key = str(req.coordinator_choice.get("node_key") or f"{zone_id}::manual::{veh_id}")
                    self.plan_store.lock_assignment(node_key, veh_id, current_plan.plan_version)

                ai_rec = {"previous_plan_version": current_ver}
                prev_state = {"locked": False}
                new_state = {
                    "vehicle_id": veh_id,
                    "zone_id": zone_id,
                    "lock_id": lock.lock_id,
                    "lock_status": "active",
                }
                reopt_triggered = True
                reopt_id = f"reopt_{uuid.uuid4().hex[:8]}"

            elif req.action_type == "reject_preposition":
                rec_id = str(req.coordinator_choice.get("recommendation_id") or req.entity_id)
                if self.rec_store is not None:
                    updated = self.rec_store.update_status(rec_id, "rejected")
                    if updated is not None:
                        ai_rec = {"recommendation_id": rec_id, "previous_status": updated.get("status", "recommended")}
                prev_state = {"status": "recommended"}
                new_state = {"recommendation_id": rec_id, "status": "rejected"}
                reopt_triggered = False

            elif req.action_type == "verify_or_clear_roadblock":
                status = str(req.coordinator_choice["status"])
                u, v, _ = self.routing_engine.edge_index[req.entity_id]
                mlat, mlng = self.routing_engine._edge_midpoint(u, v)
                prev_gv = self.routing_engine.graph_version
                res = self.routing_engine.apply_spatial_event(
                    event_id=f"hitl_{req.override_id}",
                    event_type="road_cleared" if status == "open" else "road_closure",
                    lat=mlat,
                    lng=mlng,
                    confidence=0.99,
                    source="responder",
                    status=status,
                    edge_id=req.entity_id,
                )
                ai_rec = {"graph_version": prev_gv}
                prev_state = {"edge_id": req.entity_id}
                new_state = {
                    "edge_id": req.entity_id,
                    "status": status,
                    "updated_graph_version": res.get("graph_version", self.routing_engine.graph_version),
                    "expires_at": (datetime.now(timezone.utc) + timedelta(minutes=120)).isoformat(),
                }
                reopt_triggered = bool(res.get("affected_edges"))

            record = OverrideAuditRecord(
                override_id=req.override_id,
                timestamp_utc=now_iso,
                operator_id=operator_id,
                plan_version=current_ver or req.plan_version,
                action_type=req.action_type,
                entity_type=req.entity_type,
                entity_id=req.entity_id,
                ai_recommendation=ai_rec,
                coordinator_choice=req.coordinator_choice,
                reason_category=req.reason_category,
                operator_notes=req.operator_notes,
                affected_vehicle_ids=affected_vehicles,
                affected_zone_ids=affected_zones,
                previous_state=prev_state,
                new_state=new_state,
                validation_result="accepted",
                execution_status="applied",
                reoptimization_id=reopt_id,
                correlation_id=corr_id,
                idempotency_key=req.idempotency_key,
            )
            self.store.append_record(record)
            return {
                "success": True,
                "duplicate": False,
                "audit_record": record.model_dump(mode="json"),
                "active_locks": [lk.model_dump(mode="json") for lk in self.store.get_active_locks()],
                "reoptimization_triggered": reopt_triggered,
                "reoptimization_id": reopt_id,
                "plan_version": current_ver or req.plan_version,
            }
        except Exception as exc:
            failed_rec = OverrideAuditRecord(
                override_id=req.override_id,
                timestamp_utc=now_iso,
                operator_id=operator_id,
                plan_version=current_ver or req.plan_version,
                action_type=req.action_type,
                entity_type=req.entity_type,
                entity_id=req.entity_id,
                ai_recommendation=ai_rec,
                coordinator_choice=req.coordinator_choice,
                reason_category=req.reason_category,
                operator_notes=req.operator_notes,
                affected_vehicle_ids=affected_vehicles,
                affected_zone_ids=affected_zones,
                previous_state=prev_state,
                new_state=new_state,
                validation_result="accepted",
                execution_status="failed",
                execution_error=str(exc),
                correlation_id=corr_id,
                idempotency_key=req.idempotency_key,
            )
            self.store.append_record(failed_rec)
            return {
                "success": False,
                "duplicate": False,
                "error": str(exc),
                "audit_record": failed_rec.model_dump(mode="json"),
                "active_locks": [lk.model_dump(mode="json") for lk in self.store.get_active_locks()],
                "reoptimization_triggered": False,
                "plan_version": current_ver or req.plan_version,
            }
