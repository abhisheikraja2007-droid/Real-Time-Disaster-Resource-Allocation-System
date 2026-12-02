import dotenv from "dotenv";

dotenv.config();

const rawMlUrl = process.env.ML_ENGINE_URL || "http://127.0.0.1:8000";
const normalizedMlUrl =
  rawMlUrl.startsWith("http://") || rawMlUrl.startsWith("https://")
    ? rawMlUrl
    : `http://${rawMlUrl}`;

export const mlConfig = {
  baseUrl: normalizedMlUrl,
  timeoutMs: Number(process.env.ML_ENGINE_TIMEOUT_MS || 5000),
};

export const serverConfig = {
  port: Number(process.env.PORT || 5000),
  corsOrigin: process.env.CORS_ORIGIN || "http://localhost:5173",
  simScenarioPath: process.env.SIM_SCENARIO_PATH || "../ml-engine/data/sim_scenario_01.json",
  simTickMs: Number(process.env.SIM_TICK_MS || 1000),
  operatingMode: process.env.OPERATING_MODE || "LIVE_REAL_TIME",
  liveMonitoringEnabled: process.env.LIVE_MONITORING_ENABLED !== "false",
  livePollIntervalMs: Math.max(5000, Number(process.env.LIVE_POLL_INTERVAL_MS || 30000)),
};
