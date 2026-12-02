import { z } from "zod";

export const CoordinateSchema = z.object({
  lat: z.number().min(-90).max(90),
  lng: z.number().min(-180).max(180),
});

export const DemandVectorSchema = z.object({
  medical: z.number().int().min(0),
  food_water: z.number().int().min(0),
  rescue: z.number().int().min(0),
  shelter: z.number().int().min(0),
});

export const SOSIncidentSchema = z.object({
  id: z.string().min(1),
  lat: z.number().min(-90).max(90),
  lng: z.number().min(-180).max(180),
  raw_text: z.string().min(1),
  timestamp: z.string(),
  source: z.enum(["citizen", "sensor", "responder"]),
  status: z.enum(["received", "verified", "dispatched", "resolved"]),
  duplicate_of: z.string().nullable().optional(),
  related_incident_id: z.string().nullable().optional(),
});

export const VulnerabilityFlagSchema = z.object({
  detected: z.boolean(),
  confidence: z.number().min(0).max(1),
  evidence_terms: z.array(z.string()).default([]),
});

export const ZoneStateSchema = z.object({
  zone_id: z.string().regex(/^[0-9a-fA-F]{15}$/),
  center_lat: z.number().min(-90).max(90),
  center_lng: z.number().min(-180).max(180),
  urgency_score: z.number().min(0).max(100),
  demand_vector: DemandVectorSchema,
  unfulfilled_time_mins: z.number().min(0),
  incident_count: z.number().int().min(0),
  corroboration_count: z.number().int().min(0).optional(),
  vulnerability_flags: z.record(z.string(), VulnerabilityFlagSchema).optional(),
  urgency_drivers: z.array(z.string()).optional(),
  coordinator_priority: z.number().nullable().optional(),
  effective_operational_priority: z.number().nullable().optional(),
  explanation: z.any().nullable().optional(),
});

export const VehicleSchema = z.object({
  vehicle_id: z.string().min(1),
  depot_id: z.string().min(1),
  lat: z.number().min(-90).max(90),
  lng: z.number().min(-180).max(180),
  capacity: z.number().int().positive(),
  status: z.enum(["idle", "en_route", "returning"]),
  assigned_route: z.array(CoordinateSchema),
});

export const RoadEventNoticeSchema = z.object({
  event_id: z.string(),
  edge_id: z.string().optional(),
  status: z.enum(["open", "degraded", "blocked", "unknown"]).optional(),
  blockage_probability: z.number().min(0).max(1).optional(),
  risk_multiplier: z.number().min(1).max(5).optional(),
  risk_level: z.string().optional(),
  detour_reason: z.string().optional(),
  warning_tags: z.array(z.string()).optional(),
  graph_version: z.number().int().optional(),
  timestamp: z.string().optional(),
});

export type RoadEventNotice = z.infer<typeof RoadEventNoticeSchema>;

export const DispatchDecisionSchema = z.object({
  allocation_id: z.string().min(1),
  vehicle_id: z.string().min(1),
  from_depot: z.string().min(1),
  to_zone: z.string().regex(/^[0-9a-fA-F]{15}$/),
  payload: DemandVectorSchema,
  route_coords: z.array(CoordinateSchema),
  eta_sec: z.number().min(0),
  explanation_tags: z.array(z.string()),
  plan_version: z.string().nullable().optional(),
  diff_status: z.string().nullable().optional(),
  is_handoff: z.boolean().optional(),
  graph_version: z.number().int().nullable().optional(),
  is_locked: z.boolean().optional(),
  lock_id: z.string().nullable().optional(),
  explanation: z.any().nullable().optional(),
});

export type Coordinate = z.infer<typeof CoordinateSchema>;
export type DemandVector = z.infer<typeof DemandVectorSchema>;
export type SOSIncident = z.infer<typeof SOSIncidentSchema>;
export type ZoneState = z.infer<typeof ZoneStateSchema>;
export type Vehicle = z.infer<typeof VehicleSchema>;
export type DispatchDecision = z.infer<typeof DispatchDecisionSchema>;

export const ResourceDemandForecastSchema = z.object({
  resource_type: z.enum(["medical", "food_water", "rescue", "shelter"]),
  current_demand: z.number().min(0),
  p50_60m: z.number().min(0),
  p85_60m: z.number().min(0),
  p50_120m: z.number().min(0),
  p85_120m: z.number().min(0),
  expected_incremental_demand: z.number().min(0),
  forecast_unit: z.string(),
});

export const ZoneForecastSchema = z.object({
  zone_id: z.string(),
  forecast_timestamp: z.string(),
  surge_risk_score: z.number().min(0).max(1),
  forecast_quality: z.enum(["high", "medium", "low", "unavailable"]),
  history_coverage: z.number().min(0).max(1),
  model_status: z.string(),
  anticipated_blockage: z.boolean().optional(),
  resources: z.record(z.string(), ResourceDemandForecastSchema),
  graph_version: z.number().int(),
  forecast_version: z.string(),
});

