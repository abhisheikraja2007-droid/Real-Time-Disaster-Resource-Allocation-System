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
  status: z.enum(["idle", "en_route", "returning"]),
  assigned_route: z.array(CoordinateSchema).default([]),
});

export const RoadSegmentSchema = z.object({
  edge_id: z.string().min(1),
  u: z.string().min(1),
  v: z.string().min(1),
  base_travel_time_sec: z.number().positive(),
  status: z.enum(["open", "degraded", "blocked"]),
  risk_multiplier: z.number().positive(),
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
});

export const OptimizeResponseSchema = z.object({
  success: z.boolean(),
  decisions: z.array(DispatchDecisionSchema),
  unassigned_zones: z.array(z.string()),
  optimization_metadata: z.object({
    algorithm: z.string(),
    processing_time_ms: z.number().min(0),
  }),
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
});
