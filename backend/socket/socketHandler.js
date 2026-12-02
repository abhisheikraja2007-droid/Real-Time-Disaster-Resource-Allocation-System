import { RoadEventRequestSchema, SOSIncidentSchema } from "../schemas/contracts.js";
import { optimizeDispatch, reportRoadEvent, triageIncidents } from "../services/mlClient.js";
import { SimulationRunner } from "../services/simulationRunner.js";

export function registerSocketHandlers(io) {
  const runner = new SimulationRunner(io);
  const liveIncidents = [];

  io.on("connection", (socket) => {
    console.log(`[socket.io] Client connected: ${socket.id}`);

    socket.on("sos:submit", async (payload) => {
      const parsed = SOSIncidentSchema.safeParse(payload);
      if (!parsed.success) {
        socket.emit("system:error", {
          event: "sos:submit",
          message: "Invalid SOS incident payload",
          details: parsed.error.flatten(),
        });
        return;
      }

      const incident = parsed.data;
      liveIncidents.push(incident);
      io.emit("incident:received", incident);

      try {
        const triageRes = await triageIncidents({
          incidents: liveIncidents,
          timestamp: new Date().toISOString(),
          simulation_mode: false,
        });
        io.emit("incident:triaged", {
          processed_count: triageRes.processed_count,
          duplicate_count: triageRes.duplicate_count,
        });
        io.emit("zone:updated", { zones: triageRes.zones });
      } catch (err) {
        socket.emit("system:error", {
          event: "sos:submit",
          message: err.message || "Failed to triage SOS incident",
        });
      }
    });

    socket.on("simulation:start", () => {
      try {
        runner.start();
      } catch (err) {
        socket.emit("system:error", {
          event: "simulation:start",
          message: err.message,
        });
      }
    });

    socket.on("simulation:stop", () => {
      runner.stop();
    });

    socket.on("simulation:reset", () => {
      try {
        runner.reset();
      } catch (err) {
        socket.emit("system:error", {
          event: "simulation:reset",
          message: err.message,
        });
      }
    });

    socket.on("road:event", async (payload) => {
      const parsed = RoadEventRequestSchema.safeParse(payload);
      if (!parsed.success) {
        socket.emit("system:error", {
          event: "road:event",
          message: "Invalid road:event payload",
          details: parsed.error.flatten(),
        });
        return;
      }
      try {
        const roadRes = await reportRoadEvent(parsed.data);
        io.emit("road:event", { ...parsed.data, ml_response: roadRes });
        if (roadRes.rerouting_required) {
          io.emit("route:updated", {
            event_id: parsed.data.event_id,
            affected_routes: roadRes.affected_routes,
            graph_version: roadRes.updated_graph_version,
          });
        }
      } catch (err) {
        socket.emit("system:error", {
          event: "road:event",
          message: err.message || "Failed to process road event",
        });
      }
    });

    socket.on("vehicle:status_update", async (payload) => {
      try {
        const { vehicle_id, status } = payload || {};
        if (!vehicle_id || !["idle", "en_route", "returning"].includes(status)) {
          socket.emit("system:error", { event: "vehicle:status_update", message: "Invalid vehicle status update" });
          return;
        }
        if (!runner.scenario) runner.loadScenario();
        const veh = runner.vehicles.find((v) => v.vehicle_id === vehicle_id);
        if (veh) {
          veh.status = status;
          if (status === "idle") veh.assigned_route = [];
          io.emit("vehicle:updated", veh);
        }
        if (status === "idle" && runner.zones.length > 0) {
          const optRes = await optimizeDispatch(
            {
              zones: runner.zones,
              depots: runner.depots,
              vehicles: runner.vehicles,
              road_segments: [],
              simulation_mode: true,
            },
            `veh_reopt_${vehicle_id}_${Date.now()}`
          );
          if (optRes.plan_version) {
            io.emit("dispatch:plan_updated", {
              plan_version: optRes.plan_version,
              previous_plan_version: optRes.previous_plan_version,
              graph_version: optRes.graph_version,
              diffs: optRes.diffs,
              timestamp: new Date().toISOString(),
            });
          }
          for (const decision of optRes.decisions) {
            io.emit("dispatch:created", decision);
          }
        }
      } catch (err) {
        socket.emit("system:error", {
          event: "vehicle:status_update",
          message: err.message || "Vehicle status update failed",
        });
      }
    });

    socket.on("disconnect", (reason) => {
      console.log(`[socket.io] Client disconnected: ${socket.id} (${reason})`);
    });
  });

  return { runner };
}
