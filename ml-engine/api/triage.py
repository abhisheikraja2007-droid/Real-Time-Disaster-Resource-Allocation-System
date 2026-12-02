from fastapi import APIRouter, Depends

from dependencies import EngineState, get_engine_state
from schemas import TriageRequest, TriageResponse
from services.triage_service import run_triage

router = APIRouter(prefix="/api/ml", tags=["triage"])


@router.post("/triage", response_model=TriageResponse)
def triage_incidents(
    payload: TriageRequest,
    state: EngineState = Depends(get_engine_state),
) -> TriageResponse:
    return run_triage(
        incidents=payload.incidents,
        reference_time=payload.timestamp,
        nlp_manager=state.nlp_manager,
        urgency_scorer=state.urgency_scorer,
    )
