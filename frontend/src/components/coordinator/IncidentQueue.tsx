import { useState, type FC } from "react";
import type { DecisionExplanation, ZoneForecast, ZoneState } from "../../types/contracts";
import { formatSurgeOutlook } from "../../utils/explanationFormatters";
import { formatUrgencyLevel, formatZoneLabel } from "../../utils/formatters";
import { DecisionExplanationAccordion } from "../phase5/DecisionExplanationAccordion";

interface IncidentQueueProps {
  zones: ZoneState[];
  forecasts: ZoneForecast[];
  selectedZoneId: string | null;
  onSelectZone: (zone: ZoneState) => void;
  onDispatchOverride: (zoneId: string) => void;
  onCollapse: () => void;
}

export const IncidentQueue: FC<IncidentQueueProps> = ({
  zones,
  forecasts,
  selectedZoneId,
  onSelectZone,
  onDispatchOverride,
  onCollapse,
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
      aria-label="Active Incident Queue"
      style={{
        position: "absolute",
        top: 68,
        left: 12,
        bottom: 12,
        width: 315,
        zIndex: 1000,
        background: "rgba(17, 24, 39, 0.92)",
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
          <strong style={{ fontSize: 12, color: "#F8FAFC" }}>Active Incidents ({zones.length})</strong>
          <button
            type="button"
            onClick={onCollapse}
            title="Collapse drawer"
            style={{ background: "transparent", color: "#94A3B8", border: "none", cursor: "pointer", fontSize: 12 }}
          >
            ✕
          </button>
        </div>
        <div style={{ display: "flex", gap: 4, marginTop: 8 }}>
          {(["ALL", "CRITICAL", "HIGH", "MODERATE"] as const).map((f) => (
            <button
              key={f}
              type="button"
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
          <div style={{ color: "#94A3B8", fontSize: 12, padding: 8 }}>
            No active emergencies matching filter.
          </div>
        ) : (
          filtered.map((z) => {
            const isSelected = z.zone_id === selectedZoneId;
            const locality = formatZoneLabel(z.zone_id, z.center_lat, z.center_lng);
            const sev = formatUrgencyLevel(z.urgency_score);
            const fc = fcMap[z.zone_id];
            const surgeText = formatSurgeOutlook(fc?.surge_risk_score);
            const supplies: string[] = [];
            if (z.demand_vector.medical > 0) supplies.push(`${z.demand_vector.medical} Medical`);
            if (z.demand_vector.food_water > 0) supplies.push(`${z.demand_vector.food_water} Food/Water`);
            if (z.demand_vector.rescue > 0) supplies.push(`${z.demand_vector.rescue} Rescue`);
            if (z.demand_vector.shelter > 0) supplies.push(`${z.demand_vector.shelter} Shelter`);

            return (
              <div
                key={z.zone_id}
                onClick={() => onSelectZone(z)}
                style={{
                  background: isSelected ? "rgba(6, 182, 212, 0.12)" : "#0B0F17",
                  border: `1px solid ${isSelected ? "#06B6D4" : "#1E293B"}`,
                  borderLeft: `3px solid ${sev.color}`,
                  borderRadius: 8,
                  padding: 10,
                  marginBottom: 8,
                  cursor: "pointer",
                  fontSize: 12,
                }}
              >
                <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                  <strong style={{ color: "#F8FAFC", fontSize: 13, textTransform: "uppercase" }}>{locality}</strong>
                  <span
                    style={{
                      fontSize: 10,
                      fontWeight: 700,
                      color: sev.color,
                      border: `1px solid ${sev.color}`,
                      borderRadius: 4,
                      padding: "1px 6px",
                    }}
                  >
                    {sev.label}
                  </span>
                </div>

                <div style={{ color: "#CBD5E1", fontSize: 11, marginTop: 4 }}>
                  {supplies.length > 0 ? supplies.join(" • ") : "Assessing supply needs"}
                </div>

                <div style={{ color: "#94A3B8", fontSize: 11, marginTop: 3 }}>
                  Waiting: {Math.round(z.unfulfilled_time_mins)} min
                </div>

                {surgeText && (
                  <div style={{ color: "#EAB308", fontSize: 11, marginTop: 3 }}>{surgeText}</div>
                )}

                <div style={{ marginTop: 7 }}>
                  <button
                    type="button"
                    onClick={(e) => {
                      e.stopPropagation();
                      onDispatchOverride(z.zone_id);
                    }}
                    style={{
                      background: "#1E293B",
                      color: "#EAB308",
                      border: "1px solid #EAB308",
                      borderRadius: 5,
                      padding: "4px 9px",
                      fontSize: 11,
                      fontWeight: 600,
                      cursor: "pointer",
                    }}
                  >
                    Dispatch / Override
                  </button>
                </div>

                <DecisionExplanationAccordion
                  explanation={z.explanation as DecisionExplanation | undefined}
                  corroborationCount={z.corroboration_count}
                />
              </div>
            );
          })
        )}
      </div>
    </aside>
  );
};
