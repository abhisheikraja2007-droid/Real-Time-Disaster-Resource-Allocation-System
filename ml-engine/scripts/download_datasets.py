from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
from typing import Any

from datasets import load_dataset
import requests

BASE_DIR = Path(__file__).resolve().parent.parent
RAW_DIR = BASE_DIR / "data" / "raw"
MANIFEST_PATH = BASE_DIR / "data" / "dataset_manifest.json"


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def download_humaid() -> dict[str, Any]:
    out_dir = RAW_DIR / "humaid"
    out_dir.mkdir(parents=True, exist_ok=True)
    ds = load_dataset("QCRI/HumAID-all", verification_mode="no_checks")
    split_info: dict[str, Any] = {}
    for split_name, split_ds in ds.items():
        out_path = out_dir / f"{split_name}.parquet"
        split_ds.to_parquet(str(out_path))
        split_info[split_name] = {
            "rows": len(split_ds),
            "columns": list(split_ds.column_names),
            "file": str(out_path.relative_to(BASE_DIR)),
            "sha256": sha256_file(out_path),
        }
    return {
        "repository": "QCRI/HumAID-all",
        "url": "https://huggingface.co/datasets/QCRI/HumAID-all",
        "license": "CC-BY-NC-SA-4.0 (see Hugging Face dataset card; Twitter ToS applies to tweet content)",
        "citation": "Alam et al., HumAID: Human-Annotated Disaster Incidents Data from Twitter, ICWSM 2021",
        "downloaded_at": datetime.now(timezone.utc).isoformat(),
        "splits": split_info,
    }


def download_crisismmd() -> dict[str, Any]:
    out_dir = RAW_DIR / "crisismmd"
    out_dir.mkdir(parents=True, exist_ok=True)
    try:
        ds = load_dataset("QCRI/CrisisMMD", "humanitarian", verification_mode="no_checks")
        split_info: dict[str, Any] = {}
        for split_name, split_ds in ds.items():
            keep_cols = [c for c in split_ds.column_names if c != "image"]
            text_ds = split_ds.select_columns(keep_cols)
            out_path = out_dir / f"{split_name}.parquet"
            text_ds.to_parquet(str(out_path))
            split_info[split_name] = {
                "rows": len(text_ds),
                "columns": list(text_ds.column_names),
                "file": str(out_path.relative_to(BASE_DIR)),
                "sha256": sha256_file(out_path),
            }
        return {
            "repository": "QCRI/CrisisMMD",
            "config": "humanitarian (text-only)",
            "url": "https://huggingface.co/datasets/QCRI/CrisisMMD",
            "license": "CC-BY-NC-SA-4.0 (see Hugging Face dataset card)",
            "citation": "Alam et al., CrisisMMD: Multimodal Twitter Datasets from Natural Disasters, ICWSM 2018",
            "downloaded_at": datetime.now(timezone.utc).isoformat(),
            "status": "downloaded",
            "splits": split_info,
        }
    except Exception as exc:
        return {
            "repository": "QCRI/CrisisMMD",
            "url": "https://huggingface.co/datasets/QCRI/CrisisMMD",
            "downloaded_at": datetime.now(timezone.utc).isoformat(),
            "status": "failed",
            "error": str(exc),
        }


def check_crisislext26() -> dict[str, Any]:
    url = "https://raw.githubusercontent.com/sajao/CrisisLex/master/data/CrisisLexT26/README.md"
    try:
        resp = requests.get(url, timeout=10)
        return {
            "repository": "sajao/CrisisLex (CrisisLexT26)",
            "url": "https://github.com/sajao/CrisisLex/tree/master/data/CrisisLexT26",
            "checked_at": datetime.now(timezone.utc).isoformat(),
            "accessible": resp.status_code == 200,
            "http_status": resp.status_code,
            "note": "Optional external evaluation dataset",
        }
    except Exception as exc:
        return {
            "repository": "sajao/CrisisLex (CrisisLexT26)",
            "checked_at": datetime.now(timezone.utc).isoformat(),
            "accessible": False,
            "error": str(exc),
        }


def main() -> None:
    manifest = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "humaid": download_humaid(),
        "crisismmd": download_crisismmd(),
        "crisislext26": check_crisislext26(),
    }
    MANIFEST_PATH.parent.mkdir(parents=True, exist_ok=True)
    MANIFEST_PATH.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    print(f"Saved dataset manifest to {MANIFEST_PATH}")
    print(json.dumps(manifest, indent=2))


if __name__ == "__main__":
    main()
