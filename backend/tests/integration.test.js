import assert from "node:assert/strict";
import { spawn } from "node:child_process";
import path from "node:path";
import test from "node:test";
import {
  SOSIncidentSchema,
  TriageResponseSchema,
  ZoneStateSchema,
} from "../schemas/contracts.js";
import { checkMlHealth, getForecast, optimizeDispatch, reportRoadEvent, triageIncidents } from "../services/mlClient.js";

test("Zod contracts validate valid payloads and reject invalid coordinates", () => {
  const valid = SOSIncidentSchema.safeParse({
    id: "sos_test_1",
    lat: 13.0827,
    lng: 80.2707,
    raw_text: "Need medical help urgently.",
    timestamp: "2026-12-02T04:30:00Z",
    source: "citizen",
    status: "received",
  });
  assert.equal(valid.success, true);

  const invalid = SOSIncidentSchema.safeParse({
    id: "sos_bad",
    lat: 120.0,
    lng: 80.27,
    raw_text: "bad",
    timestamp: "2026-12-02T04:30:00Z",
    source: "citizen",
  });
  assert.equal(invalid.success, false);

  const invalidZone = ZoneStateSchema.safeParse({
    zone_id: "invalid",
    center_lat: 13.08,
    center_lng: 80.27,
    urgency_score: 50,
    demand_vector: { medical: 1, food_water: 1, rescue: 1, shelter: 0 },
    unfulfilled_time_mins: 5,
  });
  assert.equal(invalidZone.success, false);
});

test("Node mlClient integrates with running Python FastAPI ML Engine", async () => {
  const mlDir = path.resolve(process.cwd(), "..", "ml-engine");
  const pythonExe = path.join(mlDir, ".venv", "Scripts", "python.exe");
  const proc = spawn(pythonExe, ["-m", "uvicorn", "main:app", "--host", "127.0.0.1", "--port", "8000"], {
    cwd: mlDir,
    stdio: "ignore",
  });

  const waitForHealth = async () => {
    for (let i = 0; i < 60; i++) {
      try {
        return await checkMlHealth();
      } catch {
        await new Promise((r) => setTimeout(r, 500));
      }
    }
    throw new Error("ML Engine did not become healthy in time");
  };

  try {
    const health = await waitForHealth();
    assert.equal(health.status, "healthy");
    assert.equal(health.phase, 4);

    const now = "2026-12-02T04:30:00Z";
    const triage = await triageIncidents({
      incidents: [
        {
          id: "sos_node_1",
          lat: 13.0827,
          lng: 80.2707,
          raw_text: "people trapped in water",
          timestamp: now,
          source: "citizen",
          status: "received",
        },
      ],
      timestamp: now,
      simulation_mode: true,
    });
    assert.equal(TriageResponseSchema.safeParse(triage).success, true);
    assert.equal(triage.zones.length, 1);

    const opt = await optimizeDispatch(
      {
        zones: triage.zones,
        depots: [
          {
            depot_id: "depot_01",
            lat: 13.085,
            lng: 80.26,
            inventory: { medical: 10, food_water: 20, rescue: 10 },
          },
        ],
        vehicles: [
          {
            vehicle_id: "veh_01",
            depot_id: "depot_01",
            lat: 13.085,
            lng: 80.26,
            capacity: 12,
            status: "idle",
            assigned_route: [],
          },
        ],
        road_segments: [],
        simulation_mode: true,
      },
      "node_test_key_1"
    );
    assert.ok(opt.decisions.length >= 1);

    const roadRes = await reportRoadEvent({
      event_id: "node_re_1",
      edge_id: "edge_001",
      event_type: "road_closure",
      severity: "high",
      status: "blocked",
      risk_multiplier: 5.0,
    });
    assert.equal(roadRes.edge_found, true);

    const fcRes = await getForecast({
      zone_ids: triage.zones.map((z) => z.zone_id),
      include_prepositioning: false,
    });
    assert.equal(fcRes.success, true);
    assert.equal(fcRes.forecasts.length, 1);
  } finally {
    proc.kill();
  }
});
