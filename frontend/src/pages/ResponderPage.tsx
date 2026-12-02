import axios from "axios";
import { useState, type FC } from "react";

const BACKEND_URL = import.meta.env.VITE_BACKEND_URL || "http://127.0.0.1:5000";

export const ResponderPage: FC = () => {
  const [edgeId, setEdgeId] = useState("edge_106");
  const [status, setStatus] = useState<"blocked" | "degraded">("blocked");
  const [reason, setReason] = useState("FLOODING");
  const [submitting, setSubmitting] = useState(false);
  const [result, setResult] = useState<{ event_id: string; graph_version: number } | null>(null);
  const [error, setError] = useState<string | null>(null);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setSubmitting(true);
    setError(null);
    try {
      const res = await axios.post(`${BACKEND_URL}/api/responder/roadblock`, {
        edge_id: edgeId.trim(),
        status,
        reason: reason.trim(),
        source: "FIELD_RESPONDER",
        reported_at: new Date().toISOString(),
      });
      setResult({ event_id: res.data.event_id, graph_version: res.data.graph_version });
    } catch (err: any) {
      setError(err?.response?.data?.error || err?.message || "Roadblock report failed");
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div style={{ minHeight: "100vh", background: "#0B0F17", color: "#F8FAFC", padding: 16 }}>
      <div style={{ maxWidth: 520, margin: "0 auto", background: "#111827", border: "1px solid #1E293B", borderRadius: 10, padding: 18 }}>
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 12 }}>
          <strong style={{ color: "#F97316", fontSize: 15 }}>FIELD RESPONDER ROADBLOCK REPORT</strong>
          <a href="/" style={{ color: "#06B6D4", fontSize: 12, textDecoration: "none" }}>
            ← Command Center
          </a>
        </div>

        <form onSubmit={handleSubmit} style={{ display: "flex", flexDirection: "column", gap: 10 }}>
          <div>
            <label style={{ display: "block", fontSize: 12, color: "#94A3B8", marginBottom: 4 }}>Road Edge ID</label>
            <input
              required
              value={edgeId}
              onChange={(e) => setEdgeId(e.target.value)}
              style={{ width: "100%", padding: 8, background: "#0B0F17", color: "#F8FAFC", border: "1px solid #334155", borderRadius: 6 }}
            />
          </div>
          <div>
            <label style={{ display: "block", fontSize: 12, color: "#94A3B8", marginBottom: 4 }}>Status</label>
            <select
              value={status}
              onChange={(e) => setStatus(e.target.value as any)}
              style={{ width: "100%", padding: 8, background: "#0B0F17", color: "#F8FAFC", border: "1px solid #334155", borderRadius: 6 }}
            >
              <option value="blocked">BLOCKED (Impassable)</option>
              <option value="degraded">DEGRADED (Waterlogged / Slow)</option>
            </select>
          </div>
          <div>
            <label style={{ display: "block", fontSize: 12, color: "#94A3B8", marginBottom: 4 }}>Reason</label>
            <input
              required
              value={reason}
              onChange={(e) => setReason(e.target.value)}
              style={{ width: "100%", padding: 8, background: "#0B0F17", color: "#F8FAFC", border: "1px solid #334155", borderRadius: 6 }}
            />
          </div>
          {error && (
            <div role="alert" style={{ background: "#450A0A", border: "1px solid #EF4444", color: "#FCA5A5", padding: 8, borderRadius: 6, fontSize: 12 }}>
              {error}
            </div>
          )}
          {result && (
            <div role="status" style={{ background: "#042F2E", border: "1px solid #14B8A6", color: "#99F6E4", padding: 8, borderRadius: 6, fontSize: 12 }}>
              Roadblock applied: {result.event_id} (Graph v{result.graph_version})
            </div>
          )}
          <button
            type="submit"
            disabled={submitting}
            style={{ background: "#F97316", color: "#0B0F17", border: "none", padding: "10px 14px", borderRadius: 6, fontWeight: 700, cursor: "pointer" }}
          >
            {submitting ? "Submitting..." : "Submit Roadblock Report"}
          </button>
        </form>
      </div>
    </div>
  );
};
