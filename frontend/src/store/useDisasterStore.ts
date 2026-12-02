import { create } from "zustand";
import type { ToastItem } from "../components/ui/ToastBanner";
import type {
  AssignmentLock,
  BenchmarkReport,
  CalibrationSuggestion,
  DispatchDecision,
  OverrideAuditRecord,
  PrepositionRecommendation,
  RoadEventNotice,
  SOSIncident,
  Vehicle,
  ZoneForecast,
  ZoneState,
} from "../types/contracts";

export interface LiveFeedStatus {
  active_mode: "LIVE_REAL_TIME" | "SCENARIO_REPLAY" | "DEGRADED_LIVE";
  fallback_reason?: string | null;
  sources: Record<
    string,
    {
      status: string;
      last_successful_fetch: string | null;
      cache_age_seconds: number | null;
      is_stale: boolean;
      last_error: string | null;
    }
  >;
}

export interface DepotState {
  depot_id: string;
  lat: number;
  lng: number;
  inventory: {
    medical: number;
    food_water: number;
    rescue: number;
  };
}

export interface MapLayerVisibility {
  zones: boolean;
  routes: boolean;
  roadblocks: boolean;
  depots: boolean;
  prepositions: boolean;
}

interface DisasterState {
  operatingMode: "LIVE_REAL_TIME" | "SCENARIO_REPLAY" | "SANDBOX";
  lastSuccessfulSync: string | null;
  nextSyncAt: string | null;
  connected: boolean;
  mlEngineHealthy: boolean | null;
  lastHealthCheckAt: string | null;
  simRunning: boolean;
  simTick: number;
  spikeActive: boolean;
  graphVersion: number;
  planVersion: string;
  incidents: SOSIncident[];
  zones: ZoneState[];
  depots: DepotState[];
  vehicles: Vehicle[];
  decisions: DispatchDecision[];
  roadEvents: RoadEventNotice[];
  forecasts: ZoneForecast[];
  prepositions: PrepositionRecommendation[];
  liveFeeds: LiveFeedStatus | null;
  overrides: OverrideAuditRecord[];
  activeLocks: AssignmentLock[];
  calibrationSuggestions: CalibrationSuggestion[];
  benchmarkReport: BenchmarkReport | null;
  selectedZoneId: string | null;
  mapLayers: MapLayerVisibility;
  loadingActions: Record<string, boolean>;
  toasts: ToastItem[];
  lastError: string | null;
  setConnected: (connected: boolean) => void;
  setOperatingMode: (mode: "LIVE_REAL_TIME" | "SCENARIO_REPLAY" | "SANDBOX") => void;
  setSyncTimings: (lastSuccessfulSync: string | null, nextSyncAt: string | null) => void;
  setIncidents: (incidents: SOSIncident[]) => void;
  setMlHealth: (healthy: boolean, checkedAt: string) => void;
  setSimRunning: (running: boolean) => void;
  setSimTick: (tick: number, spikeActive?: boolean) => void;
  setGraphVersion: (v: number) => void;
  setPlanVersion: (v: string) => void;
  addIncident: (incident: SOSIncident) => void;
  setZones: (zones: ZoneState[]) => void;
  setDepots: (depots: DepotState[]) => void;
  upsertVehicle: (vehicle: Vehicle) => void;
  addDecision: (decision: DispatchDecision) => void;
  addRoadEvent: (ev: RoadEventNotice) => void;
  setForecastPayload: (forecasts: ZoneForecast[], prepositions: PrepositionRecommendation[]) => void;
  updatePrepositionStatus: (id: string, status: PrepositionRecommendation["status"]) => void;
  setLiveFeeds: (status: LiveFeedStatus) => void;
  setOverrideSummary: (
    overrides: OverrideAuditRecord[],
    locks: AssignmentLock[],
    suggestions: CalibrationSuggestion[]
  ) => void;
  setBenchmarkReport: (report: BenchmarkReport | null) => void;
  setSelectedZoneId: (zoneId: string | null) => void;
  toggleMapLayer: (layer: keyof MapLayerVisibility) => void;
  setLoadingAction: (key: string, loading: boolean) => void;
  addToast: (toast: Omit<ToastItem, "id">) => void;
  dismissToast: (id: string) => void;
  setError: (msg: string | null) => void;
  resetAll: () => void;
}

