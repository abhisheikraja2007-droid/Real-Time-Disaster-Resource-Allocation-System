import express from "express";
import {
  approvePreposition,
  checkMlHealth,
  computeRoute,
  computeTravelMatrix,
  getBenchmarkJobStatus,
  getForecast,
  getGraphStatus,
  getLatestBenchmark,
  getLiveFeedStatus,
  getOverridesSummary,
  MlServiceError,
  optimizeDispatch,
  releaseAssignmentLock,
  reportRoadEvent,
  runBenchmark,
  setLiveFeedMode,
  submitOverride,
  syncLiveFeeds,
  triageIncidents,
} from "../services/mlClient.js";

const router = express.Router();

function sendError(res, err) {
  if (err instanceof MlServiceError) {
    return res.status(err.statusCode).json({
      success: false,
      error: err.message,
      details: err.details,
    });
  }
  return res.status(500).json({
    success: false,
    error: err.message || "Internal server error",
  });
}

router.get("/health", async (_req, res) => {
  try {
    const data = await checkMlHealth();
    res.json({ success: true, ml_engine: data });
  } catch (err) {
    sendError(res, err);
  }
});

router.post("/triage", async (req, res) => {
  try {
    const data = await triageIncidents(req.body);
    res.json(data);
  } catch (err) {
    sendError(res, err);
  }
});

router.post("/optimize", async (req, res) => {
  try {
    const idempotencyKey = req.headers["x-idempotency-key"] || null;
    const data = await optimizeDispatch(req.body, idempotencyKey);
    res.json(data);
  } catch (err) {
    sendError(res, err);
  }
});

router.post("/road-event", async (req, res) => {
  try {
    const data = await reportRoadEvent(req.body);
    res.json(data);
  } catch (err) {
    sendError(res, err);
  }
});

router.post("/travel-matrix", async (req, res) => {
  try {
    const data = await computeTravelMatrix(req.body);
    res.json(data);
  } catch (err) {
    sendError(res, err);
  }
});

router.post("/route", async (req, res) => {
  try {
    const data = await computeRoute(req.body);
    res.json(data);
  } catch (err) {
    sendError(res, err);
  }
});

router.get("/graph-status", async (_req, res) => {
  try {
    const data = await getGraphStatus();
    res.json(data);
  } catch (err) {
    sendError(res, err);
  }
});

router.post("/forecast", async (req, res) => {
  try {
    const data = await getForecast(req.body);
    res.json(data);
  } catch (err) {
    sendError(res, err);
  }
});

router.post("/forecast/approve", async (req, res) => {
  try {
    const data = await approvePreposition(req.body);
    res.json(data);
  } catch (err) {
    sendError(res, err);
  }
});

router.get("/live-feeds/status", async (_req, res) => {
  try {
    const data = await getLiveFeedStatus();
    res.json(data);
  } catch (err) {
    sendError(res, err);
  }
});

router.post("/live-feeds/sync", async (req, res) => {
  try {
    const data = await syncLiveFeeds(req.query.force !== "false");
    const io = req.app.get("io");
    if (io && data?.status) {
      io.emit("live-feeds:updated", data.status);
    }
    res.json(data);
  } catch (err) {
    sendError(res, err);
  }
});

router.post("/live-feeds/mode", async (req, res) => {
  try {
    const data = await setLiveFeedMode(req.body?.mode, req.body?.reason || null);
    const io = req.app.get("io");
    if (io && data) {
      io.emit("live-feeds:updated", data);
    }
    res.json(data);
  } catch (err) {
    sendError(res, err);
  }
});

router.post("/overrides", async (req, res) => {
  try {
    const role = req.headers["x-coordinator-role"] || "coordinator";
    const data = await submitOverride(req.body, String(role));
    const io = req.app.get("io");
    if (io && data?.success && data?.audit_record) {
      io.emit("dispatch:override_applied", {
        override_id: data.audit_record.override_id,
        plan_version: data.plan_version,
        action_type: data.audit_record.action_type,
        affected_zone_ids: data.audit_record.affected_zone_ids || [],
        affected_vehicle_ids: data.audit_record.affected_vehicle_ids || [],
        execution_status: data.audit_record.execution_status,
        timestamp_utc: data.audit_record.timestamp_utc,
      });
    }
    res.json(data);
  } catch (err) {
    sendError(res, err);
  }
});

router.get("/overrides/summary", async (_req, res) => {
  try {
    const data = await getOverridesSummary();
    res.json(data);
  } catch (err) {
    sendError(res, err);
  }
});

router.post("/overrides/locks/:lockId/release", async (req, res) => {
  try {
    const data = await releaseAssignmentLock(req.params.lockId);
    res.json(data);
  } catch (err) {
    sendError(res, err);
  }
});

router.post("/benchmark/run", async (req, res) => {
  try {
    const asyncJob = req.query.async_job !== "false";
    const io = req.app.get("io");
    if (io) {
      io.emit("benchmark:started", { scenario_id: req.body?.scenario_id || "sim_scenario_01" });
    }
    const data = await runBenchmark(req.body || {}, asyncJob);
    if (!asyncJob && io && data?.benchmark_id) {
      io.emit("benchmark:completed", { benchmark_id: data.benchmark_id, scenario_id: data.scenario_id });
    }
    res.json(data);
  } catch (err) {
    const io = req.app.get("io");
    if (io) {
      io.emit("benchmark:failed", { error: err?.message || "Benchmark failed" });
    }
    sendError(res, err);
  }
});

router.get("/benchmark/status/:jobId", async (req, res) => {
  try {
    const data = await getBenchmarkJobStatus(req.params.jobId);
    const io = req.app.get("io");
    if (io && data?.status === "completed" && data?.report) {
      io.emit("benchmark:completed", {
        benchmark_id: data.report.benchmark_id,
        scenario_id: data.report.scenario_id,
      });
    }
    res.json(data);
  } catch (err) {
    sendError(res, err);
  }
});

router.get("/benchmark/latest", async (_req, res) => {
  try {
    const data = await getLatestBenchmark();
    res.json(data);
  } catch (err) {
    sendError(res, err);
  }
});

export default router;
