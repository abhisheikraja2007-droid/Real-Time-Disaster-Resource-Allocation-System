# Role-Based UX Audit Report

## 1. Current Frontend Exposure of Developer / ML Internals
1. **Top Header (`frontend/src/App.tsx`):** Currently displays `GRAPH vX`, `Sync Live Feeds`, `Mode: ...`, `LIVE FEEDS: 3/3`, `INCIDENTS: N | DISPATCHES: N`, `SYNC: time`, `Citizen SOS`, `Responder`, `Override Control`, `KPI Benchmark`, and `Sandbox / Replay` all simultaneously in the primary bar.
2. **Raw H3 IDs:** `IncidentTriageDrawer.tsx`, `FleetDispatchDrawer.tsx`, and `CoordinatorOverrideDialog.tsx` render raw 15-character H3 hashes (e.g., `88618c4f45fffff`) as primary titles.
3. **Internal ML Reason Codes & Technical Metrics:** `ExplanationBadge.tsx` renders raw code strings (`CORROBORATED SOS`, `ALLOC_LOCKED_ASSIGNMENT`) and `IncidentTriageDrawer.tsx` shows `Surge Risk: 0.1189 (low)` permanently.
4. **SHAP & Override Audit History:** `DecisionExplanationPanel.tsx` and `OverrideHistoryPanel.tsx` occupy permanent sidebar space instead of sitting behind progressive disclosure accordions.
5. **Calm-State Map:** Both left and right 320px/340px drawers remain permanently open even when `zones.length === 0`.
6. **Citizen `/sos` & Responder `/responder`:** `/sos` currently uses a single technical form instead of a 3-step reassuring mobile-first flow with real-time Socket.IO confirmation; `/responder` only has a roadblock form rather than showing the active assignment, safe route map, `CONFIRM DELIVERY`, and `REPORT ROAD BLOCKED`.

## 2. Files to Create & Modify
- **Formatters:** `frontend/src/utils/formatters.ts`, `frontend/src/utils/explanationFormatters.ts`
- **Layout & Calm State:** `frontend/src/components/layout/CleanHeader.tsx`, `RoleSwitcher.tsx`, `ToolsDropdown.tsx`, `CalmStateOverlay.tsx`
- **Coordinator:** `frontend/src/components/coordinator/IncidentQueue.tsx`, `ActiveDispatchPanel.tsx`, `DepotStockAccordion.tsx`, `frontend/src/components/phase5/DecisionExplanationAccordion.tsx`
- **Citizen & Responder:** `frontend/src/pages/SOSPage.tsx`, `frontend/src/pages/ResponderPage.tsx`
- **E2E & Verification:** `tests/e2e/test_clean_ux.py`, `docs/ROLE_BASED_UX_IMPLEMENTATION_REPORT.md`
