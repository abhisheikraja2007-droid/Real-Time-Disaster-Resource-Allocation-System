import json
from pathlib import Path
import pickle
import time
from typing import Any

import numpy as np
import pandas as pd
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import accuracy_score, classification_report, f1_score

from models.calibration import TemperatureScaler, compute_brier_score, compute_ece, softmax
from training.evaluate_classifier import CRISISMMD_TO_HUMAID

BASE_DIR = Path(__file__).resolve().parent.parent
PROC_DIR = BASE_DIR / "data" / "processed"
OUT_DIR = BASE_DIR / "data" / "humaid_tfidf_logreg"
REPORT_PATH = BASE_DIR / "experiments" / "reports" / "humaid_ood_report.json"


def train_and_evaluate() -> dict[str, Any]:
    t0 = time.perf_counter()
    train_df = pd.read_parquet(PROC_DIR / "humaid_train.parquet")
    val_df = pd.read_parquet(PROC_DIR / "humaid_val.parquet")
    test_df = pd.read_parquet(PROC_DIR / "humaid_test.parquet")

    labels = sorted(train_df["label"].unique().tolist())
    label2id = {l: i for i, l in enumerate(labels)}
    id2label = {i: l for i, l in enumerate(labels)}

    vec = TfidfVectorizer(ngram_range=(1, 2), max_features=40000, sublinear_tf=True)
    x_tr = vec.fit_transform(train_df["text"])
    y_tr = train_df["label"].map(label2id).to_numpy()

    clf = LogisticRegression(C=2.0, max_iter=500, random_state=42)
    clf.fit(x_tr, y_tr)

    x_va = vec.transform(val_df["text"])
    y_va = val_df["label"].map(label2id).to_numpy()
    val_logits = clf.decision_function(x_va)
    scaler = TemperatureScaler()
    cal_rep = scaler.fit(val_logits, y_va)

    def eval_df(df: pd.DataFrame) -> dict[str, Any]:
        x = vec.transform(df["text"])
        y = df["label"].map(label2id).to_numpy()
        logits = clf.decision_function(x)
        raw_p = softmax(logits)
        cal_p = scaler.transform(logits)
        y_pred = np.argmax(cal_p, axis=1)
        present = sorted(set(y.tolist()))
        names = [id2label[i] for i in present]
        return {
            "sample_count": len(df),
            "accuracy": round(float(accuracy_score(y, y_pred)), 4),
            "macro_f1": round(float(f1_score(y, y_pred, labels=present, average="macro", zero_division=0)), 4),
            "weighted_f1": round(float(f1_score(y, y_pred, labels=present, average="weighted", zero_division=0)), 4),
            "ece_before_cal": round(compute_ece(raw_p, y), 5),
            "ece_after_cal": round(compute_ece(cal_p, y), 5),
            "brier_after_cal": round(compute_brier_score(cal_p, y), 5),
            "per_class": classification_report(y, y_pred, labels=present, target_names=names, output_dict=True, zero_division=0),
        }

    humaid_test_eval = eval_df(test_df)

    cm_path = PROC_DIR / "crisismmd_external.parquet"
    cm_eval: dict[str, Any] = {"status": "missing"}
    if cm_path.exists():
        cm_df = pd.read_parquet(cm_path).copy()
        cm_df["mapped_label"] = cm_df["label"].map(CRISISMMD_TO_HUMAID)
        compat = cm_df[cm_df["mapped_label"].isin(label2id.keys())].copy()
        compat_eval_df = pd.DataFrame({"text": compat["text"], "label": compat["mapped_label"]})
        cm_eval = eval_df(compat_eval_df)
        cm_eval["coverage"] = round(len(compat) / max(1, len(cm_df)), 4)

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    with (OUT_DIR / "model.pkl").open("wb") as f:
        pickle.dump({"vectorizer": vec, "classifier": clf, "temperature": cal_rep.temperature, "label2id": label2id, "id2label": id2label}, f)

    report = {
        "model": "tfidf_logreg_humaid_real",
        "training_duration_sec": round(time.perf_counter() - t0, 2),
        "calibration": cal_rep.__dict__,
        "ood_gate_threshold": 0.80,
        "ood_gate_passed": humaid_test_eval["macro_f1"] >= 0.80,
        "humaid_test": humaid_test_eval,
        "crisismmd_external": cm_eval,
    }
    REPORT_PATH.parent.mkdir(parents=True, exist_ok=True)
    REPORT_PATH.write_text(json.dumps(report, indent=2), encoding="utf-8")
    return report


if __name__ == "__main__":
    r = train_and_evaluate()
    print(json.dumps({
        "duration_sec": r["training_duration_sec"],
        "calibration": r["calibration"],
        "ood_gate_passed": r["ood_gate_passed"],
        "humaid_test_acc": r["humaid_test"]["accuracy"],
        "humaid_test_macro_f1": r["humaid_test"]["macro_f1"],
        "crisismmd_acc": r["crisismmd_external"].get("accuracy"),
        "crisismmd_macro_f1": r["crisismmd_external"].get("macro_f1"),
    }, indent=2))
