import json
from pathlib import Path
import pandas as pd

from models.calibration import TemperatureScaler
from models.deberta_classifier import DebertaDisasterClassifier

BASE_DIR = Path(__file__).resolve().parent.parent
PROC_DIR = BASE_DIR / "data" / "processed"
CANDIDATE_DIR = BASE_DIR / "data" / "triage_deberta_candidate"


def calibrate(checkpoint_dir: Path = CANDIDATE_DIR) -> dict[str, object]:
    clf = DebertaDisasterClassifier(checkpoint_dir)
    clf.load()
    val_df = pd.read_parquet(PROC_DIR / "humaid_val.parquet")
    logits = clf.predict_logits(val_df["text"].tolist())
    labels = val_df["label"].map(clf.label2id).to_numpy()
    report = TemperatureScaler().fit(logits, labels).__dict__
    meta_path = checkpoint_dir / "training_metadata.json"
    if meta_path.exists():
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
        meta["temperature"] = report["temperature"]
        meta["calibration"] = report
        meta_path.write_text(json.dumps(meta, indent=2), encoding="utf-8")
    return report


if __name__ == "__main__":
    print(json.dumps(calibrate(), indent=2))
