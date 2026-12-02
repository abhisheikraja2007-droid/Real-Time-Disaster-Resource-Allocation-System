import { useState, type FC } from "react";
import type { DepotState } from "../../store/useDisasterStore";
import type {
  AssignmentLock,
  CalibrationSuggestion,
  DecisionExplanation,
  DispatchDecision,
  OverrideAuditRecord,
  PrepositionRecommendation,
  ZoneState,
} from "../../types/contracts";
import { formatZoneLabel } from "../../utils/formatters";
import { DecisionExplanationAccordion } from "../phase5/DecisionExplanationAccordion";
import { OverrideHistoryPanel } from "../phase5/OverrideHistoryPanel";
import { DepotStockAccordion } from "./DepotStockAccordion";

interface ActiveDispatchPanelProps {
  zones: ZoneState[];
  depots: DepotState[];
  decisions: DispatchDecision[];
  prepositions: PrepositionRecommendation[];
  overrides: OverrideAuditRecord[];
  activeLocks: AssignmentLock[];
  calibrationSuggestions: CalibrationSuggestion[];
  onOverrideVehicle: (vehicleId: string, zoneId: string) => void;
  onReleaseLock: (lockId: string) => void;
  onApprovePreposition: (recId: string, approved: boolean) => void;
  onCollapse: () => void;
}

export const ActiveDispatchPanel: FC<ActiveDispatchPanelProps> = ({
  zones,
  depots,
  decisions,
  prepositions,
  overrides,
  activeLocks,
  calibrationSuggestions,
  onOverrideVehicle,
  onReleaseLock,
  onApprovePreposition,
  onCollapse,
}) => {
  const [historyOpen, setHistoryOpen] = useState(false);
  const zoneById = Object.fromEntries(zones.map((z) => [z.zone_id, z]));
  const lockedVids = new Set(activeLocks.map((l) => l.vehicle_id).filter(Boolean));

  return (
    <aside
      aria-label="Active Dispatches"
      style={{
        position: "absolute",
        top: 68,
        right: 12,
        bottom: 12,
        width: 325,
        zIndex: 1000,
        background: "rgba(17, 24, 39, 0.92)",
        backdropFilter: "blur(10px)",
        border: "1px solid #1E293B",
        borderRadius: 10,
        padding: 12,
        overflowY: "auto",
      }}
    >
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 10 }}>
        <strong style={{ fontSize: 12, color: "#F8FAFC" }}>Active Dispatches ({decisions.length})</strong>
        <button
          type="button"
          onClick={onCollapse}
          title="Collapse drawer"
          style={{ background: "transparent", color: "#94A3B8", border: "none", cursor: "pointer", fontSize: 12 }}
        >
          ✕
        </button>
      </div>

      {decisions.length === 0 ? (
        <div style={{ color: "#94A3B8", fontSize: 12, marginBottom: 10 }}>
          No active dispatches in progress.
        </div>
      ) : (
        decisions.slice(0, 8).map((d) => {
          const z = zoneById[d.to_zone];
          const destLabel = formatZoneLabel(d.to_zone, z?.center_lat, z?.center_lng);
          const isLocked = d.is_locked || lockedVids.has(d.vehicle_id);
          const cargo: string[] = [];
          if (d.payload.medical > 0) cargo.push(`Medical: ${d.payload.medical}`);
          if (d.payload.food_water > 0) cargo.push(`Food/Water: ${d.payload.food_water}`);
          if (d.payload.rescue > 0) cargo.push(`Rescue: ${d.payload.rescue}`);

          return (
            <div
              key={d.allocation_id}
              style={{
                background: "#0B0F17",
                border: `1px solid ${isLocked ? "#EAB308" : "#1E293B"}`,
                borderRadius: 8,
                padding: 10,
                marginBottom: 8,
                fontSize: 11,
              }}
            >
              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                <strong style={{ color: "#14B8A6", fontSize: 12 }}>{d.vehicle_id}</strong>
                <span style={{ color: isLocked ? "#EAB308" : "#06B6D4", fontWeight: 700, fontSize: 10 }}>
                  {isLocked ? "LOCKED" : "EN ROUTE"}
                </span>
              </div>
              <div style={{ color: "#F8FAFC", marginTop: 4 }}>Destination: {destLabel}</div>
              <div style={{ color: "#94A3B8", marginTop: 2 }}>ETA: {Math.max(1, Math.round(d.eta_sec / 60))} min</div>
              <div style={{ color: "#CBD5E1", marginTop: 2 }}>{cargo.join(" • ")}</div>
              <div style={{ marginTop: 6 }}>
                <button
                  type="button"
                  onClick={() => onOverrideVehicle(d.vehicle_id, d.to_zone)}
                  style={{
                    background: "#1E293B",
                    color: "#EAB308",
                    border: "1px solid #EAB308",
                    padding: "3px 8px",
                    borderRadius: 4,
                    fontSize: 10,
                    cursor: "pointer",
                  }}
                >
                  Override
                </button>
              </div>
              <DecisionExplanationAccordion explanation={d.explanation as DecisionExplanation | undefined} />
            </div>
          );
        })
      )}

      {prepositions.length > 0 && (
        <div style={{ marginTop: 10 }}>
          <div style={{ fontSize: 12, fontWeight: 700, color: "#A855F7", marginBottom: 6 }}>
            Recommended Staging ({prepositions.length})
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
                {p.vehicle_id} ({p.status})
              </div>
              <div style={{ color: "#94A3B8" }}>ETA: {Math.max(1, Math.round(p.eta_sec / 60))} min</div>
              {p.status === "recommended" && (
                <div style={{ display: "flex", gap: 6, marginTop: 5 }}>
                  <button
                    type="button"
                    onClick={() => onApprovePreposition(p.recommendation_id, true)}
                    style={{ background: "#14B8A6", color: "#0B0F17", border: "none", padding: "3px 8px", borderRadius: 4, fontSize: 10, fontWeight: 600, cursor: "pointer" }}
                  >
                    Approve
                  </button>
                  <button
                    type="button"
                    onClick={() => onApprovePreposition(p.recommendation_id, false)}
                    style={{ background: "#1E293B", color: "#F8FAFC", border: "1px solid #334155", padding: "3px 8px", borderRadius: 4, fontSize: 10, cursor: "pointer" }}
                  >
                    Decline
                  </button>
                </div>
              )}
            </div>
          ))}
        </div>
      )}

      <DepotStockAccordion depots={depots} />

      <div style={{ marginTop: 12, borderTop: "1px solid #1E293B", paddingTop: 10 }}>
        <button
          type="button"
          onClick={() => setHistoryOpen((v) => !v)}
          style={{
            width: "100%",
            textAlign: "left",
            background: "transparent",
            border: "none",
            color: "#94A3B8",
            fontSize: 11,
            fontWeight: 600,
            cursor: "pointer",
            padding: 0,
          }}
        >
          {historyOpen ? "Coordinator Actions & History ▴" : "Coordinator Actions & History ▾"}
        </button>
        {historyOpen && (
          <OverrideHistoryPanel
            overrides={overrides}
            locks={activeLocks}
            suggestions={calibrationSuggestions}
            onReleaseLock={onReleaseLock}
          />
        )}
      </div>
    </aside>
  );
};
