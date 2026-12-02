import { io, Socket } from "socket.io-client";
import { useDisasterStore } from "../store/useDisasterStore";
import {
  DispatchDecisionSchema,
  PrepositionRecommendationSchema,
  SOSIncidentSchema,
  VehicleSchema,
  ZoneForecastSchema,
  ZoneStateSchema,
} from "../types/contracts";

const BACKEND_URL = import.meta.env.VITE_BACKEND_URL || "http://127.0.0.1:5000";

let socket: Socket | null = null;

export function getSocket(): Socket {
  if (socket) return socket;

  socket = io(BACKEND_URL, {
    transports: ["websocket", "polling"],
    autoConnect: true,
  });

  socket.on("connect", () => useDisasterStore.getState().setConnected(true));
  socket.on("disconnect", () => useDisasterStore.getState().setConnected(false));

  socket.on("incident:received", (data: unknown) => {
    const parsed = SOSIncidentSchema.safeParse(data);
    if (parsed.success) useDisasterStore.getState().addIncident(parsed.data);
  });

  socket.on("zone:updated", (payload: { zones?: unknown[] }) => {
    if (!Array.isArray(payload?.zones)) return;
    const valid = payload.zones
      .map((z) => ZoneStateSchema.safeParse(z))
      .filter((r) => r.success)
      .map((r) => r.data);
    useDisasterStore.getState().setZones(valid);
  });

  socket.on("dispatch:created", (data: unknown) => {
    const parsed = DispatchDecisionSchema.safeParse(data);
    if (parsed.success) useDisasterStore.getState().addDecision(parsed.data);
  });

  socket.on("vehicle:updated", (data: unknown) => {
    const parsed = VehicleSchema.safeParse(data);
    if (parsed.success) useDisasterStore.getState().upsertVehicle(parsed.data);
  });

  socket.on("simulation:tick", (payload: { tick?: number; spike_active?: boolean; status?: string }) => {
    if (payload.status === "reset") {
      useDisasterStore.getState().resetAll();
      return;
    }
    if (typeof payload.tick === "number") {
      useDisasterStore.getState().setSimTick(payload.tick, Boolean(payload.spike_active));
    }
  });

  socket.on("road:event", (payload: { event_id?: string; edge_id?: string; status?: string; ml_response?: { updated_graph_version?: number } }) => {
    useDisasterStore.getState().addRoadEvent({
      event_id: payload.event_id || "road_evt",
      edge_id: payload.edge_id,
      status: (payload.status as "open" | "degraded" | "blocked" | "unknown") || "unknown",
      graph_version: payload.ml_response?.updated_graph_version,
    });
  });

  socket.on("forecast:updated", (payload: { forecasts?: unknown[]; preposition_recommendations?: unknown[] }) => {
    const fcs = Array.isArray(payload?.forecasts)
      ? payload.forecasts.map((f) => ZoneForecastSchema.safeParse(f)).filter((r) => r.success).map((r) => r.data)
      : [];
    const preps = Array.isArray(payload?.preposition_recommendations)
      ? payload.preposition_recommendations.map((p) => PrepositionRecommendationSchema.safeParse(p)).filter((r) => r.success).map((r) => r.data)
      : [];
    useDisasterStore.getState().setForecastPayload(fcs, preps);
  });

  socket.on("live-feeds:updated", (payload: unknown) => {
    if (payload && typeof payload === "object" && "active_mode" in payload) {
      useDisasterStore.getState().setLiveFeeds(payload as any);
    }
  });

  socket.on("dispatch:override_applied", (payload: unknown) => {
    if (payload && typeof payload === "object") {
      useDisasterStore.getState().setError(null);
    }
  });

  socket.on("benchmark:failed", (payload: { error?: string }) => {
    useDisasterStore.getState().setError(payload?.error || "Benchmark failed");
  });

  socket.on("system:error", (err: { message?: string }) => {
    useDisasterStore.getState().setError(err?.message || "Unknown system error");
  });

  return socket;
}
