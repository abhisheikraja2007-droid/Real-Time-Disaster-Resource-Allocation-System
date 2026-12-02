# Phase 5 Engineering Report — Unified Decision Explainability, HITL Overrides & KPI Benchmarking

## 1. Explainability Architecture
- Implemented `ml-engine/explainability/` (`reason_codes.py`, `attribution_service.py`, `explanation_formatter.py`, `explanation_validator.py`, `decision_explainer.py`).
- Centralized `REASON_CODES` registry containing 37 stable codes across `phase_1`, `phase_2`, `phase_3`, `phase_4`, and `phase_5`.
- Structured `DecisionExplanation` Pydantic schema attached to `ZoneState`, `DispatchDecision`, and `PrepositionRecommendation` without altering underlying ML or solver outputs.

## 2. SHAP & Multi-Phase Attribution
- **Phase 1 Triage:** Exact LightGBM TreeSHAP via `Booster.predict(row, pred_contrib=True)` on `urgency_lgbm.txt` (16 aligned features, finite-value verified). Warm-path latency: **P50 = 3.368 ms**, **P95 = 3.572 ms** (< 20 ms target).
- **Phase 2 Routing:** Extracts active `DynamicRoutingEngine` risk multipliers, blockage probabilities, SRTM 30m elevation context, and handoff status.
- **Phase 3 Allocation:** Reports observed solver status, objective constraints, equity/fairness tags, and active manual lock status without fabricating causal counterfactuals.
- **Phase 4 Forecasting:** Reports `surge_risk_score`, `forecast_quality`, staging elevation, and clarifies `p85` as the 85th-percentile upper quantile (not an 85% event probability).

## 3. Human-in-the-Loop Override & Lock Engine
- Implemented `ml-engine/feedback/` (`override_store.py`, `override_validator.py`, `override_executor.py`, `calibrator.py`, `feedback_report.py`).
- Supports 5 actions: `reprioritize_zone`, `reassign_vehicle`, `force_dispatch`, `reject_preposition`, `verify_or_clear_roadblock`.
- Append-only JSONL persistence (`ml-engine/data/coordinator_overrides.jsonl`) + lock persistence (`coordinator_locks.json`), idempotency-key deduplication, role authorization, and audit retention for failed/rejected requests.
- Manual locks integrate with `PlanStore` so Phase 3 reoptimization preserves coordinator-assigned vehicles while continuing to optimize unaffected vehicles.

## 4. Feedback Calibrator
- Aggregates overrides by action and reason category, enforces `min_sample_size = 10` and `min_override_count = 3`, surfaces `insufficient_evidence` when under-sampled, and keeps `auto_applied_to_production = False` (human approval required).

## 5. 60-Minute Deterministic KPI Benchmark (`bench_6f6a24fae3`, `sim_scenario_01`, seed `42`)
- Executed 60 deterministic ticks (3600s) with shocks at `t=12, 24, 25, 38` in isolated per-strategy states.
- **Hard Constraint Violations:** `0` across all 3 strategies.
- **Strategy C vs Strategy A:**
  - Mean Time to Dispatch: `81.82s` vs `340.0s` (`+75.94%`)
  - Critical Demand Fulfillment: `47.20%` vs `34.65%` (`+36.22%`)
  - Jain's Equity Index: `0.6439` vs `0.3147` (`+104.61%`)
  - Starvation Score: `9.83` vs `299.83` (`+96.72%`)

## 6. Known Limitations
- Coordinator role authentication relies on `x-coordinator-role` header / `operator_id` rather than a full JWT/OAuth identity provider.
- Strategy C's OR-Tools solver takes ~2s (`2007.25 ms` P50) per shock tick due to the configured solver time limit, trading critical-only greedy throughput (`47.20%` vs Strategy B's `66.36%`) for higher multi-zone equity (`0.6439` vs `0.4320`).
- Benchmark metrics reflect deterministic simulation replay on `sim_scenario_01` and are labelled `simulation_only: true`.
