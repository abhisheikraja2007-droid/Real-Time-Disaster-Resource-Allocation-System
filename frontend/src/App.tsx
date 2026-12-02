import axios from "axios";
import { useEffect, useState } from "react";
import { MapContainer, TileLayer } from "react-leaflet";
import { ActiveDispatchPanel } from "./components/coordinator/ActiveDispatchPanel";
import { IncidentQueue } from "./components/coordinator/IncidentQueue";
import { CalmStateOverlay } from "./components/layout/CalmStateOverlay";
import { CleanHeader } from "./components/layout/CleanHeader";
import { MapViewController, TacticalMapLayers } from "./components/map/TacticalMapLayers";
import { BenchmarkComparisonDrawer } from "./components/phase5/BenchmarkComparisonDrawer";
import { CoordinatorOverrideDialog } from "./components/phase5/CoordinatorOverrideDialog";
import { FieldSimulatorDrawer } from "./components/phase5/FieldSimulatorDrawer";
import { LiveFeedStatusDrawer } from "./components/phase5/LiveFeedStatusDrawer";
import { formatActionError, ToastBanner } from "./components/ui/ToastBanner";
import { getSocket } from "./services/socket";
import { useDisasterStore, type MapLayerVisibility } from "./store/useDisasterStore";
import {
  GEO_CONFIG,
  type CoordinatorOverrideRequest,
  type ZoneState,
} from "./types/contracts";

const BACKEND_URL =
  import.meta.env.VITE_API_URL || import.meta.env.VITE_BACKEND_URL || "http://127.0.0.1:5000";

