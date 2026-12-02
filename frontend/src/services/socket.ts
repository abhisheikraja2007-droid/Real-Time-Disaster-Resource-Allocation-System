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

const BACKEND_URL =
  import.meta.env.VITE_SOCKET_URL || import.meta.env.VITE_API_URL || import.meta.env.VITE_BACKEND_URL || "http://127.0.0.1:5000";

let socket: Socket | null = null;

export function getSocket(): Socket {
  if (socket) return socket;

  socket = io(BACKEND_URL, {
    transports: ["websocket", "polling"],
    autoConnect: true,
    reconnection: true,
    reconnectionAttempts: Infinity,
    reconnectionDelay: 1000,
  });

  socket.on("connect", () => useDisasterStore.getState().setConnected(true));
  socket.on("disconnect", () => useDisasterStore.getState().setConnected(false));

  socket.on("simulation:started", (payload: { depots?: unknown[]; vehicles?: unknown[] }) => {
    const st = useDisasterStore.getState();
    st.setSimRunning(true);
    if (Array.isArray(payload?.depots)) st.setDepots(payload.depots as any);
    if (Array.isArray(payload?.vehicles)) {
      for (const v of payload.vehicles) {
        const parsed = VehicleSchema.safeParse(v);
        if (parsed.success) st.upsertVehicle(parsed.data);
      }
    }
  });

  socket.on("simulation:stopped", () => {
    useDisasterStore.getState().setSimRunning(false);
  });

  socket.on("simulation:completed", () => {
    const st = useDisasterStore.getState();
    st.setSimRunning(false);
    st.addToast({
      level: "success",
      title: "Simulation Completed",
      message: "60-tick scenario replay finished.",
    });
  });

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

  socket.on("dispatch:plan_updated", (payload: { plan_version?: string; graph_version?: number }) => {
    const st = useDisasterStore.getState();
    if (payload?.plan_version) st.setPlanVersion(payload.plan_version);
    if (typeof payload?.graph_version === "number") st.setGraphVersion(payload.graph_version);
  });

  socket.on("vehicle:updated", (data: unknown) => {
    const parsed = VehicleSchema.safeParse(data);
    if (parsed.success) useDisasterStore.getState().upsertVehicle(parsed.data);
  });

  socket.on(
    "simulation:tick",
    (payload: { tick?: number; spike_active?: boolean; status?: string; depots?: unknown[]; vehicles?: unknown[] }) => {
      const st = useDisasterStore.getState();
      if (payload.status === "reset") {
        st.resetAll();
        if (Array.isArray(payload.depots)) st.setDepots(payload.depots as any);
        if (Array.isArray(payload.vehicles)) {
          for (const v of payload.vehicles) {
            const parsed = VehicleSchema.safeParse(v);
            if (parsed.success) st.upsertVehicle(parsed.data);
          }
        }
        return;
      }
      if (typeof payload.tick === "number") {
        st.setSimTick(payload.tick, Boolean(payload.spike_active));
      }
      if (Array.isArray(payload.depots)) {
        st.setDepots(payload.depots as any);
      }
    }
  );

  socket.on(
    "road:event",
    (payload: { event_id?: string; edge_id?: string; status?: string; ml_response?: { updated_graph_version?: number } }) => {
      useDisasterStore.getState().addRoadEvent({
        event_id: payload.event_id || "road_evt",
        edge_id: payload.edge_id,
        status: (payload.status as "open" | "degraded" | "blocked" | "unknown") || "unknown",
        graph_version: payload.ml_response?.updated_graph_version,
      });
    }
  );

  socket.on("route:updated", (payload: { graph_version?: number }) => {
    if (typeof payload?.graph_version === "number") {
      useDisasterStore.getState().setGraphVersion(payload.graph_version);
    }
  });

  socket.on("forecast:updated", (payload: { forecasts?: unknown[]; preposition_recommendations?: unknown[] }) => {
    const fcs = Array.isArray(payload?.forecasts)
      ? payload.forecasts.map((f) => ZoneForecastSchema.safeParse(f)).filter((r) => r.success).map((r) => r.data)
      : [];
    const preps = Array.isArray(payload?.preposition_recommendations)
      ? payload.preposition_recommendations
          .map((p) => PrepositionRecommendationSchema.safeParse(p))
          .filter((r) => r.success)
          .map((r) => r.data)
      : [];
    useDisasterStore.getState().setForecastPayload(fcs, preps);
  });

  socket.on("live-feeds:updated", (payload: unknown) => {
    if (payload && typeof payload === "object" && "active_mode" in payload) {
      useDisasterStore.getState().setLiveFeeds(payload as any);
    }
  });

  socket.on(
    "live:status",
    (payload: {
      operating_mode?: "LIVE_REAL_TIME" | "SCENARIO_REPLAY" | "SANDBOX";
      last_successful_sync?: string | null;
      next_sync_at?: string | null;
      feeds?: unknown;
    }) => {
      const st = useDisasterStore.getState();
      if (payload?.operating_mode) st.setOperatingMode(payload.operating_mode);
      st.setSyncTimings(payload?.last_successful_sync ?? st.lastSuccessfulSync, payload?.next_sync_at ?? st.nextSyncAt);
      if (payload?.feeds && typeof payload.feeds === "object" && "active_mode" in (payload.feeds as object)) {
        st.setLiveFeeds(payload.feeds as any);
      }
    }
  );

  socket.on("live:feed_updated", (payload: { synced_at?: string; next_sync_at?: string; active_mode?: string }) => {
    const st = useDisasterStore.getState();
    st.setSyncTimings(payload?.synced_at ?? st.lastSuccessfulSync, payload?.next_sync_at ?? st.nextSyncAt);
    if (payload && "active_mode" in payload) {
      st.setLiveFeeds(payload as any);
    }
  });

  socket.on("live:feed_error", (payload: { error?: string }) => {
    if (payload?.error) {
      useDisasterStore.getState().addToast({
        level: "warning",
        title: "Live Telemetry Sync Warning",
        message: payload.error,
      });
    }
  });

  socket.on("dispatch:override_applied", (payload: { override_id?: string; plan_version?: string; action_type?: string }) => {
    const st = useDisasterStore.getState();
    st.setError(null);
    if (payload?.plan_version) st.setPlanVersion(payload.plan_version);
    st.addToast({
      level: "info",
      title: "Coordinator Override Synced",
      message: `${payload?.action_type || "override"} (${payload?.override_id || ""}) applied on ${payload?.plan_version || "latest"}.`,
    });
  });

  socket.on("benchmark:failed", (payload: { error?: string }) => {
    const msg = payload?.error || "Benchmark failed";
    const st = useDisasterStore.getState();
    st.setError(msg);
    st.addToast({ level: "error", title: "Benchmark Execution Error", message: msg });
  });

  socket.on("system:error", (err: { event?: string; message?: string }) => {
    const msg = err?.message || "Unknown system error";
    const st = useDisasterStore.getState();
    st.setError(msg);
    st.addToast({
      level: "error",
      title: `System Error (${err?.event || "socket"})`,
      message: msg,
    });
  });

  return socket;
}
