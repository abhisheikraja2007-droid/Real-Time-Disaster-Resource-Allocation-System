import { z } from "zod";

export const CoordinateSchema = z.object({
  lat: z.number().min(-90).max(90),
  lng: z.number().min(-180).max(180),
});

export const DemandVectorSchema = z.object({
  medical: z.number().int().min(0).default(0),
  food_water: z.number().int().min(0).default(0),
  rescue: z.number().int().min(0).default(0),
  shelter: z.number().int().min(0).default(0),
});

export const DepotInventorySchema = z.object({
  medical: z.number().int().min(0).default(0),
  food_water: z.number().int().min(0).default(0),
  rescue: z.number().int().min(0).default(0),
});

export const SOSIncidentSchema = z.object({
  id: z.string().min(1),
  lat: z.number().min(-90).max(90),
  lng: z.number().min(-180).max(180),
  raw_text: z.string().min(1),
  timestamp: z.string().datetime({ offset: true }),
  source: z.enum(["citizen", "sensor", "responder"]),
  status: z.enum(["received", "verified", "dispatched", "resolved"]).default("received"),
  duplicate_of: z.string().nullable().optional(),
  related_incident_id: z.string().nullable().optional(),
});

export const VulnerabilityFlagSchema = z.object({
  detected: z.boolean(),
  confidence: z.number().min(0).max(1),
  evidence_terms: z.array(z.string()).default([]),
});

export const ZoneStateSchema = z.object({
  zone_id: z.string().regex(/^[0-9a-fA-F]{15}$/, "Invalid H3 cell index"),
  center_lat: z.number().min(-90).max(90),
  center_lng: z.number().min(-180).max(180),
  urgency_score: z.number().min(0).max(100),
  demand_vector: DemandVectorSchema,
  unfulfilled_time_mins: z.number().min(0),
  incident_count: z.number().int().min(0).default(0),
  corroboration_count: z.number().int().min(0).optional().default(0),
  vulnerability_flags: z.record(z.string(), VulnerabilityFlagSchema).optional().default({}),
  urgency_drivers: z.array(z.string()).optional().default([]),
  coordinator_priority: z.number().nullable().optional(),
  effective_operational_priority: z.number().nullable().optional(),
  explanation: z.record(z.string(), z.unknown()).nullable().optional(),
});

export const DepotSchema = z.object({
  depot_id: z.string().min(1),
  lat: z.number().min(-90).max(90),
  lng: z.number().min(-180).max(180),
  inventory: DepotInventorySchema,
});

export const VehicleSchema = z.object({
  vehicle_id: z.string().min(1),
  depot_id: z.string().min(1),
  lat: z.number().min(-90).max(90),
  lng: z.number().min(-180).max(180),
  capacity: z.number().int().positive(),
  status: z.enum(["idle", "en_route", "returning", "loading", "unloading", "unavailable"]),
  assigned_route: z.array(CoordinateSchema).default([]),
  resource_capabilities: z.array(z.string()).nullable().optional(),
  max_route_time_sec: z.number().int().positive().nullable().optional(),
});

export const RoadSegmentSchema = z.object({
  edge_id: z.string().min(1),
  u: z.string().min(1),
  v: z.string().min(1),
  base_travel_time_sec: z.number().positive(),
  status: z.enum(["open", "degraded", "blocked", "unknown"]),
  risk_multiplier: z.number().positive(),
  blockage_probability: z.number().min(0).max(1).nullable().optional(),
  elevation_m: z.number().nullable().optional(),
  risk_level: z.enum(["low", "moderate", "high", "critical", "unknown"]).nullable().optional(),
  warning_tags: z.array(z.string()).optional().default([]),
});

export const DispatchDecisionSchema = z.object({
  allocation_id: z.string().min(1),
  vehicle_id: z.string().min(1),
  from_depot: z.string().min(1),
  to_zone: z.string().regex(/^[0-9a-fA-F]{15}$/),
  payload: DemandVectorSchema,
  route_coords: z.array(CoordinateSchema),
  eta_sec: z.number().min(0),
  explanation_tags: z.array(z.string()).default([]),
  plan_version: z.string().nullable().optional(),
  diff_status: z.string().nullable().optional(),
  is_handoff: z.boolean().optional().default(false),
  graph_version: z.number().int().nullable().optional(),
  is_locked: z.boolean().optional().default(false),
  lock_id: z.string().nullable().optional(),
  explanation: z.record(z.string(), z.unknown()).nullable().optional(),
});

