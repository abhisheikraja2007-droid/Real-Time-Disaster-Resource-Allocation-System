import json
from pathlib import Path
import pandas as pd

BASE_DIR = Path(__file__).resolve().parent.parent
PROC_DIR = BASE_DIR / "data" / "processed"
LEAKAGE_REPORT = BASE_DIR / "data" / "reports" / "leakage_audit.json"


def test_event_level_splits_have_zero_leakage() -> None:
    if not (PROC_DIR / "humaid_train.parquet").exists():
        return
    train = pd.read_parquet(PROC_DIR / "humaid_train.parquet")
    val = pd.read_parquet(PROC_DIR / "humaid_val.parquet")
    test = pd.read_parquet(PROC_DIR / "humaid_test.parquet")

    assert len(set(train["event"]) & set(val["event"])) == 0
    assert len(set(train["event"]) & set(test["event"])) == 0
    assert len(set(val["event"]) & set(test["event"])) == 0

    assert len(set(train["norm_text"]) & set(val["norm_text"])) == 0
    assert len(set(train["norm_text"]) & set(test["norm_text"])) == 0

    if LEAKAGE_REPORT.exists():
        rep = json.loads(LEAKAGE_REPORT.read_text(encoding="utf-8"))
        assert rep["passed"] is True
