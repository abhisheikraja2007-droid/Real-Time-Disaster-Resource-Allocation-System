import type { FC } from "react";
import type { AssignmentLock, CalibrationSuggestion, OverrideAuditRecord } from "../../types/contracts";

interface OverrideHistoryPanelProps {
  overrides: OverrideAuditRecord[];
  locks: AssignmentLock[];
  suggestions: CalibrationSuggestion[];
  onReleaseLock: (lockId: string) => void;
}

export const OverrideHistoryPanel: FC<OverrideHistoryPanelProps> = ({
  overrides,
  locks,
  suggestions,
  onReleaseLock,
}) => {
  return (
    <div style={{ marginTop: 14 }}>
      {locks.length > 0 && (
        <div style={{ marginBottom: 12 }}>
          <h3 style={{ fontSize: 13, color: "#06B6D4", margin: "0 0 6px" }}>
            Active Manual Locks ({locks.length})
          </h3>
          {locks.map((lk) => (
            <div
              key={lk.lock_id}
              style={{
                background: "#0B0F17",
                border: "1px solid #06B6D4",
                borderRadius: 6,
                padding: 8,
                marginBottom: 6,
                fontSize: 11,
              }}
            >
              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                <strong style={{ color: "#06B6D4" }}>MANUALLY LOCKED: {lk.vehicle_id || lk.entity_id}</strong>
                <button
                  onClick={() => onReleaseLock(lk.lock_id)}
                  style={{ background: "#1E293B", color: "#F8FAFC", border: "1px solid #334155", borderRadius: 4, padding: "2px 6px", fontSize: 10, cursor: "pointer" }}
                >
                  Release
                </button>
              </div>
              <div style={{ color: "#94A3B8" }}>Zone: {lk.zone_id || "N/A"} | Reason: {lk.lock_reason}</div>
            </div>
          ))}
        </div>
      )}

      {overrides.length > 0 && (
        <div style={{ marginBottom: 12 }}>
          <h3 style={{ fontSize: 13, color: "#EAB308", margin: "0 0 6px" }}>
            Override Audit Log ({overrides.length})
          </h3>
          {overrides.slice(0, 6).map((ov) => (
            <div
              key={ov.override_id}
              style={{
                background: "#0B0F17",
                border: "1px solid #1E293B",
                borderRadius: 6,
                padding: 8,
                marginBottom: 6,
                fontSize: 11,
              }}
            >
              <div style={{ color: ov.execution_status === "applied" ? "#14B8A6" : "#EF4444", fontWeight: 600 }}>
                {ov.action_type} ({ov.execution_status})
              </div>
              <div style={{ color: "#94A3B8" }}>
                Entity: {ov.entity_id} | By: {ov.operator_id}
              </div>
            </div>
          ))}
        </div>
      )}

      {suggestions.length > 0 && (
        <div>
          <h3 style={{ fontSize: 13, color: "#14B8A6", margin: "0 0 6px" }}>
            Calibration Proposals (Approval Required)
          </h3>
          {suggestions.slice(0, 3).map((s) => (
            <div
              key={s.parameter}
              style={{
                background: "#0B0F17",
                border: "1px solid #1E293B",
                borderRadius: 6,
                padding: 8,
                marginBottom: 6,
                fontSize: 11,
              }}
            >
              <div style={{ color: "#14B8A6", fontWeight: 600 }}>
                {s.parameter} ({s.confidence})
              </div>
              <div style={{ color: "#94A3B8" }}>
                Overrides: {s.override_count}/{s.total_relevant_decisions} ({Math.round(s.override_rate * 100)}%)
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
};