export const useDisasterStore = create<DisasterState>((set) => ({
  operatingMode: "LIVE_REAL_TIME",
  lastSuccessfulSync: null,
  nextSyncAt: null,
  connected: false,
  mlEngineHealthy: null,
  lastHealthCheckAt: null,
  simRunning: false,
  simTick: 0,
  spikeActive: false,
  graphVersion: 1,
  planVersion: "latest",
  incidents: [],
  zones: [],
  depots: [],
  vehicles: [],
  decisions: [],
  roadEvents: [],
  forecasts: [],
  prepositions: [],
  liveFeeds: null,
  overrides: [],
  activeLocks: [],
  calibrationSuggestions: [],
  benchmarkReport: null,
  selectedZoneId: null,
  mapLayers: {
    zones: true,
    routes: true,
    roadblocks: true,
    depots: true,
    prepositions: true,
  },
  loadingActions: {},
  toasts: [],
  lastError: null,
  setConnected: (connected) => set({ connected }),
  setOperatingMode: (operatingMode) => set({ operatingMode }),
  setSyncTimings: (lastSuccessfulSync, nextSyncAt) => set({ lastSuccessfulSync, nextSyncAt }),
  setIncidents: (incidents) => set({ incidents }),
  setMlHealth: (mlEngineHealthy, lastHealthCheckAt) => set({ mlEngineHealthy, lastHealthCheckAt }),
  setSimRunning: (simRunning) => set({ simRunning }),
  setSimTick: (simTick, spikeActive = false) => set({ simTick, spikeActive }),
  setGraphVersion: (graphVersion) =>
    set((s) => ({ graphVersion: Math.max(s.graphVersion, graphVersion) })),
  setPlanVersion: (planVersion) => set({ planVersion }),
  addIncident: (incident) =>
    set((s) => {
      if (s.incidents.some((i) => i.id === incident.id)) return s;
      return { incidents: [incident, ...s.incidents].slice(0, 150) };
    }),
  setZones: (zones) => set({ zones }),
  setDepots: (depots) => set({ depots }),
  upsertVehicle: (vehicle) =>
    set((s) => {
      const idx = s.vehicles.findIndex((v) => v.vehicle_id === vehicle.vehicle_id);
      if (idx === -1) return { vehicles: [...s.vehicles, vehicle] };
      const next = [...s.vehicles];
      next[idx] = vehicle;
      return { vehicles: next };
    }),
  addDecision: (decision) =>
    set((s) => {
      const filtered = s.decisions.filter((d) => d.allocation_id !== decision.allocation_id);
      return {
        planVersion: decision.plan_version || s.planVersion,
        graphVersion: decision.graph_version ? Math.max(s.graphVersion, decision.graph_version) : s.graphVersion,
        decisions: [decision, ...filtered].slice(0, 50),
      };
    }),
  addRoadEvent: (ev) =>
    set((s) => ({
      graphVersion: ev.graph_version ? Math.max(s.graphVersion, ev.graph_version) : s.graphVersion,
      roadEvents: [ev, ...s.roadEvents.filter((e) => e.event_id !== ev.event_id)].slice(0, 30),
    })),
  setForecastPayload: (forecasts, prepositions) => set({ forecasts, prepositions }),
  updatePrepositionStatus: (id, status) =>
    set((s) => ({
      prepositions: s.prepositions.map((p) => (p.recommendation_id === id ? { ...p, status } : p)),
    })),
  setLiveFeeds: (liveFeeds) => set({ liveFeeds }),
  setOverrideSummary: (overrides, activeLocks, calibrationSuggestions) =>
    set({ overrides, activeLocks, calibrationSuggestions }),
  setBenchmarkReport: (benchmarkReport) => set({ benchmarkReport }),
  setSelectedZoneId: (selectedZoneId) => set({ selectedZoneId }),
  toggleMapLayer: (layer) =>
    set((s) => ({
      mapLayers: { ...s.mapLayers, [layer]: !s.mapLayers[layer] },
    })),
  setLoadingAction: (key, loading) =>
    set((s) => ({
      loadingActions: { ...s.loadingActions, [key]: loading },
    })),
  addToast: (toast) => {
    const id = `toast_${Date.now()}_${Math.random().toString(36).slice(2, 6)}`;
    set((s) => ({ toasts: [{ ...toast, id }, ...s.toasts].slice(0, 4) }));
    setTimeout(() => {
      set((s) => ({ toasts: s.toasts.filter((t) => t.id !== id) }));
    }, 10000);
  },
  dismissToast: (id) =>
    set((s) => ({ toasts: s.toasts.filter((t) => t.id !== id) })),
  setError: (lastError) => set({ lastError }),
  resetAll: () =>
    set({
      simRunning: false,
      simTick: 0,
      spikeActive: false,
      graphVersion: 1,
      planVersion: "latest",
      incidents: [],
      zones: [],
      decisions: [],
      roadEvents: [],
      forecasts: [],
      prepositions: [],
      selectedZoneId: null,
      lastError: null,
    }),
}));
