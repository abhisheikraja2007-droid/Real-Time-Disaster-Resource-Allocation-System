import { useState, type FC } from "react";
import type { DecisionExplanation, ZoneForecast, ZoneState } from "../../types/contracts";
import { ExplanationBadge } from "./ExplanationBadge";

interface IncidentTriageDrawerProps {
  zones: ZoneState[];
  forecasts: ZoneForecast[];
  selectedZoneId: string | null;
  onSelectZone: (zone: ZoneState) => void;
  onInspectExplanation: (exp: DecisionExplanation) => void;
}

export const IncidentTriageDrawer: FC<IncidentTriageDrawerProps> = ({
  zones,
  forecasts,
  selectedZoneId,
  onSelectZone,
  onInspectExplanation,
}) => {
  const [filter, setFilter] = useState<"ALL" | "CRITICAL" | "HIGH" | "MODERATE">("ALL");
  const fcMap = Object.fromEntries(forecasts.map((f) => [f.zone_id, f]));

  const sorted = [...zones].sort((a, b) => b.urgency_score - a.urgency_score);
  const filtered = sorted.filter((z) => {
    if (filter === "CRITICAL") return z.urgency_score >= 80;
    if (filter === "HIGH") return z.urgency_score >= 60 && z.urgency_score < 80;
    if (filter === "MODERATE") return z.urgency_score < 60;
    return true;
  });

  return (
    <aside
      style={{
        position: "absolute",
        top: 68,
        left: 12,
        bottom: 12,
        width: 320,
        zIndex: 1000,
        background: "rgba(17, 24, 39, 0.90)",
        backdropFilter: "blur(10px)",
        border: "1px solid #1E293B",
        borderRadius: 10,
        display: "flex",
        flexDirection: "column",
        overflow: "hidden",
      }}
    >
      <div style={{ padding: "10px 12px", borderBottom: "1px solid #1E293B" }}>
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
          <strong style={{ fontSize: 12, color: "#06B6D4", letterSpacing: 0.4 }}>
            INCIDENT TRIAGE QUEUE ({zones.length})
          </strong>
        </div>
        <div style={{ display: "flex", gap: 4, marginTop: 8 }}>
          {(["ALL", "CRITICAL", "HIGH", "MODERATE"] as const).map((f) => (
            <button
              key={f}
              onClick={() => setFilter(f)}
              style={{
                flex: 1,
                background: filter === f ? "#06B6D4" : "#0B0F17",
                color: filter === f ? "#0B0F17" : "#94A3B8",
                border: "1px solid #334155",
                borderRadius: 4,
                padding: "3px 4px",
                fontSize: 10,
                fontWeight: 600,
                cursor: "pointer",
              }}
            >
              {f}
            </button>
          ))}
        </div>
      </div>

      <div style={{ flex: 1, overflowY: "auto", padding: 10 }}>
        {filtered.length === 0 ? (
          <div style={{ color: "#64748B", fontSize: 12, padding: 8 }}>
            No active triaged zones. Start simulation or inject an SOS report.
          </div>
        ) : (
          filtered.map((z) => {
            const isSelected = z.zone_id === selectedZoneId;
            const sevColor = z.urgency_score >= 80 ? "#EF4444" : z.urgency_score >= 60 ? "#F97316" : "#EAB308";
            const fc = fcMap[z.zone_id];
            const exp = z.explanation as DecisionExplanation | undefined;

            return (
              <div
                key={z.zone_id}
                onClick={() => onSelectZone(z)}
                style={{
                  background: isSelected ? "rgba(6, 182, 212, 0.12)" : "#0B0F17",
                  border: `1px solid ${isSelected ? "#06B6D4" : "#1E293B"}`,
                  borderLeft: `3px solid ${sevColor}`,
                  borderRadius: 6,
                  padding: 9,
                  marginBottom: 8,
                  cursor: "pointer",
                  fontSize: 11,
                }}
              >
                <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                  <strong style={{ color: "#F8FAFC" }}>{z.zone_id.slice(0, 11)}…</strong>
                  <span style={{ color: sevColor, fontWeight: 700 }}>{z.urgency_score.toFixed(1)}</span>
                </div>
                <div style={{ color: "#94A3B8", marginTop: 3 }}>
                  SOS: ×{z.corroboration_count ?? z.incident_count} | Wait: {Math.round(z.unfulfilled_time_mins)}m
                </div>
                <div style={{ color: "#CBD5E1", marginTop: 3 }}>
                  Med: {z.demand_vector.medical} | Food: {z.demand_vector.food_water} | Rescue: {z.demand_vector.rescue}
                </div>
                {fc && (
                  <div style={{ color: "#14B8A6", marginTop: 3 }}>
                    Surge Risk: {fc.surge_risk_score} ({fc.forecast_quality})
                  </div>
                )}
                {exp?.reason_codes && (
                  <div style={{ marginTop: 5 }}>
                    {exp.reason_codes.slice(0, 3).map((c) => (
                      <ExplanationBadge key={c} code={c} />
                    ))}
                    <button
                      onClick={(e) => {
                        e.stopPropagation();
                        onInspectExplanation(exp);
                      }}
                      style={{
                        background: "#1E293B",
                        color: "#06B6D4",
                        border: "none",
                        borderRadius: 4,
                        padding: "2px 6px",
                        fontSize: 10,
                        cursor: "pointer",
                      }}
                    >
                      Explain
                    </button>
                  </div>
                )}
              </div>
            );
          })
        )}
      </div>
    </aside>
  );
};
