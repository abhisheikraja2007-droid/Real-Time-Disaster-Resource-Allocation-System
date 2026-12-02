import json
import math
from pathlib import Path
from typing import Any

import lightgbm as lgb
import numpy as np
import pandas as pd
from scipy.stats import spearmanr
from sklearn.metrics import mean_absolute_error, mean_squared_error, ndcg_score
from sklearn.model_selection import GroupKFold

from models.urgency_scorer import FEATURE_COLUMNS, compute_waiting_penalty, generate_training_dataset

BASE_DIR = Path(__file__).resolve().parent.parent
BACKUP_MODEL = BASE_DIR / "artifacts" / "phase1_synthetic_backup" / "urgency_lgbm.txt"
REG_DATASET = BASE_DIR / "data" / "urgency_regularized.csv"
REG_MODEL = BASE_DIR / "data" / "urgency_lgbm_regularized.txt"
REPORT_PATH = BASE_DIR / "experiments" / "reports" / "urgency_comparison_report.json"

FEATURE_PROVENANCE = {
    "total_corroboration_count": "WEAKLY_SUPERVISED_FEATURE (capped to limit brigading)",
    "responder_verified_flag": "SIMULATED_OPERATIONAL_FEATURE",
    "trapped_victims_count": "WEAKLY_SUPERVISED_FEATURE (regex/NLP extraction)",
    "medical_trauma_count": "WEAKLY_SUPERVISED_FEATURE (regex/NLP extraction)",
    "children_elderly_count": "WEAKLY_SUPERVISED_FEATURE (regex/NLP extraction)",
    "rising_water_flag": "WEAKLY_SUPERVISED_FEATURE (regex/NLP extraction)",
    "infrastructure_collapse_flag": "REAL_NLP_SIGNAL / WEAKLY_SUPERVISED_FEATURE",
    "medical_demand": "WEAKLY_SUPERVISED_FEATURE",
    "rescue_demand": "WEAKLY_SUPERVISED_FEATURE",
    "food_water_demand": "WEAKLY_SUPERVISED_FEATURE",
    "shelter_demand": "WEAKLY_SUPERVISED_FEATURE",
    "unfulfilled_time_mins": "SIMULATED_OPERATIONAL_FEATURE",
    "waiting_time_penalty": "SIMULATED_OPERATIONAL_FEATURE (unfulfilled_time_mins ** 1.35)",
    "incident_count": "REAL_OBSERVATIONS (clustered count)",
    "unique_source_count": "REAL_OBSERVATIONS (deduplicated source count)",
    "severity_score": "REAL_NLP_SIGNAL + WEAKLY_SUPERVISED_FEATURE",
    "urgency_target": "SYNTHETIC_TARGET (simulation-based ranking target, not human ground truth)",
}

MONOTONE_CONSTRAINTS = [
    0,   # total_corroboration_count (capped; avoid brigading dominance)
    0,   # responder_verified_flag
    1,   # trapped_victims_count (+1)
    0,   # medical_trauma_count
    0,   # children_elderly_count
    0,   # rising_water_flag
    0,   # infrastructure_collapse_flag
    1,   # medical_demand (+1)
    0,   # rescue_demand
    0,   # food_water_demand
    0,   # shelter_demand
    1,   # unfulfilled_time_mins (+1)
    1,   # waiting_time_penalty (+1)
    0,   # incident_count
    1,   # unique_source_count (+1)
    1,   # severity_score (+1)
]


def rule_based_baseline(df: pd.DataFrame) -> np.ndarray:
    scores = (
        0.35 * df["severity_score"].to_numpy()
        + 4.5 * df["trapped_victims_count"].to_numpy()
        + 0.08 * df["waiting_time_penalty"].to_numpy()
        + 3.0 * np.log1p(np.minimum(10.0, df["unique_source_count"].to_numpy()))
    )
    scores = np.where(df["incident_count"].to_numpy() <= 0, 0.0, scores)
    return np.clip(scores, 0.0, 100.0)


