import express from "express";
import {
  approvePreposition,
  checkMlHealth,
  computeRoute,
  computeTravelMatrix,
  getForecast,
  getGraphStatus,
  getLiveFeedStatus,
  MlServiceError,
  optimizeDispatch,
  reportRoadEvent,
  setLiveFeedMode,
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
    res.json(data);
  } catch (err) {
    sendError(res, err);
  }
});

router.post("/live-feeds/mode", async (req, res) => {
  try {
    const data = await setLiveFeedMode(req.body?.mode, req.body?.reason || null);
    res.json(data);
  } catch (err) {
    sendError(res, err);
  }
});

export default router;
