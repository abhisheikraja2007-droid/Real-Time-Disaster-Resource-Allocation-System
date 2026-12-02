import axios from "axios";
import { useEffect, useState } from "react";
import { CircleMarker, MapContainer, Polyline, Popup, TileLayer } from "react-leaflet";
import { BenchmarkComparisonDrawer } from "./components/phase5/BenchmarkComparisonDrawer";
import { CoordinatorOverrideDialog } from "./components/phase5/CoordinatorOverrideDialog";
import { DecisionExplanationPanel } from "./components/phase5/DecisionExplanationPanel";
import { ExplanationBadge } from "./components/phase5/ExplanationBadge";
import { OverrideHistoryPanel } from "./components/phase5/OverrideHistoryPanel";
import { getSocket } from "./services/socket";
import { useDisasterStore } from "./store/useDisasterStore";
import { GEO_CONFIG, type CoordinatorOverrideRequest, type DecisionExplanation } from "./types/contracts";

const BACKEND_URL = import.meta.env.VITE_BACKEND_URL || "http://127.0.0.1:5000";

export function App() {
  const {
    connected,
    simTick,
    spikeActive,
    incidents,
    zones,
    decisions,
    forecasts,
    prepositions,
    liveFeeds,
    overrides,
    activeLocks,
    calibrationSuggestions,
    benchmarkReport,
    lastError,
    updatePrepositionStatus,
    setLiveFeeds,
    setOverrideSummary,
    setBenchmarkReport,
  } = useDisasterStore();

  const [selectedExplanation, setSelectedExplanation] = useState<DecisionExplanation | null>(null);
  const [overrideOpen, setOverrideOpen] = useState(false);
  const [benchmarkOpen, setBenchmarkOpen] = useState(false);
  const [benchmarkRunning, setBenchmarkRunning] = useState(false);

  const refreshOverrideSummary = async () => {
    try {
      const res = await axios.get(`${BACKEND_URL}/api/ml/overrides/summary`);
      setOverrideSummary(
        res.data?.recent_overrides || [],
        res.data?.active_locks || [],
        res.data?.calibration?.suggestions || []
      );
    } catch {
      // ignore initial empty summary errors
    }
  };

  const handleSubmitOverride = async (req: CoordinatorOverrideRequest) => {
    try {
      await axios.post(`${BACKEND_URL}/api/ml/overrides`, req);
      await refreshOverrideSummary();
    } catch (err: any) {
      useDisasterStore.getState().setError(err?.response?.data?.error || "Override rejected");
    }
  };

  const handleReleaseLock = async (lockId: string) => {
    try {
      await axios.post(`${BACKEND_URL}/api/ml/overrides/locks/${lockId}/release`);
      await refreshOverrideSummary();
    } catch {
      useDisasterStore.getState().setError("Failed to release lock");
    }
  };

  const handleRunBenchmark = async () => {
    setBenchmarkRunning(true);
    try {
      const res = await axios.post(`${BACKEND_URL}/api/ml/benchmark/run`, {});
      setBenchmarkReport(res.data);
    } catch {
      useDisasterStore.getState().setError("KPI benchmark execution failed");
    } finally {
      setBenchmarkRunning(false);
    }
  };

  const handleSyncFeeds = async () => {
    try {
      const res = await axios.post(`${BACKEND_URL}/api/ml/live-feeds/sync?force=true`);
      if (res.data?.status) setLiveFeeds(res.data.status);
    } catch {
      useDisasterStore.getState().setError("Live feed sync failed");
    }
  };

  const handleModeSwitch = async (targetMode: "LIVE_REAL_TIME" | "SCENARIO_REPLAY") => {
    if (!window.confirm(`Switch telemetry mode to ${targetMode}?`)) return;
    try {
      const res = await axios.post(`${BACKEND_URL}/api/ml/live-feeds/mode`, { mode: targetMode });
      setLiveFeeds(res.data);
    } catch {
      useDisasterStore.getState().setError("Failed to switch telemetry mode");
    }
  };

  const handleApproval = async (recId: string, approved: boolean) => {
    try {
      await axios.post(`${BACKEND_URL}/api/ml/forecast/approve`, {
        recommendation_id: recId,
        approved,
      });
      updatePrepositionStatus(recId, approved ? "approved" : "rejected");
    } catch {
      useDisasterStore.getState().setError(`Failed to ${approved ? "approve" : "reject"} ${recId}`);
    }
  };

  useEffect(() => {
    getSocket();
    refreshOverrideSummary();
    axios
      .get(`${BACKEND_URL}/api/ml/benchmark/latest`)
      .then((res) => setBenchmarkReport(res.data))
      .catch(() => {});
  }, []);

  const socket = getSocket();

  return (
    <div style={{ display: "flex", flexDirection: "column", height: "100vh", background: "#0B0F17" }}>
      <header
        style={{
          display: "flex",
          alignItems: "center",
          justifyContent: "space-between",
          padding: "12px 20px",
          background: "#111827",
          borderBottom: "1px solid #1E293B",
        }}
      >
        <div>
          <strong style={{ color: "#06B6D4", fontSize: 16 }}>
            DISASTER RESOURCE ALLOCATION — PHASE 0
          </strong>
          <span style={{ marginLeft: 12, fontSize: 12, color: connected ? "#14B8A6" : "#EAB308" }}>
            {connected ? "● SOCKET CONNECTED" : "○ DISCONNECTED"}
          </span>
          <span style={{ marginLeft: 12, fontSize: 12, color: spikeActive ? "#EAB308" : "#94A3B8" }}>
            Tick: {simTick}/60 {spikeActive ? "⚠ SEVERITY SPIKE" : ""}
          </span>
          <span style={{ marginLeft: 12, fontSize: 11, color: liveFeeds?.active_mode === "LIVE_REAL_TIME" ? "#14B8A6" : "#EAB308" }}>
            Mode: {liveFeeds?.active_mode || "SCENARIO_REPLAY"}
          </span>
        </div>
        <div style={{ display: "flex", gap: 8 }}>
          <button
            onClick={() => setOverrideOpen(true)}
            style={{ background: "#1E293B", color: "#EAB308", border: "1px solid #EAB308", padding: "6px 10px", borderRadius: 6, fontSize: 12, cursor: "pointer" }}
          >
            Override Control
          </button>
          <button
            onClick={() => setBenchmarkOpen(true)}
            style={{ background: "#1E293B", color: "#14B8A6", border: "1px solid #14B8A6", padding: "6px 10px", borderRadius: 6, fontSize: 12, cursor: "pointer" }}
          >
            KPI Benchmark
          </button>
          <button
            onClick={handleSyncFeeds}
            style={{ background: "#1E293B", color: "#06B6D4", border: "1px solid #334155", padding: "6px 10px", borderRadius: 6, fontSize: 12, cursor: "pointer" }}
          >
            Sync Live Feeds
          </button>
          <button
            onClick={() => handleModeSwitch(liveFeeds?.active_mode === "LIVE_REAL_TIME" ? "SCENARIO_REPLAY" : "LIVE_REAL_TIME")}
            style={{ background: "#1E293B", color: "#94A3B8", border: "1px solid #334155", padding: "6px 10px", borderRadius: 6, fontSize: 12, cursor: "pointer" }}
          >
            Switch Mode
          </button>
          <button
            onClick={() => socket.emit("simulation:start")}
            style={{
              background: "#06B6D4",
              color: "#0B0F17",
              border: "none",
              padding: "6px 12px",
              borderRadius: 6,
              fontWeight: 600,
              cursor: "pointer",
            }}
          >
            Start Sim
          </button>
          <button
            onClick={() => socket.emit("simulation:stop")}
            style={{
              background: "#1E293B",
              color: "#F8FAFC",
              border: "1px solid #334155",
              padding: "6px 12px",
              borderRadius: 6,
              cursor: "pointer",
            }}
          >
            Stop
          </button>
          <button
            onClick={() => socket.emit("simulation:reset")}
            style={{
              background: "#1E293B",
              color: "#EAB308",
              border: "1px solid #334155",
              padding: "6px 12px",
              borderRadius: 6,
              cursor: "pointer",
            }}
          >
            Reset
          </button>
        </div>
      </header>

      {lastError && (
        <div style={{ background: "#451A03", color: "#EAB308", padding: "6px 20px", fontSize: 12 }}>
          {lastError}
        </div>
      )}

      <div style={{ display: "grid", gridTemplateColumns: "1fr 340px", flex: 1, minHeight: 0 }}>
        <MapContainer
          center={[GEO_CONFIG.centerLat, GEO_CONFIG.centerLng]}
          zoom={12}
          style={{ height: "100%", width: "100%" }}
        >
          <TileLayer
            attribution="&copy; OpenStreetMap contributors"
            url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"
          />
          {zones.map((z) => (
            <CircleMarker
              key={z.zone_id}
              center={[z.center_lat, z.center_lng]}
              radius={Math.max(8, Math.min(24, z.urgency_score / 4))}
              pathOptions={{ color: z.urgency_score > 70 ? "#EAB308" : "#06B6D4", fillOpacity: 0.45 }}
            >
              <Popup>
                <div>
                  <strong>Zone {z.zone_id}</strong>
                  <div>Urgency: {z.urgency_score}</div>
                  <div>Incidents: {z.incident_count}</div>
                </div>
              </Popup>
            </CircleMarker>
          ))}
          {decisions.map((d) => (
            <Polyline
              key={d.allocation_id}
              positions={d.route_coords.map((c) => [c.lat, c.lng])}
              pathOptions={{ color: "#14B8A6", weight: 3 }}
            />
          ))}
          {prepositions.map((p) => (
            <CircleMarker
              key={p.recommendation_id}
              center={[p.target_latitude, p.target_longitude]}
              radius={7}
              pathOptions={{ color: "#EAB308", dashArray: "4 4", fillOpacity: 0.7 }}
            >
              <Popup>
                <div>
                  <strong>Advisory Staging ({p.status})</strong>
                  <div>Vehicle: {p.vehicle_id}</div>
                  <div>Elev: {p.staging_elevation_m}m</div>
                </div>
              </Popup>
            </CircleMarker>
          ))}
        </MapContainer>

        <aside
          style={{
            background: "#111827",
            borderLeft: "1px solid #1E293B",
            padding: 16,
            overflowY: "auto",
          }}
        >
          <div style={{ fontSize: 12, color: "#94A3B8", marginBottom: 12 }}>
            Zones: <strong style={{ color: "#06B6D4" }}>{zones.length}</strong> | Incidents:{" "}
            <strong style={{ color: "#14B8A6" }}>{incidents.length}</strong> | Dispatches:{" "}
            <strong style={{ color: "#EAB308" }}>{decisions.length}</strong>
          </div>
          <DecisionExplanationPanel
            explanation={selectedExplanation}
            onClose={() => setSelectedExplanation(null)}
          />
          {decisions.slice(0, 3).map((d) => (
            <div
              key={d.allocation_id}
              style={{
                background: "#0B0F17",
                border: `1px solid ${d.is_locked ? "#06B6D4" : "#1E293B"}`,
                borderRadius: 6,
                padding: 8,
                marginBottom: 8,
                fontSize: 11,
              }}
            >
              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                <strong style={{ color: "#14B8A6" }}>
                  {d.vehicle_id} → {d.to_zone.slice(0, 8)}… {d.is_locked ? "[LOCKED]" : ""}
                </strong>
                {d.explanation && (
                  <button
                    onClick={() => setSelectedExplanation(d.explanation as DecisionExplanation)}
                    style={{ background: "#1E293B", color: "#06B6D4", border: "none", padding: "2px 6px", borderRadius: 4, fontSize: 10, cursor: "pointer" }}
                  >
                    Why?
                  </button>
                )}
              </div>
              {d.explanation?.reason_codes && (
                <div style={{ marginTop: 4 }}>
                  {(d.explanation as DecisionExplanation).reason_codes.slice(0, 3).map((c) => (
                    <ExplanationBadge key={c} code={c} />
                  ))}
                </div>
              )}
            </div>
          ))}
          <OverrideHistoryPanel
            overrides={overrides}
            locks={activeLocks}
            suggestions={calibrationSuggestions}
            onReleaseLock={handleReleaseLock}
          />
          {prepositions.length > 0 && (
            <>
              <h3 style={{ fontSize: 13, color: "#EAB308", margin: "12px 0 8px" }}>
                Advisory Staging (Requires Approval)
              </h3>
              {prepositions.map((p) => (
                <div
                  key={p.recommendation_id}
                  style={{
                    background: "#0B0F17",
                    border: "1px dashed #EAB308",
                    borderRadius: 6,
                    padding: 8,
                    marginBottom: 8,
                    fontSize: 12,
                  }}
                >
                  <div style={{ color: "#EAB308", fontWeight: 600 }}>
                    {p.vehicle_id} → {p.target_staging_node_id} ({p.status})
                  </div>
                  <div style={{ color: "#94A3B8", marginTop: 2 }}>
                    Elev: {p.staging_elevation_m}m | ETA: {Math.round(p.eta_sec)}s
                  </div>
                  {p.status === "recommended" && (
                    <div style={{ display: "flex", gap: 6, marginTop: 6 }}>
                      <button
                        onClick={() => handleApproval(p.recommendation_id, true)}
                        style={{ background: "#14B8A6", color: "#0B0F17", border: "none", padding: "3px 8px", borderRadius: 4, fontSize: 11, cursor: "pointer" }}
                      >
                        Approve
                      </button>
                      <button
                        onClick={() => handleApproval(p.recommendation_id, false)}
                        style={{ background: "#1E293B", color: "#F8FAFC", border: "1px solid #334155", padding: "3px 8px", borderRadius: 4, fontSize: 11, cursor: "pointer" }}
                      >
                        Reject
                      </button>
                    </div>
                  )}
                </div>
              ))}
            </>
          )}
          {forecasts.length > 0 && (
            <>
              <h3 style={{ fontSize: 13, color: "#06B6D4", margin: "12px 0 8px" }}>
                60m/120m Surge Forecasts (p50 / p85)
              </h3>
              {forecasts.slice(0, 4).map((f) => (
                <div
                  key={f.zone_id}
                  style={{
                    background: "#0B0F17",
                    border: "1px solid #1E293B",
                    borderRadius: 6,
                    padding: 8,
                    marginBottom: 8,
                    fontSize: 12,
                  }}
                >
                  <div style={{ color: "#06B6D4", fontWeight: 600 }}>
                    {f.zone_id.slice(0, 10)}… | Surge: {f.surge_risk_score}
                  </div>
                  <div style={{ color: "#94A3B8", marginTop: 2 }}>
                    Quality: {f.forecast_quality} | Cov: {Math.round(f.history_coverage * 100)}%
                  </div>
                </div>
              ))}
            </>
          )}
          <h3 style={{ fontSize: 13, color: "#06B6D4", margin: "12px 0 8px" }}>
            Latest SOS Incidents
          </h3>
          {incidents.slice(0, 12).map((inc) => (
            <div
              key={inc.id}
              style={{
                background: "#0B0F17",
                border: "1px solid #1E293B",
                borderRadius: 6,
                padding: 8,
                marginBottom: 8,
                fontSize: 12,
              }}
            >
              <div style={{ color: "#14B8A6", fontWeight: 600 }}>
                {inc.id} ({inc.source})
              </div>
              <div style={{ color: "#E2E8F0", marginTop: 2 }}>{inc.raw_text}</div>
            </div>
          ))}
        </aside>
      </div>
      <CoordinatorOverrideDialog
        open={overrideOpen}
        planVersion="latest"
        onClose={() => setOverrideOpen(false)}
        onSubmit={handleSubmitOverride}
      />
      <BenchmarkComparisonDrawer
        open={benchmarkOpen}
        report={benchmarkReport}
        running={benchmarkRunning}
        onClose={() => setBenchmarkOpen(false)}
        onRunBenchmark={handleRunBenchmark}
      />
    </div>
  );
}

export default App;
