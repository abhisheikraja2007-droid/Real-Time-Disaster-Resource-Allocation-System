from datetime import datetime
from typing import Any, Literal, Optional
import h3
from pydantic import BaseModel, Field, field_validator, model_validator


class Coordinate(BaseModel):
    lat: float = Field(ge=-90.0, le=90.0)
    lng: float = Field(ge=-180.0, le=180.0)


class DemandVector(BaseModel):
    medical: int = Field(ge=0, default=0)
    food_water: int = Field(ge=0, default=0)
    rescue: int = Field(ge=0, default=0)
    shelter: int = Field(ge=0, default=0)

    def total_units(self) -> int:
        return self.medical + self.food_water + self.rescue + self.shelter


class DepotInventory(BaseModel):
    medical: int = Field(ge=0, default=0)
    food_water: int = Field(ge=0, default=0)
    rescue: int = Field(ge=0, default=0)


class SOSIncident(BaseModel):
    id: str = Field(min_length=1)
    lat: float = Field(ge=-90.0, le=90.0)
    lng: float = Field(ge=-180.0, le=180.0)
    raw_text: str = Field(min_length=1)
    timestamp: datetime
    source: Literal["citizen", "sensor", "responder"]
    status: Literal["received", "verified", "dispatched", "resolved"] = "received"
    duplicate_of: Optional[str] = None
    related_incident_id: Optional[str] = None

    @field_validator("timestamp")
    @classmethod
    def ensure_timezone_aware(cls, value: datetime) -> datetime:
        if value.tzinfo is None or value.tzinfo.utcoffset(value) is None:
            raise ValueError("timestamp must be timezone-aware ISO 8601")
        return value


class VulnerabilityFlag(BaseModel):
    detected: bool
    confidence: float = Field(ge=0.0, le=1.0)
    evidence_terms: list[str] = Field(default_factory=list)


class DecisionExplanation(BaseModel):
    explanation_id: str = Field(min_length=1)
    explanation_version: str = "phase5_v1"
    entity_type: Literal["zone_state", "dispatch_decision", "preposition_recommendation"]
    entity_id: str = Field(min_length=1)
    decision_type: str = Field(min_length=1)
    summary: str = Field(min_length=1)
    reason_codes: list[str] = Field(default_factory=list)
    contributing_factors: list[dict[str, Any]] = Field(default_factory=list)
    confidence: Optional[float] = Field(default=None, ge=0.0, le=1.0)
    evidence: list[dict[str, Any]] = Field(default_factory=list)
    alternatives_considered: list[dict[str, Any]] = Field(default_factory=list)
    constraints_applied: list[str] = Field(default_factory=list)
    trade_offs: list[str] = Field(default_factory=list)
    source_phase: list[str] = Field(default_factory=list)
    model_version: Optional[str] = None
    graph_version: Optional[str] = None
    plan_version: Optional[str] = None
    generated_at: datetime


class ZoneState(BaseModel):
    zone_id: str = Field(min_length=1)
    center_lat: float = Field(ge=-90.0, le=90.0)
    center_lng: float = Field(ge=-180.0, le=180.0)
    urgency_score: float = Field(ge=0.0, le=100.0)
    demand_vector: DemandVector
    unfulfilled_time_mins: float = Field(ge=0.0)
    incident_count: int = Field(ge=0, default=0)
    corroboration_count: int = Field(ge=0, default=0)
    vulnerability_flags: dict[str, VulnerabilityFlag] = Field(default_factory=dict)
    urgency_drivers: list[str] = Field(default_factory=list)
    coordinator_priority: Optional[float] = Field(default=None, ge=0.0, le=100.0)
    effective_operational_priority: Optional[float] = Field(default=None, ge=0.0, le=100.0)
    explanation: Optional[DecisionExplanation] = None

    @field_validator("zone_id")
    @classmethod
    def validate_h3_index(cls, value: str) -> str:
        if not h3.is_valid_cell(value):
            raise ValueError(f"Invalid H3 cell index: {value}")
        return value


class Depot(BaseModel):
    depot_id: str = Field(min_length=1)
    lat: float = Field(ge=-90.0, le=90.0)
    lng: float = Field(ge=-180.0, le=180.0)
    inventory: DepotInventory


class Vehicle(BaseModel):
    vehicle_id: str = Field(min_length=1)
    depot_id: str = Field(min_length=1)
    lat: float = Field(ge=-90.0, le=90.0)
    lng: float = Field(ge=-180.0, le=180.0)
    capacity: int = Field(gt=0)
    status: Literal["idle", "en_route", "returning", "loading", "unloading", "unavailable"]
    assigned_route: list[Coordinate] = Field(default_factory=list)
    resource_capabilities: Optional[list[str]] = None
    max_route_time_sec: Optional[int] = Field(default=None, gt=0)


