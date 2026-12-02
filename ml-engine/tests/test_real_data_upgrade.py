import asyncio
from datetime import datetime, timezone
import json
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

from fastapi.testclient import TestClient
import pytest

from connectors.live_feeds import LiveFeedManager
from main import app

BASE_DIR = Path(__file__).resolve().parent.parent
MANIFEST_PATH = BASE_DIR / "data" / "reports" / "real_dataset_manifest.json"
SPLIT_AUDIT_PATH = BASE_DIR / "data" / "reports" / "forecast_split_audit.json"


def test_live_feed_manager_caching_and_fallback() -> None:
    mgr = LiveFeedManager(ttl_seconds=300)
    st = mgr.get_status()
    assert st["active_mode"] == "LIVE_REAL_TIME"
    assert st["sources"]["weather"]["is_stale"] is True

    mgr.set_mode("SCENARIO_REPLAY", reason="unit_test")
    assert mgr.get_status()["active_mode"] == "SCENARIO_REPLAY"


def test_live_feeds_fastapi_status_and_mode_endpoints() -> None:
    with TestClient(app) as client:
        r = client.get("/api/ml/live-feeds/status")
        assert r.status_code == 200
        assert "sources" in r.json()

        m = client.post("/api/ml/live-feeds/mode", json={"mode": "SCENARIO_REPLAY", "reason": "test"})
        assert m.status_code == 200
        assert m.json()["active_mode"] == "SCENARIO_REPLAY"

        m2 = client.post("/api/ml/live-feeds/mode", json={"mode": "LIVE_REAL_TIME"})
        assert m2.status_code == 200
        assert m2.json()["active_mode"] == "LIVE_REAL_TIME"


def test_live_feed_connectors_mocked_and_offline_degraded() -> None:
    mgr = LiveFeedManager(ttl_seconds=300)

    async def fail_get(*_args, **_kwargs):
        raise RuntimeError("Simulated timeout")

    async def _run():
        with patch("httpx.AsyncClient.get", side_effect=fail_get):
            res = await mgr.sync_all(force=True)
            assert res["status"]["active_mode"] == "DEGRADED_LIVE"
            assert res["outcomes"]["weather"]["success"] is False
            assert res["outcomes"]["earthquake"]["success"] is False
            assert res["outcomes"]["gdacs"]["success"] is False

    asyncio.run(_run())


def test_real_dataset_manifest_and_ood_split_if_present() -> None:
    if SPLIT_AUDIT_PATH.exists():
        audit = json.loads(SPLIT_AUDIT_PATH.read_text(encoding="utf-8"))
        assert all(y <= 2021 for y in audit["train_years"])
        assert audit["validation_years"] == [2022]
        assert audit["ood_test_years"] == [2023]
        assert audit["event_overlap_count"] == 0
        assert audit["temporal_overlap_count"] == 0
        assert audit["synthetic_rows_in_real_splits"] == 0
