import type { FC } from "react";
import type { BenchmarkReport } from "../../types/contracts";

interface BenchmarkComparisonDrawerProps {
  open: boolean;
  report: BenchmarkReport | null;
  running: boolean;
  onClose: () => void;
  onRunBenchmark: () => void;
}

export const BenchmarkComparisonDrawer: FC<BenchmarkComparisonDrawerProps> = ({
  open,
  report,
  running,
  onClose,
  onRunBenchmark,
}) => {
  if (!open) return null;

  const byId = Object.fromEntries((report?.strategies || []).map((s) => [s.strategy_id, s.metrics]));
  const a = byId["STRATEGY_A_NAIVE_GREEDY"] || {};
  const b = byId["STRATEGY_B_ML_HAZARD_GREEDY"] || {};
  const c = byId["STRATEGY_C_FULL_PIPELINE"] || {};

  const rows: Array<[string, string]> = [
    ["Mean Time to Dispatch (s)", "mean_time_to_dispatch_sec"],
    ["Avg Response Time (s)", "average_response_time_sec"],
    ["Critical Fulfillment (%)", "critical_demand_fulfillment_pct"],
    ["Jain's Equity Index", "jains_equity_index"],
    ["Starvation Score", "starvation_score"],
    ["Realloc Latency P50 (ms)", "reallocation_latency_p50_ms"],
    ["Vehicle Utilization (%)", "vehicle_utilization_pct"],
    ["Hard Constraint Violations", "hard_constraint_violations"],
  ];

  return (
    <div
      style={{
        position: "fixed",
        right: 0,
        top: 56,
        bottom: 0,
        width: 560,
        background: "#111827",
        borderLeft: "1px solid #06B6D4",
        padding: 18,
        overflowY: "auto",
        zIndex: 1500,
        color: "#F8FAFC",
        fontSize: 12,
      }}
    >
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 10 }}>
        <div>
          <strong style={{ color: "#06B6D4", fontSize: 14 }}>60-Min KPI Benchmark (Simulation Only)</strong>
          <div style={{ color: "#EAB308", fontSize: 11 }}>
            Deterministic replay on {report?.scenario_id || "sim_scenario_01"} — NOT live field telemetry
          </div>
        </div>
        <button
          onClick={onClose}
          style={{ background: "#1E293B", color: "#F8FAFC", border: "1px solid #334155", padding: "4px 8px", borderRadius: 4, cursor: "pointer" }}
        >
          Close
        </button>
      </div>

      <button
        onClick={onRunBenchmark}
        disabled={running}
        style={{
          background: "#14B8A6",
          color: "#0B0F17",
          border: "none",
          padding: "6px 12px",
          borderRadius: 4,
          fontWeight: 600,
          cursor: "pointer",
          marginBottom: 14,
        }}
      >
        {running ? "Running 60-Min Benchmark..." : "Run 3-Strategy Benchmark"}
      </button>

      {report ? (
        <>
          <div style={{ color: "#94A3B8", fontSize: 11, marginBottom: 8 }}>
            Benchmark ID: {report.benchmark_id} | Seed: {report.seed} | Ticks: {report.tick_count}
          </div>
          <table style={{ width: "100%", borderCollapse: "collapse", fontSize: 11 }}>
            <thead>
              <tr style={{ borderBottom: "1px solid #334155", color: "#06B6D4", textAlign: "left" }}>
                <th style={{ padding: "6px 4px" }}>KPI</th>
                <th style={{ padding: "6px 4px" }}>Strategy A</th>
                <th style={{ padding: "6px 4px" }}>Strategy B</th>
                <th style={{ padding: "6px 4px" }}>Strategy C</th>
              </tr>
            </thead>
            <tbody>
              {rows.map(([label, key]) => (
                <tr key={key} style={{ borderBottom: "1px solid #1E293B" }}>
                  <td style={{ padding: "6px 4px", color: "#CBD5E1" }}>{label}</td>
                  <td style={{ padding: "6px 4px" }}>{a[key] ?? "N/A"}</td>
                  <td style={{ padding: "6px 4px" }}>{b[key] ?? "N/A"}</td>
                  <td style={{ padding: "6px 4px", color: "#14B8A6", fontWeight: 600 }}>{c[key] ?? "N/A"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </>
      ) : (
        <div style={{ color: "#94A3B8" }}>No benchmark report loaded yet. Click "Run 3-Strategy Benchmark" to execute.</div>
      )}
    </div>
  );
};
