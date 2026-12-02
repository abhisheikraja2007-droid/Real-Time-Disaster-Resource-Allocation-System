from fastapi import APIRouter, Depends

from dependencies import EngineState, get_engine_state
from schemas import RoadEventRequest, RoadEventResponse
from services.routing_service import process_road_event

router = APIRouter(prefix="/api/ml", tags=["road-events"])


@router.post("/road-event", response_model=RoadEventResponse)
def handle_road_event(
    payload: RoadEventRequest,
    state: EngineState = Depends(get_engine_state),
) -> RoadEventResponse:
    return process_road_event(payload, state)
