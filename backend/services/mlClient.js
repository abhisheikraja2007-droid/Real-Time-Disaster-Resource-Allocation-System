import axios from "axios";
import { mlConfig } from "../config/mlConfig.js";
import {
  CoordinatorOverrideRequestSchema,
  ForecastRequestSchema,
  OptimizeRequestSchema,
  OptimizeResponseSchema,
  PrepositionApprovalRequestSchema,
  RoadEventRequestSchema,
  RoadEventResponseSchema,
  RouteQueryRequestSchema,
  TravelMatrixRequestSchema,
  TriageRequestSchema,
  TriageResponseSchema,
} from "../schemas/contracts.js";

export class MlServiceError extends Error {
  constructor(message, statusCode = 502, details = null) {
    super(message);
    this.name = "MlServiceError";
    this.statusCode = statusCode;
    this.details = details;
  }
}

const httpClient = axios.create({
  baseURL: mlConfig.baseUrl,
  timeout: mlConfig.timeoutMs,
  headers: { "Content-Type": "application/json" },
});

const inFlightOptimizeKeys = new Set();

function handleAxiosError(error, endpoint) {
  if (error instanceof MlServiceError) {
    throw error;
  }
  if (error.response) {
    console.error(`[mlClient] ${endpoint} returned ${error.response.status}:`, error.response.data);
    throw new MlServiceError(
      `ML Engine error on ${endpoint} (${error.response.status})`,
      error.response.status,
      error.response.data
    );
  }
  if (error.code === "ECONNABORTED" || error.code === "ECONNREFUSED") {
    console.error(`[mlClient] ${endpoint} unreachable (${error.code})`);
    throw new MlServiceError(`ML Engine unavailable at ${mlConfig.baseUrl}`, 503);
  }
  console.error(`[mlClient] ${endpoint} unexpected error:`, error.message);
  throw new MlServiceError(`ML Engine communication failure: ${error.message}`, 502);
}

function validateResponse(schema, data, endpoint) {
  const parsed = schema.safeParse(data);
  if (!parsed.success) {
    console.error(`[mlClient] Malformed response from ${endpoint}:`, parsed.error.flatten());
    throw new MlServiceError(`Malformed ML Engine response from ${endpoint}`, 502, parsed.error.flatten());
  }
  return parsed.data;
}

export async function checkMlHealth() {
  try {
    const res = await httpClient.get("/health");
    return res.data;
  } catch (err) {
    handleAxiosError(err, "/health");
  }
}

export async function triageIncidents(payload) {
  const reqParsed = TriageRequestSchema.safeParse(payload);
  if (!reqParsed.success) {
    throw new MlServiceError("Invalid triage request payload", 400, reqParsed.error.flatten());
  }
  try {
    const res = await httpClient.post("/api/ml/triage", reqParsed.data);
    return validateResponse(TriageResponseSchema, res.data, "/api/ml/triage");
  } catch (err) {
    handleAxiosError(err, "/api/ml/triage");
  }
}

export async function optimizeDispatch(payload, idempotencyKey = null) {
  const reqParsed = OptimizeRequestSchema.safeParse(payload);
  if (!reqParsed.success) {
    throw new MlServiceError("Invalid optimize request payload", 400, reqParsed.error.flatten());
  }
  if (idempotencyKey && inFlightOptimizeKeys.has(idempotencyKey)) {
    throw new MlServiceError("Duplicate optimization request in flight", 409);
  }
  if (idempotencyKey) {
    inFlightOptimizeKeys.add(idempotencyKey);
  }
  try {
    const res = await httpClient.post("/api/ml/optimize", reqParsed.data);
    return validateResponse(OptimizeResponseSchema, res.data, "/api/ml/optimize");
  } catch (err) {
    handleAxiosError(err, "/api/ml/optimize");
  } finally {
    if (idempotencyKey) {
      inFlightOptimizeKeys.delete(idempotencyKey);
    }
  }
}

export async function reportRoadEvent(payload) {
  const reqParsed = RoadEventRequestSchema.safeParse(payload);
  if (!reqParsed.success) {
    throw new MlServiceError("Invalid road-event request payload", 400, reqParsed.error.flatten());
  }
  try {
    const res = await httpClient.post("/api/ml/road-event", reqParsed.data);
    return validateResponse(RoadEventResponseSchema, res.data, "/api/ml/road-event");
  } catch (err) {
    handleAxiosError(err, "/api/ml/road-event");
  }
}

