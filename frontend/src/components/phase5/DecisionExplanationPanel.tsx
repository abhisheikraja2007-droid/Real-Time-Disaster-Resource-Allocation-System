import type { FC } from "react";
import type { DecisionExplanation } from "../../types/contracts";
import { ExplanationBadge } from "./ExplanationBadge";

interface DecisionExplanationPanelProps {
  explanation: DecisionExplanation | null;
  onClose: () => void;
}

export const DecisionExplanationPanel: FC<DecisionExplanationPanelProps> = ({
  explanation,
  onClose,
}) => {
  if (!explanation) return null;

  return (
    <div
      style={{
        background: "#0B0F17",
        border: "1px solid #06B6D4",
        borderRadius: 6,
        padding: 12,
        marginBottom: 12,
        fontSize: 12,
        color: "#E2E8F0",
      }}
    >
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 6 }}>
        <strong style={{ color: "#06B6D4" }}>Decision Explanation</strong>
        <button
          onClick={onClose}
          style={{ background: "transparent", color: "#94A3B8", border: "none", cursor: "pointer", fontSize: 12 }}
        >
          ✕
        </button>
      </div>
      <div style={{ marginBottom: 8 }}>{explanation.summary}</div>
      <div style={{ marginBottom: 8 }}>
        {explanation.reason_codes.map((code) => (
          <ExplanationBadge key={code} code={code} />
        ))}
      </div>
      {explanation.contributing_factors.length > 0 && (
        <div style={{ marginBottom: 8 }}>
          <div style={{ color: "#94A3B8", fontWeight: 600, marginBottom: 4 }}>Contributing Factors</div>
          {explanation.contributing_factors.slice(0, 4).map((f, idx) => (
            <div key={idx} style={{ display: "flex", justifyContent: "space-between", fontSize: 11, color: "#CBD5E1" }}>
              <span>{String(f.description || f.feature)}</span>
              <span style={{ color: "#14B8A6" }}>{String(f.contribution ?? f.value)}</span>
            </div>
          ))}
        </div>
      )}
      <div style={{ fontSize: 10, color: "#64748B" }}>
        Phases: {explanation.source_phase.join(", ")} | Model: {explanation.model_version || "N/A"} | Plan:{" "}
        {explanation.plan_version || "N/A"}
      </div>
    </div>
  );
};
