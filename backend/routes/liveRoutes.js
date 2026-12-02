import express from "express";
import { LiveSOSRequestSchema, RoadblockReportRequestSchema } from "../schemas/contracts.js";

const router = express.Router();

// Lightweight in-memory rate limiter for public /api/sos (30 req/min per IP)
const sosRateWindow = new Map();
const RATE_LIMIT_MAX = 30;
const RATE_WINDOW_MS = 60_000;

function checkRateLimit(ip) {
  const now = Date.now();
  const entry = sosRateWindow.get(ip);
  if (!entry || now - entry.start > RATE_WINDOW_MS) {
    sosRateWindow.set(ip, { start: now, count: 1 });
    return true;
  }
  if (entry.count >= RATE_LIMIT_MAX) return false;
  entry.count += 1;
  return true;
}

router.get("/live/status", (req, res) => {
  const poller = req.app.get("livePoller");
  const orchestrator = req.app.get("liveOrchestrator");
  res.json({
    success: true,
    poller: poller ? poller.getPollerStatus() : null,
    snapshot: orchestrator ? orchestrator.getLiveStateSnapshot() : null,
  });
});

router.post("/live/mode", async (req, res) => {
  const mode = req.body?.mode;
  if (!["LIVE_REAL_TIME", "SCENARIO_REPLAY", "SANDBOX"].includes(mode)) {
    return res.status(400).json({ success: false, error: "Invalid operating mode" });
  }
  const poller = req.app.get("livePoller");
  if (poller) {
    poller.setOperatingMode(mode);
    if (mode === "LIVE_REAL_TIME") {
      void poller.pollOnce(false);
    }
  }
  return res.json({ success: true, operating_mode: mode });
});

router.post("/sos", async (req, res) => {
  const ip = req.ip || req.socket?.remoteAddress || "unknown";
  if (!checkRateLimit(ip)) {
    return res.status(429).json({
      success: false,
      error: "Rate limit exceeded for SOS submissions. Please wait a moment.",
    });
  }

  const parsed = LiveSOSRequestSchema.safeParse(req.body);
  if (!parsed.success) {
    return res.status(400).json({
      success: false,
      error: "Invalid SOS submission payload",
      details: parsed.error.flatten(),
    });
  }

  const orchestrator = req.app.get("liveOrchestrator");
  if (!orchestrator) {
    return res.status(503).json({ success: false, error: "Live orchestrator not initialized" });
  }

  try {
    const result = await orchestrator.processCitizenSOS(parsed.data);
    return res.status(201).json({ success: true, ...result });
  } catch (err) {
    return res.status(500).json({
      success: false,
      error: err?.message || "Failed to process citizen SOS",
    });
  }
});

router.post("/responder/roadblock", async (req, res) => {
  const parsed = RoadblockReportRequestSchema.safeParse(req.body);
  if (!parsed.success) {
    return res.status(400).json({
      success: false,
      error: "Invalid roadblock report payload",
      details: parsed.error.flatten(),
    });
  }

  const orchestrator = req.app.get("liveOrchestrator");
  if (!orchestrator) {
    return res.status(503).json({ success: false, error: "Live orchestrator not initialized" });
  }

  try {
    const result = await orchestrator.processResponderRoadblock(parsed.data);
    if (!result.success) {
      return res.status(result.status || 400).json({ success: false, error: result.error });
    }
    return res.status(201).json(result);
  } catch (err) {
    return res.status(500).json({
      success: false,
      error: err?.message || "Failed to process roadblock report",
    });
  }
});

export default router;
