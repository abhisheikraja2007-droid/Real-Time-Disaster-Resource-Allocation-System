from datetime import datetime, timezone
import time
from typing import Any
import uuid

import networkx as nx

from evaluation.benchmark_report import compute_improvements, write_benchmark_reports
from evaluation.event_scheduler import load_scenario_and_schedule
from evaluation.strategy_runner import run_single_strategy
from models.nlp_models import NLPModelManager, get_nlp_manager
from models.urgency_scorer import UrgencyScorer
from schemas import BenchmarkReport, BenchmarkStrategyResult

STRATEGY_NAMES = {
    "STRATEGY_A_NAIVE_GREEDY": "Strategy A — Naive Greedy Baseline",
    "STRATEGY_B_ML_HAZARD_GREEDY": "Strategy B — ML Triage + Hazard Routing + Greedy",
    "STRATEGY_C_FULL_PIPELINE": "Strategy C — Full ML + OR-Tools + Pre-Positioning",
}


def run_kpi_benchmark(
    base_graph: nx.MultiDiGraph,
    nlp_manager: NLPModelManager | None = None,
    urgency_scorer: UrgencyScorer | None = None,
    scenario_id: str = "sim_scenario_01",
    seed: int = 42,
    duration_seconds: int = 3600,
    tick_interval_seconds: int = 60,
    strategy_ids: list[str] | None = None,
    write_reports: bool = True,
) -> BenchmarkReport:
    t0 = time.perf_counter()
    nlp = nlp_manager or get_nlp_manager()
    if not nlp.classifier.loaded:
        nlp.load_models()
    scorer = urgency_scorer or UrgencyScorer()
    if not scorer.loaded and scorer.model_path.exists():
        scorer.load()

    scenario, schedule, tick_count = load_scenario_and_schedule(
        scenario_id=scenario_id,
        duration_seconds=duration_seconds,
        tick_interval_seconds=tick_interval_seconds,
    )

    selected_ids = strategy_ids or [
        "STRATEGY_A_NAIVE_GREEDY",
        "STRATEGY_B_ML_HAZARD_GREEDY",
        "STRATEGY_C_FULL_PIPELINE",
    ]

    strategies_out: list[BenchmarkStrategyResult] = []
    constraint_audit: dict[str, dict[str, int]] = {}
    combined_events: list[dict[str, Any]] = []
    total_violations = 0

    for sid in selected_ids:
        kpis, c_audit, ev_log = run_single_strategy(
            strategy_id=sid,
            strategy_name=STRATEGY_NAMES.get(sid, sid),
            scenario=scenario,
            schedule=schedule,
            tick_count=tick_count,
            base_graph=base_graph,
            nlp_manager=nlp,
            urgency_scorer=scorer,
            seed=seed,
            tick_interval_seconds=tick_interval_seconds,
        )
        strategies_out.append(
            BenchmarkStrategyResult(
                strategy_id=sid,
                strategy_name=STRATEGY_NAMES.get(sid, sid),
                metrics=kpis,
            )
        )
        constraint_audit[sid] = c_audit
        total_violations += int(c_audit.get("total_violations", 0))
        combined_events.extend(ev_log)

    by_id = {s.strategy_id: s.metrics for s in strategies_out}
    improvements = {}
    if "STRATEGY_A_NAIVE_GREEDY" in by_id and "STRATEGY_C_FULL_PIPELINE" in by_id:
        improvements = compute_improvements(
            by_id["STRATEGY_A_NAIVE_GREEDY"],
            by_id["STRATEGY_C_FULL_PIPELINE"],
        )

    runtime_ms = round((time.perf_counter() - t0) * 1000.0, 2)
    report = BenchmarkReport(
        benchmark_id=f"bench_{uuid.uuid4().hex[:10]}",
        scenario_id=scenario_id,
        duration_seconds=tick_count * tick_interval_seconds,
        tick_count=tick_count,
        seed=seed,
        strategies=strategies_out,
        constraint_violations=total_violations,
        constraint_audit=constraint_audit,
        event_log=combined_events[:120],
        generated_at=datetime.now(timezone.utc).isoformat(),
        reproducibility={
            "seed": seed,
            "scenario_id": scenario_id,
            "tick_interval_seconds": tick_interval_seconds,
            "runtime_ms": runtime_ms,
            "improvements_c_vs_a": improvements,
        },
        limitations=[
            "Simulation-only benchmark on sim_scenario_01; does not represent live field deployment.",
            "Road graph is the SRTM-enriched 64-node/274-edge network.",
        ],
        simulation_only=True,
    )

    if write_reports:
        write_benchmark_reports(report.model_dump(mode="json"))

    return report
