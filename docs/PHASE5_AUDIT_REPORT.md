# Phase 5 Audit Report — Repository, Top-Bar Actions & Concurrency

## 1. Git & Environment Audit
- **Branch:** `main`
- **Verified Previous Commit:** `4facfc4` (`feat: add explainability HITL overrides and KPI benchmarking`) and `ed753c0` (Phase 4 real-data upgrade) both exist in Git history.
- **Active Port Conflict Discovered:** Port `5000` was occupied by an older `node` process (`PID 31544`) launched prior to Phase 5, missing `/api/ml/overrides` and `/api/ml/benchmark` routes.
- **Missing Test/Map Packages:** `playwright` and `python-socketio` were not installed in `ml-engine/.venv`; `h3-js` was not installed in `frontend`.

## 2. Trace of All 7 Top-Bar Actions

| Action | Flow | Root Cause of Failure |
|---|---|---|
| 1. **Override Control** | `CoordinatorOverrideDialog` → `POST /api/ml/overrides` → `mlRoutes.js` → `mlClient.submitOverride` → FastAPI `/api/ml/overrides` | Stale port-5000 process (404); `mlClient` 5000ms timeout; `CoordinatorOverrideDialog` required manual ID typing without auto-populated dropdowns; `App.tsx` caught errors as generic `"Override rejected"`. |
| 2. **KPI Benchmark** | `BenchmarkComparisonDrawer` → `POST /api/ml/benchmark/run` → `mlRoutes.js` → `mlClient.runBenchmark` → FastAPI `/api/ml/benchmark/run` | Synchronous 60-tick × 3-strategy benchmark (~100s) can block or hit client/proxy timeouts; lacks async background `job_id` + status polling; `App.tsx` caught errors as generic `"KPI benchmark execution failed"`. |
| 3. **Sync Live Feeds** | `App.tsx` → `POST /api/ml/live-feeds/sync` → `mlRoutes.js` → `mlClient.syncLiveFeeds` → FastAPI `/api/ml/live-feeds/sync` | `mlClient.js` global Axios timeout was `5000ms` (`mlConfig.timeoutMs`), while live Open-Meteo + USGS + GDACS fetches take ~10–14s, triggering `ECONNABORTED` -> `503`. |
| 4. **Switch Mode** | `App.tsx` → `POST /api/ml/live-feeds/mode` → `mlRoutes.js` → `mlClient.setLiveFeedMode` → FastAPI `/api/ml/live-feeds/mode` | Generic `"Failed to switch telemetry mode"` error masking HTTP status; `window.confirm` blocked automated/non-blocking UX; no loading spinner. |
| 5. **Start Sim** | `App.tsx` → `socket.emit("simulation:start")` → `socketHandler.js` → `SimulationRunner.start()` | No `simulation:started` acknowledgement or loading feedback; `depots` not broadcast on ticks; no `Pause` / `Resume` or `vehicle:status_update` support. |
| 6. **Stop** | `App.tsx` → `socket.emit("simulation:stop")` → `SimulationRunner.stop()` | No `simulation:stopped` event emitted back to clients; UI had no running/stopped state indicator. |
| 7. **Reset** | `App.tsx` → `socket.emit("simulation:reset")` → `SimulationRunner.reset()` | Reset broadcast `simulation:tick` with `status: "reset"`, but frontend did not clear locks/override banners or show toast confirmation. |

## 3. Concurrency & Persistence Gaps
1. `ml-engine/feedback/override_store.py` used in-memory `RLock` + direct JSONL append without SQLite transactional backing.
2. `ml-engine/api/benchmark.py` ran synchronous `run_kpi_benchmark` inside FastAPI route handler rather than background job execution with `job_id` + `GET /api/ml/benchmark/status/{job_id}`.
3. `backend/services/mlClient.js` used a single `5000ms` Axios timeout for all endpoints and lacked structured timeout/connection/4xx/5xx error classification.
4. `backend/socket/socketHandler.js` lacked `vehicle:status_update` and `simulation:started`/`simulation:stopped` state broadcasts.

## 4. Implementation Plan
1. **Backend & ML Engine Hardening:** Endpoint-specific Axios timeouts + structured error classification in `mlClient.js`; SQLite + atomic JSONL export in `OverrideStore`; async background job support in `api/benchmark.py` (`job_id` + `/status/{job_id}`); `scripts/verify_stack.py`.
2. **Socket.IO & Concurrency:** Add `vehicle:status_update`, `simulation:started`, `simulation:stopped`, `depots` in `simulation:tick`, reconnect/stale-version guards in `socket.ts`.
3. **Frontend Feedback & Overhaul:** `ToastBanner.tsx`, loading spinners & retry, 3 live health pills (`ML ENGINE :8000`, `SOCKET :5000`, `GRAPH vX`), full-viewport tactical map (`100vh` × `100vw`) with `h3-js` hexagons, route polylines, roadblock markers, layer toggles, `IncidentTriageDrawer.tsx`, `FleetDispatchDrawer.tsx`, `FieldSimulatorDrawer.tsx`, upgraded `CoordinatorOverrideDialog.tsx` & `BenchmarkComparisonDrawer.tsx`.
4. **10-User Concurrent Playwright E2E:** `tests/e2e/test_10_users_e2e.py` generating `ml-engine/data/reports/e2e_10_users_report.json` + traces.
