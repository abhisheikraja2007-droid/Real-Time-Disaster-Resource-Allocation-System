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
  const improvements = (report?.reproducibility?.improvements_c_vs_a || {}) as Record<
    string,
    { abs_diff?: number; pct_improvement?: number | null }
  >;

  const rows: Array<[string, string, string]> = [
    ["Mean Time to Dispatch", "mean_time_to_dispatch_sec", "s"],
    ["Avg Response Time", "average_response_time_sec", "s"],
    ["Critical Fulfillment", "critical_demand_fulfillment_pct", "%"],
    ["Jain's Equity Index", "jains_equity_index", ""],
    ["Starvation Score", "starvation_score", ""],
    ["Realloc Latency P50", "reallocation_latency_p50_ms", "ms"],
    ["Realloc Latency P95", "reallocation_latency_p95_ms", "ms"],
    ["Vehicle Utilization", "vehicle_utilization_pct", "%"],
    ["Stranded Stock Ratio", "stranded_stock_ratio_pct", "%"],
    ["Hard Constraint Violations", "hard_constraint_violations", ""],
  ];

  return (
    <div
      style={{
        position: "fixed",
        right: 0,
        top: 56,
        bottom: 0,
        width: 600,
        maxWidth: "96vw",
        background: "rgba(17, 24, 39, 0.97)",
        backdropFilter: "blur(12px)",
        borderLeft: "1px solid #06B6D4",
        padding: 18,
        overflowY: "auto",
        zIndex: 2000,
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
          background: running ? "#334155" : "#14B8A6",
          color: running ? "#CBD5E1" : "#0B0F17",
          border: "none",
          padding: "7px 14px",
          borderRadius: 6,
          fontWeight: 600,
          cursor: running ? "wait" : "pointer",
          marginBottom: 14,
        }}
      >
        {running ? "Running 60-Min Benchmark (Async Job)..." : "Run 3-Strategy Benchmark"}
      </button>

      {report ? (
        <>
          <div style={{ color: "#94A3B8", fontSize: 11, marginBottom: 10 }}>
            ID: {report.benchmark_id} | Seed: {report.seed} | Ticks: {report.tick_count} | Generated:{" "}
            {new Date(report.generated_at).toLocaleTimeString()}
          </div>
          <table style={{ width: "100%", borderCollapse: "collapse", fontSize: 11 }}>
            <thead>
              <tr style={{ borderBottom: "1px solid #334155", color: "#06B6D4", textAlign: "left" }}>
                <th style={{ padding: "6px 4px" }}>KPI</th>
                <th style={{ padding: "6px 4px" }}>Strat A</th>
                <th style={{ padding: "6px 4px" }}>Strat B</th>
                <th style={{ padding: "6px 4px" }}>Strat C</th>
                <th style={{ padding: "6px 4px" }}>C vs A</th>
              </tr>
            </thead>
            <tbody>
              {rows.map(([label, key, unit]) => {
                const imp = improvements[key]?.pct_improvement;
                const aNum = Number(a[key] ?? 0);
                const cNum = Number(c[key] ?? 0);
                const maxVal = Math.max(1, aNum, Number(b[key] ?? 0), cNum);
                return (
                  <tr key={key} style={{ borderBottom: "1px solid #1E293B" }}>
                    <td style={{ padding: "7px 4px", color: "#CBD5E1" }}>
                      <div>{label}</div>
                      <div style={{ display: "flex", gap: 3, marginTop: 3, height: 4 }}>
                        <div style={{ width: `${Math.min(100, (aNum / maxVal) * 100)}%`, background: "#64748B", borderRadius: 2 }} />
                        <div style={{ width: `${Math.min(100, (cNum / maxVal) * 100)}%`, background: "#14B8A6", borderRadius: 2 }} />
                      </div>
                    </td>
                    <td style={{ padding: "7px 4px" }}>{a[key] !== undefined ? `${a[key]}${unit}` : "N/A"}</td>
                    <td style={{ padding: "7px 4px" }}>{b[key] !== undefined ? `${b[key]}${unit}` : "N/A"}</td>
                    <td style={{ padding: "7px 4px", color: "#14B8A6", fontWeight: 600 }}>
                      {c[key] !== undefined ? `${c[key]}${unit}` : "N/A"}
                    </td>
                    <td style={{ padding: "7px 4px", color: imp !== null && imp !== undefined && imp >= 0 ? "#14B8A6" : "#EAB308" }}>
                      {imp !== null && imp !== undefined ? `${imp >= 0 ? "+" : ""}${imp}%` : "N/A"}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </>
      ) : (
        <div style={{ color: "#94A3B8" }}>No benchmark report loaded yet. Click "Run 3-Strategy Benchmark" to execute.</div>
      )}
    </div>
  );
};
