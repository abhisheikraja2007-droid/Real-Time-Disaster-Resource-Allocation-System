import { useState, type FC } from "react";
import type { DecisionExplanation } from "../../types/contracts";
import { translateReasonCode } from "../../utils/explanationFormatters";
import { formatShortZoneRef } from "../../utils/formatters";

interface DecisionExplanationAccordionProps {
  explanation?: DecisionExplanation | null;
  corroborationCount?: number;
}

export const DecisionExplanationAccordion: FC<DecisionExplanationAccordionProps> = ({
  explanation,
  corroborationCount,
}) => {
  const [open, setOpen] = useState(false);
  const [techOpen, setTechOpen] = useState(false);

  if (!explanation) return null;

  return (
    <div style={{ marginTop: 6, borderTop: "1px solid #1E293B", paddingTop: 5 }}>
      <button
        type="button"
        onClick={(e) => {
          e.stopPropagation();
          setOpen((v) => !v);
        }}
        style={{
          background: "transparent",
          border: "none",
          color: "#06B6D4",
          fontSize: 11,
          fontWeight: 600,
          padding: 0,
          cursor: "pointer",
        }}
      >
        {open ? "Why this priority? ▴" : "Why this priority? ▾"}
      </button>

      {open && (
        <div
          onClick={(e) => e.stopPropagation()}
          style={{
            marginTop: 6,
            background: "#111827",
            border: "1px solid #1E293B",
            borderRadius: 6,
            padding: 8,
            fontSize: 11,
            color: "#E2E8F0",
          }}
        >
          <div style={{ marginBottom: 6, lineHeight: 1.4 }}>{explanation.summary}</div>

          {explanation.reason_codes.length > 0 && (
            <ul style={{ margin: "0 0 6px 14px", padding: 0, color: "#CBD5E1" }}>
              {explanation.reason_codes.map((code) => (
                <li key={code} style={{ marginBottom: 2 }}>
                  {translateReasonCode(code, corroborationCount)}
                </li>
              ))}
            </ul>
          )}

          <button
            type="button"
            onClick={() => setTechOpen((v) => !v)}
            style={{
              background: "transparent",
              border: "none",
              color: "#64748B",
              fontSize: 10,
              padding: 0,
              cursor: "pointer",
            }}
          >
            {techOpen ? "Technical Details ▴" : "Technical Details ▾"}
          </button>

          {techOpen && (
            <div style={{ marginTop: 5, fontSize: 10, color: "#94A3B8", borderTop: "1px dashed #334155", paddingTop: 5 }}>
              <div>Zone Reference: {formatShortZoneRef(explanation.entity_id)}</div>
              <div>Reason Codes: {explanation.reason_codes.join(", ")}</div>
              <div>
                Model: {explanation.model_version || "N/A"} | Graph: {explanation.graph_version || "N/A"} | Plan:{" "}
                {explanation.plan_version || "N/A"}
              </div>
              {explanation.contributing_factors.length > 0 && (
                <div style={{ marginTop: 4 }}>
                  <strong style={{ color: "#CBD5E1" }}>SHAP / Feature Attributions:</strong>
                  {explanation.contributing_factors.slice(0, 4).map((f, idx) => (
                    <div key={idx} style={{ display: "flex", justifyContent: "space-between" }}>
                      <span>{String(f.feature)}</span>
                      <span>{String(f.contribution ?? f.value)}</span>
                    </div>
                  ))}
                </div>
              )}
            </div>
          )}
        </div>
      )}
    </div>
  );
};
