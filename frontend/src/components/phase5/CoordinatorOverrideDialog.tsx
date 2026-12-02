import { useState, type FC } from "react";
import type { CoordinatorOverrideRequest, OverrideActionType } from "../../types/contracts";

interface CoordinatorOverrideDialogProps {
  open: boolean;
  planVersion: string;
  defaultEntityId?: string;
  onClose: () => void;
  onSubmit: (req: CoordinatorOverrideRequest) => Promise<void>;
}

export const CoordinatorOverrideDialog: FC<CoordinatorOverrideDialogProps> = ({
  open,
  planVersion,
  defaultEntityId = "",
  onClose,
  onSubmit,
}) => {
  const [actionType, setActionType] = useState<OverrideActionType>("reprioritize_zone");
  const [entityId, setEntityId] = useState<string>(defaultEntityId);
  const [priority, setPriority] = useState<string>("90");
  const [vehicleId, setVehicleId] = useState<string>("veh_01");
  const [targetZone, setTargetZone] = useState<string>("");
  const [roadStatus, setRoadStatus] = useState<"open" | "degraded" | "blocked">("blocked");
  const [reasonCategory, setReasonCategory] = useState<string>("field_intelligence");
  const [notes, setNotes] = useState<string>("");
  const [submitting, setSubmitting] = useState<boolean>(false);

  if (!open) return null;

  const entityTypeMap: Record<OverrideActionType, CoordinatorOverrideRequest["entity_type"]> = {
    reprioritize_zone: "zone",
    reassign_vehicle: "vehicle",
    force_dispatch: "vehicle",
    reject_preposition: "preposition",
    verify_or_clear_roadblock: "road_segment",
  };

  const handleConfirm = async () => {
    if (!entityId.trim()) return;
    if (!window.confirm(`Confirm coordinator override (${actionType}) on ${entityId}?`)) return;
    setSubmitting(true);
    try {
      const choice: Record<string, unknown> = {};
      if (actionType === "reprioritize_zone") {
        choice.coordinator_priority = Number(priority);
      } else if (actionType === "reassign_vehicle" || actionType === "force_dispatch") {
        choice.vehicle_id = vehicleId || entityId;
        choice.to_zone = targetZone || entityId;
      } else if (actionType === "reject_preposition") {
        choice.recommendation_id = entityId;
      } else if (actionType === "verify_or_clear_roadblock") {
        choice.status = roadStatus;
      }
      const id = `ovr_${Date.now()}`;
      await onSubmit({
        override_id: id,
        action_type: actionType,
        plan_version: planVersion || "latest",
        entity_id: entityId.trim(),
        entity_type: entityTypeMap[actionType],
        coordinator_choice: choice,
        reason_category: reasonCategory,
        operator_notes: notes || undefined,
        idempotency_key: id,
        operator_id: "coord_01",
      });
      onClose();
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div
      style={{
        position: "fixed",
        inset: 0,
        background: "rgba(11, 15, 23, 0.8)",
        display: "flex",
        alignItems: "center",
        justifyContent: "center",
        zIndex: 2000,
      }}
    >
      <div
        style={{
          background: "#111827",
          border: "1px solid #06B6D4",
          borderRadius: 8,
          padding: 18,
          width: 400,
          color: "#F8FAFC",
          fontSize: 12,
        }}
      >
        <strong style={{ color: "#06B6D4", fontSize: 14 }}>Coordinator Override Control</strong>
        <div style={{ marginTop: 10 }}>
          <label style={{ display: "block", color: "#94A3B8", marginBottom: 4 }}>Action Type</label>
          <select
            value={actionType}
            onChange={(e) => setActionType(e.target.value as OverrideActionType)}
            style={{ width: "100%", padding: 6, background: "#0B0F17", color: "#F8FAFC", border: "1px solid #334155" }}
          >
            <option value="reprioritize_zone">Reprioritize Zone</option>
            <option value="reassign_vehicle">Reassign Vehicle (Locks Assignment)</option>
            <option value="force_dispatch">Force Dispatch</option>
            <option value="reject_preposition">Reject Pre-Position</option>
            <option value="verify_or_clear_roadblock">Verify / Clear Roadblock</option>
          </select>
        </div>
        <div style={{ marginTop: 8 }}>
          <label style={{ display: "block", color: "#94A3B8", marginBottom: 4 }}>Entity ID (Zone / Vehicle / Edge)</label>
          <input
            value={entityId}
            onChange={(e) => setEntityId(e.target.value)}
            placeholder="e.g. 88618c4f45fffff or edge_106"
            style={{ width: "100%", padding: 6, background: "#0B0F17", color: "#F8FAFC", border: "1px solid #334155" }}
          />
        </div>
        {actionType === "reprioritize_zone" && (
          <div style={{ marginTop: 8 }}>
            <label style={{ display: "block", color: "#94A3B8", marginBottom: 4 }}>New Priority (0-100)</label>
            <input
              type="number"
              min={0}
              max={100}
              value={priority}
              onChange={(e) => setPriority(e.target.value)}
              style={{ width: "100%", padding: 6, background: "#0B0F17", color: "#F8FAFC", border: "1px solid #334155" }}
            />
          </div>
        )}
        {(actionType === "reassign_vehicle" || actionType === "force_dispatch") && (
          <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 8, marginTop: 8 }}>
            <input
              value={vehicleId}
              onChange={(e) => setVehicleId(e.target.value)}
              placeholder="Vehicle ID"
              style={{ padding: 6, background: "#0B0F17", color: "#F8FAFC", border: "1px solid #334155" }}
            />
            <input
              value={targetZone}
              onChange={(e) => setTargetZone(e.target.value)}
              placeholder="Target Zone H3"
              style={{ padding: 6, background: "#0B0F17", color: "#F8FAFC", border: "1px solid #334155" }}
            />
          </div>
        )}
        {actionType === "verify_or_clear_roadblock" && (
          <div style={{ marginTop: 8 }}>
            <select
              value={roadStatus}
              onChange={(e) => setRoadStatus(e.target.value as "open" | "degraded" | "blocked")}
              style={{ width: "100%", padding: 6, background: "#0B0F17", color: "#F8FAFC", border: "1px solid #334155" }}
            >
              <option value="blocked">Blocked</option>
              <option value="degraded">Degraded</option>
              <option value="open">Open (Cleared)</option>
            </select>
          </div>
        )}
        <div style={{ marginTop: 8 }}>
          <label style={{ display: "block", color: "#94A3B8", marginBottom: 4 }}>Reason Category</label>
          <input
            value={reasonCategory}
            onChange={(e) => setReasonCategory(e.target.value)}
            style={{ width: "100%", padding: 6, background: "#0B0F17", color: "#F8FAFC", border: "1px solid #334155" }}
          />
        </div>
        <div style={{ marginTop: 8 }}>
          <label style={{ display: "block", color: "#94A3B8", marginBottom: 4 }}>Operator Notes</label>
          <input
            value={notes}
            onChange={(e) => setNotes(e.target.value)}
            placeholder="Optional operational justification"
            style={{ width: "100%", padding: 6, background: "#0B0F17", color: "#F8FAFC", border: "1px solid #334155" }}
          />
        </div>
        <div style={{ display: "flex", justifyContent: "flex-end", gap: 8, marginTop: 14 }}>
          <button
            onClick={onClose}
            style={{ background: "#1E293B", color: "#F8FAFC", border: "1px solid #334155", padding: "6px 12px", borderRadius: 4, cursor: "pointer" }}
          >
            Cancel
          </button>
          <button
            onClick={handleConfirm}
            disabled={submitting}
            style={{ background: "#EAB308", color: "#0B0F17", border: "none", padding: "6px 12px", borderRadius: 4, fontWeight: 600, cursor: "pointer" }}
          >
            {submitting ? "Applying..." : "Confirm Override"}
          </button>
        </div>
      </div>
    </div>
  );
};
