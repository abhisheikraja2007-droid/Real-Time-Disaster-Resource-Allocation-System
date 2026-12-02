import express from "express";
import {
  checkMlHealth,
  MlServiceError,
  optimizeDispatch,
  reportRoadEvent,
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

export default router;
