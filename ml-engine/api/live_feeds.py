from typing import Any, Literal, Optional
from fastapi import APIRouter, Depends
from pydantic import BaseModel

from dependencies import EngineState, get_engine_state

router = APIRouter(prefix="/api/ml/live-feeds", tags=["live-feeds"])


class ModeSwitchRequest(BaseModel):
    mode: Literal["LIVE_REAL_TIME", "SCENARIO_REPLAY"]
    reason: Optional[str] = None


@router.get("/status")
def live_feed_status(state: EngineState = Depends(get_engine_state)) -> dict[str, Any]:
    return state.live_feed_manager.get_status()


@router.post("/sync")
async def sync_live_feeds(
    force: bool = True,
    state: EngineState = Depends(get_engine_state),
) -> dict[str, Any]:
    return await state.live_feed_manager.sync_all(routing_engine=state.routing_engine, force=force)


@router.post("/mode")
def switch_live_mode(
    payload: ModeSwitchRequest,
    state: EngineState = Depends(get_engine_state),
) -> dict[str, Any]:
    state.live_feed_manager.set_mode(payload.mode, reason=payload.reason)
    return state.live_feed_manager.get_status()
