import { create } from "zustand";
import type {
  DispatchDecision,
  PrepositionRecommendation,
  RoadEventNotice,
  SOSIncident,
  Vehicle,
  ZoneForecast,
  ZoneState,
} from "../types/contracts";

interface DisasterState {
  connected: boolean;
  simTick: number;
  spikeActive: boolean;
  graphVersion: number;
  incidents: SOSIncident[];
  zones: ZoneState[];
  vehicles: Vehicle[];
  decisions: DispatchDecision[];
  roadEvents: RoadEventNotice[];
  forecasts: ZoneForecast[];
  prepositions: PrepositionRecommendation[];
  lastError: string | null;
  setConnected: (connected: boolean) => void;
  setSimTick: (tick: number, spikeActive?: boolean) => void;
  addIncident: (incident: SOSIncident) => void;
  setZones: (zones: ZoneState[]) => void;
  upsertVehicle: (vehicle: Vehicle) => void;
  addDecision: (decision: DispatchDecision) => void;
  addRoadEvent: (ev: RoadEventNotice) => void;
  setForecastPayload: (forecasts: ZoneForecast[], prepositions: PrepositionRecommendation[]) => void;
  updatePrepositionStatus: (id: string, status: PrepositionRecommendation["status"]) => void;
  setError: (msg: string | null) => void;
  resetAll: () => void;
}

export const useDisasterStore = create<DisasterState>((set) => ({
  connected: false,
  simTick: 0,
  spikeActive: false,
  graphVersion: 1,
  incidents: [],
  zones: [],
  vehicles: [],
  decisions: [],
  roadEvents: [],
  forecasts: [],
  prepositions: [],
  lastError: null,
  setConnected: (connected) => set({ connected }),
  setSimTick: (simTick, spikeActive = false) => set({ simTick, spikeActive }),
  addIncident: (incident) =>
    set((s) => ({ incidents: [incident, ...s.incidents].slice(0, 150) })),
  setZones: (zones) => set({ zones }),
  upsertVehicle: (vehicle) =>
    set((s) => {
      const idx = s.vehicles.findIndex((v) => v.vehicle_id === vehicle.vehicle_id);
      if (idx === -1) return { vehicles: [...s.vehicles, vehicle] };
      const next = [...s.vehicles];
      next[idx] = vehicle;
      return { vehicles: next };
    }),
  addDecision: (decision) =>
    set((s) => ({ decisions: [decision, ...s.decisions].slice(0, 50) })),
  addRoadEvent: (ev) =>
    set((s) => ({
      graphVersion: ev.graph_version ?? s.graphVersion,
      roadEvents: [ev, ...s.roadEvents].slice(0, 30),
    })),
  setForecastPayload: (forecasts, prepositions) => set({ forecasts, prepositions }),
  updatePrepositionStatus: (id, status) =>
    set((s) => ({
      prepositions: s.prepositions.map((p) => (p.recommendation_id === id ? { ...p, status } : p)),
    })),
  setError: (lastError) => set({ lastError }),
  resetAll: () =>
    set({
      simTick: 0,
      spikeActive: false,
      graphVersion: 1,
      incidents: [],
      zones: [],
      vehicles: [],
      decisions: [],
      roadEvents: [],
      forecasts: [],
      prepositions: [],
      lastError: null,
    }),
}));
