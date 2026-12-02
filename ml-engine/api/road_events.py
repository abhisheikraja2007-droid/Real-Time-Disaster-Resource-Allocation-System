from datetime import datetime, timezone
from typing import Any, Union
from fastapi import APIRouter, Depends

from dependencies import EngineState, get_engine_state
from models.road_risk_model import WeatherObservation
from schemas import (
    RoadEventRequest,
    RoadEventResponse,
    RouteQueryRequest,
    SpatialRoadEventRequest,
    TravelMatrixRequest,
    WeatherUpdateRequest,
)
from services.routing_service import process_road_event

router = APIRouter(prefix="/api/ml", tags=["routing-and-hazards"])


@router.post("/road-event")
def handle_road_event(
    payload: Union[RoadEventRequest, SpatialRoadEventRequest],
    state: EngineState = Depends(get_engine_state),
) -> Any:
    if isinstance(payload, RoadEventRequest):
        return process_road_event(payload, state)
    return state.routing_engine.apply_spatial_event(
        event_id=payload.event_id,
        event_type=payload.event_type,
        lat=payload.latitude,
        lng=payload.longitude,
        confidence=payload.confidence,
        source=payload.source,
        status=payload.status,
        timestamp=payload.timestamp,
        edge_id=payload.edge_id,
    )


@router.post("/travel-matrix")
def compute_travel_matrix(
    payload: TravelMatrixRequest,
    state: EngineState = Depends(get_engine_state),
) -> dict[str, Any]:
    return state.routing_engine.compute_travel_matrix(
        origins=[o.model_dump() for o in payload.origins],
        destinations=[d.model_dump() for d in payload.destinations],
        vehicle_profile=payload.vehicle_profile,
        include_base_times=payload.include_base_times,
    )


@router.post("/route")
def compute_route(
    payload: RouteQueryRequest,
    state: EngineState = Depends(get_engine_state),
) -> dict[str, Any]:
    return state.routing_engine.compute_route(
        origin_lat=payload.origin_lat,
        origin_lng=payload.origin_lng,
        dest_lat=payload.dest_lat,
        dest_lng=payload.dest_lng,
    )


@router.post("/weather")
def update_weather(
    payload: WeatherUpdateRequest,
    state: EngineState = Depends(get_engine_state),
) -> dict[str, Any]:
    obs = WeatherObservation(
        timestamp=payload.timestamp or datetime.now(timezone.utc),
        lat=13.0827,
        lng=80.2707,
        rainfall_rate_mm_hr=payload.rainfall_rate_mm_hr,
        rainfall_3h_mm=payload.rainfall_3h_mm,
        rainfall_6h_mm=payload.rainfall_6h_mm,
        source=payload.source,
        confidence=payload.confidence,
    )
    version = state.routing_engine.update_weather(obs)
    return {"success": True, "graph_version": version, "rainfall_rate_mm_hr": payload.rainfall_rate_mm_hr}


@router.get("/graph-status")
def graph_status(state: EngineState = Depends(get_engine_state)) -> dict[str, Any]:
    return state.routing_engine.get_status()
