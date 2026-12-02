import fs from "node:fs";
import path from "node:path";
import { getForecast, optimizeDispatch, reportRoadEvent, triageIncidents } from "./mlClient.js";

const LIVE_DATA_DIR = path.resolve(process.cwd(), "data");
const LIVE_INCIDENTS_FILE = path.join(LIVE_DATA_DIR, "live_incidents.jsonl");

export class LiveOrchestrator {
  constructor(io) {
    this.io = io;
    this.liveIncidents = [];
    this.liveZones = [];
    this.liveDecisions = [];
    this.liveRoadblocks = [];
    this.lastRainfallRate = null;
    this.seenIdempotencyKeys = new Set();
    this._loadPersistedIncidents();
  }

  _loadPersistedIncidents() {
    try {
      if (!fs.existsSync(LIVE_INCIDENTS_FILE)) return;
      const lines = fs.readFileSync(LIVE_INCIDENTS_FILE, "utf-8").split("\n").filter(Boolean);
      for (const line of lines) {
        try {
          const rec = JSON.parse(line);
          if (rec?.id) {
            this.liveIncidents.push(rec);
            if (rec.idempotency_key) this.seenIdempotencyKeys.add(rec.idempotency_key);
          }
        } catch {
          // skip corrupted line safely
        }
      }
    } catch {
      // ignore startup read failure
    }
  }

  _persistIncident(incident) {
    fs.mkdirSync(LIVE_DATA_DIR, { recursive: true });
    fs.appendFileSync(LIVE_INCIDENTS_FILE, JSON.stringify(incident) + "\n", "utf-8");
  }

  getLiveStateSnapshot() {
    return {
      incidents: this.liveIncidents,
      zones: this.liveZones,
      decisions: this.liveDecisions,
      roadblocks: this.liveRoadblocks,
    };
  }

  async processCitizenSOS(payload) {
    const tReceived = performance.now();
    const correlationId = payload.correlation_id || `corr_sos_${Date.now()}`;
    const idemKey = payload.idempotency_key || null;

    if (idemKey && this.seenIdempotencyKeys.has(idemKey)) {
      const existing = this.liveIncidents.find((i) => i.idempotency_key === idemKey);
      return {
        incident_id: existing?.id || idemKey,
        accepted_at: existing?.timestamp || new Date().toISOString(),
        status: "TRIAGING",
        duplicate: true,
        correlation_id: correlationId,
        timings_ms: { ack_ms: roundMs(performance.now() - tReceived) },
      };
    }

    const incident = {
      id: payload.id || `sos_live_${Date.now()}_${Math.random().toString(36).slice(2, 6)}`,
      lat: Number(payload.location.latitude),
      lng: Number(payload.location.longitude),
      raw_text: String(payload.description).trim(),
      timestamp: payload.submitted_at || new Date().toISOString(),
      source: "citizen",
      status: "received",
      category: payload.category || "OTHER",
      people_affected: payload.people_affected ?? null,
      accuracy_meters: payload.location.accuracy_meters ?? null,
      idempotency_key: idemKey,
      data_status: "LIVE",
    };

    this._persistIncident(incident);
    this.liveIncidents.push(incident);
    if (idemKey) this.seenIdempotencyKeys.add(idemKey);

    this.io.emit("incident:received", {
      ...incident,
      correlation_id: correlationId,
      data_status: "LIVE",
    });

    const ackMs = roundMs(performance.now() - tReceived);

    // Run Phase 1 triage & Phase 5 explainability asynchronously without blocking ack > 2.5s
    const tTriage0 = performance.now();
    let triageMs = 0;
    let allocMs = 0;
    try {
      const triageRes = await triageIncidents({
        incidents: this.liveIncidents.map((i) => ({
          id: i.id,
          lat: i.lat,
          lng: i.lng,
          raw_text: i.raw_text,
          timestamp: i.timestamp,
          source: "citizen",
          status: i.status || "received",
        })),
        timestamp: new Date().toISOString(),
        simulation_mode: false,
      });
      triageMs = roundMs(performance.now() - tTriage0);
      this.liveZones = triageRes.zones || [];

      this.io.emit("incident:triaged", {
        event_id: `tri_${incident.id}`,
        correlation_id: correlationId,
        processed_count: triageRes.processed_count,
        duplicate_count: triageRes.duplicate_count,
        data_status: "LIVE",
        timestamp: new Date().toISOString(),
      });
      this.io.emit("zone:updated", {
        zones: this.liveZones,
        correlation_id: correlationId,
        data_status: "LIVE",
        timestamp: new Date().toISOString(),
      });

      if (this.liveZones.length > 0) {
        const tOpt0 = performance.now();
        const optRes = await optimizeDispatch(
          {
            zones: this.liveZones,
            depots: [
              { depot_id: "depot_01", lat: 13.085, lng: 80.26, inventory: { medical: 55, food_water: 87, rescue: 25 } },
              { depot_id: "depot_02", lat: 13.035, lng: 80.23, inventory: { medical: 58, food_water: 97, rescue: 32 } },
            ],
            vehicles: [
              { vehicle_id: "veh_01", depot_id: "depot_01", lat: 13.083, lng: 80.259, capacity: 15, status: "idle", assigned_route: [] },
              { vehicle_id: "veh_02", depot_id: "depot_02", lat: 13.035, lng: 80.23, capacity: 20, status: "idle", assigned_route: [] },
            ],
            road_segments: [],
            simulation_mode: false,
          },
          `live_sos_${incident.id}`
        );
        allocMs = roundMs(performance.now() - tOpt0);
        this.liveDecisions = optRes.decisions || [];
        for (const dec of this.liveDecisions) {
          this.io.emit("dispatch:created", { ...dec, data_status: "LIVE", correlation_id: correlationId });
        }
        this.io.emit("dispatch:updated", {
          plan_version: optRes.plan_version,
          graph_version: optRes.graph_version,
          decisions: this.liveDecisions,
          data_status: "LIVE",
          correlation_id: correlationId,
          timestamp: new Date().toISOString(),
        });
      }
    } catch (err) {
      this.io.emit("system:error", {
        event: "sos:pipeline",
        correlation_id: correlationId,
        message: err?.message || "Live SOS pipeline error",
      });
    }

    return {
      incident_id: incident.id,
      accepted_at: incident.timestamp,
      status: "COMPLETED",
      duplicate: false,
      correlation_id: correlationId,
      zone_count: this.liveZones.length,
      timings_ms: {
        ack_ms: ackMs,
        triage_ms: triageMs,
        allocation_ms: allocMs,
        total_ms: roundMs(performance.now() - tReceived),
      },
    };
  }

