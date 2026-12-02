from typing import Any, Optional

from fastapi import APIRouter, Header, HTTPException

from dependencies import get_engine_state
from feedback.calibrator import FeedbackCalibrator
from feedback.override_executor import OverrideExecutor
from schemas import CoordinatorOverrideRequest

router = APIRouter(prefix="/api/ml/overrides", tags=["overrides"])


@router.post("")
def submit_override(
    req: CoordinatorOverrideRequest,
    x_coordinator_role: str = Header(default="coordinator"),
    x_correlation_id: Optional[str] = Header(default=None),
) -> dict[str, Any]:
    state = get_engine_state()
    executor = OverrideExecutor(
        store=state.override_store,
        plan_store=state.plan_store,
        routing_engine=state.routing_engine,
        rec_store=state.recommendation_store,
    )
    res = executor.execute(
        req=req,
        operator_role=x_coordinator_role,
        correlation_id=x_correlation_id,
    )
    if not res.get("success", False):
        raise HTTPException(status_code=400, detail=res)
    return res


@router.get("/summary")
def get_overrides_summary() -> dict[str, Any]:
    state = get_engine_state()
    summary = state.override_store.get_summary()
    calibration = FeedbackCalibrator().analyze(state.override_store)
    return {
        **summary,
        "calibration": calibration,
    }


@router.post("/locks/{lock_id}/release")
def release_assignment_lock(lock_id: str) -> dict[str, Any]:
    state = get_engine_state()
    lk = state.override_store.release_lock(lock_id)
    if lk is None:
        raise HTTPException(status_code=404, detail=f"Lock '{lock_id}' not found")
    return {"success": True, "lock": lk.model_dump(mode="json")}
