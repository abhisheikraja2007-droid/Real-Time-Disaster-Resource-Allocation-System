from datetime import datetime, timezone
import json
from pathlib import Path
import time
import urllib.request

from playwright.sync_api import sync_playwright

BASE_DIR = Path(__file__).resolve().parent.parent.parent
FRONTEND_URL = "http://127.0.0.1:5173/"
BACKEND_URL = "http://127.0.0.1:5000"
REPORT_PATH = BASE_DIR / "ml-engine" / "data" / "reports" / "live_monitoring_verification.json"


def run_live_monitoring_e2e() -> dict:
    browser_errors: list[str] = []
    http_errors: list[str] = []
    failed_assertions: list[str] = []
    sos_latency_ms = None
    map_load_ms = None

    with sync_playwright() as p:
        browser = p.chromium.launch(channel="chrome", headless=True)
        cmd_ctx = browser.new_context(viewport={"width": 1440, "height": 900})
        cit_ctx = browser.new_context(viewport={"width": 430, "height": 900})

        cmd = cmd_ctx.new_page()
        cit = cit_ctx.new_page()

        for name, page in (("cmd", cmd), ("citizen", cit)):
            page.on("pageerror", lambda err, n=name: browser_errors.append(f"{n}: {err}"))
            page.on(
                "response",
                lambda r, n=name: http_errors.append(f"{n} HTTP {r.status} {r.url}") if r.status >= 500 else None,
            )

        t_map0 = time.perf_counter()
        cmd.goto(FRONTEND_URL, wait_until="domcontentloaded")
        cmd.get_by_text("DISASTER COMMAND CENTER").wait_for(timeout=15000)
        cmd.locator("img.leaflet-tile").first.wait_for(timeout=15000)
        map_load_ms = round((time.perf_counter() - t_map0) * 1000.0, 2)

        # Verify OSM tiles and NO carto API-key tiles
        tile_srcs = cmd.evaluate("() => Array.from(document.querySelectorAll('img.leaflet-tile')).map(i => i.src)")
        if not tile_srcs or any("cartocdn" in s for s in tile_srcs):
            failed_assertions.append(f"Invalid tile sources detected: {tile_srcs[:3]}")
        if not any("openstreetmap.org" in s for s in tile_srcs):
            failed_assertions.append(f"OpenStreetMap tile source not found: {tile_srcs[:3]}")

        # Verify LIVE_REAL_TIME default mode and no auto-started replay tick in header
        header_txt = cmd.locator("header").inner_text()
        if "LIVE_REAL_TIME" not in header_txt:
            failed_assertions.append(f"Expected LIVE_REAL_TIME in header, got: {header_txt}")
        if "Tick" in header_txt:
            failed_assertions.append("Replay tick should not appear in LIVE_REAL_TIME header")

        # Open Citizen /sos page in second browser context and submit real SOS
        cit.goto(f"{FRONTEND_URL}sos", wait_until="domcontentloaded")
        cit.get_by_text("CITIZEN EMERGENCY SOS PORTAL").wait_for(timeout=10000)
        cit.locator("textarea").fill("12 people trapped in Adyar flooded school building")
        t_sos0 = time.perf_counter()
        with cit.expect_response(lambda r: "/api/sos" in r.url and r.status == 201, timeout=15000):
            cit.get_by_role("button", name="SUBMIT EMERGENCY SOS").click()
        cit.get_by_text("SOS Received").wait_for(timeout=10000)
        sos_latency_ms = round((time.perf_counter() - t_sos0) * 1000.0, 2)

        # Verify Command Center updates via Socket.IO without page refresh
        cmd.get_by_text("INCIDENT TRIAGE QUEUE").wait_for(timeout=10000)
        cmd.wait_for_timeout(1500)
        triage_txt = cmd.locator("aside").first.inner_text()
        if "No active triaged zones" in triage_txt:
            failed_assertions.append("Command Center triage queue did not update after citizen SOS")

        # Verify /responder roadblock reporting
        cit.goto(f"{FRONTEND_URL}responder", wait_until="domcontentloaded")
        cit.get_by_text("FIELD RESPONDER ROADBLOCK REPORT").wait_for(timeout=10000)
        with cit.expect_response(lambda r: "/api/responder/roadblock" in r.url and r.status == 201, timeout=15000):
            cit.get_by_role("button", name="Submit Roadblock Report").click()
        cit.get_by_text("Roadblock applied:").wait_for(timeout=10000)

        browser.close()

    with urllib.request.urlopen(f"{BACKEND_URL}/api/live/status", timeout=10) as resp:
        live_status = json.loads(resp.read().decode("utf-8"))

    poller = live_status.get("poller") or {}
    snap = live_status.get("snapshot") or {}
    report = {
        "execution_timestamp": datetime.now(timezone.utc).isoformat(),
        "status": "PASS" if not failed_assertions and not browser_errors and not http_errors else "FAIL",
        "operating_mode": poller.get("operating_mode"),
        "map_tile_provider": "osm",
        "map_initial_render_ms": map_load_ms,
        "sos_to_receipt_ms": sos_latency_ms,
        "last_successful_sync": poller.get("last_successful_sync"),
        "live_feed_statuses": (poller.get("feeds") or {}).get("sources", {}),
        "incident_count": len(snap.get("incidents", [])),
        "zone_count": len(snap.get("zones", [])),
        "roadblock_count": len(snap.get("roadblocks", [])),
        "browser_errors": browser_errors,
        "http_errors": http_errors,
        "failed_assertions": failed_assertions,
    }
    REPORT_PATH.parent.mkdir(parents=True, exist_ok=True)
    REPORT_PATH.write_text(json.dumps(report, indent=2), encoding="utf-8")
    return report


if __name__ == "__main__":
    res = run_live_monitoring_e2e()
    print(json.dumps(res, indent=2))
    raise SystemExit(0 if res["status"] == "PASS" else 1)