export function App() {
  const {
    operatingMode,
    lastSuccessfulSync,
    nextSyncAt,
    connected,
    simRunning,
    simTick,
    spikeActive,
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
    setDepots,
    upsertVehicle,
    setLiveFeeds,
    setOverrideSummary,
    setBenchmarkReport,
    setSelectedZoneId,
    toggleMapLayer,
    setLoadingAction,
    addToast,
    dismissToast,
  } = useDisasterStore();

  const [overrideOpen, setOverrideOpen] = useState(false);
  const [overrideDefaults, setOverrideDefaults] = useState<{ vehicleId?: string; zoneId?: string }>({});
  const [benchmarkOpen, setBenchmarkOpen] = useState(false);
  const [simulatorOpen, setSimulatorOpen] = useState(false);
  const [feedsDrawerOpen, setFeedsDrawerOpen] = useState(false);
  const [sandboxOpen, setSandboxOpen] = useState(false);
  const [manualLeftOpen, setManualLeftOpen] = useState<boolean | null>(null);
  const [manualRightOpen, setManualRightOpen] = useState<boolean | null>(null);

  const debugEnabled = new URLSearchParams(window.location.search).get("debug") === "1";
  const selectedZone = zones.find((z) => z.zone_id === selectedZoneId) || null;
  const isCalmMode = operatingMode === "LIVE_REAL_TIME" && zones.length === 0;
  const showLeftDrawer = manualLeftOpen !== null ? manualLeftOpen : !isCalmMode;
  const showRightDrawer = manualRightOpen !== null ? manualRightOpen : !isCalmMode;

  const readyVehiclesCount = vehicles.filter((v) => v.status === "idle").length;
  const totalVehiclesCount = vehicles.length;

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
        if (Array.isArray(snap?.depots)) setDepots(snap.depots);
        if (Array.isArray(snap?.vehicles)) {
          for (const v of snap.vehicles) upsertVehicle(v);
        }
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
  }, []);

  useEffect(() => {
    if (zones.length > 0) {
      setManualLeftOpen(null);
      setManualRightOpen(null);
    }
  }, [zones.length]);

  const handleSyncFeeds = async () => {
    if (loadingActions.syncFeeds) return;
    setLoadingAction("syncFeeds", true);
    try {
      const res = await axios.post(`${BACKEND_URL}/api/ml/live-feeds/sync?force=true`, {}, { timeout: 30000 });
      if (res.data?.status) setLiveFeeds(res.data.status);
      addToast({
        level: "success",
        title: "Live Telemetry Synced",
        message: "Live weather and hazard feeds updated.",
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
    const targetMode = operatingMode === "LIVE_REAL_TIME" ? "SCENARIO_REPLAY" : "LIVE_REAL_TIME";
    setLoadingAction("switchMode", true);
    try {
      await axios.post(`${BACKEND_URL}/api/live/mode`, { mode: targetMode });
      const res = await axios.post(`${BACKEND_URL}/api/ml/live-feeds/mode`, { mode: targetMode });
      setLiveFeeds(res.data);
      setOperatingMode(targetMode);
      addToast({
        level: "success",
        title: "Telemetry Mode Updated",
        message: `Switched to ${targetMode}.`,
      });
    } catch (err) {
      addToast({ level: "error", ...formatActionError(err, "Switch Mode") });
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
        message: `Assignment updated (plan ${res.data?.plan_version || "latest"}).`,
      });
    } catch (err) {
      addToast({ level: "error", ...formatActionError(err, "Coordinator Override") });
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
        title: `Staging ${approved ? "Approved" : "Declined"}`,
        message: `Recommendation updated.`,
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
        message: `Job ${jobId} started. Results will appear when replay completes.`,
      });

      for (let i = 0; i < 90; i++) {
        await new Promise((r) => setTimeout(r, 2000));
        const stRes = await axios.get(`${BACKEND_URL}/api/ml/benchmark/status/${jobId}`);
        if (stRes.data?.status === "completed" && stRes.data?.report) {
          setBenchmarkReport(stRes.data.report);
          addToast({ level: "success", title: "Benchmark Completed", message: "Three-strategy KPI report ready." });
          return;
        }
        if (stRes.data?.status === "failed") {
          throw new Error(stRes.data?.error || "Benchmark job failed");
        }
      }
      throw new Error("Benchmark polling timed out");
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
      addToast({ level: "success", title: "Forecast Updated", message: "Short-horizon outlook refreshed." });
    } catch (err) {
      addToast({ level: "error", ...formatActionError(err, "Forecast") });
    }
  };

  const socket = getSocket();

  return (
    <div style={{ position: "relative", width: "100vw", height: "100vh", overflow: "hidden", background: "#0B0F17" }}>
      <ToastBanner toasts={toasts} onDismiss={dismissToast} />

      <CleanHeader
        connected={connected}
        operatingMode={operatingMode}
        activeZonesCount={zones.length}
        readyVehiclesCount={readyVehiclesCount}
        totalVehiclesCount={totalVehiclesCount}
        syncingFeeds={Boolean(loadingActions.syncFeeds)}
        activeLocksCount={activeLocks.length}
        debugEnabled={debugEnabled}
        onSyncFeeds={() => void handleSyncFeeds()}
        onOpenFeedStatus={() => setFeedsDrawerOpen((v) => !v)}
        onOpenOverride={() => {
          setOverrideDefaults({});
          setOverrideOpen(true);
        }}
        onOpenBenchmark={() => setBenchmarkOpen(true)}
        onToggleSandbox={() => setSandboxOpen((v) => !v)}
        onToggleSimulator={() => setSimulatorOpen((v) => !v)}
        onSwitchMode={() => void handleModeSwitch()}
      />

      <MapContainer
        center={[GEO_CONFIG.centerLat, GEO_CONFIG.centerLng]}
        zoom={12}
        zoomControl={true}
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
                message: "OpenStreetMap tile request failed or was rate-limited.",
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
          onSelectZone={(z: ZoneState) => setSelectedZoneId(z.zone_id)}
        />
      </MapContainer>

      {isCalmMode && !showLeftDrawer && !showRightDrawer && (
        <CalmStateOverlay
          activeIncidentsCount={incidents.length}
          readyVehiclesCount={readyVehiclesCount}
          liveFeeds={liveFeeds}
          connected={connected}
          onExpandIncidents={() => setManualLeftOpen(true)}
          onExpandFleet={() => setManualRightOpen(true)}
        />
      )}

      {showLeftDrawer && (
        <IncidentQueue
          zones={zones}
          forecasts={forecasts}
          selectedZoneId={selectedZoneId}
          onSelectZone={(z) => setSelectedZoneId(z.zone_id)}
          onDispatchOverride={(zoneId) => {
            setOverrideDefaults({ zoneId });
            setOverrideOpen(true);
          }}
          onCollapse={() => setManualLeftOpen(false)}
        />
      )}

      {showRightDrawer && (
        <ActiveDispatchPanel
          zones={zones}
          depots={depots}
          decisions={decisions}
          prepositions={prepositions}
          overrides={overrides}
          activeLocks={activeLocks}
          calibrationSuggestions={calibrationSuggestions}
          onOverrideVehicle={(vehicleId, zoneId) => {
            setOverrideDefaults({ vehicleId, zoneId });
            setOverrideOpen(true);
          }}
          onReleaseLock={(id) => void handleReleaseLock(id)}
          onApprovePreposition={(id, ok) => void handleApproval(id, ok)}
          onCollapse={() => setManualRightOpen(false)}
        />
      )}

      {debugEnabled && (
        <div
          style={{
            position: "absolute",
            bottom: 16,
            left: "50%",
            transform: "translateX(-50%)",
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
      )}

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
            right: 16,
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
        </div>
      )}
    </div>
  );
}

export default App;