export const TriageRequestSchema = z.object({
  incidents: z.array(SOSIncidentSchema),
  timestamp: z.string().datetime({ offset: true }),
  simulation_mode: z.boolean().default(true),
});

export const TriageResponseSchema = z.object({
  success: z.boolean(),
  zones: z.array(ZoneStateSchema),
  processed_count: z.number().int().min(0),
  duplicate_count: z.number().int().min(0),
  cluster_count: z.number().int().min(0).optional().default(0),
  filtered_count: z.number().int().min(0).optional().default(0),
  processing_time_ms: z.number().min(0),
  model_version: z.string().optional().default("phase_1_v1"),
});

export const OptimizeRequestSchema = z.object({
  zones: z.array(ZoneStateSchema),
  depots: z.array(DepotSchema),
  vehicles: z.array(VehicleSchema),
  road_segments: z.array(RoadSegmentSchema).default([]),
  simulation_mode: z.boolean().default(true),
  problem_version: z.string().nullable().optional(),
  previous_plan_version: z.string().nullable().optional(),
  graph_version: z.number().int().nullable().optional(),
  trigger: z.record(z.string(), z.unknown()).nullable().optional(),
});

export const OptimizeResponseSchema = z.object({
  success: z.boolean(),
  decisions: z.array(DispatchDecisionSchema),
  unassigned_zones: z.array(z.string()),
  optimization_metadata: z.object({
    algorithm: z.string(),
    processing_time_ms: z.number().min(0),
  }),
  plan_version: z.string().nullable().optional(),
  previous_plan_version: z.string().nullable().optional(),
  graph_version: z.number().int().nullable().optional(),
  solver_status: z.string().nullable().optional(),
  solver_metrics: z.record(z.string(), z.unknown()).nullable().optional(),
  assignments: z.array(z.record(z.string(), z.unknown())).optional().default([]),
  diffs: z.record(z.string(), z.array(z.record(z.string(), z.unknown()))).nullable().optional(),
  unfulfilled_demand: z.array(z.record(z.string(), z.unknown())).optional().default([]),
});

export const RoadEventRequestSchema = z.object({
  event_id: z.string().min(1),
  edge_id: z.string().min(1),
  event_type: z.enum(["road_closure", "road_degradation", "weather_disruption", "road_cleared"]),
  severity: z.enum(["low", "medium", "high", "critical"]),
  status: z.enum(["open", "degraded", "blocked"]),
  risk_multiplier: z.number().positive().default(2.0),
});

export const RoadEventResponseSchema = z.object({
  success: z.boolean(),
  event_id: z.string(),
  edge_id: z.string(),
  edge_found: z.boolean(),
  affected_routes: z.array(
    z.object({
      vehicle_id: z.string(),
      from_depot: z.string(),
      to_zone: z.string(),
      rerouted: z.boolean(),
      new_route_coords: z.array(CoordinateSchema).default([]),
      new_eta_sec: z.number().nullable().optional(),
      reason: z.string().nullable().optional(),
    })
  ),
  rerouting_required: z.boolean(),
  updated_graph_version: z.number().int().min(1),
  message: z.string().nullable().optional(),
  blockage_probability: z.number().min(0).max(1).nullable().optional(),
  risk_multiplier: z.number().min(1).max(5).nullable().optional(),
  risk_level: z.string().nullable().optional(),
  detour_reason: z.string().nullable().optional(),
  warning_tags: z.array(z.string()).optional().default([]),
  graph_version: z.number().int().nullable().optional(),
});

export const TravelMatrixRequestSchema = z.object({
  origins: z.array(
    z.object({
      id: z.string().min(1),
      latitude: z.number().min(-90).max(90),
      longitude: z.number().min(-180).max(180),
    })
  ).min(1),
  destinations: z.array(
    z.object({
      id: z.string().min(1),
      latitude: z.number().min(-90).max(90),
      longitude: z.number().min(-180).max(180),
    })
  ).min(1),
  vehicle_profile: z.string().optional().default("emergency_vehicle"),
  include_base_times: z.boolean().optional().default(true),
});

export const RouteQueryRequestSchema = z.object({
  origin_lat: z.number().min(-90).max(90),
  origin_lng: z.number().min(-180).max(180),
  dest_lat: z.number().min(-90).max(90),
  dest_lng: z.number().min(-180).max(180),
});

