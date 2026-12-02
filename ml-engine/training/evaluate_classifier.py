import json
from pathlib import Path
import shutil
from typing import Any

import numpy as np
import pandas as pd
from sklearn.metrics import accuracy_score, classification_report, confusion_matrix, f1_score

from models.calibration import compute_brier_score, compute_ece, softmax
from models.deberta_classifier import DebertaDisasterClassifier

BASE_DIR = Path(__file__).resolve().parent.parent
PROC_DIR = BASE_DIR / "data" / "processed"
CANDIDATE_DIR = BASE_DIR / "data" / "triage_deberta_candidate"
PROD_DIR = BASE_DIR / "data" / "triage_deberta"
REPORT_PATH = BASE_DIR / "experiments" / "reports" / "ood_evaluation_report.json"

CRISISMMD_TO_HUMAID: dict[str, str | None] = {
    "injured_or_dead_people": "injured_or_dead_people",
    "infrastructure_and_utility_damage": "infrastructure_and_utility_damage",
    "rescue_volunteering_or_donation_effort": "rescue_volunteering_or_donation_effort",
    "other_relevant_information": "other_relevant_information",
    "not_humanitarian": "not_humanitarian",
    "affected_individuals": "displaced_people_and_evacuations",
    "missing_or_found_people": "missing_or_found_people",
    "vehicle_damage": "infrastructure_and_utility_damage",
}


def evaluate_split(clf: DebertaDisasterClassifier, texts: list[str], labels: list[str], label_names: list[str]) -> dict[str, Any]:
    logits = clf.predict_logits(texts)
    raw_probs = softmax(logits)
    cal_probs = clf._scaler.transform(logits)

    y_true = np.array([clf.label2id[l] for l in labels])
    y_pred = np.argmax(cal_probs, axis=1)

    present_ids = sorted(set(y_true.tolist()))
    present_names = [clf.id2label[i] for i in present_ids]

    report = classification_report(
        y_true,
        y_pred,
        labels=present_ids,
        target_names=present_names,
        output_dict=True,
        zero_division=0,
    )
    cm = confusion_matrix(y_true, y_pred, labels=present_ids).tolist()

    return {
        "sample_count": len(texts),
        "accuracy": round(float(accuracy_score(y_true, y_pred)), 4),
        "macro_f1": round(float(f1_score(y_true, y_pred, labels=present_ids, average="macro", zero_division=0)), 4),
        "weighted_f1": round(float(f1_score(y_true, y_pred, labels=present_ids, average="weighted", zero_division=0)), 4),
        "ece_before_cal": round(compute_ece(raw_probs, y_true), 5),
        "ece_after_cal": round(compute_ece(cal_probs, y_true), 5),
        "brier_after_cal": round(compute_brier_score(cal_probs, y_true), 5),
        "per_class": report,
        "confusion_matrix_labels": present_names,
        "confusion_matrix": cm,
    }


def run_evaluation(checkpoint_dir: Path = CANDIDATE_DIR, promote_if_passed: bool = True) -> dict[str, Any]:
    clf = DebertaDisasterClassifier(checkpoint_dir)
    clf.load()

    test_df = pd.read_parquet(PROC_DIR / "humaid_test.parquet")
    humaid_eval = evaluate_split(
        clf,
        test_df["text"].tolist(),
        test_df["label"].tolist(),
        sorted(clf.label2id.keys()),
    )

    cm_path = PROC_DIR / "crisismmd_external.parquet"
    crisismmd_eval: dict[str, Any] = {"status": "not_available"}
    if cm_path.exists():
        cm_df = pd.read_parquet(cm_path)
        cm_df = cm_df.copy()
        cm_df["mapped_label"] = cm_df["label"].map(CRISISMMD_TO_HUMAID)
        compatible = cm_df[cm_df["mapped_label"].isin(clf.label2id.keys())].copy()
        excluded = sorted(cm_df[~cm_df["mapped_label"].isin(clf.label2id.keys())]["label"].unique().tolist())
        crisismmd_eval = evaluate_split(
            clf,
            compatible["text"].tolist(),
            compatible["mapped_label"].tolist(),
            sorted(clf.label2id.keys()),
        )
        crisismmd_eval["coverage"] = round(len(compatible) / max(1, len(cm_df)), 4)
        crisismmd_eval["excluded_labels"] = excluded
        crisismmd_eval["mapping_used"] = CRISISMMD_TO_HUMAID

    gate_passed = humaid_eval["macro_f1"] >= 0.80
    promoted = False
    if promote_if_passed and gate_passed:
        if PROD_DIR.exists():
            shutil.rmtree(PROD_DIR)
        shutil.copytree(checkpoint_dir, PROD_DIR)
        meta_file = PROD_DIR / "training_metadata.json"
        if meta_file.exists():
            meta = json.loads(meta_file.read_text(encoding="utf-8"))
            meta["promoted"] = True
            meta["ood_macro_f1"] = humaid_eval["macro_f1"]
            meta_file.write_text(json.dumps(meta, indent=2), encoding="utf-8")
        promoted = True

    result = {
        "checkpoint": str(checkpoint_dir),
        "ood_gate_threshold": 0.80,
        "ood_gate_passed": gate_passed,
        "promoted_to_production": promoted,
        "humaid_unseen_events": humaid_eval,
        "crisismmd_external": crisismmd_eval,
    }
    REPORT_PATH.parent.mkdir(parents=True, exist_ok=True)
    REPORT_PATH.write_text(json.dumps(result, indent=2), encoding="utf-8")
    return result


if __name__ == "__main__":
    res = run_evaluation()
    print(json.dumps({
        "ood_gate_passed": res["ood_gate_passed"],
        "promoted_to_production": res["promoted_to_production"],
        "humaid_accuracy": res["humaid_unseen_events"]["accuracy"],
        "humaid_macro_f1": res["humaid_unseen_events"]["macro_f1"],
        "humaid_ece_after": res["humaid_unseen_events"]["ece_after_cal"],
        "crisismmd_macro_f1": res["crisismmd_external"].get("macro_f1"),
    }, indent=2))