class RoadSegment(BaseModel):
    edge_id: str = Field(min_length=1)
    u: str = Field(min_length=1)
    v: str = Field(min_length=1)
    base_travel_time_sec: float = Field(gt=0.0)
    status: Literal["open", "degraded", "blocked", "unknown"]
    risk_multiplier: float = Field(gt=0.0)
    blockage_probability: Optional[float] = Field(default=None, ge=0.0, le=1.0)
    elevation_m: Optional[float] = None
    risk_level: Optional[Literal["low", "moderate", "high", "critical", "unknown"]] = None
    warning_tags: list[str] = Field(default_factory=list)


class DispatchDecision(BaseModel):
    allocation_id: str = Field(min_length=1)
    vehicle_id: str = Field(min_length=1)
    from_depot: str = Field(min_length=1)
    to_zone: str = Field(min_length=1)
    payload: DemandVector
    route_coords: list[Coordinate]
    eta_sec: float = Field(ge=0.0)
    explanation_tags: list[str] = Field(default_factory=list)
    plan_version: Optional[str] = None
    diff_status: Optional[str] = None
    is_handoff: bool = False
    graph_version: Optional[int] = None
    is_locked: bool = False
    lock_id: Optional[str] = None
    explanation: Optional[DecisionExplanation] = None

    @field_validator("to_zone")
    @classmethod
    def validate_target_zone(cls, value: str) -> str:
        if not h3.is_valid_cell(value):
            raise ValueError(f"Invalid target H3 zone_id: {value}")
        return value


class Shelter(BaseModel):
    shelter_id: str = Field(min_length=1)
    lat: float = Field(ge=-90.0, le=90.0)
    lng: float = Field(ge=-180.0, le=180.0)
    total_bed_capacity: int = Field(ge=0)
    occupied_beds: int = Field(ge=0)
    available_beds: int = Field(ge=0)
    operational_status: Literal["open", "full", "closed"]

    @model_validator(mode="after")
    def validate_beds(self) -> "Shelter":
        if self.occupied_beds > self.total_bed_capacity:
            raise ValueError("occupied_beds cannot exceed total_bed_capacity")
        if self.occupied_beds + self.available_beds != self.total_bed_capacity:
            raise ValueError("occupied_beds + available_beds must equal total_bed_capacity")
        return self


class HealthResponse(BaseModel):
    status: str
    service: str
    version: str
    phase: int


class TriageRequest(BaseModel):
    incidents: list[SOSIncident]
    timestamp: datetime
    simulation_mode: bool = True


class TriageResponse(BaseModel):
    success: bool = True
    zones: list[ZoneState]
    processed_count: int = Field(ge=0)
    duplicate_count: int = Field(ge=0)
    cluster_count: int = Field(ge=0, default=0)
    filtered_count: int = Field(ge=0, default=0)
    processing_time_ms: float = Field(ge=0.0)
    model_version: str = "phase_1_v1"


class OptimizationMetadata(BaseModel):
    algorithm: str = "phase_0_mock"
    processing_time_ms: float = Field(ge=0.0)


class OptimizeRequest(BaseModel):
    zones: list[ZoneState]
    depots: list[Depot]
    vehicles: list[Vehicle]
    road_segments: list[RoadSegment] = Field(default_factory=list)
    simulation_mode: bool = True
    problem_version: Optional[str] = None
    previous_plan_version: Optional[str] = None
    graph_version: Optional[int] = None
    trigger: Optional[dict[str, object]] = None


class OptimizeResponse(BaseModel):
    success: bool = True
    decisions: list[DispatchDecision]
    unassigned_zones: list[str]
    optimization_metadata: OptimizationMetadata
    plan_version: Optional[str] = None
    previous_plan_version: Optional[str] = None
    graph_version: Optional[int] = None
    solver_status: Optional[str] = None
    solver_metrics: Optional[dict[str, object]] = None
    assignments: list[dict[str, object]] = Field(default_factory=list)
    diffs: Optional[dict[str, list[dict[str, object]]]] = None
    unfulfilled_demand: list[dict[str, object]] = Field(default_factory=list)


class RoadEventRequest(BaseModel):
    event_id: str = Field(min_length=1)
    edge_id: str = Field(min_length=1)
    event_type: Literal["road_closure", "road_degradation", "weather_disruption", "road_cleared"]
    severity: Literal["low", "medium", "high", "critical"]
    status: Literal["open", "degraded", "blocked"]
    risk_multiplier: float = Field(gt=0.0, default=2.0)


