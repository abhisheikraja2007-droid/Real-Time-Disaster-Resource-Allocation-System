from datetime import datetime, timezone
import json
import threading
from typing import Any
import uuid

from fastapi import APIRouter, HTTPException, Query

from config import settings
from dependencies import get_engine_state
from evaluation.kpi_benchmark import run_kpi_benchmark
from schemas import BenchmarkRunRequest

router = APIRouter(prefix="/api/ml/benchmark", tags=["benchmark"])
_benchmark_lock = threading.Lock()
_jobs: dict[str, dict[str, Any]] = {}


def _execute_benchmark_job(job_id: str, req: BenchmarkRunRequest) -> None:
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
        _jobs[job_id] = {
            "job_id": job_id,
            "status": "completed",
            "completed_at": datetime.now(timezone.utc).isoformat(),
            "report": report.model_dump(mode="json"),
        }
    except Exception as exc:
        _jobs[job_id] = {
            "job_id": job_id,
            "status": "failed",
            "completed_at": datetime.now(timezone.utc).isoformat(),
            "error": str(exc),
        }
    finally:
        if _benchmark_lock.locked():
            _benchmark_lock.release()


@router.post("/run")
def run_benchmark_endpoint(
    req: BenchmarkRunRequest,
    async_job: bool = Query(default=False),
) -> dict[str, Any]:
    if not _benchmark_lock.acquire(blocking=False):
        raise HTTPException(status_code=409, detail="A benchmark execution is already in progress")

    if async_job:
        job_id = f"job_{uuid.uuid4().hex[:10]}"
        _jobs[job_id] = {
            "job_id": job_id,
            "status": "running",
            "started_at": datetime.now(timezone.utc).isoformat(),
        }
        t = threading.Thread(target=_execute_benchmark_job, args=(job_id, req), daemon=True)
        t.start()
        return {"job_id": job_id, "status": "running", "scenario_id": req.scenario_id}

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


@router.get("/status/{job_id}")
def get_benchmark_job_status(job_id: str) -> dict[str, Any]:
    job = _jobs.get(job_id)
    if job is None:
        raise HTTPException(status_code=404, detail=f"Benchmark job '{job_id}' not found")
    return job


@router.get("/latest")
def get_latest_benchmark() -> dict[str, Any]:
    report_path = settings.base_dir / "data" / "reports" / "final_kpi_benchmark.json"
    if not report_path.exists():
        raise HTTPException(status_code=404, detail="No benchmark report has been generated yet")
    return json.loads(report_path.read_text(encoding="utf-8"))
