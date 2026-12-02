import fs from "node:fs";
import path from "node:path";
import { serverConfig } from "../config/mlConfig.js";
import { getForecast, optimizeDispatch, reportRoadEvent, triageIncidents } from "./mlClient.js";

export class SimulationRunner {
  constructor(io) {
    this.io = io;
    this.timer = null;
    this.running = false;
    this.tickIndex = 0;
    this.scenario = null;
    this.incidents = [];
    this.depots = [];
    this.vehicles = [];
    this.zones = [];
    this.isTickBusy = false;
  }

  loadScenario() {
    const resolved = path.resolve(process.cwd(), serverConfig.simScenarioPath);
    if (!fs.existsSync(resolved)) {
      throw new Error(`Simulation scenario not found at ${resolved}`);
    }
    const raw = fs.readFileSync(resolved, "utf-8");
    this.scenario = JSON.parse(raw);
    this.resetState();
  }

  resetState() {
    if (!this.scenario) {
      return;
    }
    this.tickIndex = 0;
    this.incidents = [];
    this.zones = [];
    this.depots = structuredClone(this.scenario.baseline.depots);
    this.vehicles = structuredClone(this.scenario.baseline.vehicles);
  }

  start() {
    if (this.running) {
      return;
    }
    if (!this.scenario) {
      this.loadScenario();
    }
    this.running = true;
    this.io.emit("simulation:started", {
      tick: this.tickIndex,
      depots: this.depots,
      vehicles: this.vehicles,
    });
    this.timer = setInterval(() => {
      void this.step();
    }, serverConfig.simTickMs);
  }

  stop() {
    this.running = false;
    if (this.timer) {
      clearInterval(this.timer);
      this.timer = null;
    }
    this.io.emit("simulation:stopped", { tick: this.tickIndex });
  }

  reset() {
    this.stop();
    if (!this.scenario) {
      this.loadScenario();
    } else {
      this.resetState();
    }
    this.io.emit("simulation:tick", {
      tick: 0,
      status: "reset",
      zones: this.zones,
      vehicles: this.vehicles,
      depots: this.depots,
    });
  }

  async step() {
    if (!this.running || this.isTickBusy || !this.scenario) {
      return;
    }
    if (this.tickIndex >= this.scenario.timeline.length) {
      this.stop();
      this.io.emit("simulation:completed", {
        scenario_id: this.scenario.scenario_id,
        total_ticks: this.scenario.timeline.length,
        total_incidents: this.incidents.length,
      });
      return;
    }

    this.isTickBusy = true;
    const tickData = this.scenario.timeline[this.tickIndex];
    this.tickIndex += 1;

    try {
      for (const inc of tickData.new_incidents) {
        this.incidents.push(inc);
        this.io.emit("incident:received", inc);
      }

      for (const re of tickData.road_events) {
        const roadRes = await reportRoadEvent({
          event_id: re.event_id,
          edge_id: re.edge_id,
          event_type: re.event_type,
          severity: re.severity,
          status: re.status,
          risk_multiplier: re.status === "blocked" ? 10.0 : 1.8,
        });
        this.io.emit("road:event", { ...re, ml_response: roadRes });
        if (roadRes.rerouting_required) {
          this.io.emit("route:updated", {
            event_id: re.event_id,
            affected_routes: roadRes.affected_routes,
            graph_version: roadRes.updated_graph_version,
          });
        }
      }

      const triageRes = await triageIncidents({
        incidents: this.incidents,
        timestamp: tickData.timestamp,
        simulation_mode: true,
      });
      this.zones = triageRes.zones;
      this.io.emit("incident:triaged", {
        tick: tickData.tick,
        processed_count: triageRes.processed_count,
        duplicate_count: triageRes.duplicate_count,
      });
      this.io.emit("zone:updated", { zones: this.zones });

      if (this.zones.length > 0) {
        const optRes = await optimizeDispatch(
          {
            zones: this.zones,
            depots: this.depots,
            vehicles: this.vehicles,
            road_segments: [],
            simulation_mode: true,
          },
          `sim_tick_${tickData.tick}`
        );
        if (optRes.plan_version) {
          this.io.emit("dispatch:plan_updated", {
            plan_version: optRes.plan_version,
            previous_plan_version: optRes.previous_plan_version,
            graph_version: optRes.graph_version,
            diffs: optRes.diffs,
            unfulfilled_demand: optRes.unfulfilled_demand,
            timestamp: tickData.timestamp,
          });
        }
        for (const decision of optRes.decisions) {
          this.io.emit("dispatch:created", decision);
          this.io.emit("dispatch:vehicle_assignment_updated", {
            vehicle_id: decision.vehicle_id,
            plan_version: optRes.plan_version,
            assignment: decision,
            timestamp: tickData.timestamp,
          });
          const veh = this.vehicles.find((v) => v.vehicle_id === decision.vehicle_id);
          if (veh) {
            veh.status = "en_route";
            veh.assigned_route = decision.route_coords;
            this.io.emit("vehicle:updated", veh);
          }
        }

        if (tickData.tick % 5 === 0) {
          const fcRes = await getForecast({
            zone_ids: this.zones.slice(0, 10).map((z) => z.zone_id),
            include_prepositioning: true,
            zones: this.zones,
            depots: this.depots,
            vehicles: this.vehicles,
          });
          this.io.emit("forecast:updated", fcRes);
        }
      }

      this.io.emit("simulation:tick", {
        tick: tickData.tick,
        timestamp: tickData.timestamp,
        spike_active: tickData.spike_active,
        incident_count: this.incidents.length,
        zone_count: this.zones.length,
        depots: this.depots,
      });
    } catch (err) {
      this.io.emit("system:error", {
        tick: tickData.tick,
        message: err.message || "Simulation tick error",
      });
    } finally {
      this.isTickBusy = false;
    }
  }
}