def compute_ranking_metrics(y_true: np.ndarray, y_pred: np.ndarray) -> dict[str, float]:
    mae = float(mean_absolute_error(y_true, y_pred))
    rmse = float(np.sqrt(mean_squared_error(y_true, y_pred)))
    spearman = float(spearmanr(y_true, y_pred).statistic)
    ndcg10 = float(ndcg_score([y_true], [y_pred], k=min(10, len(y_true))))
    return {
        "mae": round(mae, 4),
        "rmse": round(rmse, 4),
        "spearman": round(spearman, 4),
        "ndcg_at_10": round(ndcg10, 4),
    }


def run_regularized_training(seed: int = 42) -> dict[str, Any]:
    df = generate_training_dataset(n_samples=2000, seed=seed, output_csv=REG_DATASET)
    df["total_corroboration_count"] = np.minimum(10, df["total_corroboration_count"])

    x = df[FEATURE_COLUMNS]
    y = df["urgency_target"].to_numpy()
    groups = df["scenario_group"].to_numpy()

    gkf = GroupKFold(n_splits=5)
    oof_preds = np.zeros(len(df), dtype=np.float64)
    fold_metrics: list[dict[str, float]] = []

    reg_params = {
        "n_estimators": 250,
        "learning_rate": 0.04,
        "max_depth": 5,
        "num_leaves": 15,
        "min_child_samples": 40,
        "colsample_bytree": 0.8,
        "subsample": 0.8,
        "subsample_freq": 1,
        "reg_alpha": 1.0,
        "reg_lambda": 2.0,
        "monotone_constraints": MONOTONE_CONSTRAINTS,
        "random_state": seed,
        "n_jobs": 1,
        "verbose": -1,
    }

    for fold, (tr_idx, va_idx) in enumerate(gkf.split(x, y, groups), start=1):
        model = lgb.LGBMRegressor(**reg_params)
        model.fit(
            x.iloc[tr_idx],
            y[tr_idx],
            eval_set=[(x.iloc[va_idx], y[va_idx])],
            callbacks=[lgb.early_stopping(stopping_rounds=25, verbose=False)],
        )
        preds = np.clip(model.predict(x.iloc[va_idx]), 0.0, 100.0)
        oof_preds[va_idx] = preds
        m = compute_ranking_metrics(y[va_idx], preds)
        m["fold"] = fold
        fold_metrics.append(m)

    final_model = lgb.LGBMRegressor(**reg_params)
    final_model.fit(x, y)
    REG_MODEL.parent.mkdir(parents=True, exist_ok=True)
    final_model.booster_.save_model(str(REG_MODEL))

    reg_overall = compute_ranking_metrics(y, oof_preds)
    rule_overall = compute_ranking_metrics(y, rule_based_baseline(df))

    old_overall: dict[str, Any] = {"status": "missing"}
    if BACKUP_MODEL.exists():
        old_booster = lgb.Booster(model_file=str(BACKUP_MODEL))
        old_preds = np.clip(old_booster.predict(x), 0.0, 100.0)
        old_overall = compute_ranking_metrics(y, old_preds)
        old_overall["note"] = "Evaluated in-sample on regenerated distribution for comparison"

    report = {
        "hyperparameters": reg_params,
        "feature_provenance": FEATURE_PROVENANCE,
        "group_kfold_5_oof": reg_overall,
        "fold_metrics": fold_metrics,
        "rule_based_baseline": rule_overall,
        "phase1_synthetic_baseline": old_overall,
        "model_path": str(REG_MODEL),
    }
    REPORT_PATH.parent.mkdir(parents=True, exist_ok=True)
    REPORT_PATH.write_text(json.dumps(report, indent=2), encoding="utf-8")
    return report


if __name__ == "__main__":
    res = run_regularized_training()
    print(json.dumps({
        "group_kfold_5_oof": res["group_kfold_5_oof"],
        "rule_based_baseline": res["rule_based_baseline"],
        "phase1_synthetic_baseline": res["phase1_synthetic_baseline"],
    }, indent=2))