export async function computeTravelMatrix(payload) {
  const reqParsed = TravelMatrixRequestSchema.safeParse(payload);
  if (!reqParsed.success) {
    throw new MlServiceError("Invalid travel-matrix request payload", 400, reqParsed.error.flatten());
  }
  try {
    const res = await httpClient.post("/api/ml/travel-matrix", reqParsed.data);
    return res.data;
  } catch (err) {
    handleAxiosError(err, "/api/ml/travel-matrix");
  }
}

export async function computeRoute(payload) {
  const reqParsed = RouteQueryRequestSchema.safeParse(payload);
  if (!reqParsed.success) {
    throw new MlServiceError("Invalid route query payload", 400, reqParsed.error.flatten());
  }
  try {
    const res = await httpClient.post("/api/ml/route", reqParsed.data);
    return res.data;
  } catch (err) {
    handleAxiosError(err, "/api/ml/route");
  }
}

export async function getGraphStatus() {
  try {
    const res = await httpClient.get("/api/ml/graph-status");
    return res.data;
  } catch (err) {
    handleAxiosError(err, "/api/ml/graph-status");
  }
}

export async function getForecast(payload) {
  const reqParsed = ForecastRequestSchema.safeParse(payload);
  if (!reqParsed.success) {
    throw new MlServiceError("Invalid forecast request payload", 400, reqParsed.error.flatten());
  }
  try {
    const res = await httpClient.post("/api/ml/forecast", reqParsed.data);
    return res.data;
  } catch (err) {
    handleAxiosError(err, "/api/ml/forecast");
  }
}

export async function approvePreposition(payload) {
  const reqParsed = PrepositionApprovalRequestSchema.safeParse(payload);
  if (!reqParsed.success) {
    throw new MlServiceError("Invalid approval request payload", 400, reqParsed.error.flatten());
  }
  try {
    const res = await httpClient.post("/api/ml/forecast/approve", reqParsed.data);
    return res.data;
  } catch (err) {
    handleAxiosError(err, "/api/ml/forecast/approve");
  }
}

export async function getLiveFeedStatus() {
  try {
    const res = await httpClient.get("/api/ml/live-feeds/status");
    return res.data;
  } catch (err) {
    handleAxiosError(err, "/api/ml/live-feeds/status");
  }
}

export async function syncLiveFeeds(force = true) {
  try {
    const res = await httpClient.post(`/api/ml/live-feeds/sync?force=${Boolean(force)}`);
    return res.data;
  } catch (err) {
    handleAxiosError(err, "/api/ml/live-feeds/sync");
  }
}

export async function setLiveFeedMode(mode, reason = null) {
  try {
    const res = await httpClient.post("/api/ml/live-feeds/mode", { mode, reason });
    return res.data;
  } catch (err) {
    handleAxiosError(err, "/api/ml/live-feeds/mode");
  }
}

export async function submitOverride(payload, role = "coordinator") {
  const parsed = CoordinatorOverrideRequestSchema.safeParse(payload);
  if (!parsed.success) {
    throw new MlServiceError("Invalid override request payload", 400, parsed.error.flatten());
  }
  try {
    const res = await httpClient.post("/api/ml/overrides", parsed.data, {
      headers: { "x-coordinator-role": role },
    });
    return res.data;
  } catch (err) {
    handleAxiosError(err, "/api/ml/overrides");
  }
}

export async function getOverridesSummary() {
  try {
    const res = await httpClient.get("/api/ml/overrides/summary");
    return res.data;
  } catch (err) {
    handleAxiosError(err, "/api/ml/overrides/summary");
  }
}

export async function releaseAssignmentLock(lockId) {
  try {
    const res = await httpClient.post(`/api/ml/overrides/locks/${encodeURIComponent(lockId)}/release`);
    return res.data;
  } catch (err) {
    handleAxiosError(err, "/api/ml/overrides/locks/release");
  }
}

export async function runBenchmark(payload = {}) {
  try {
    const res = await httpClient.post("/api/ml/benchmark/run", payload, { timeout: 120000 });
    return res.data;
  } catch (err) {
    handleAxiosError(err, "/api/ml/benchmark/run");
  }
}

export async function getLatestBenchmark() {
  try {
    const res = await httpClient.get("/api/ml/benchmark/latest");
    return res.data;
  } catch (err) {
    handleAxiosError(err, "/api/ml/benchmark/latest");
  }
}
