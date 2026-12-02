import { create } from "zustand";
import type { DispatchDecision, SOSIncident, Vehicle, ZoneState } from "../types/contracts";

interface DisasterState {
  connected: boolean;
  simTick: number;
  spikeActive: boolean;
  incidents: SOSIncident[];
  zones: ZoneState[];
  vehicles: Vehicle[];
  decisions: DispatchDecision[];
  lastError: string | null;
  setConnected: (connected: boolean) => void;
  setSimTick: (tick: number, spikeActive?: boolean) => void;
  addIncident: (incident: SOSIncident) => void;
  setZones: (zones: ZoneState[]) => void;
  upsertVehicle: (vehicle: Vehicle) => void;
  addDecision: (decision: DispatchDecision) => void;
  setError: (msg: string | null) => void;
  resetAll: () => void;
}

export const useDisasterStore = create<DisasterState>((set) => ({
  connected: false,
  simTick: 0,
  spikeActive: false,
  incidents: [],
  zones: [],
  vehicles: [],
  decisions: [],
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
  setError: (lastError) => set({ lastError }),
  resetAll: () =>
    set({
      simTick: 0,
      spikeActive: false,
      incidents: [],
      zones: [],
      vehicles: [],
      decisions: [],
      lastError: null,
    }),
}));
