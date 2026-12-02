# Live Real-Time Upgrade Audit Report

## 1. Repository & Operating Mode State
- **Branch:** `main` (`88a1f8a`)
- **Current Map Tile Provider (`frontend/src/App.tsx`):** Uses `https://{s}.basemaps.cartocdn.com/dark_all/{z}/{x}/{y}{r}.png`, which renders `API KEY REQUIRED (carto.com/basemaps/apikey)` placeholder tiles.
- **Current Operating Mode:** `ml-engine/connectors/live_feeds.py` defaults to `LIVE_REAL_TIME`, while `frontend/src/App.tsx` renders `Tick 0/60` and top-bar `Start Sim / Stop / Reset` prominently, and has no continuous 30s background poller in `backend/`.
- **Existing Live Sources:** `Open-Meteo` (weather), `USGS` (earthquakes within 500km of Chennai), and `GDACS` (RSS alerts) already exist in `ml-engine/connectors/live_feeds.py`.
- **Existing SOS & Roadblock Intake:** Currently Socket.IO-only (`sos:submit`, `road:event`) or embedded inside `FieldSimulatorDrawer`; there is no dedicated public Citizen `/sos` page (`POST /api/sos`) or dedicated Field Responder `/responder` workflow (`POST /api/responder/roadblock`).

## 2. Identified Risks & Implementation Plan
1. **Map Tiles:** Switch to OpenStreetMap raster tiles (`https://tile.openstreetmap.org/{z}/{x}/{y}.png`) with `&copy; OpenStreetMap contributors` attribution and a scoped `.tactical-osm-tiles` CSS filter on the tile layer only (preserving H3 polygons, polylines, and markers).
2. **Mode Architecture:** Explicitly enforce `LIVE_REAL_TIME` startup (no auto-replay), separate `SCENARIO_REPLAY` and `SANDBOX` into a collapsible `Sandbox / Replay` drawer, and hide replay ticks in live mode.
3. **Continuous Poller & Orchestrator:** Add `backend/services/livePoller.js` (configurable `LIVE_POLL_INTERVAL_MS=30000`, single scheduler, change-detection) and `backend/services/liveOrchestrator.js` (SQLite/JSONL-backed real incident persistence + Phase 1–5 pipeline).
4. **Public `/sos` & `/responder`:** Add `POST /api/sos` (rate-limited, sanitized, GPS-validated, no coordinator auth required) + `frontend/src/pages/SOSPage.tsx`, and `POST /api/responder/roadblock` + `frontend/src/pages/ResponderPage.tsx`.
5. **Live Dashboard & Verification:** Add `LiveFeedStatusDrawer.tsx`, real-time sync timestamps, and Playwright + unit/integration E2E verification (`live_monitoring_verification.json`).
