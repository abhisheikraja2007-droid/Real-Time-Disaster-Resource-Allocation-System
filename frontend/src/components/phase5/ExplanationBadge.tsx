import type { FC } from "react";

interface ExplanationBadgeProps {
  code: string;
}

const BADGE_LABELS: Record<string, { label: string; color: string }> = {
  TRIAGE_HIGH_URGENCY: { label: "HIGH URGENCY", color: "#EAB308" },
  TRIAGE_CORROBORATED_REPORTS: { label: "CORROBORATED SOS", color: "#06B6D4" },
  TRIAGE_VULNERABILITY_EVIDENCE: { label: "VULNERABLE POP", color: "#EF4444" },
  TRIAGE_LONG_UNFULFILLED_WAIT: { label: "LONG WAIT", color: "#EAB308" },
  ROUTE_FLOOD_RISK_AVOIDANCE: { label: "FLOOD-RISK DETOUR", color: "#EAB308" },
  ROUTE_HANDOFF_NODE_REQUIRED: { label: "HANDOFF NODE", color: "#F97316" },
  ALLOC_REMOTE_ZONE_FAIRNESS: { label: "REMOTE-ZONE FAIRNESS", color: "#14B8A6" },
  ALLOC_LOCKED_ASSIGNMENT: { label: "MANUALLY LOCKED", color: "#06B6D4" },
  FORECAST_DEMAND_SURGE: { label: "FORECAST SURGE", color: "#EAB308" },
  HITL_COORDINATOR_OVERRIDE: { label: "MANUAL OVERRIDE", color: "#06B6D4" },
};

export const ExplanationBadge: FC<ExplanationBadgeProps> = ({ code }) => {
  const spec = BADGE_LABELS[code] || { label: code.replace(/_/g, " "), color: "#94A3B8" };
  return (
    <span
      style={{
        display: "inline-block",
        fontSize: 10,
        fontWeight: 600,
        padding: "2px 6px",
        borderRadius: 4,
        border: `1px solid ${spec.color}`,
        color: spec.color,
        background: "#0B0F17",
        marginRight: 4,
        marginBottom: 4,
      }}
    >
      {spec.label}
    </span>
  );
};
