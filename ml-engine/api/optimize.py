from fastapi import APIRouter, Depends

from dependencies import EngineState, get_engine_state
from schemas import OptimizeRequest, OptimizeResponse
from services.optimization_service import run_optimization

router = APIRouter(prefix="/api/ml", tags=["optimization"])


@router.post("/optimize", response_model=OptimizeResponse)
def optimize_dispatch(
    payload: OptimizeRequest,
    state: EngineState = Depends(get_engine_state),
) -> OptimizeResponse:
    response, decision_edges = run_optimization(
        payload,
        state.routing_engine,
        state.plan_store,
    )
    state.active_decisions = response.decisions
    state.decision_edges = decision_edges
    return response
