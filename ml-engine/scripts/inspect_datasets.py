import json
from pathlib import Path
import pandas as pd

BASE_DIR = Path(__file__).resolve().parent.parent
RAW_DIR = BASE_DIR / "data" / "raw"


def inspect_parquet_dir(name: str, folder: Path) -> dict[str, object]:
    files = sorted(folder.glob("*.parquet"))
    if not files:
        return {"dataset": name, "status": "missing"}
    frames = []
    splits = {}
    for f in files:
        df = pd.read_parquet(f)
        splits[f.stem] = len(df)
        frames.append(df)
    full = pd.concat(frames, ignore_index=True)
    info: dict[str, object] = {
        "dataset": name,
        "total_rows": len(full),
        "splits": splits,
        "columns": list(full.columns),
        "null_counts": {c: int(full[c].isna().sum()) for c in full.columns},
    }
    for col in ("class_label", "label", "label_text", "event", "event_name"):
        if col in full.columns:
            info[f"unique_{col}"] = sorted(full[col].dropna().astype(str).unique().tolist())
    return info


def main() -> None:
    report = {
        "humaid": inspect_parquet_dir("QCRI/HumAID-all", RAW_DIR / "humaid"),
        "crisismmd": inspect_parquet_dir("QCRI/CrisisMMD", RAW_DIR / "crisismmd"),
    }
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
