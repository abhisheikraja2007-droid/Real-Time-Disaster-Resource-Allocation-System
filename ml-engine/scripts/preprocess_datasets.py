import json
from pathlib import Path
import re
import pandas as pd

BASE_DIR = Path(__file__).resolve().parent.parent
RAW_DIR = BASE_DIR / "data" / "raw"
PROC_DIR = BASE_DIR / "data" / "processed"

_URL_RE = re.compile(r"https?://\S+|www\.\S+", re.I)
_WS_RE = re.compile(r"\s+")

CRISISMMD_LABELS = [
    "affected_individuals",
    "infrastructure_and_utility_damage",
    "injured_or_dead_people",
    "missing_or_found_people",
    "not_humanitarian",
    "other_relevant_information",
    "rescue_volunteering_or_donation_effort",
    "vehicle_damage",
]


def clean_text(text: str) -> str:
    text = _URL_RE.sub("<URL>", str(text))
    text = _WS_RE.sub(" ", text).strip()
    return text


def normalize_for_dedup(text: str) -> str:
    return clean_text(text).lower()


def _prepare_humaid_split(path: Path, split_name: str) -> pd.DataFrame:
    df = pd.read_parquet(path)
    out = pd.DataFrame({
        "tweet_id": [f"hm_{split_name}_{i}" for i in range(len(df))],
        "text": df["tweet_text"].fillna("").astype(str).map(clean_text),
        "label": df["class_label"].astype(str).str.strip(),
        "event": f"humaid_official_{split_name}",
    })
    out = out[out["text"].str.len() > 0].copy()
    out["norm_text"] = out["text"].map(normalize_for_dedup)
    return out.drop_duplicates(subset=["norm_text"]).reset_index(drop=True)


def preprocess_humaid() -> dict[str, object]:
    tr_path = RAW_DIR / "humaid" / "train.parquet"
    va_path = RAW_DIR / "humaid" / "validation.parquet"
    te_path = RAW_DIR / "humaid" / "test.parquet"
    if not (tr_path.exists() and va_path.exists() and te_path.exists()):
        raise FileNotFoundError("HumAID raw parquet files not found.")

    train_df = _prepare_humaid_split(tr_path, "train")
    val_df = _prepare_humaid_split(va_path, "validation")
    test_df = _prepare_humaid_split(te_path, "test")

    tr_norms = set(train_df["norm_text"])
    val_df = val_df[~val_df["norm_text"].isin(tr_norms)].reset_index(drop=True)
    va_norms = set(val_df["norm_text"])
    test_df = test_df[~test_df["norm_text"].isin(tr_norms | va_norms)].reset_index(drop=True)

    PROC_DIR.mkdir(parents=True, exist_ok=True)
    train_df.to_parquet(PROC_DIR / "humaid_train.parquet", index=False)
    val_df.to_parquet(PROC_DIR / "humaid_val.parquet", index=False)
    test_df.to_parquet(PROC_DIR / "humaid_test.parquet", index=False)

    return {
        "event_column_in_hf_parquet": False,
        "split_strategy": "Official QCRI/HumAID-all event-partitioned train/validation/test splits + cross-split normalized-text deduplication",
        "train_rows": len(train_df),
        "val_rows": len(val_df),
        "test_rows": len(test_df),
        "labels": sorted(train_df["label"].unique().tolist()),
    }


def preprocess_crisismmd(humaid_norms: set[str]) -> dict[str, object]:
    files = sorted((RAW_DIR / "crisismmd").glob("*.parquet"))
    if not files:
        return {"status": "missing"}

    df = pd.concat([pd.read_parquet(f) for f in files], ignore_index=True)
    label_strs = [
        CRISISMMD_LABELS[int(lbl)] if str(lbl).isdigit() and int(lbl) < len(CRISISMMD_LABELS) else str(lbl)
        for lbl in df["label"]
    ]
    out = pd.DataFrame({
        "tweet_id": df["tweet_id"].astype(str),
        "text": df["tweet_text"].fillna("").astype(str).map(clean_text),
        "label": label_strs,
        "event": df["event_name"].astype(str).str.strip(),
    })
    initial = len(out)
    out = out[out["text"].str.len() > 0].copy()
    out["norm_text"] = out["text"].map(normalize_for_dedup)
    out = out.drop_duplicates(subset=["norm_text"]).copy()
    cross_overlap = int(out["norm_text"].isin(humaid_norms).sum())
    out = out[~out["norm_text"].isin(humaid_norms)].reset_index(drop=True)

    PROC_DIR.mkdir(parents=True, exist_ok=True)
    out.to_parquet(PROC_DIR / "crisismmd_external.parquet", index=False)
    return {
        "initial_rows": initial,
        "final_rows": len(out),
        "cross_dataset_duplicates_removed": cross_overlap,
        "labels": sorted(out["label"].unique().tolist()),
        "events": sorted(out["event"].unique().tolist()),
    }


def main() -> None:
    hm_stats = preprocess_humaid()
    humaid_norms = set(
        pd.concat(
            [
                pd.read_parquet(PROC_DIR / "humaid_train.parquet")["norm_text"],
                pd.read_parquet(PROC_DIR / "humaid_val.parquet")["norm_text"],
                pd.read_parquet(PROC_DIR / "humaid_test.parquet")["norm_text"],
            ],
            ignore_index=True,
        )
    )
    cm_stats = preprocess_crisismmd(humaid_norms)
    summary = {"humaid": hm_stats, "crisismmd": cm_stats}
    (BASE_DIR / "data" / "reports" / "preprocessing_summary.json").write_text(
        json.dumps(summary, indent=2), encoding="utf-8"
    )
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