export const PrepositionRecommendationSchema = z.object({
  recommendation_id: z.string(),
  vehicle_id: z.string(),
  source_depot_id: z.string(),
  target_staging_node_id: z.string(),
  target_latitude: z.number(),
  target_longitude: z.number(),
  predicted_surge_zone_id: z.string(),
  eta_sec: z.number().min(0),
  staging_elevation_m: z.number(),
  priority: z.literal("advisory_preposition"),
  status: z.enum(["recommended", "approved", "rejected", "in_progress", "completed", "expired", "superseded"]),
  requires_coordinator_approval: z.boolean(),
  explanation_tags: z.array(z.string()),
  forecast_version: z.string(),
  graph_version: z.number().int(),
  explanation: z.any().nullable().optional(),
});

export type ResourceDemandForecast = z.infer<typeof ResourceDemandForecastSchema>;
export type ZoneForecast = z.infer<typeof ZoneForecastSchema>;
export type PrepositionRecommendation = z.infer<typeof PrepositionRecommendationSchema>;

export const DecisionExplanationSchema = z.object({
  explanation_id: z.string().min(1),
  explanation_version: z.string().default("phase5_v1"),
  entity_type: z.enum(["zone_state", "dispatch_decision", "preposition_recommendation"]),
  entity_id: z.string().min(1),
  decision_type: z.string().min(1),
  summary: z.string().min(1),
  reason_codes: z.array(z.string()).default([]),
  contributing_factors: z.array(z.record(z.string(), z.unknown())).default([]),
  confidence: z.number().min(0).max(1).nullable().optional(),
  evidence: z.array(z.record(z.string(), z.unknown())).default([]),
  alternatives_considered: z.array(z.record(z.string(), z.unknown())).default([]),
  constraints_applied: z.array(z.string()).default([]),
  trade_offs: z.array(z.string()).default([]),
  source_phase: z.array(z.string()).default([]),
  model_version: z.string().nullable().optional(),
  graph_version: z.string().nullable().optional(),
  plan_version: z.string().nullable().optional(),
  generated_at: z.string(),
});

export type DecisionExplanation = z.infer<typeof DecisionExplanationSchema>;

export const OverrideActionTypeSchema = z.enum([
  "reprioritize_zone",
  "reassign_vehicle",
  "force_dispatch",
  "reject_preposition",
  "verify_or_clear_roadblock",
]);

export type OverrideActionType = z.infer<typeof OverrideActionTypeSchema>;

export interface CoordinatorOverrideRequest {
  override_id: string;
  action_type: OverrideActionType;
  plan_version: string;
  entity_id: string;
  entity_type: "zone" | "vehicle" | "preposition" | "road_segment";
  coordinator_choice: Record<string, unknown>;
  reason_category: string;
  operator_notes?: string;
  idempotency_key: string;
  operator_id?: string;
}

export interface OverrideAuditRecord {
  override_id: string;
  timestamp_utc: string;
  operator_id: string;
  plan_version: string;
  action_type: OverrideActionType;
  entity_type: string;
  entity_id: string;
  ai_recommendation: Record<string, unknown>;
  coordinator_choice: Record<string, unknown>;
  reason_category: string;
  operator_notes?: string;
  affected_vehicle_ids?: string[];
  affected_zone_ids?: string[];
  validation_result: "accepted" | "rejected";
  execution_status: "applied" | "rejected" | "failed" | "duplicate";
  execution_error?: string | null;
  reoptimization_id?: string | null;
}

export interface AssignmentLock {
  lock_id: string;
  entity_type: string;
  entity_id: string;
  vehicle_id?: string | null;
  zone_id?: string | null;
  override_id: string;
  plan_version: string;
  locked_at: string;
  locked_by: string;
  lock_reason: string;
  expires_at?: string | null;
  lock_status: "active" | "released" | "expired" | "superseded";
}

export interface CalibrationSuggestion {
  parameter: string;
  current_value: unknown;
  suggested_value: unknown;
  override_count: number;
  total_relevant_decisions: number;
  override_rate: number;
  confidence: string;
  reason: string;
  requires_human_approval: boolean;
}

export interface BenchmarkReport {
  benchmark_id: string;
  scenario_id: string;
  duration_seconds: number;
  tick_count: number;
  seed?: number;
  strategies: {
    strategy_id: string;
    strategy_name: string;
    metrics: Record<string, number>;
  }[];
  constraint_violations: number;
  constraint_audit?: Record<string, Record<string, number>>;
  event_log: Record<string, unknown>[];
  generated_at: string;
  reproducibility: Record<string, unknown>;
  simulation_only?: boolean;
}

export const GEO_CONFIG = {
  centerLat: Number(import.meta.env.VITE_GEO_CENTER_LAT || 13.0827),
  centerLng: Number(import.meta.env.VITE_GEO_CENTER_LNG || 80.2707),
  minLat: Number(import.meta.env.VITE_GEO_MIN_LAT || 12.98),
  maxLat: Number(import.meta.env.VITE_GEO_MAX_LAT || 13.18),
  minLng: Number(import.meta.env.VITE_GEO_MIN_LNG || 80.16),
  maxLng: Number(import.meta.env.VITE_GEO_MAX_LNG || 80.32),
};