class AffectedRoute(BaseModel):
    vehicle_id: str
    from_depot: str
    to_zone: str
    rerouted: bool
    new_route_coords: list[Coordinate] = Field(default_factory=list)
    new_eta_sec: Optional[float] = None
    reason: Optional[str] = None


class RoadEventResponse(BaseModel):
    success: bool
    event_id: str
    edge_id: str
    edge_found: bool
    affected_routes: list[AffectedRoute]
    rerouting_required: bool
    updated_graph_version: int = Field(ge=1)
    message: Optional[str] = None
    blockage_probability: Optional[float] = Field(default=None, ge=0.0, le=1.0)
    risk_multiplier: Optional[float] = Field(default=None, ge=1.0, le=5.0)
    risk_level: Optional[str] = None
    detour_reason: Optional[str] = None
    warning_tags: list[str] = Field(default_factory=list)
    graph_version: Optional[int] = None


class LocationPoint(BaseModel):
    id: str = Field(min_length=1)
    latitude: float = Field(ge=-90.0, le=90.0)
    longitude: float = Field(ge=-180.0, le=180.0)


class TravelMatrixRequest(BaseModel):
    origins: list[LocationPoint] = Field(min_length=1)
    destinations: list[LocationPoint] = Field(min_length=1)
    vehicle_profile: str = "emergency_vehicle"
    include_base_times: bool = True


class RouteQueryRequest(BaseModel):
    origin_lat: float = Field(ge=-90.0, le=90.0)
    origin_lng: float = Field(ge=-180.0, le=180.0)
    dest_lat: float = Field(ge=-90.0, le=90.0)
    dest_lng: float = Field(ge=-180.0, le=180.0)


class SpatialRoadEventRequest(BaseModel):
    event_id: str = Field(min_length=1)
    event_type: Literal["rising_water", "infrastructure_collapse", "road_closure", "weather_disruption", "road_cleared"]
    latitude: float = Field(ge=-90.0, le=90.0)
    longitude: float = Field(ge=-180.0, le=180.0)
    confidence: float = Field(ge=0.0, le=1.0, default=0.9)
    source: Literal["citizen", "sensor", "responder"] = "responder"
    status: Literal["active", "open", "degraded", "blocked", "cleared"] = "active"
    timestamp: Optional[datetime] = None
    edge_id: Optional[str] = None


class WeatherUpdateRequest(BaseModel):
    rainfall_rate_mm_hr: float = Field(ge=0.0)
    rainfall_3h_mm: float = Field(ge=0.0, default=0.0)
    rainfall_6h_mm: float = Field(ge=0.0, default=0.0)
    source: str = "telemetry"
    confidence: float = Field(ge=0.0, le=1.0, default=0.85)
    timestamp: Optional[datetime] = None


class ResourceDemandForecast(BaseModel):
    resource_type: Literal["medical", "food_water", "rescue", "shelter"]
    current_demand: float = Field(ge=0.0)
    p50_60m: float = Field(ge=0.0)
    p85_60m: float = Field(ge=0.0)
    p50_120m: float = Field(ge=0.0)
    p85_120m: float = Field(ge=0.0)
    expected_incremental_demand: float = Field(ge=0.0)
    forecast_unit: str = "requested_units"


class ZoneForecast(BaseModel):
    zone_id: str
    forecast_timestamp: str
    surge_risk_score: float = Field(ge=0.0, le=1.0)
    forecast_quality: Literal["high", "medium", "low", "unavailable"]
    history_coverage: float = Field(ge=0.0, le=1.0)
    model_status: str
    anticipated_blockage: bool = False
    resources: dict[str, ResourceDemandForecast]
    graph_version: int
    forecast_version: str


class PrepositionRecommendation(BaseModel):
    recommendation_id: str
    vehicle_id: str
    source_depot_id: str
    target_staging_node_id: str
    target_latitude: float = Field(ge=-90.0, le=90.0)
    target_longitude: float = Field(ge=-180.0, le=180.0)
    predicted_surge_zone_id: str
    eta_sec: float = Field(ge=0.0)
    staging_elevation_m: float
    priority: Literal["advisory_preposition"] = "advisory_preposition"
    status: Literal["recommended", "approved", "rejected", "in_progress", "completed", "expired", "superseded"]
    requires_coordinator_approval: bool = True
    explanation_tags: list[str] = Field(default_factory=list)
    forecast_version: str
    graph_version: int
    explanation: Optional[DecisionExplanation] = None


