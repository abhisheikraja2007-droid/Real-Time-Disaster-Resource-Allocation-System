import axios from "axios";
import { useEffect, useState } from "react";
import { MapContainer, TileLayer } from "react-leaflet";
import { MapViewController, TacticalMapLayers } from "./components/map/TacticalMapLayers";
import { BenchmarkComparisonDrawer } from "./components/phase5/BenchmarkComparisonDrawer";
import { CoordinatorOverrideDialog } from "./components/phase5/CoordinatorOverrideDialog";
import { FieldSimulatorDrawer } from "./components/phase5/FieldSimulatorDrawer";
import { FleetDispatchDrawer } from "./components/phase5/FleetDispatchDrawer";
import { IncidentTriageDrawer } from "./components/phase5/IncidentTriageDrawer";
import { LiveFeedStatusDrawer } from "./components/phase5/LiveFeedStatusDrawer";
import { formatActionError, ToastBanner } from "./components/ui/ToastBanner";
import { getSocket } from "./services/socket";
import { useDisasterStore, type MapLayerVisibility } from "./store/useDisasterStore";
import {
  GEO_CONFIG,
  type CoordinatorOverrideRequest,
  type DecisionExplanation,
  type ZoneState,
} from "./types/contracts";

const BACKEND_URL = import.meta.env.VITE_BACKEND_URL || "http://127.0.0.1:5000";