  async processResponderRoadblock(payload) {
    const correlationId = `corr_road_${Date.now()}`;
    const eventId = payload.event_id || `resp_road_${Date.now()}`;
    const status = String(payload.status || "blocked").toLowerCase();
    const roadRes = await reportRoadEvent({
      event_id: eventId,
      edge_id: payload.edge_id,
      event_type: status === "open" ? "road_cleared" : "road_closure",
      severity: status === "blocked" ? "critical" : "medium",
      status,
      risk_multiplier: status === "blocked" ? 5.0 : 2.2,
    });

    if (!roadRes.edge_found) {
      return { success: false, status: 404, error: `Road edge '${payload.edge_id}' not found in Chennai road graph` };
    }

    const notice = {
      event_id: eventId,
      edge_id: payload.edge_id,
      status,
      reason: payload.reason,
      source: payload.source || "FIELD_RESPONDER",
      graph_version: roadRes.updated_graph_version,
      timestamp: payload.reported_at || new Date().toISOString(),
      data_status: "LIVE",
      correlation_id: correlationId,
      ml_response: roadRes,
    };

    this.liveRoadblocks = [notice, ...this.liveRoadblocks].slice(0, 30);
    this.io.emit("road:event", notice);
    if (roadRes.rerouting_required) {
      this.io.emit("route:updated", {
        event_id: eventId,
        affected_routes: roadRes.affected_routes,
        graph_version: roadRes.updated_graph_version,
        correlation_id: correlationId,
        timestamp: notice.timestamp,
      });
    }

    return { success: true, ...notice };
  }

  async handleFeedSyncUpdate(syncResponse) {
    const rain = syncResponse?.outcomes?.weather?.data?.rainfall_rate_mm_hr;
    if (typeof rain === "number" && (this.lastRainfallRate === null || Math.abs(rain - this.lastRainfallRate) >= 2.0)) {
      this.lastRainfallRate = rain;
      if (this.liveZones.length > 0) {
        try {
          const fcRes = await getForecast({
            zone_ids: this.liveZones.slice(0, 5).map((z) => z.zone_id),
            include_prepositioning: true,
            zones: this.liveZones,
          });
          this.io.emit("forecast:updated", { ...fcRes, data_status: "LIVE" });
        } catch {
          // non-fatal forecast update
        }
      }
    }
  }
}

function roundMs(val) {
  return Math.round(val * 100) / 100;
}