class ForecastRequest(BaseModel):
    zone_ids: list[str] = Field(min_length=1, max_length=100)
    horizons_minutes: list[Literal[60, 120]] = Field(default_factory=lambda: [60, 120])
    resources: list[Literal["medical", "food_water", "rescue", "shelter"]] = Field(
        default_factory=lambda: ["medical", "food_water", "rescue", "shelter"]
    )
    include_prepositioning: bool = True
    graph_version: Optional[int] = None
    zones: list[ZoneState] = Field(default_factory=list)
    depots: list[Depot] = Field(default_factory=list)
    vehicles: list[Vehicle] = Field(default_factory=list)

    @field_validator("zone_ids")
    @classmethod
    def validate_zone_ids(cls, value: list[str]) -> list[str]:
        for zid in value:
            if not h3.is_valid_cell(zid):
                raise ValueError(f"Invalid H3 zone_id: {zid}")
        return value


class PrepositionApprovalRequest(BaseModel):
    recommendation_id: str = Field(min_length=1)
    approved: bool


OverrideActionType = Literal[
    "reprioritize_zone",
    "reassign_vehicle",
    "force_dispatch",
    "reject_preposition",
    "verify_or_clear_roadblock",
]


class CoordinatorOverrideRequest(BaseModel):
    override_id: str = Field(min_length=1)
    action_type: OverrideActionType
    plan_version: str = Field(min_length=1)
    entity_id: str = Field(min_length=1)
    entity_type: Literal["zone", "vehicle", "preposition", "road_segment"]
    coordinator_choice: dict[str, Any]
    reason_category: str = Field(min_length=1)
    operator_notes: Optional[str] = None
    idempotency_key: str = Field(min_length=1)
    operator_id: Optional[str] = None
    emergency_constraint_bypass: bool = False
    bypass_justification: Optional[str] = None


class AssignmentLock(BaseModel):
    lock_id: str = Field(min_length=1)
    entity_type: str = Field(min_length=1)
    entity_id: str = Field(min_length=1)
    vehicle_id: Optional[str] = None
    zone_id: Optional[str] = None
    override_id: str = Field(min_length=1)
    plan_version: str = Field(min_length=1)
    locked_at: datetime
    locked_by: str = Field(min_length=1)
    lock_reason: str = Field(min_length=1)
    expires_at: Optional[datetime] = None
    lock_status: Literal["active", "released", "expired", "superseded"] = "active"


class OverrideAuditRecord(BaseModel):
    override_id: str
    timestamp_utc: str
    operator_id: str
    plan_version: str
    action_type: OverrideActionType
    entity_type: str
    entity_id: str
    ai_recommendation: dict[str, Any]
    coordinator_choice: dict[str, Any]
    reason_category: str
    operator_notes: Optional[str] = None
    affected_vehicle_ids: list[str] = Field(default_factory=list)
    affected_zone_ids: list[str] = Field(default_factory=list)
    previous_state: dict[str, Any] = Field(default_factory=dict)
    new_state: dict[str, Any] = Field(default_factory=dict)
    validation_result: Literal["accepted", "rejected"]
    execution_status: Literal["applied", "rejected", "failed", "duplicate"]
    execution_error: Optional[str] = None
    reoptimization_id: Optional[str] = None
    correlation_id: Optional[str] = None
    idempotency_key: str
    record_version: str = "1.0"


class CalibrationSuggestion(BaseModel):
    parameter: str
    current_value: Any
    suggested_value: Any
    override_count: int = Field(ge=0)
    total_relevant_decisions: int = Field(ge=0)
    override_rate: float = Field(ge=0.0, le=1.0)
    confidence: str
    reason: str
    uncertainty: Optional[str] = None
    expected_effect: Optional[str] = None
    risk_of_change: Optional[str] = None
    requires_human_approval: bool = True


class BenchmarkRunRequest(BaseModel):
    scenario_id: str = "sim_scenario_01"
    seed: int = 42
    duration_seconds: int = Field(default=3600, ge=60, le=7200)
    tick_interval_seconds: int = Field(default=60, ge=10, le=300)
    strategy_ids: list[str] = Field(
        default_factory=lambda: [
            "STRATEGY_A_NAIVE_GREEDY",
            "STRATEGY_B_ML_HAZARD_GREEDY",
            "STRATEGY_C_FULL_PIPELINE",
        ]
    )


class BenchmarkStrategyResult(BaseModel):
    strategy_id: str
    strategy_name: str
    metrics: dict[str, float]


class BenchmarkReport(BaseModel):
    benchmark_id: str
    scenario_id: str
    duration_seconds: int
    tick_count: int
    seed: int = 42
    strategies: list[BenchmarkStrategyResult]
    constraint_violations: int = Field(ge=0)
    constraint_audit: dict[str, dict[str, int]] = Field(default_factory=dict)
    event_log: list[dict[str, Any]] = Field(default_factory=list)
    generated_at: str
    reproducibility: dict[str, Any] = Field(default_factory=dict)
    limitations: list[str] = Field(default_factory=list)
    simulation_only: bool = True
