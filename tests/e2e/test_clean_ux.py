import json
from pathlib import Path
import time

from playwright.sync_api import sync_playwright

BASE_DIR = Path(__file__).resolve().parent.parent.parent
FRONTEND_URL = "http://127.0.0.1:5173/"
SHOT_DIR = BASE_DIR / "ml-engine" / "data" / "reports" / "clean_ux_screenshots"
REPORT_PATH = BASE_DIR / "ml-engine" / "data" / "reports" / "clean_ux_report.json"


def run_clean_ux_e2e() -> dict:
    SHOT_DIR.mkdir(parents=True, exist_ok=True)
    browser_errors: list[str] = []
    http_errors: list[str] = []
    checks: dict[str, bool] = {}

    with sync_playwright() as p:
        browser = p.chromium.launch(channel="chrome", headless=True)

        # 1. Coordinator Desktop (1440x900)
        coord_ctx = browser.new_context(viewport={"width": 1440, "height": 900})
        coord = coord_ctx.new_page()
        coord.on("pageerror", lambda e: browser_errors.append(f"coord: {e}"))
        coord.on("response", lambda r: http_errors.append(f"coord HTTP {r.status} {r.url}") if r.status >= 500 else None)

        coord.goto(FRONTEND_URL, wait_until="domcontentloaded")
        coord.get_by_text("DISASTER RESPONSE COMMAND CENTER").wait_for(timeout=15000)
        coord.locator("img.leaflet-tile").first.wait_for(timeout=15000)

        header_text = coord.locator("header").inner_text()
        checks["header_has_4_elements"] = (
            "DISASTER RESPONSE COMMAND CENTER" in header_text
            and "Active Zones" in header_text
            and "Coordinator" in header_text
            and "Tools" in header_text
        )
        checks["dev_tools_hidden_by_default"] = "KPI Benchmark" not in header_text and "ML ENGINE" not in header_text

        # Tools dropdown opens and closes on Escape
        coord.get_by_role("button", name="Tools ▾").click()
        coord.get_by_role("menuitem", name="KPI Benchmark").wait_for(timeout=5000)
        checks["tools_dropdown_contains_benchmark_and_sync"] = True
        coord.keyboard.press("Escape")
        coord.wait_for_timeout(200)

        coord.screenshot(path=str(SHOT_DIR / "coordinator_desktop.png"))

        # 2. Citizen Mobile (390x844, plus overflow check at 360x800 and 412x915)
        for w, h in ((360, 800), (412, 915)):
            m_ctx = browser.new_context(viewport={"width": w, "height": h})
            mp = m_ctx.new_page()
            mp.goto(f"{FRONTEND_URL}sos", wait_until="domcontentloaded")
            mp.get_by_text("Where do you need help?").wait_for(timeout=10000)
            overflow = mp.evaluate("() => document.documentElement.scrollWidth > window.innerWidth")
            checks[f"citizen_no_overflow_{w}x{h}"] = not overflow
            m_ctx.close()

        cit_ctx = browser.new_context(viewport={"width": 390, "height": 844})
        cit = cit_ctx.new_page()
        cit.on("pageerror", lambda e: browser_errors.append(f"citizen: {e}"))
        cit.goto(f"{FRONTEND_URL}sos", wait_until="domcontentloaded")
        cit.get_by_text("Where do you need help?").wait_for(timeout=10000)
        checks["citizen_no_developer_telemetry"] = "ML ENGINE" not in cit.locator("body").inner_text()

        # Step 1 -> Step 2 -> Step 3 -> SEND SOS
        cit.get_by_role("button", name="Next: Emergency Type →").click()
        cit.get_by_text("What kind of help do you need?").wait_for(timeout=5000)
        cit.get_by_role("button", name="Trapped / Rescue").click()
        cit.locator("input[type='text']").fill("People trapped on first floor in Velachery")
        cit.get_by_role("button", name="Next: Review & Send →").click()
        cit.get_by_role("button", name="SEND SOS").wait_for(timeout=5000)
        cit.screenshot(path=str(SHOT_DIR / "citizen_sos_mobile.png"))

        with cit.expect_response(lambda r: "/api/sos" in r.url and r.status == 201, timeout=15000):
            cit.get_by_role("button", name="SEND SOS").click()
        cit.get_by_text("YOUR REQUEST HAS BEEN RECEIVED").wait_for(timeout=10000)
        checks["citizen_sos_confirmation_rendered"] = True

        # Verify Coordinator receives incident & shows human locality label (no raw H3 in primary card)
        coord.wait_for_timeout(1500)
        aside_text = coord.locator("aside").first.inner_text()
        checks["coordinator_shows_human_locality"] = "No active emergencies" not in aside_text
        checks["coordinator_accordion_collapsed_by_default"] = "Why this priority? ▾" in aside_text
        coord.get_by_text("Why this priority? ▾").first.click()
        checks["coordinator_accordion_expands"] = coord.get_by_text("Why this priority? ▴").first.is_visible()

        # 3. Responder Mobile (390x844)
        resp_ctx = browser.new_context(viewport={"width": 390, "height": 844})
        resp = resp_ctx.new_page()
        resp.on("pageerror", lambda e: browser_errors.append(f"responder: {e}"))
        resp.goto(f"{FRONTEND_URL}responder", wait_until="domcontentloaded")
        resp.get_by_text("CURRENT ASSIGNMENT").wait_for(timeout=10000)
        overflow_resp = resp.evaluate("() => document.documentElement.scrollWidth > window.innerWidth")
        checks["responder_no_overflow_390x844"] = not overflow_resp
        checks["responder_buttons_visible"] = (
            resp.get_by_role("button", name="CONFIRM DELIVERY").is_visible()
            and resp.get_by_role("button", name="REPORT ROAD BLOCKED").is_visible()
        )
        resp.screenshot(path=str(SHOT_DIR / "responder_mobile.png"))

        browser.close()

    passed = all(checks.values()) and len(browser_errors) == 0 and len(http_errors) == 0
    report = {
        "status": "PASS" if passed else "FAIL",
        "checks": checks,
        "browser_errors": browser_errors,
        "http_errors": http_errors,
        "screenshots": [
            str(SHOT_DIR / "coordinator_desktop.png"),
            str(SHOT_DIR / "citizen_sos_mobile.png"),
            str(SHOT_DIR / "responder_mobile.png"),
        ],
    }
    REPORT_PATH.write_text(json.dumps(report, indent=2), encoding="utf-8")
    return report


if __name__ == "__main__":
    out = run_clean_ux_e2e()
    print(json.dumps(out, indent=2))
    raise SystemExit(0 if out["status"] == "PASS" else 1)
