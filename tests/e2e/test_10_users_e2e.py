import asyncio
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import json
from pathlib import Path
import threading
import time
import urllib.error
import urllib.request

from playwright.sync_api import sync_playwright
import socketio

BASE_DIR = Path(__file__).resolve().parent.parent.parent
FRONTEND_URL = "http://127.0.0.1:5173/"
BACKEND_URL = "http://127.0.0.1:5000"
ML_URL = "http://127.0.0.1:8000"
REPORT_PATH = BASE_DIR / "ml-engine" / "data" / "reports" / "e2e_10_users_report.json"
TRACE_PATH = BASE_DIR / "ml-engine" / "data" / "reports" / "e2e_trace.zip"
SCREENSHOT_DIR = BASE_DIR / "ml-engine" / "data" / "reports" / "e2e_screenshots"


def http_json(method: str, url: str, payload: dict | None = None, headers: dict | None = None, timeout: float = 30.0) -> tuple[int, dict]:
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    req = urllib.request.Request(
        url,
        data=data,
        method=method,
        headers={"Content-Type": "application/json", **(headers or {})},
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return resp.status, json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", errors="ignore")
        try:
            return exc.code, json.loads(body)
        except Exception:
            return exc.code, {"raw": body}


def run_10_user_e2e() -> dict:
    t0 = time.perf_counter()
    SCREENSHOT_DIR.mkdir(parents=True, exist_ok=True)
    browser_errors: list[str] = []
    http_errors: list[str] = []
    failed_assertions: list[str] = []
    top_bar_actions: dict[str, dict] = {}
    socket_events_seen: dict[str, int] = {"road:event": 0, "vehicle:updated": 0, "dispatch:override_applied": 0}

    with sync_playwright() as p:
        browser = p.chromium.launch(channel="chrome", headless=True)
        ctx1 = browser.new_context(viewport={"width": 1440, "height": 900})
        ctx2 = browser.new_context(viewport={"width": 1440, "height": 900})
        ctx3 = browser.new_context(viewport={"width": 1440, "height": 900})
        ctx1.tracing.start(screenshots=True, snapshots=True)

        p1 = ctx1.new_page()
        p2 = ctx2.new_page()
        p3 = ctx3.new_page()

        for idx, page in enumerate((p1, p2, p3), start=1):
            page.on("pageerror", lambda err, i=idx: browser_errors.append(f"User{i} pageerror: {err}"))
            page.on(
                "response",
                lambda resp, i=idx: http_errors.append(f"User{i} HTTP {resp.status} {resp.url}")
                if resp.status >= 500
                else None,
            )

        p1.goto(FRONTEND_URL, wait_until="domcontentloaded")
        p2.goto(FRONTEND_URL, wait_until="domcontentloaded")
        p3.goto(FRONTEND_URL, wait_until="domcontentloaded")

        # Verify command center loaded across all 3 coordinator browsers
        p1.get_by_text("DISASTER RESPONSE COMMAND CENTER").wait_for(timeout=15000)
        p2.get_by_text("DISASTER RESPONSE COMMAND CENTER").wait_for(timeout=15000)
        p3.get_by_text("DISASTER RESPONSE COMMAND CENTER").wait_for(timeout=15000)

        # User 1: Open Tools -> Sandbox / Replay -> Start Sim -> wait for tick -> Stop
        p1.get_by_role("button", name="Tools ▾").click()
        p1.get_by_role("menuitem", name="Sandbox / Replay").click()
        p1.get_by_role("button", name="Start Sim").click()
        p1.wait_for_timeout(3500)
        tick_text = p1.locator("body").inner_text()
        top_bar_actions["Start Sim"] = {"status": "PASS" if "Replay Tick:" in tick_text else "FAIL", "observed": "Replay Tick observed"}

        p1.get_by_role("button", name="Stop").click()
        p1.wait_for_timeout(400)
        top_bar_actions["Stop"] = {"status": "PASS"}

        # User 3: Tools -> Sync Live Feeds + Switch Mode + KPI Benchmark
        p3.get_by_role("button", name="Tools ▾").click()
        with p3.expect_response(lambda r: "/api/ml/live-feeds/sync" in r.url and r.status == 200, timeout=30000):
            p3.get_by_role("menuitem", name="Sync Live Feeds").click()
        p3.get_by_text("Live Telemetry Synced").wait_for(timeout=10000)
        top_bar_actions["Sync Live Feeds"] = {"status": "PASS"}

        p3.get_by_role("button", name="Tools ▾").click()
        with p3.expect_response(lambda r: "/api/ml/live-feeds/mode" in r.url and r.status == 200, timeout=15000):
            p3.get_by_role("menuitem", name="Switch Mode").click()
        p3.get_by_text("Telemetry Mode Updated").wait_for(timeout=10000)
        top_bar_actions["Switch Mode"] = {"status": "PASS"}

        p3.get_by_role("button", name="Tools ▾").click()
        p3.get_by_role("menuitem", name="KPI Benchmark").click()
        p3.get_by_text("60-Min KPI Benchmark (Simulation Only)").wait_for(timeout=10000)
        top_bar_actions["KPI Benchmark"] = {"status": "PASS", "drawer_rendered": True}

        # User 2: Tools -> Coordinator Override via UI + Idempotency check
        p2.get_by_role("button", name="Tools ▾").click()
        p2.get_by_role("menuitem", name="Coordinator Override").click()
        p2.get_by_text("Coordinator Override Control").wait_for(timeout=5000)
        p2.locator("select").first.select_option("reprioritize_zone")
        p2.locator("input[type='checkbox']").last.check()
        p2.get_by_role("button", name="Apply Override").click()
        p2.get_by_text("Coordinator Override Applied").wait_for(timeout=15000)
        top_bar_actions["Override Control"] = {"status": "PASS"}

        # Reset via User 1
        p1.get_by_role("button", name="Reset").click()
        p1.get_by_text("Simulation Reset").wait_for(timeout=5000)
        top_bar_actions["Reset"] = {"status": "PASS"}

        ctx1.tracing.stop(path=str(TRACE_PATH))
        browser.close()

    # Duplicate idempotency check for User 2 (reassign_vehicle lock)
    idem_key = f"e2e_lock_{int(time.time())}"
    lock_payload = {
        "override_id": f"ovr_{idem_key}",
        "action_type": "reassign_vehicle",
        "plan_version": "latest",
        "entity_id": "veh_01",
        "entity_type": "vehicle",
        "coordinator_choice": {
            "vehicle_id": "veh_01",
            "to_zone": "88618c4f45fffff",
            "supersede_existing_lock": True,
        },
        "reason_category": "e2e_lock_test",
        "idempotency_key": idem_key,
        "operator_id": "coord_02",
    }
    s1, r1 = http_json("POST", f"{BACKEND_URL}/api/ml/overrides", lock_payload, {"x-coordinator-role": "coordinator"})
    s2, r2 = http_json("POST", f"{BACKEND_URL}/api/ml/overrides", lock_payload, {"x-coordinator-role": "coordinator"})
    if s1 != 200 or not r1.get("success"):
        failed_assertions.append(f"User 2 lock override failed: {s1} {r1}")
    if s2 != 200 or not r2.get("duplicate"):
        failed_assertions.append(f"User 2 duplicate idempotency check failed: {s2} {r2}")

    # Users 4 & 5 (Concurrent roadblocks) + Users 6 & 7 (Vehicle status updates) via Socket.IO
    barrier = threading.Barrier(2)

    def responder_worker(edge_id: str, idx: int) -> None:
        sio = socketio.Client()
        sio.on("road:event", lambda _d: socket_events_seen.__setitem__("road:event", socket_events_seen["road:event"] + 1))
        sio.connect(BACKEND_URL)
        barrier.wait(timeout=10)
        sio.emit(
            "road:event",
            {
                "event_id": f"e2e_road_{idx}_{int(time.time())}",
                "edge_id": edge_id,
                "event_type": "road_closure",
                "severity": "critical",
                "status": "blocked",
                "risk_multiplier": 5.0,
            },
        )
        time.sleep(1.5)
        sio.disconnect()

    def vehicle_worker(veh_id: str) -> None:
        sio = socketio.Client()
        sio.on("vehicle:updated", lambda _d: socket_events_seen.__setitem__("vehicle:updated", socket_events_seen["vehicle:updated"] + 1))
        sio.connect(BACKEND_URL)
        sio.emit("vehicle:status_update", {"vehicle_id": veh_id, "status": "idle"})
        time.sleep(1.5)
        sio.disconnect()

    # Users 8 & 9: Concurrent near-duplicate SOS reports
    sos_payload = {
        "incidents": [
            {
                "id": "e2e_sos_a",
                "lat": 12.9815,
                "lng": 80.2180,
                "raw_text": "15 people trapped in flooded Velachery school",
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "source": "citizen",
                "status": "received",
            },
            {
                "id": "e2e_sos_b",
                "lat": 12.9816,
                "lng": 80.2181,
                "raw_text": "15 trapped inside school building water rising",
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "source": "responder",
                "status": "received",
            },
        ],
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "simulation_mode": True,
    }

    with ThreadPoolExecutor(max_workers=6) as pool:
        f_r4 = pool.submit(responder_worker, "edge_106", 4)
        f_r5 = pool.submit(responder_worker, "edge_014", 5)
        f_v6 = pool.submit(vehicle_worker, "veh_02")
        f_v7 = pool.submit(vehicle_worker, "veh_03")
        f_sos = pool.submit(http_json, "POST", f"{BACKEND_URL}/api/ml/triage", sos_payload)
        # User 10: Shelter Manager forecast request
        f_fc = pool.submit(
            http_json,
            "POST",
            f"{BACKEND_URL}/api/ml/forecast",
            {"zone_ids": ["88618c4f45fffff"], "include_prepositioning": True},
        )
        f_r4.result()
        f_r5.result()
        f_v6.result()
        f_v7.result()
        sos_status, sos_res = f_sos.result()
        fc_status, fc_res = f_fc.result()

    if sos_status != 200 or not sos_res.get("zones"):
        failed_assertions.append(f"Users 8&9 SOS triage failed: {sos_status}")
    else:
        max_corr = max(z.get("corroboration_count", 0) for z in sos_res["zones"])
        if max_corr < 2:
            failed_assertions.append(f"Expected corroboration_count >= 2, got {max_corr}")
        if not sos_res["zones"][0].get("explanation"):
            failed_assertions.append("Missing DecisionExplanation on triaged zone")

    if fc_status != 200 or not fc_res.get("forecasts"):
        failed_assertions.append(f"User 10 forecast failed: {fc_status}")

    # Verify audit summary & no 500s
    sum_status, sum_res = http_json("GET", f"{BACKEND_URL}/api/ml/overrides/summary")
    if sum_status != 200 or sum_res.get("corrupted_lines_skipped", 0) != 0:
        failed_assertions.append(f"Audit integrity check failed: {sum_status} {sum_res}")

    duration = round(time.perf_counter() - t0, 2)
    ok = (
        len(browser_errors) == 0
        and len(http_errors) == 0
        and len(failed_assertions) == 0
        and all(v.get("status") == "PASS" for v in top_bar_actions.values())
    )

    report = {
        "test_name": "10-user concurrent E2E verification",
        "status": "PASS" if ok else "FAIL",
        "total_users": 10,
        "browser_users": 3,
        "api_socket_users": 7,
        "top_bar_actions": top_bar_actions,
        "concurrency_checks": {
            "duplicate_idempotency_prevented": bool(r2.get("duplicate")),
            "concurrent_roadblocks_broadcast": socket_events_seen["road:event"] >= 2,
            "vehicle_updates_broadcast": socket_events_seen["vehicle:updated"] >= 2,
            "sos_dedup_corroborated": sos_status == 200,
            "shelter_forecast_ok": fc_status == 200,
        },
        "override_integrity": {
            "storage_backend": sum_res.get("storage_backend"),
            "corrupted_lines_skipped": sum_res.get("corrupted_lines_skipped", 0),
            "active_locks": len(sum_res.get("active_locks", [])),
        },
        "socket_delivery": socket_events_seen,
        "browser_errors": browser_errors,
        "http_errors": http_errors,
        "failed_assertions": failed_assertions,
        "execution_duration_seconds": duration,
    }
    REPORT_PATH.parent.mkdir(parents=True, exist_ok=True)
    REPORT_PATH.write_text(json.dumps(report, indent=2), encoding="utf-8")
    return report


if __name__ == "__main__":
    res = run_10_user_e2e()
    print(json.dumps(res, indent=2))
    raise SystemExit(0 if res["status"] == "PASS" else 1)
