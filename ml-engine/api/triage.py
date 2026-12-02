from fastapi import APIRouter, Depends

from dependencies import EngineState, get_engine_state
from forecasting.zone_history import ZoneObservation
from schemas import TriageRequest, TriageResponse
from services.triage_service import run_triage
from spatial_grid import latlng_to_h3

router = APIRouter(prefix="/api/ml", tags=["triage"])


@router.post("/triage", response_model=TriageResponse)
def triage_incidents(
    payload: TriageRequest,
    state: EngineState = Depends(get_engine_state),
) -> TriageResponse:
    response = run_triage(
        incidents=payload.incidents,
        reference_time=payload.timestamp,
        nlp_manager=state.nlp_manager,
        urgency_scorer=state.urgency_scorer,
    )
    zone_map = {z.zone_id: z for z in response.zones}
    for inc in payload.incidents:
        if inc.duplicate_of is not None:
            continue
        zid = latlng_to_h3(inc.lat, inc.lng)
        z = zone_map.get(zid)
        if z is not None:
            state.zone_history.add_observation(
                ZoneObservation(
                    zone_id=zid,
                    timestamp=inc.timestamp,
                    incident_id=inc.id,
                    urgency_score=z.urgency_score,
                    confidence=0.85,
                    demand_vector=z.demand_vector,
                    latitude=inc.lat,
                    longitude=inc.lng,
                    source=inc.source,
                )
            )
    return response
