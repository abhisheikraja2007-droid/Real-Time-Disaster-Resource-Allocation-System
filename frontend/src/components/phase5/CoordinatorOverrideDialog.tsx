import { useEffect, useState, type FC } from "react";
import type {
  CoordinatorOverrideRequest,
  OverrideActionType,
  Vehicle,
  ZoneState,
} from "../../types/contracts";

interface CoordinatorOverrideDialogProps {
  open: boolean;
  planVersion: string;
  zones: ZoneState[];
  vehicles: Vehicle[];
  defaultVehicleId?: string;
  defaultZoneId?: string;
  onClose: () => void;
  onSubmit: (req: CoordinatorOverrideRequest) => Promise<void>;
}

export const CoordinatorOverrideDialog: FC<CoordinatorOverrideDialogProps> = ({
  open,
  planVersion,
  zones = [],
  vehicles = [],
  defaultVehicleId,
  defaultZoneId,
  onClose,
  onSubmit,
}) => {
  const [actionType, setActionType] = useState<OverrideActionType>(
    defaultVehicleId ? "reassign_vehicle" : "reprioritize_zone"
  );
  const [entityId, setEntityId] = useState<string>(defaultZoneId || zones?.[0]?.zone_id || "");
  const [priority, setPriority] = useState<string>("90");
  const [vehicleId, setVehicleId] = useState<string>(defaultVehicleId || vehicles?.[0]?.vehicle_id || "veh_01");
  const [targetZone, setTargetZone] = useState<string>(defaultZoneId || zones?.[0]?.zone_id || "");
  const [roadStatus, setRoadStatus] = useState<"open" | "degraded" | "blocked">("blocked");
  const [reasonCategory, setReasonCategory] = useState<string>("field_intelligence");
  const [notes, setNotes] = useState<string>("");
  const [confirmed, setConfirmed] = useState<boolean>(false);
  const [submitting, setSubmitting] = useState<boolean>(false);

  useEffect(() => {
    if (defaultVehicleId) {
      setActionType("reassign_vehicle");
      setVehicleId(defaultVehicleId);
      setEntityId(defaultVehicleId);
    }
    if (defaultZoneId) {
      setTargetZone(defaultZoneId);
      if (!defaultVehicleId) setEntityId(defaultZoneId);
    } else if (zones?.[0]?.zone_id && !entityId) {
      setEntityId(zones[0].zone_id);
      setTargetZone(zones[0].zone_id);
    }
    if (vehicles?.[0]?.vehicle_id && !vehicleId) {
      setVehicleId(vehicles[0].vehicle_id);
    }
  }, [defaultVehicleId, defaultZoneId, zones, vehicles, open]);

  if (!open) return null;

  const entityTypeMap: Record<OverrideActionType, CoordinatorOverrideRequest["entity_type"]> = {
    reprioritize_zone: "zone",
    reassign_vehicle: "vehicle",
    force_dispatch: "vehicle",
    reject_preposition: "preposition",
    verify_or_clear_roadblock: "road_segment",
  };

  const effectiveEntityId =
    actionType === "reassign_vehicle" || actionType === "force_dispatch"
      ? vehicleId
      : entityId;

  const handleConfirm = async () => {
    if (!effectiveEntityId.trim() || !confirmed) return;
    setSubmitting(true);
    try {
      const choice: Record<string, unknown> = {};
      if (actionType === "reprioritize_zone") {
        choice.coordinator_priority = Number(priority);
      } else if (actionType === "reassign_vehicle" || actionType === "force_dispatch") {
        choice.vehicle_id = vehicleId;
        choice.to_zone = targetZone;
      } else if (actionType === "reject_preposition") {
        choice.recommendation_id = entityId;
      } else if (actionType === "verify_or_clear_roadblock") {
        choice.status = roadStatus;
      }
      const id = `ovr_${Date.now()}_${Math.random().toString(36).slice(2, 6)}`;
      await onSubmit({
        override_id: id,
        action_type: actionType,
        plan_version: planVersion || "latest",
        entity_id: effectiveEntityId.trim(),
        entity_type: entityTypeMap[actionType],
        coordinator_choice: choice,
        reason_category: reasonCategory,
        operator_notes: notes || undefined,
        idempotency_key: id,
        operator_id: "coord_01",
      });
      setConfirmed(false);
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
        background: "rgba(11, 15, 23, 0.82)",
        display: "flex",
        alignItems: "center",
        justifyContent: "center",
        zIndex: 2500,
      }}
    >
      <div
        style={{
          background: "#111827",
          border: "1px solid #06B6D4",
          borderRadius: 10,
          padding: 18,
          width: 440,
          maxWidth: "94vw",
          color: "#F8FAFC",
          fontSize: 12,
        }}
      >
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
          <strong style={{ color: "#06B6D4", fontSize: 14 }}>Coordinator Override Control</strong>
          <span style={{ fontSize: 11, color: "#94A3B8" }}>Plan: {planVersion || "latest"}</span>
        </div>

        <div style={{ marginTop: 10 }}>
          <label style={{ display: "block", color: "#94A3B8", marginBottom: 4 }}>Action Type</label>
          <select
            value={actionType}
            onChange={(e) => setActionType(e.target.value as OverrideActionType)}
            style={{ width: "100%", padding: 6, background: "#0B0F17", color: "#F8FAFC", border: "1px solid #334155", borderRadius: 4 }}
          >
            <option value="reprioritize_zone">Reprioritize Zone</option>
            <option value="reassign_vehicle">Reassign Vehicle (Locks Assignment)</option>
            <option value="force_dispatch">Force Dispatch (Safety-Validated)</option>
            <option value="reject_preposition">Reject Pre-Position</option>
            <option value="verify_or_clear_roadblock">Verify / Clear Roadblock</option>
          </select>
        </div>

        {actionType === "reprioritize_zone" && (
          <>
            <div style={{ marginTop: 8 }}>
              <label style={{ display: "block", color: "#94A3B8", marginBottom: 4 }}>Target Zone</label>
              {zones.length > 0 ? (
                <select
                  value={entityId}
                  onChange={(e) => setEntityId(e.target.value)}
                  style={{ width: "100%", padding: 6, background: "#0B0F17", color: "#F8FAFC", border: "1px solid #334155", borderRadius: 4 }}
                >
                  {zones.map((z) => (
                    <option key={z.zone_id} value={z.zone_id}>
                      {z.zone_id} (Urgency: {z.urgency_score.toFixed(1)})
                    </option>
                  ))}
                </select>
              ) : (
                <input
                  value={entityId}
                  onChange={(e) => setEntityId(e.target.value)}
                  placeholder="H3 Zone ID"
                  style={{ width: "100%", padding: 6, background: "#0B0F17", color: "#F8FAFC", border: "1px solid #334155" }}
                />
              )}
            </div>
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
          </>
        )}

        {(actionType === "reassign_vehicle" || actionType === "force_dispatch") && (
          <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 8, marginTop: 8 }}>
            <div>
              <label style={{ display: "block", color: "#94A3B8", marginBottom: 4 }}>Vehicle</label>
              {vehicles.length > 0 ? (
                <select
                  value={vehicleId}
                  onChange={(e) => setVehicleId(e.target.value)}
                  style={{ width: "100%", padding: 6, background: "#0B0F17", color: "#F8FAFC", border: "1px solid #334155" }}
                >
                  {vehicles.map((v) => (
                    <option key={v.vehicle_id} value={v.vehicle_id}>
                      {v.vehicle_id} ({v.status}, cap {v.capacity})
                    </option>
                  ))}
                </select>
              ) : (
                <input
                  value={vehicleId}
                  onChange={(e) => setVehicleId(e.target.value)}
                  style={{ width: "100%", padding: 6, background: "#0B0F17", color: "#F8FAFC", border: "1px solid #334155" }}
                />
              )}
            </div>
            <div>
              <label style={{ display: "block", color: "#94A3B8", marginBottom: 4 }}>Destination Zone</label>
              {zones.length > 0 ? (
                <select
                  value={targetZone}
                  onChange={(e) => setTargetZone(e.target.value)}
                  style={{ width: "100%", padding: 6, background: "#0B0F17", color: "#F8FAFC", border: "1px solid #334155" }}
                >
                  {zones.map((z) => (
                    <option key={z.zone_id} value={z.zone_id}>
                      {z.zone_id.slice(0, 12)}… ({z.urgency_score.toFixed(0)})
                    </option>
                  ))}
                </select>
              ) : (
                <input
                  value={targetZone}
                  onChange={(e) => setTargetZone(e.target.value)}
                  placeholder="Target Zone H3"
                  style={{ width: "100%", padding: 6, background: "#0B0F17", color: "#F8FAFC", border: "1px solid #334155" }}
                />
              )}
            </div>
          </div>
        )}

        {(actionType === "reject_preposition" || actionType === "verify_or_clear_roadblock") && (
          <div style={{ marginTop: 8 }}>
            <label style={{ display: "block", color: "#94A3B8", marginBottom: 4 }}>Entity ID</label>
            <input
              value={entityId}
              onChange={(e) => setEntityId(e.target.value)}
              placeholder={actionType === "verify_or_clear_roadblock" ? "edge_106" : "prep_0001"}
              style={{ width: "100%", padding: 6, background: "#0B0F17", color: "#F8FAFC", border: "1px solid #334155" }}
            />
          </div>
        )}

        {actionType === "verify_or_clear_roadblock" && (
          <div style={{ marginTop: 8 }}>
            <label style={{ display: "block", color: "#94A3B8", marginBottom: 4 }}>Verified Road Status</label>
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
            placeholder="Operational justification for audit record"
            style={{ width: "100%", padding: 6, background: "#0B0F17", color: "#F8FAFC", border: "1px solid #334155" }}
          />
        </div>

        <label style={{ display: "flex", alignItems: "center", gap: 6, marginTop: 10, color: "#EAB308", cursor: "pointer" }}>
          <input type="checkbox" checked={confirmed} onChange={(e) => setConfirmed(e.target.checked)} />
          Confirm override preserves safety bounds and creates an immutable audit record.
        </label>

        <div style={{ display: "flex", justifyContent: "flex-end", gap: 8, marginTop: 14 }}>
          <button
            onClick={onClose}
            style={{ background: "#1E293B", color: "#F8FAFC", border: "1px solid #334155", padding: "6px 12px", borderRadius: 4, cursor: "pointer" }}
          >
            Cancel
          </button>
          <button
            onClick={handleConfirm}
            disabled={submitting || !confirmed || !effectiveEntityId.trim()}
            style={{
              background: confirmed ? "#EAB308" : "#334155",
              color: "#0B0F17",
              border: "none",
              padding: "6px 12px",
              borderRadius: 4,
              fontWeight: 600,
              cursor: confirmed ? "pointer" : "not-allowed",
            }}
          >
            {submitting ? "Applying..." : "Apply Override"}
          </button>
        </div>
      </div>
    </div>
  );
};
