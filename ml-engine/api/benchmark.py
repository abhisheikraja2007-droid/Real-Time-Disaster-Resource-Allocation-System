import json
import threading
from typing import Any

from fastapi import APIRouter, HTTPException

from config import settings
from dependencies import get_engine_state
from evaluation.kpi_benchmark import run_kpi_benchmark
from schemas import BenchmarkRunRequest

router = APIRouter(prefix="/api/ml/benchmark", tags=["benchmark"])
_benchmark_lock = threading.Lock()


@router.post("/run")
def run_benchmark_endpoint(req: BenchmarkRunRequest) -> dict[str, Any]:
    if not _benchmark_lock.acquire(blocking=False):
        raise HTTPException(status_code=409, detail="A benchmark execution is already in progress")
    try:
        state = get_engine_state()
        report = run_kpi_benchmark(
            base_graph=state.routing_engine.graph,
            nlp_manager=state.nlp_manager,
            urgency_scorer=state.urgency_scorer,
            scenario_id=req.scenario_id,
            seed=req.seed,
            duration_seconds=req.duration_seconds,
            tick_interval_seconds=req.tick_interval_seconds,
            strategy_ids=req.strategy_ids,
            write_reports=True,
        )
        return report.model_dump(mode="json")
    finally:
        _benchmark_lock.release()


@router.get("/latest")
def get_latest_benchmark() -> dict[str, Any]:
    report_path = settings.base_dir / "data" / "reports" / "final_kpi_benchmark.json"
    if not report_path.exists():
        raise HTTPException(status_code=404, detail="No benchmark report has been generated yet")
    return json.loads(report_path.read_text(encoding="utf-8"))
