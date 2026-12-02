import type { FC } from "react";
import type { DepotState } from "../../store/useDisasterStore";
import type {
  AssignmentLock,
  CalibrationSuggestion,
  DecisionExplanation,
  DispatchDecision,
  OverrideAuditRecord,
  PrepositionRecommendation,
  Vehicle,
} from "../../types/contracts";
import { DecisionExplanationPanel } from "./DecisionExplanationPanel";
import { ExplanationBadge } from "./ExplanationBadge";
import { OverrideHistoryPanel } from "./OverrideHistoryPanel";

interface FleetDispatchDrawerProps {
  depots: DepotState[];
  vehicles: Vehicle[];
  decisions: DispatchDecision[];
  prepositions: PrepositionRecommendation[];
  overrides: OverrideAuditRecord[];
  activeLocks: AssignmentLock[];
  calibrationSuggestions: CalibrationSuggestion[];
  selectedExplanation: DecisionExplanation | null;
  onCloseExplanation: () => void;
  onInspectExplanation: (exp: DecisionExplanation) => void;
  onOverrideVehicle: (vehicleId: string, zoneId: string) => void;
  onReleaseLock: (lockId: string) => void;
  onApprovePreposition: (recId: string, approved: boolean) => void;
}

export const FleetDispatchDrawer: FC<FleetDispatchDrawerProps> = ({
  depots,
  vehicles,
  decisions,
  prepositions,
  overrides,
  activeLocks,
  calibrationSuggestions,
  selectedExplanation,
  onCloseExplanation,
  onInspectExplanation,
  onOverrideVehicle,
  onReleaseLock,
  onApprovePreposition,
}) => {
  const lockedVids = new Set(activeLocks.map((l) => l.vehicle_id).filter(Boolean));

  return (
    <aside
      style={{
        position: "absolute",
        top: 68,
        right: 12,
        bottom: 12,
        width: 340,
        zIndex: 1000,
        background: "rgba(17, 24, 39, 0.90)",
        backdropFilter: "blur(10px)",
        border: "1px solid #1E293B",
        borderRadius: 10,
        padding: 12,
        overflowY: "auto",
      }}
    >
      <DecisionExplanationPanel explanation={selectedExplanation} onClose={onCloseExplanation} />

      <div style={{ fontSize: 12, fontWeight: 700, color: "#14B8A6", marginBottom: 6 }}>
        DEPOT INVENTORY ({depots.length})
      </div>
      {depots.map((d) => (
        <div
          key={d.depot_id}
          style={{
            background: "#0B0F17",
            border: "1px solid #1E293B",
            borderRadius: 6,
            padding: 7,
            marginBottom: 6,
            fontSize: 11,
          }}
        >
          <strong style={{ color: "#06B6D4" }}>{d.depot_id}</strong>
          <div style={{ color: "#CBD5E1", marginTop: 2 }}>
            Med: {d.inventory.medical} | Food: {d.inventory.food_water} | Rescue: {d.inventory.rescue}
          </div>
        </div>
      ))}

      <div style={{ fontSize: 12, fontWeight: 700, color: "#06B6D4", margin: "10px 0 6px" }}>
        ACTIVE DISPATCHES ({decisions.length}) & FLEET ({vehicles.length})
      </div>
      {decisions.slice(0, 6).map((d) => {
        const isLocked = d.is_locked || lockedVids.has(d.vehicle_id);
        const exp = d.explanation as DecisionExplanation | undefined;
        return (
          <div
            key={d.allocation_id}
            style={{
              background: "#0B0F17",
              border: `1px solid ${isLocked ? "#EAB308" : "#1E293B"}`,
              borderRadius: 6,
              padding: 8,
              marginBottom: 6,
              fontSize: 11,
            }}
          >
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
              <strong style={{ color: isLocked ? "#EAB308" : "#14B8A6" }}>
                {d.vehicle_id} → {d.to_zone.slice(0, 8)}… {isLocked ? "[LOCKED]" : ""}
              </strong>
              <span style={{ color: "#94A3B8" }}>{Math.round(d.eta_sec / 60)}m</span>
            </div>
            <div style={{ color: "#94A3B8", marginTop: 2 }}>
              From {d.from_depot} | Units: {d.payload.medical + d.payload.food_water + d.payload.rescue}
            </div>
            {exp?.reason_codes && (
              <div style={{ marginTop: 4 }}>
                {exp.reason_codes.slice(0, 2).map((c) => (
                  <ExplanationBadge key={c} code={c} />
                ))}
              </div>
            )}
            <div style={{ display: "flex", gap: 6, marginTop: 5 }}>
              {exp && (
                <button
                  onClick={() => onInspectExplanation(exp)}
                  style={{ background: "#1E293B", color: "#06B6D4", border: "none", padding: "2px 6px", borderRadius: 4, fontSize: 10, cursor: "pointer" }}
                >
                  Why?
                </button>
              )}
              <button
                onClick={() => onOverrideVehicle(d.vehicle_id, d.to_zone)}
                style={{ background: "#1E293B", color: "#EAB308", border: "1px solid #EAB308", padding: "2px 6px", borderRadius: 4, fontSize: 10, cursor: "pointer" }}
              >
                Override Vehicle
              </button>
            </div>
          </div>
        );
      })}

      {prepositions.length > 0 && (
        <div style={{ marginTop: 10 }}>
          <div style={{ fontSize: 12, fontWeight: 700, color: "#A855F7", marginBottom: 6 }}>
            ADVISORY PRE-POSITIONING ({prepositions.length})
          </div>
          {prepositions.map((p) => (
            <div
              key={p.recommendation_id}
              style={{
                background: "#0B0F17",
                border: "1px dashed #A855F7",
                borderRadius: 6,
                padding: 8,
                marginBottom: 6,
                fontSize: 11,
              }}
            >
              <div style={{ color: "#E2E8F0", fontWeight: 600 }}>
                {p.vehicle_id} → {p.target_staging_node_id} ({p.status})
              </div>
              <div style={{ color: "#94A3B8" }}>
                Elev: {p.staging_elevation_m}m | ETA: {Math.round(p.eta_sec)}s
              </div>
              {p.status === "recommended" && (
                <div style={{ display: "flex", gap: 6, marginTop: 5 }}>
                  <button
                    onClick={() => onApprovePreposition(p.recommendation_id, true)}
                    style={{ background: "#14B8A6", color: "#0B0F17", border: "none", padding: "2px 8px", borderRadius: 4, fontSize: 10, fontWeight: 600, cursor: "pointer" }}
                  >
                    Approve
                  </button>
                  <button
                    onClick={() => onApprovePreposition(p.recommendation_id, false)}
                    style={{ background: "#1E293B", color: "#F8FAFC", border: "1px solid #334155", padding: "2px 8px", borderRadius: 4, fontSize: 10, cursor: "pointer" }}
                  >
                    Reject
                  </button>
                </div>
              )}
            </div>
          ))}
        </div>
      )}

      <OverrideHistoryPanel
        overrides={overrides}
        locks={activeLocks}
        suggestions={calibrationSuggestions}
        onReleaseLock={onReleaseLock}
      />
    </aside>
  );
};