export function App() {
  const {
    operatingMode,
    lastSuccessfulSync,
    nextSyncAt,
    connected,
    mlEngineHealthy,
    lastHealthCheckAt,
    simRunning,
    simTick,
    spikeActive,
    graphVersion,
    planVersion,
    incidents,
    zones,
    depots,
    vehicles,
    decisions,
    roadEvents,
    forecasts,
    prepositions,
    liveFeeds,
    overrides,
    activeLocks,
    calibrationSuggestions,
    benchmarkReport,
    selectedZoneId,
    mapLayers,
    loadingActions,
    toasts,
    updatePrepositionStatus,
    setOperatingMode,
    setSyncTimings,
    setIncidents,
    setZones,
    setLiveFeeds,
    setOverrideSummary,
    setBenchmarkReport,
    setSelectedZoneId,
    toggleMapLayer,
    setLoadingAction,
    setMlHealth,
    addToast,
    dismissToast,
  } = useDisasterStore();

  const [selectedExplanation, setSelectedExplanation] = useState<DecisionExplanation | null>(null);
  const [overrideOpen, setOverrideOpen] = useState(false);
  const [overrideDefaults, setOverrideDefaults] = useState<{ vehicleId?: string; zoneId?: string }>({});
  const [benchmarkOpen, setBenchmarkOpen] = useState(false);
  const [simulatorOpen, setSimulatorOpen] = useState(false);
  const [feedsDrawerOpen, setFeedsDrawerOpen] = useState(false);
  const [sandboxOpen, setSandboxOpen] = useState(false);

  const selectedZone = zones.find((z) => z.zone_id === selectedZoneId) || null;

  const checkHealth = async () => {
    try {
      await axios.get(`${BACKEND_URL}/api/ml/health`, { timeout: 5000 });
      setMlHealth(true, new Date().toLocaleTimeString());
    } catch {
      setMlHealth(false, new Date().toLocaleTimeString());
    }
  };

  const refreshOverrideSummary = async () => {
    try {
      const res = await axios.get(`${BACKEND_URL}/api/ml/overrides/summary`);
      setOverrideSummary(
        res.data?.recent_overrides || [],
        res.data?.active_locks || [],
        res.data?.calibration?.suggestions || []
      );
    } catch {
      // ignore initial empty summary
    }
  };

  useEffect(() => {
    getSocket();
    void checkHealth();
    void refreshOverrideSummary();
    axios
      .get(`${BACKEND_URL}/api/live/status`)
      .then((res) => {
        const poller = res.data?.poller;
        const snap = res.data?.snapshot;
        if (poller?.operating_mode) setOperatingMode(poller.operating_mode);
        if (poller?.last_successful_sync || poller?.next_sync_at) {
          setSyncTimings(poller.last_successful_sync || null, poller.next_sync_at || null);
        }
        if (poller?.feeds) setLiveFeeds(poller.feeds);
        if (Array.isArray(snap?.incidents) && snap.incidents.length > 0) setIncidents(snap.incidents);
        if (Array.isArray(snap?.zones) && snap.zones.length > 0) setZones(snap.zones);
      })
      .catch(() => {});
    axios
      .get(`${BACKEND_URL}/api/ml/live-feeds/status`)
      .then((res) => setLiveFeeds(res.data))
      .catch(() => {});
    axios
      .get(`${BACKEND_URL}/api/ml/benchmark/latest`)
      .then((res) => setBenchmarkReport(res.data))
      .catch(() => {});

    const timer = setInterval(() => {
      void checkHealth();
    }, 15000);
    return () => clearInterval(timer);
  }, []);

  const handleSyncFeeds = async () => {
    if (loadingActions.syncFeeds) return;
    setLoadingAction("syncFeeds", true);
    try {
      const res = await axios.post(`${BACKEND_URL}/api/ml/live-feeds/sync?force=true`, {}, { timeout: 30000 });
      if (res.data?.status) setLiveFeeds(res.data.status);
      addToast({
        level: "success",
        title: "Live Telemetry Synced",
        message: `Active mode: ${res.data?.status?.active_mode || "LIVE_REAL_TIME"}`,
      });
    } catch (err) {
      const formatted = formatActionError(err, "Sync Live Feeds");
      addToast({ level: "error", ...formatted, onRetry: () => void handleSyncFeeds() });
    } finally {
      setLoadingAction("syncFeeds", false);
    }
  };

  const handleModeSwitch = async () => {
    if (loadingActions.switchMode) return;
    const targetMode = liveFeeds?.active_mode === "LIVE_REAL_TIME" ? "SCENARIO_REPLAY" : "LIVE_REAL_TIME";
    setLoadingAction("switchMode", true);
    try {
      const res = await axios.post(`${BACKEND_URL}/api/ml/live-feeds/mode`, { mode: targetMode });
      setLiveFeeds(res.data);
      addToast({
        level: "success",
        title: "Telemetry Mode Updated",
        message: `Switched to ${res.data?.active_mode || targetMode}.`,
      });
    } catch (err) {
      const formatted = formatActionError(err, "Switch Mode");
      addToast({ level: "error", ...formatted });
    } finally {
      setLoadingAction("switchMode", false);
    }
  };

  const handleSubmitOverride = async (req: CoordinatorOverrideRequest) => {
    setLoadingAction("override", true);
    try {
      const res = await axios.post(`${BACKEND_URL}/api/ml/overrides`, req, { timeout: 15000 });
      await refreshOverrideSummary();
      addToast({
        level: "success",
        title: "Coordinator Override Applied",
        message: `${req.action_type} on ${req.entity_id} persisted (plan ${res.data?.plan_version || "latest"}).`,
      });
    } catch (err) {
      const formatted = formatActionError(err, "Coordinator Override");
      addToast({ level: "error", ...formatted });
      throw err;
    } finally {
      setLoadingAction("override", false);
    }
  };

  const handleReleaseLock = async (lockId: string) => {
    try {
      await axios.post(`${BACKEND_URL}/api/ml/overrides/locks/${lockId}/release`);
      await refreshOverrideSummary();
      addToast({ level: "info", title: "Assignment Lock Released", message: `Lock ${lockId} released.` });
    } catch (err) {
      addToast({ level: "error", ...formatActionError(err, "Release Lock") });
    }
  };

  const handleApproval = async (recId: string, approved: boolean) => {
    try {
      await axios.post(`${BACKEND_URL}/api/ml/forecast/approve`, { recommendation_id: recId, approved });
      updatePrepositionStatus(recId, approved ? "approved" : "rejected");
      addToast({
        level: "success",
        title: `Pre-Position ${approved ? "Approved" : "Rejected"}`,
        message: `Recommendation ${recId} updated.`,
      });
    } catch (err) {
      addToast({ level: "error", ...formatActionError(err, "Pre-Position Approval") });
    }
  };

  const handleRunBenchmark = async () => {
    if (loadingActions.benchmark) return;
    setLoadingAction("benchmark", true);
    try {
      const startRes = await axios.post(`${BACKEND_URL}/api/ml/benchmark/run?async_job=true`, {});
      const jobId = startRes.data?.job_id;
      if (!jobId) {
        if (startRes.data?.benchmark_id) setBenchmarkReport(startRes.data);
        setLoadingAction("benchmark", false);
        return;
      }
      addToast({
        level: "info",
        title: "Benchmark Running",
        message: `Job ${jobId} started. Results will appear when the 60-tick replay completes.`,
      });

      const poll = async () => {
        for (let i = 0; i < 90; i++) {
          await new Promise((r) => setTimeout(r, 2000));
          const stRes = await axios.get(`${BACKEND_URL}/api/ml/benchmark/status/${jobId}`);
          if (stRes.data?.status === "completed" && stRes.data?.report) {
            setBenchmarkReport(stRes.data.report);
            addToast({
              level: "success",
              title: "Benchmark Completed",
              message: `Report ${stRes.data.report.benchmark_id} ready.`,
            });
            return;
          }
          if (stRes.data?.status === "failed") {
            throw new Error(stRes.data?.error || "Benchmark job failed");
          }
        }
        throw new Error("Benchmark polling timed out");
      };
      await poll();
    } catch (err) {
      addToast({ level: "error", ...formatActionError(err, "KPI Benchmark") });
    } finally {
      setLoadingAction("benchmark", false);
    }
  };

  const handleForecastUpdate = async (zoneId: string) => {
    try {
      await axios.post(`${BACKEND_URL}/api/ml/forecast`, {
        zone_ids: [zoneId],
        include_prepositioning: true,
        zones,
        vehicles,
      });
      addToast({ level: "success", title: "Forecast Updated", message: `Computed 60m/120m outlook for ${zoneId}.` });
    } catch (err) {
      addToast({ level: "error", ...formatActionError(err, "Forecast") });
    }
  };

  const healthyFeedsCount = Object.values(liveFeeds?.sources || {}).filter((s) => s.status === "healthy").length;
  const totalFeedsCount = Object.keys(liveFeeds?.sources || {}).length;

  const socket = getSocket();

  return (
    <div style={{ position: "relative", width: "100vw", height: "100vh", overflow: "hidden", background: "#0B0F17" }}>
      <ToastBanner toasts={toasts} onDismiss={dismissToast} />

      <header
        style={{
          position: "absolute",
          top: 8,
          left: 12,
          right: 12,
          height: 50,
          zIndex: 1200,
          background: "rgba(17, 24, 39, 0.92)",
          backdropFilter: "blur(10px)",
          border: "1px solid #1E293B",
          borderRadius: 10,
          padding: "0 14px",
          display: "flex",
          alignItems: "center",
          justifyContent: "space-between",
          gap: 10,
        }}
      >
        {/* Group A: System Telemetry & Health Pills */}
        <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
          <strong style={{ color: "#06B6D4", fontSize: 13, letterSpacing: 0.4 }}>
            DISASTER COMMAND CENTER
          </strong>
          <span
            title={lastHealthCheckAt ? `Last check: ${lastHealthCheckAt}` : "Checking"}
            style={{
              fontSize: 10,
              padding: "2px 7px",
              borderRadius: 99,
              border: `1px solid ${mlEngineHealthy ? "#14B8A6" : mlEngineHealthy === false ? "#EF4444" : "#EAB308"}`,
              color: mlEngineHealthy ? "#14B8A6" : mlEngineHealthy === false ? "#EF4444" : "#EAB308",
            }}
          >
            ML ENGINE :8000
          </span>
          <span
            style={{
              fontSize: 10,
              padding: "2px 7px",
              borderRadius: 99,
              border: `1px solid ${connected ? "#14B8A6" : "#EF4444"}`,
              color: connected ? "#14B8A6" : "#EF4444",
            }}
          >
            SOCKET :5000
          </span>
          <span
            style={{
              fontSize: 10,
              padding: "2px 7px",
              borderRadius: 99,
              border: "1px solid #334155",
              color: "#CBD5E1",
            }}
          >
            GRAPH v{graphVersion}
          </span>
          <button
            onClick={() => void handleSyncFeeds()}
            disabled={Boolean(loadingActions.syncFeeds)}
            style={{
              background: "#1E293B",
              color: "#06B6D4",
              border: "1px solid #334155",
              padding: "4px 9px",
              borderRadius: 5,
              fontSize: 11,
              cursor: loadingActions.syncFeeds ? "wait" : "pointer",
            }}
          >
            {loadingActions.syncFeeds ? "Syncing..." : "Sync Live Feeds"}
          </button>
          <button
            onClick={() => void handleModeSwitch()}
            disabled={Boolean(loadingActions.switchMode)}
            style={{
              background: "#1E293B",
              color: liveFeeds?.active_mode === "LIVE_REAL_TIME" ? "#14B8A6" : "#EAB308",
              border: "1px solid #334155",
              padding: "4px 9px",
              borderRadius: 5,
              fontSize: 11,
              cursor: "pointer",
            }}
          >
            {loadingActions.switchMode ? "Switching..." : `Mode: ${liveFeeds?.active_mode || "SCENARIO_REPLAY"}`}
          </button>
        </div>

        {/* Group B: Live Monitoring Counters & Mode */}
        <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
          <button
            onClick={() => setFeedsDrawerOpen((v) => !v)}
            style={{
              background: "#0B0F17",
              color: healthyFeedsCount === 3 ? "#14B8A6" : "#EAB308",
              border: `1px solid ${healthyFeedsCount === 3 ? "#14B8A6" : "#EAB308"}`,
              padding: "3px 8px",
              borderRadius: 99,
              fontSize: 10,
              fontWeight: 600,
              cursor: "pointer",
            }}
          >
            LIVE FEEDS: {totalFeedsCount > 0 ? `${healthyFeedsCount}/${totalFeedsCount}` : "CONNECTING"}
          </button>
          <span style={{ fontSize: 10, color: "#94A3B8" }}>
            INCIDENTS: <strong style={{ color: "#F8FAFC" }}>{incidents.length}</strong> | DISPATCHES:{" "}
            <strong style={{ color: "#06B6D4" }}>{decisions.length}</strong>
          </span>
          {lastSuccessfulSync && (
            <span style={{ fontSize: 10, color: "#64748B" }}>
              SYNC: {new Date(lastSuccessfulSync).toLocaleTimeString()}
            </span>
          )}
        </div>

        {/* Group C: Command Actions & Portals */}
        <div style={{ display: "flex", alignItems: "center", gap: 6 }}>
          <a
            href="/sos"
            style={{ background: "#450A0A", color: "#FCA5A5", border: "1px solid #EF4444", padding: "4px 8px", borderRadius: 5, fontSize: 11, textDecoration: "none", fontWeight: 600 }}
          >
            Citizen SOS
          </a>
          <a
            href="/responder"
            style={{ background: "#1E293B", color: "#F97316", border: "1px solid #F97316", padding: "4px 8px", borderRadius: 5, fontSize: 11, textDecoration: "none" }}
          >
            Responder
          </a>
          <button
            onClick={() => {
              setOverrideDefaults({});
              setOverrideOpen(true);
            }}
            style={{ background: "#1E293B", color: "#EAB308", border: "1px solid #EAB308", padding: "4px 9px", borderRadius: 5, fontSize: 11, cursor: "pointer" }}
          >
            Override Control {activeLocks.length > 0 ? `(${activeLocks.length})` : ""}
          </button>
          <button
            onClick={() => setBenchmarkOpen(true)}
            style={{ background: "#1E293B", color: "#14B8A6", border: "1px solid #14B8A6", padding: "4px 9px", borderRadius: 5, fontSize: 11, cursor: "pointer" }}
          >
            KPI Benchmark
          </button>
          <button
            onClick={() => setSandboxOpen((v) => !v)}
            style={{ background: sandboxOpen ? "#334155" : "#1E293B", color: "#CBD5E1", border: "1px solid #334155", padding: "4px 9px", borderRadius: 5, fontSize: 11, cursor: "pointer" }}
          >
            Sandbox / Replay
          </button>
        </div>
      </header>

      <MapContainer
        center={[GEO_CONFIG.centerLat, GEO_CONFIG.centerLng]}
        zoom={12}
        zoomControl={false}
        style={{ height: "100%", width: "100%" }}
      >
        <TileLayer
          attribution="&copy; OpenStreetMap contributors"
          url={import.meta.env.VITE_MAP_TILE_URL || "https://tile.openstreetmap.org/{z}/{x}/{y}.png"}
          className="tactical-osm-tiles"
          eventHandlers={{
            tileerror: () => {
              addToast({
                level: "warning",
                title: "Map Tile Provider Warning",
                message: "OpenStreetMap tile request failed or was rate-limited. Check network connectivity.",
              });
            },
          }}
        />
        <MapViewController targetZone={selectedZone} />
        <TacticalMapLayers
          zones={zones}
          decisions={decisions}
          depots={depots}
          prepositions={prepositions}
          roadEvents={roadEvents}
          forecasts={forecasts}
          layers={mapLayers}
          selectedZoneId={selectedZoneId}
          onSelectZone={(z: ZoneState) => {
            setSelectedZoneId(z.zone_id);
            if (z.explanation) setSelectedExplanation(z.explanation as DecisionExplanation);
          }}
        />
      </MapContainer>

      {/* Compact Map Layer Switcher */}
      <div
        style={{
          position: "absolute",
          bottom: 16,
          left: 344,
          zIndex: 1000,
          background: "rgba(17, 24, 39, 0.90)",
          border: "1px solid #1E293B",
          borderRadius: 8,
          padding: "6px 10px",
          display: "flex",
          gap: 10,
          fontSize: 11,
        }}
      >
        {(
          [
            ["zones", "Zones"],
            ["routes", "Routes"],
            ["roadblocks", "Blocked Roads"],
            ["depots", "Depots"],
            ["prepositions", "Pre-Position"],
          ] as Array<[keyof MapLayerVisibility, string]>
        ).map(([key, label]) => (
          <label key={key} style={{ display: "flex", alignItems: "center", gap: 4, cursor: "pointer", color: "#CBD5E1" }}>
            <input type="checkbox" checked={mapLayers[key]} onChange={() => toggleMapLayer(key)} />
            {label}
          </label>
        ))}
      </div>

      <IncidentTriageDrawer
        zones={zones}
        forecasts={forecasts}
        selectedZoneId={selectedZoneId}
        onSelectZone={(z) => setSelectedZoneId(z.zone_id)}
        onInspectExplanation={(exp) => setSelectedExplanation(exp)}
      />

      <FleetDispatchDrawer
        depots={depots}
        vehicles={vehicles}
        decisions={decisions}
        prepositions={prepositions}
        overrides={overrides}
        activeLocks={activeLocks}
        calibrationSuggestions={calibrationSuggestions}
        selectedExplanation={selectedExplanation}
        onCloseExplanation={() => setSelectedExplanation(null)}
        onInspectExplanation={(exp) => setSelectedExplanation(exp)}
        onOverrideVehicle={(vehicleId, zoneId) => {
          setOverrideDefaults({ vehicleId, zoneId });
          setOverrideOpen(true);
        }}
        onReleaseLock={(id) => void handleReleaseLock(id)}
        onApprovePreposition={(id, ok) => void handleApproval(id, ok)}
      />

      <CoordinatorOverrideDialog
        open={overrideOpen}
        planVersion={planVersion}
        zones={zones}
        vehicles={vehicles}
        defaultVehicleId={overrideDefaults.vehicleId}
        defaultZoneId={overrideDefaults.zoneId}
        onClose={() => setOverrideOpen(false)}
        onSubmit={handleSubmitOverride}
      />

      <BenchmarkComparisonDrawer
        open={benchmarkOpen}
        report={benchmarkReport}
        running={Boolean(loadingActions.benchmark)}
        onClose={() => setBenchmarkOpen(false)}
        onRunBenchmark={() => void handleRunBenchmark()}
      />

      <FieldSimulatorDrawer
        open={simulatorOpen}
        socket={socket}
        zones={zones}
        onClose={() => setSimulatorOpen(false)}
        onForecastUpdate={handleForecastUpdate}
      />

      <LiveFeedStatusDrawer
        open={feedsDrawerOpen}
        liveFeeds={liveFeeds}
        lastSuccessfulSync={lastSuccessfulSync}
        nextSyncAt={nextSyncAt}
        onClose={() => setFeedsDrawerOpen(false)}
        onSyncNow={() => void handleSyncFeeds()}
        syncing={Boolean(loadingActions.syncFeeds)}
      />

      {sandboxOpen && (
        <div
          style={{
            position: "fixed",
            top: 64,
            right: 364,
            zIndex: 1800,
            background: "rgba(17, 24, 39, 0.96)",
            border: "1px solid #EAB308",
            borderRadius: 8,
            padding: 12,
            fontSize: 11,
            color: "#F8FAFC",
            display: "flex",
            flexDirection: "column",
            gap: 8,
            width: 280,
          }}
        >
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
            <strong style={{ color: "#EAB308" }}>SANDBOX / SCENARIO REPLAY</strong>
            <button onClick={() => setSandboxOpen(false)} style={{ background: "transparent", color: "#94A3B8", border: "none", cursor: "pointer" }}>
              ✕
            </button>
          </div>
          <div style={{ color: "#94A3B8" }}>
            Mode: {operatingMode} | Replay Tick: {simTick}/60 {spikeActive ? "⚠ SPIKE" : ""}
          </div>
          <div style={{ display: "flex", gap: 6 }}>
            <button
              onClick={() => socket.emit("simulation:start")}
              disabled={simRunning}
              style={{ flex: 1, background: simRunning ? "#334155" : "#06B6D4", color: simRunning ? "#94A3B8" : "#0B0F17", border: "none", padding: "5px 8px", borderRadius: 4, fontWeight: 600, cursor: "pointer" }}
            >
              {simRunning ? "Running" : "Start Sim"}
            </button>
            <button
              onClick={() => socket.emit("simulation:stop")}
              style={{ background: "#1E293B", color: "#F8FAFC", border: "1px solid #334155", padding: "5px 8px", borderRadius: 4, cursor: "pointer" }}
            >
              Stop
            </button>
            <button
              onClick={() => {
                socket.emit("simulation:reset");
                addToast({ level: "info", title: "Simulation Reset", message: "Reset scenario state to tick 0." });
              }}
              style={{ background: "#1E293B", color: "#EAB308", border: "1px solid #334155", padding: "5px 8px", borderRadius: 4, cursor: "pointer" }}
            >
              Reset
            </button>
          </div>
          <button
            onClick={() => setSimulatorOpen((v) => !v)}
            style={{ background: "#1E293B", color: "#CBD5E1", border: "1px solid #334155", padding: "5px 8px", borderRadius: 4, cursor: "pointer" }}
          >
            Toggle Field Event Injector
          </button>
        </div>
      )}
    </div>
  );
}

export default App;
