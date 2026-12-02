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
});

export type ResourceDemandForecast = z.infer<typeof ResourceDemandForecastSchema>;
export type ZoneForecast = z.infer<typeof ZoneForecastSchema>;
export type PrepositionRecommendation = z.infer<typeof PrepositionRecommendationSchema>;

export const GEO_CONFIG = {
  centerLat: Number(import.meta.env.VITE_GEO_CENTER_LAT || 13.0827),
  centerLng: Number(import.meta.env.VITE_GEO_CENTER_LNG || 80.2707),
  minLat: Number(import.meta.env.VITE_GEO_MIN_LAT || 12.98),
  maxLat: Number(import.meta.env.VITE_GEO_MAX_LAT || 13.18),
  minLng: Number(import.meta.env.VITE_GEO_MIN_LNG || 80.16),
  maxLng: Number(import.meta.env.VITE_GEO_MAX_LNG || 80.32),
};