export const ForecastRequestSchema = z.object({
  zone_ids: z.array(z.string().regex(/^[0-9a-fA-F]{15}$/)).min(1).max(100),
  horizons_minutes: z.array(z.union([z.literal(60), z.literal(120)])).optional().default([60, 120]),
  resources: z.array(z.enum(["medical", "food_water", "rescue", "shelter"])).optional().default(["medical", "food_water", "rescue", "shelter"]),
  include_prepositioning: z.boolean().optional().default(true),
  graph_version: z.number().int().nullable().optional(),
  zones: z.array(ZoneStateSchema).optional().default([]),
  depots: z.array(DepotSchema).optional().default([]),
  vehicles: z.array(VehicleSchema).optional().default([]),
});

export const PrepositionApprovalRequestSchema = z.object({
  recommendation_id: z.string().min(1),
  approved: z.boolean(),
});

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

export const OverrideActionTypeSchema = z.enum([
  "reprioritize_zone",
  "reassign_vehicle",
  "force_dispatch",
  "reject_preposition",
  "verify_or_clear_roadblock",
]);

export const CoordinatorOverrideRequestSchema = z.object({
  override_id: z.string().min(1),
  action_type: OverrideActionTypeSchema,
  plan_version: z.string().min(1),
  entity_id: z.string().min(1),
  entity_type: z.enum(["zone", "vehicle", "preposition", "road_segment"]),
  coordinator_choice: z.record(z.string(), z.unknown()),
  reason_category: z.string().min(1),
  operator_notes: z.string().nullable().optional(),
  idempotency_key: z.string().min(1),
  operator_id: z.string().nullable().optional(),
  emergency_constraint_bypass: z.boolean().optional().default(false),
  bypass_justification: z.string().nullable().optional(),
});

export const OverrideAuditRecordSchema = z.object({
  override_id: z.string(),
  timestamp_utc: z.string(),
  operator_id: z.string(),
  plan_version: z.string(),
  action_type: OverrideActionTypeSchema,
  entity_type: z.string(),
  entity_id: z.string(),
  ai_recommendation: z.record(z.string(), z.unknown()),
  coordinator_choice: z.record(z.string(), z.unknown()),
  reason_category: z.string(),
  operator_notes: z.string().nullable().optional(),
  validation_result: z.enum(["accepted", "rejected"]),
  execution_status: z.enum(["applied", "rejected", "failed", "duplicate"]),
  reoptimization_id: z.string().nullable().optional(),
});

export const BenchmarkReportSchema = z.object({
  benchmark_id: z.string(),
  scenario_id: z.string(),
  duration_seconds: z.number().int().positive(),
  tick_count: z.number().int().positive(),
  seed: z.number().int().optional(),
  strategies: z.array(
    z.object({
      strategy_id: z.string(),
      strategy_name: z.string(),
      metrics: z.record(z.string(), z.number()),
    })
  ),
  constraint_violations: z.number().int().min(0),
  event_log: z.array(z.record(z.string(), z.unknown())),
  generated_at: z.string(),
  reproducibility: z.record(z.string(), z.unknown()),
  simulation_only: z.boolean().optional().default(true),
});

export const OperatingModeSchema = z.enum(["LIVE_REAL_TIME", "SCENARIO_REPLAY", "SANDBOX"]);

export const LiveSOSRequestSchema = z.object({
  id: z.string().optional(),
  description: z.string().min(4).max(1000),
  category: z.enum(["FLOOD", "MEDICAL", "RESCUE", "FIRE", "SHELTER", "OTHER"]).default("FLOOD"),
  location: z.object({
    latitude: z.number().min(-90).max(90),
    longitude: z.number().min(-180).max(180),
    accuracy_meters: z.number().min(0).max(50000).nullable().optional(),
  }),
  people_affected: z.number().int().min(1).max(10000).nullable().optional(),
  severity: z.enum(["low", "medium", "high", "critical"]).optional(),
  source: z.literal("CITIZEN_WEB").default("CITIZEN_WEB"),
  submitted_at: z.string().optional(),
  idempotency_key: z.string().optional(),
});

export const RoadblockReportRequestSchema = z.object({
  event_id: z.string().optional(),
  edge_id: z.string().min(1),
  status: z.enum(["blocked", "degraded", "BLOCKED", "DEGRADED"]),
  reason: z.string().min(2).max(300),
  source: z.literal("FIELD_RESPONDER").default("FIELD_RESPONDER"),
  reported_at: z.string().optional(),
  location: z
    .object({
      latitude: z.number().min(-90).max(90),
      longitude: z.number().min(-180).max(180),
    })
    .optional(),
});
