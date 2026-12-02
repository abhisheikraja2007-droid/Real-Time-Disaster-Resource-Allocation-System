from typing import Any
from fastapi import APIRouter, Depends, HTTPException

from dependencies import EngineState, get_engine_state
from schemas import Depot, ForecastRequest, PrepositionApprovalRequest, Vehicle, ZoneState
from services.forecasting_service import run_forecast

router = APIRouter(prefix="/api/ml", tags=["forecasting"])


@router.post("/forecast")
def generate_forecast(
    payload: ForecastRequest,
    state: EngineState = Depends(get_engine_state),
) -> dict[str, Any]:
    if payload.graph_version is not None and payload.graph_version < state.routing_engine.graph_version:
        raise HTTPException(
            status_code=409,
            detail=f"Stale graph_version {payload.graph_version}; current is {state.routing_engine.graph_version}",
        )

    state.forecast_counter += 1
    f_ver = f"forecast_{state.forecast_counter:03d}"
    zones_by_id = {z.zone_id: z for z in payload.zones}
    prev_plan = state.plan_store.get()
    locked_vids = prev_plan.locked_vehicle_ids if prev_plan else set()

    return run_forecast(
        zone_ids=payload.zone_ids,
        horizons=payload.horizons_minutes,
        resources=payload.resources,
        history_store=state.zone_history,
        forecaster=state.demand_forecaster,
        routing_engine=state.routing_engine,
        rec_store=state.recommendation_store,
        include_prepositioning=payload.include_prepositioning,
        zones_by_id=zones_by_id,
        depots=payload.depots,
        vehicles=payload.vehicles,
        locked_vehicle_ids=locked_vids,
        forecast_version=f_ver,
    )


@router.post("/forecast/approve")
def approve_preposition(
    payload: PrepositionApprovalRequest,
    state: EngineState = Depends(get_engine_state),
) -> dict[str, Any]:
    updated = state.recommendation_store.update_status(
        payload.recommendation_id,
        "approved" if payload.approved else "rejected",
    )
    if updated is None:
        raise HTTPException(status_code=404, detail=f"Recommendation {payload.recommendation_id} not found")
    return {"success": True, "recommendation": updated}
