# Real-Time Disaster Resource Allocation System

An end-to-end disaster-response intelligence, hazard-aware routing, mathematical resource optimization, short-horizon forecasting, and human-supervised command-center platform.

The system integrates **NLP incident triage**, **Uber H3 spatio-temporal deduplication**, **LightGBM urgency scoring & TreeSHAP explainability**, **SRTM-enriched dynamic hazard routing**, **Google OR-Tools multi-depot vehicle routing**, **multi-horizon quantile demand forecasting**, and **role-based real-time web interfaces** across three runtimes (**React 19 + Vite**, **Node.js + Socket.IO**, and **Python FastAPI**).

> **Operational Safety Principle:** Predictive ML models and OR-Tools solvers generate prioritized recommendations and explainable allocations; authorized human coordinators retain final dispatch authority through persistent assignment locks and auditable overrides.

---

## Problem Statement & Need for This Project

### Problem Statement
During rapid-onset urban floods and cyclones (such as Chennai's monsoon floods and Cyclone Michaung), emergency operations centers are overwhelmed by **thousands of fragmented, duplicate, and unstructured citizen SOS messages** arriving simultaneously across phone lines, social media, and field responders. Traditional dispatch relies on manual spreadsheets and static shortest-path routing that **cannot adapt to submerged or blocked roads**, **starves remote high-risk neighborhoods** in favor of nearby requests, and provides **zero predictive visibility** into where food, water, medical kits, and rescue boats will run out in the next 1–2 hours.

### Why This Project Is Needed
- **Eliminates Duplicate Dispatch Waste:** Consolidates overlapping SOS reports from the same street or hexagon into a single corroborated incident using **Uber H3 spatial indexing + semantic similarity**, preventing multiple rescue teams from being sent to one caller while another goes unanswered.
- **Prevents Starvation of Remote High-Risk Zones:** Replaces greedy nearest-first dispatch with **alpha-fairness (`alpha = 1.5`) OR-Tools optimization** and waiting-time urgency escalation, guaranteeing equitable relief delivery across all affected zones.
- **Routes Around Real-Time Flood & Roadblock Hazards:** Scores road segments dynamically using **SRTM 30m terrain elevation**, live rainfall/weather telemetry, and responder-confirmed road closures so convoys do not get trapped on flooded corridors.
- **Proactive Instead of Reactive:** Forecasts **+60m and +120m resource demand quantiles (`P50` / `P85`)** and recommends safe staging zones (`>= 8.0m` elevation) before shortages hit.
- **Human-Trustworthy & Auditable AI:** Every AI priority score includes a **TreeSHAP feature attribution breakdown**, and coordinators can override or lock any dispatch with persistent SQLite WAL + JSONL audit logs.
- **Role-Focused Field Usability:** Separates the **Coordinator Command Center (`/`)**, **3-step mobile Citizen SOS Portal (`/sos`)**, and **Field Responder App (`/responder`)** so citizens and responders never face cluttered internal ML telemetry during an emergency.

---

## 1. System Architecture

```mermaid
flowchart TB
    subgraph FRONTEND["Frontend — React 19 + Vite (Vercel)"]
        COORD["Coordinator Command Center /"]
        CITIZEN["Citizen SOS Portal /sos"]
        RESPONDER["Field Responder /responder"]
        MAP["React Leaflet + H3 Polygons"]
        STATE["Zustand State Store"]
    end

    subgraph NODE["Node.js Backend (Render)"]
        API["Express REST API + Zod"]
        SOCKET["Socket.IO Real-Time Hub"]
        ORCH["Live Pipeline Orchestrator"]
        POLLER["Live Telemetry Poller (30s)"]
    end

    subgraph ML["Python Decision Intelligence Engine (Render)"]
        TRIAGE["Phase 1: NLP & Urgency Triage"]
        ROUTING["Phase 2: Hazard-Aware Routing"]
        SOLVER["Phase 3: OR-Tools MD-CVRP"]
        FORECAST["Phase 4: Quantile Forecasting"]
        EXPLAIN["Phase 5: TreeSHAP, HITL & Benchmark"]
    end

    COORD --> STATE
    CITIZEN --> API
    RESPONDER --> API
    STATE --> API
    STATE <--> SOCKET
    API --> ORCH
    ORCH <--> TRIAGE
    ORCH <--> ROUTING
    ORCH <--> SOLVER
    ORCH <--> FORECAST
    API <--> EXPLAIN
    POLLER --> TRIAGE
    SOCKET --> MAP
```

### Role-Based User Interfaces
| Route | Stakeholder | Purpose & Progressive Disclosure |
| :--- | :--- | :--- |
| `/` | **Coordinator** | Full-viewport dark tactical Chennai map, calm-state monitoring when idle, locality-labeled incident queue, active dispatches, `Why this priority? ▾` TreeSHAP accordion, override dialog, and `Tools ▾` dropdown. |
| `/sos` | **Citizen** | Mobile-first 3-step emergency intake (`Location` with explicit GPS consent + map pin fallback → `Help Type` → `SEND SOS`) with real-time Socket.IO confirmation. |
| `/responder` | **Field Responder** | High-contrast mobile view showing current vehicle assignment, Phase 2 safe route, `CONFIRM DELIVERY`, and `REPORT ROAD BLOCKED`. |

---

## 2. ML, Geospatial & Operations Research Pipeline (Verified Metrics)

### Phase 1 — Spatio-Temporal Deduplication & Emergency Triage
- **Spatial Indexing & Neighbor Search:** Uber H3 Resolution 8 with `h3.grid_disk(cell, 1)` (1-ring neighbor lookup) and a 15-minute sliding temporal window so duplicate reports straddling hexagon boundaries are still consolidated.
- **Semantic Similarity:** `sentence-transformers/all-MiniLM-L6-v2` (384-dim L2-normalized embeddings) with cosine similarity threshold `0.80` (`ml-engine/services/deduplicator.py`).
- **Humanitarian Text Classification & Calibration:**
  - Trained on `QCRI/HumAID-all` (`53,531` train / `7,788` val / `15,159` test = `76,478` deduplicated rows in `preprocessing_summary.json`; `QCRI/CrisisMMD` `18,082` count: *Not found in local manifest*).
  - Temperature scaling (`humaid_ood_report.json`): **`T = 0.8547`** (`0.854736`), reducing Expected Calibration Error from `0.0380` to **`ECE = 0.0278`** (`0.02775`), with `humaid_test` accuracy `0.7479` and macro-F1 `0.7168`.
- **Urgency Scoring (`ml-engine/models/urgency_scorer.py`):** Regularized LightGBM (`n_estimators=250`, `max_depth=5`, monotonic constraints on severity/waiting/trapped counts, `waiting_time_penalty = clip(wait_mins, 0, 240) ** 1.35`).
  - 5-Fold `GroupKFold` OOF (`urgency_comparison_report.json`, synthetic ranking target): **`MAE = 1.78`** (`1.7774`), **`Spearman = 0.985`** (`0.9847`), **`NDCG@10 = 0.981`** (`0.9808`).

### Phase 2 — Hazard-Aware Dynamic Routing
- **Road Graph & Terrain:** 64-node / 274-edge NetworkX `MultiDiGraph` enriched with SRTM 30m DEM (`N12E080.hgt`, `N13E080.hgt`). Note: `Madras.osm.pbf` returned HTTP 404 from BBBike during real-data ingestion, so the SRTM-enriched grid remains active (`is_synthetic: true`, 100% DEM coverage).
- **Dynamic Risk Scoring:** Edge risk multipliers bounded in **`1.0x–5.0x`** (`config.py`) driven by live rainfall, elevation, and responder-confirmed road closures.
- **Live Hazard Feeds (`ml-engine/connectors/live_feeds.py`):** Open-Meteo (Chennai weather), USGS (earthquakes within 500 km), and GDACS RSS alerts, polled every `30s` by `backend/services/livePoller.js`.
- **Matrix Caching (`routing_benchmark_report.json`):** Cold matrix `1.346 ms`; warm cached lookup **`0.0027 ms` avg / `0.0029 ms` P95** (< 2 ms).

### Phase 3 — Hybrid ML + Google OR-Tools Multi-Depot CVRP
- **Solver:** Google OR-Tools **`9.15`** (`ortools==9.15.6755`) Multi-Depot CVRP with vehicle capacity, depot stock conservation, virtual split-delivery nodes, and warm-start Guided Local Search (`solver_time_limit_sec=2`).
- **Alpha-Fairness Equity (`config.py`, `solver.py`):** **`alpha = 1.5`** (`equity_alpha=1.5`, `equity_lambda=100.0`) prevents starvation of remote high-severity zones.
- **Performance (`solver_performance.json`):** Warm-start GLS solve **`2004.00 ms`** (total API `2009.26 ms`, < 2.1 s), `0` hard constraint violations.

### Phase 4 — Multi-Horizon Quantile Forecasting & Pre-Positioning
- **Features & Models:** **`34`** spatio-temporal features (`FORECAST_FEATURE_COLUMNS`), **`16`** LightGBM quantile regressors (`p50`/`p85` × `+60m`/`+120m` × 4 resource types) trained on scenario data, plus **`4`** real-data hazard precipitation quantile models (`hazard_precip_*`) trained on 2015–2021 Open-Meteo ERA5 Chennai reanalysis.
- **2023 Cyclone Michaung OOD Evaluation (`real_hazard_evaluation.json`):** `precip_60m` **`P50 MAE = 0.1542`** vs persistence baseline **`0.1954`** (P85 coverage `0.9205`); `precip_120m` `P50 MAE = 0.3163` vs `0.4134`.
- **Advisory Pre-Positioning:** Recommends idle vehicles to safe staging nodes with **`Elevation >= 8.0m`** (`preposition_min_staging_elevation_m=8.0`). Strictly advisory (`requires_coordinator_approval=True`) and never alters active/locked dispatches.

### Phase 5 — Explainability, HITL Overrides & 60-Min KPI Benchmark
- **TreeSHAP Explainability:** Native LightGBM `Booster.predict(row, pred_contrib=True)` across 16 aligned features; warm-path latency **`P50 = 3.368 ms`**, **`P95 = 3.572 ms`** (30-run benchmark, single-zone prediction). *SHAP values reflect model feature attribution, not causal proof.*
- **HITL Overrides & Locks:** 5 actions (`reprioritize_zone`, `reassign_vehicle`, `force_dispatch`, `reject_preposition`, `verify_or_clear_roadblock`) persisted in **SQLite WAL** (`coordinator_overrides.db`) + append-only **JSONL** (`coordinator_overrides.jsonl`), protected by idempotency keys and role checks.
- **60-Minute Deterministic KPI Benchmark (`final_kpi_benchmark.json`, `bench_6f6a24fae3`, `sim_scenario_01`, seed `42`):**

\[
J(x) = \frac{(\sum_{i=1}^{n} x_i)^2}{n \sum_{i=1}^{n} x_i^2}
\]

| KPI | Strategy A (Naive Greedy) | Strategy B (ML + Hazard + Greedy) | Strategy C (Full Pipeline) | C vs A Relative |
|---|---:|---:|---:|---:|
| Mean Time to Dispatch (s) | 340.00 | 103.64 | **81.82** | **-75.94%** |
| Critical Demand Fulfillment (%) | 34.65 | **66.36** | 47.20 | **+36.22%** |
| Jain's Equity Index | 0.3147 | 0.4320 | **0.6439** | **+104.61%** |
| Starvation Score | 299.83 | 9.83 | **9.83** | **-96.72%** |
| Hard Constraint Violations | 0 | 0 | **0** | **0** |

---

## 3. Local Installation & Startup (Windows PowerShell)

**Prerequisites:** Python `3.11+` (`uv` recommended), Node.js `20+`, npm `10+`.

```powershell
# 1. Python ML Engine (Port 8000)
cd ml-engine
uv venv .venv
.\.venv\Scripts\Activate.ps1
uv pip install -r requirements.txt
.\.venv\Scripts\python.exe -m uvicorn main:app --host 127.0.0.1 --port 8000

# 2. Node.js + Socket.IO Backend (Port 5000)
cd ..\backend
npm ci
npm run dev

# 3. React + Vite Command Center (Port 5173)
cd ..\frontend
npm ci
npm run dev
```

Verify all services at once:
```powershell
.\ml-engine\.venv\Scripts\python.exe scripts\verify_stack.py
```

---

## 4. API & Socket.IO Reference

### Node.js Backend (`http://127.0.0.1:5000`)
- `GET /health` — Backend liveness.
- `GET /api/live/status` — Live poller status & current live incident/zone/dispatch snapshot.
- `POST /api/live/mode` — Switch `LIVE_REAL_TIME` / `SCENARIO_REPLAY` / `SANDBOX`.
- `POST /api/sos` — Public citizen SOS intake (Zod-validated, rate-limited `30/min`, idempotent).
- `POST /api/responder/roadblock` — Field responder roadblock report (validated against road graph).
- `POST /api/ml/triage`, `/api/ml/optimize`, `/api/ml/forecast`, `/api/ml/road-event`, `/api/ml/overrides`, `GET /api/ml/overrides/summary`, `POST /api/ml/benchmark/run`, `GET /api/ml/benchmark/status/:jobId`, `GET /api/ml/live-feeds/status`, `POST /api/ml/live-feeds/sync`.

### Python FastAPI ML Engine (`http://127.0.0.1:8000/docs`)
- `GET /health`, `GET /api/ml/model-status`, `POST /api/ml/triage`, `POST /api/ml/optimize`, `POST /api/ml/road-event`, `POST /api/ml/route`, `POST /api/ml/travel-matrix`, `POST /api/ml/forecast`, `POST /api/ml/forecast/approve`, `POST /api/ml/overrides`, `GET /api/ml/overrides/summary`, `POST /api/ml/benchmark/run`, `GET /api/ml/benchmark/status/{job_id}`, `GET /api/ml/live-feeds/status`, `POST /api/ml/live-feeds/sync`.

### Socket.IO Events
- `incident:received`, `incident:triaged`, `zone:updated`, `dispatch:created`, `dispatch:updated`, `dispatch:override_applied`, `road:event`, `route:updated`, `vehicle:updated`, `forecast:updated`, `live:status`, `live:feed_updated`, `live:feed_error`, `simulation:tick`.

---

## 5. Testing Matrix

| Test Category | Command | Observed Result |
|---|---|---|
| Python Unit & Integration | `cd ml-engine; .\.venv\Scripts\python.exe -m pytest -v` | **47 passed, 0 failed** |
| Node Backend Integration | `cd backend; npm test` | **2 passed, 0 failed, 0 skipped** |
| Frontend Production Build | `cd frontend; npm run build` | **Passed (254 modules)** |
| 10-User Concurrent E2E | `.\ml-engine\.venv\Scripts\python.exe tests\e2e\test_10_users_e2e.py` | **PASS (10/10 users, 0 errors)** |
| Clean UX E2E (3 Roles) | `.\ml-engine\.venv\Scripts\python.exe tests\e2e\test_clean_ux.py` | **PASS (12/12 checks, 0 errors)** |
| Deployment Smoke Test | `.\ml-engine\.venv\Scripts\python.exe scripts\smoke_test_deploy.py` | **PASS (7/7 checks)** |
| Live Monitoring E2E | `.\ml-engine\.venv\Scripts\python.exe tests\e2e\test_live_monitoring_e2e.py` | **PASS (0 errors)** |

---

## 6. Production Deployment (Vercel + Render)

### Live Production Endpoints
| Service | Platform | Live URL |
|---|---|---|
| **React Command Center** (`/`, `/sos`, `/responder`) | Vercel (`frontend/`) | https://disaster-resource-allocation.vercel.app |
| **Node.js + Socket.IO Backend** | Render (`backend/`) | https://disaster-node-backend.onrender.com |
| **Python FastAPI ML/OR Engine** | Render (`ml-engine/`) | https://disaster-ml-engine.onrender.com |

### Environment Variable Inventory
| Variable | Service | Required | Secret | Example / Source |
|---|---|---|---|---|
| `VITE_API_URL` | Vercel Frontend | Yes | No | `https://disaster-node-backend.onrender.com` |
| `VITE_SOCKET_URL` | Vercel Frontend | Yes | No | `https://disaster-node-backend.onrender.com` |
| `VITE_MAP_TILE_URL` | Vercel Frontend | Optional | No | `https://tile.openstreetmap.org/{z}/{x}/{y}.png` |
| `ML_ENGINE_URL` | Render Node | Yes | No | `https://disaster-ml-engine.onrender.com` (or `fromService` in `render.yaml`) |
| `CORS_ORIGIN` | Render Node | Yes | No | `https://disaster-resource-allocation.vercel.app` |
| `NODE_ENV` | Render Node | Yes | No | `production` |
| `OPERATING_MODE` | Render Node | Optional | No | `LIVE_REAL_TIME` |
| `LOW_MEMORY_MODE` | Render ML | Optional | No | `true` for 512 MB Free tier (uses lightweight TF-IDF/Hashing NLP); omit on Standard (2 GB+) |

### Deployment Steps
1. **Render (`render.yaml`):** Connect this GitHub repo to Render Blueprint to provision `disaster-ml-engine` (Standard plan recommended for PyTorch + SentenceTransformers + LightGBM + OR-Tools) and `disaster-node-backend`. Set `CORS_ORIGIN` on `disaster-node-backend` once Vercel URL is known.
2. **Vercel (`frontend/vercel.json`):** Import the repo with Root Directory `frontend`, Framework `Vite`, Install Command `npm ci`, Build Command `npm run build`, Output Directory `dist`, and set `VITE_API_URL` & `VITE_SOCKET_URL`.
3. **Smoke Test:**
   ```powershell
   .\ml-engine\.venv\Scripts\python.exe scripts\smoke_test_deploy.py --frontend https://<vercel-url> --backend https://<render-node-url> --ml https://<render-ml-url>
   ```
