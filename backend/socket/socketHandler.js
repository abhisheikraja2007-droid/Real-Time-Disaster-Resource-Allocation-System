import { SOSIncidentSchema } from "../schemas/contracts.js";
import { triageIncidents } from "../services/mlClient.js";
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

    socket.on("disconnect", (reason) => {
      console.log(`[socket.io] Client disconnected: ${socket.id} (${reason})`);
    });
  });

  return { runner };
}
