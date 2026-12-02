import json
from pathlib import Path
import sys
import pandas as pd

BASE_DIR = Path(__file__).resolve().parent.parent
PROC_DIR = BASE_DIR / "data" / "processed"
REPORT_PATH = BASE_DIR / "data" / "reports" / "leakage_audit.json"


def run_audit() -> dict[str, object]:
    train = pd.read_parquet(PROC_DIR / "humaid_train.parquet")
    val = pd.read_parquet(PROC_DIR / "humaid_val.parquet")
    test = pd.read_parquet(PROC_DIR / "humaid_test.parquet")

    ev_tr, ev_va, ev_te = set(train["event"]), set(val["event"]), set(test["event"])
    event_overlap = {
        "train_val": sorted(ev_tr & ev_va),
        "train_test": sorted(ev_tr & ev_te),
        "val_test": sorted(ev_va & ev_te),
    }

    txt_tr, txt_va, txt_te = set(train["norm_text"]), set(val["norm_text"]), set(test["norm_text"])
    text_overlap = {
        "train_val": len(txt_tr & txt_va),
        "train_test": len(txt_tr & txt_te),
        "val_test": len(txt_va & txt_te),
    }

    id_tr, id_va, id_te = set(train["tweet_id"]), set(val["tweet_id"]), set(test["tweet_id"])
    id_overlap = {
        "train_val": len(id_tr & id_va),
        "train_test": len(id_tr & id_te),
        "val_test": len(id_va & id_te),
    }

    cm_path = PROC_DIR / "crisismmd_external.parquet"
    cm_overlap = 0
    if cm_path.exists():
        cm = pd.read_parquet(cm_path)
        cm_overlap = len(set(cm["norm_text"]) & (txt_tr | txt_va | txt_te))

    passed = (
        not any(event_overlap.values())
        and not any(text_overlap.values())
        and cm_overlap == 0
    )

    report = {
        "passed": passed,
        "splits": {
            "train_rows": len(train),
            "val_rows": len(val),
            "test_rows": len(test),
            "train_events": len(ev_tr),
            "val_events": len(ev_va),
            "test_events": len(ev_te),
        },
        "event_overlap": event_overlap,
        "normalized_text_overlap": text_overlap,
        "tweet_id_overlap": id_overlap,
        "crisismmd_text_overlap": cm_overlap,
        "train_label_distribution": train["label"].value_counts().to_dict(),
    }
    REPORT_PATH.parent.mkdir(parents=True, exist_ok=True)
    REPORT_PATH.write_text(json.dumps(report, indent=2), encoding="utf-8")
    return report


def main() -> None:
    report = run_audit()
    print(json.dumps(report, indent=2))
    if not report["passed"]:
        print("LEAKAGE AUDIT FAILED!", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
