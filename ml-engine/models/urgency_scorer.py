from dataclasses import dataclass
import json
import math
from pathlib import Path
from typing import Any

import lightgbm as lgb
import numpy as np
import pandas as pd
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score
from sklearn.model_selection import GroupShuffleSplit

from config import settings

FEATURE_COLUMNS = [
    "total_corroboration_count",
    "responder_verified_flag",
    "trapped_victims_count",
    "medical_trauma_count",
    "children_elderly_count",
    "rising_water_flag",
    "infrastructure_collapse_flag",
    "medical_demand",
    "rescue_demand",
    "food_water_demand",
    "shelter_demand",
    "unfulfilled_time_mins",
    "waiting_time_penalty",
    "incident_count",
    "unique_source_count",
    "severity_score",
]

MODEL_VERSION = "phase_1_lgbm_v1"


def compute_waiting_penalty(unfulfilled_time_mins: float) -> float:
    clipped = max(0.0, min(240.0, float(unfulfilled_time_mins)))
    return round(clipped ** 1.35, 4)


def generate_training_dataset(
    n_samples: int = 2000,
    seed: int = 42,
    output_csv: Path | None = None,
) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    rows: list[dict[str, Any]] = []

    archetypes = [
        "urban_high_density",
        "remote_old_unresolved",
        "medical_emergency",
        "rescue_collapse",
        "food_shelter",
        "low_info_empty",
    ]

    for idx in range(n_samples):
        arch = archetypes[idx % len(archetypes)]
        group_id = idx // 4

        if arch == "low_info_empty":
            inc_count = 0 if rng.random() < 0.5 else 1
            corr = inc_count
            resp_flag = 0
            trapped = 0
            med_trauma = 0
            child_eld = 0
            rising_water = 0
            infra_collapse = 0
            med_d = fw_d = res_d = sh_d = 0
            wait_mins = float(rng.uniform(0.0, 45.0))
            uniq_src = inc_count
            sev_score = 0.0 if inc_count == 0 else float(rng.uniform(5.0, 15.0))
        elif arch == "remote_old_unresolved":
            inc_count = int(rng.integers(1, 4))
            corr = int(rng.integers(1, 3))
            resp_flag = int(rng.random() < 0.35)
            trapped = int(rng.integers(0, 3))
            med_trauma = int(rng.integers(0, 2))
            child_eld = int(rng.integers(0, 2))
            rising_water = int(rng.random() < 0.5)
            infra_collapse = int(rng.random() < 0.3)
            med_d = int(rng.integers(0, 8))
            res_d = int(rng.integers(2, 15))
            fw_d = int(rng.integers(2, 20))
            sh_d = int(rng.integers(0, 15))
            wait_mins = float(rng.uniform(25.0, 95.0))
            uniq_src = max(1, min(inc_count, int(rng.integers(1, 3))))
            sev_score = float(rng.uniform(45.0, 82.0))
        elif arch == "urban_high_density":
            inc_count = int(rng.integers(4, 15))
            corr = int(rng.integers(2, 10))
            resp_flag = int(rng.random() < 0.65)
            trapped = int(rng.integers(1, 6))
            med_trauma = int(rng.integers(1, 5))
            child_eld = int(rng.integers(0, 4))
            rising_water = int(rng.random() < 0.7)
            infra_collapse = int(rng.random() < 0.55)
            med_d = int(rng.integers(5, 35))
            res_d = int(rng.integers(10, 50))
            fw_d = int(rng.integers(10, 80))
            sh_d = int(rng.integers(5, 60))
            wait_mins = float(rng.uniform(1.0, 22.0))
            uniq_src = max(1, min(corr, int(rng.integers(2, 7))))
            sev_score = float(rng.uniform(62.0, 96.0))
        elif arch == "medical_emergency":
            inc_count = int(rng.integers(1, 6))
            corr = int(rng.integers(1, 5))
            resp_flag = int(rng.random() < 0.55)
            trapped = int(rng.integers(0, 2))
            med_trauma = int(rng.integers(1, 4))
            child_eld = int(rng.integers(0, 3))
            rising_water = int(rng.random() < 0.25)
            infra_collapse = int(rng.random() < 0.2)
            med_d = int(rng.integers(4, 25))
            res_d = int(rng.integers(0, 8))
            fw_d = int(rng.integers(0, 10))
            sh_d = int(rng.integers(0, 5))
            wait_mins = float(rng.uniform(2.0, 40.0))
            uniq_src = max(1, min(corr, int(rng.integers(1, 4))))
            sev_score = float(rng.uniform(50.0, 88.0))
        elif arch == "rescue_collapse":
            inc_count = int(rng.integers(2, 9))
            corr = int(rng.integers(2, 7))
            resp_flag = int(rng.random() < 0.70)
            trapped = int(rng.integers(2, 8))
            med_trauma = int(rng.integers(1, 4))
            child_eld = int(rng.integers(0, 3))
            rising_water = int(rng.random() < 0.6)
            infra_collapse = 1
            med_d = int(rng.integers(3, 20))
            res_d = int(rng.integers(12, 45))
            fw_d = int(rng.integers(0, 20))
            sh_d = int(rng.integers(0, 25))
            wait_mins = float(rng.uniform(3.0, 45.0))
            uniq_src = max(1, min(corr, int(rng.integers(2, 5))))
            sev_score = float(rng.uniform(68.0, 98.0))
        else:
            inc_count = int(rng.integers(1, 7))
            corr = int(rng.integers(1, 5))
            resp_flag = int(rng.random() < 0.4)
            trapped = 0
            med_trauma = 0
            child_eld = int(rng.integers(0, 3))
            rising_water = int(rng.random() < 0.4)
            infra_collapse = 0
            med_d = 0
            res_d = int(rng.integers(0, 5))
            fw_d = int(rng.integers(10, 120))
            sh_d = int(rng.integers(10, 100))
            wait_mins = float(rng.uniform(5.0, 60.0))
            uniq_src = max(1, min(corr, int(rng.integers(1, 4))))
            sev_score = float(rng.uniform(30.0, 65.0))

        wait_pen = compute_waiting_penalty(wait_mins)

        if inc_count == 0 or (med_d + res_d + fw_d + sh_d == 0 and sev_score < 20.0):
            target = 0.0
        else:
            demand_signal = min(18.0, 3.2 * math.log1p(med_d * 2.0 + res_d * 2.2 + fw_d * 0.4 + sh_d * 0.5))
            vuln_signal = min(
                24.0,
                5.0 * trapped + 4.5 * med_trauma + 3.0 * child_eld + 5.0 * rising_water + 6.0 * infra_collapse,
            )
            corr_signal = min(12.0, 3.2 * math.log1p(corr) + 2.0 * uniq_src + (5.0 if resp_flag else 0.0))
            wait_signal = min(28.0, 0.08 * wait_pen)
            sev_signal = 0.28 * sev_score
            noise = float(rng.normal(0.0, 1.8))
            target = float(np.clip(sev_signal + vuln_signal + demand_signal + corr_signal + wait_signal + noise, 0.0, 100.0))

        rows.append(
            {
                "total_corroboration_count": corr,
                "responder_verified_flag": resp_flag,
                "trapped_victims_count": trapped,
                "medical_trauma_count": med_trauma,
                "children_elderly_count": child_eld,
                "rising_water_flag": rising_water,
                "infrastructure_collapse_flag": infra_collapse,
                "medical_demand": med_d,
                "rescue_demand": res_d,
                "food_water_demand": fw_d,
                "shelter_demand": sh_d,
                "unfulfilled_time_mins": round(wait_mins, 2),
                "waiting_time_penalty": wait_pen,
                "incident_count": inc_count,
                "unique_source_count": uniq_src,
                "severity_score": round(sev_score, 2),
                "scenario_group": group_id,
                "urgency_target": round(target, 2),
            }
        )

    df = pd.DataFrame(rows)
    if output_csv is not None:
        output_csv.parent.mkdir(parents=True, exist_ok=True)
        df.to_csv(output_csv, index=False)
    return df


@dataclass
class TrainingMetrics:
    mae: float
    rmse: float
    r2: float
    train_size: int
    val_size: int
    best_iteration: int
    feature_importance: dict[str, float]


def train_urgency_model(
    df: pd.DataFrame,
    model_path: Path,
    seed: int = 42,
) -> TrainingMetrics:
    splitter = GroupShuffleSplit(n_splits=1, test_size=0.20, random_state=seed)
    train_idx, val_idx = next(splitter.split(df[FEATURE_COLUMNS], df["urgency_target"], groups=df["scenario_group"]))

    x_train = df.iloc[train_idx][FEATURE_COLUMNS]
    y_train = df.iloc[train_idx]["urgency_target"]
    x_val = df.iloc[val_idx][FEATURE_COLUMNS]
    y_val = df.iloc[val_idx]["urgency_target"]

    model = lgb.LGBMRegressor(
        n_estimators=300,
        learning_rate=0.05,
        num_leaves=31,
        subsample_for_bin=2000,
        random_state=seed,
        n_jobs=1,
        verbose=-1,
    )
    model.fit(
        x_train,
        y_train,
        eval_set=[(x_val, y_val)],
        callbacks=[lgb.early_stopping(stopping_rounds=25, verbose=False)],
    )

    preds = np.clip(model.predict(x_val), 0.0, 100.0)
    mae = float(mean_absolute_error(y_val, preds))
    rmse = float(np.sqrt(mean_squared_error(y_val, preds)))
    r2 = float(r2_score(y_val, preds))

    importances = {
        col: round(float(imp), 2)
        for col, imp in sorted(
            zip(FEATURE_COLUMNS, model.feature_importances_),
            key=lambda kv: kv[1],
            reverse=True,
        )
    }

    model_path.parent.mkdir(parents=True, exist_ok=True)
    model.booster_.save_model(str(model_path))

    return TrainingMetrics(
        mae=round(mae, 4),
        rmse=round(rmse, 4),
        r2=round(r2, 4),
        train_size=len(train_idx),
        val_size=len(val_idx),
        best_iteration=int(model.best_iteration_ or model.n_estimators),
        feature_importance=importances,
    )


class UrgencyScorer:
    def __init__(self, model_path: Path | None = None) -> None:
        self.model_path = model_path or (settings.base_dir / "data" / "urgency_lgbm.txt")
        self.model_version = MODEL_VERSION
        self._booster: lgb.Booster | None = None
        self.loaded = False

    def load(self) -> None:
        if self.loaded:
            return
        if not self.model_path.exists():
            raise FileNotFoundError(f"LightGBM model not found at {self.model_path}")
        self._booster = lgb.Booster(model_file=str(self.model_path))
        self.loaded = True

    def predict_urgency(self, zone_features: dict[str, float]) -> dict[str, Any]:
        if not self.loaded or self._booster is None:
            raise RuntimeError("UrgencyScorer model is not loaded")

        wait_mins = float(zone_features.get("unfulfilled_time_mins", 0.0))
        features = dict(zone_features)
        features["waiting_time_penalty"] = compute_waiting_penalty(wait_mins)

        if float(features.get("incident_count", 0.0)) <= 0:
            return {
                "urgency_score": 0.0,
                "urgency_drivers": ["no_active_incidents"],
                "feature_contributions": {"incident_count": 0.0},
                "model_version": self.model_version,
            }

        row = np.array([[float(features.get(col, 0.0)) for col in FEATURE_COLUMNS]], dtype=np.float32)
        raw_pred = float(self._booster.predict(row)[0])
        urgency_score = round(float(np.clip(raw_pred, 0.0, 100.0)), 2)

        drivers, contributions = self._build_explanations(features)
        return {
            "urgency_score": urgency_score,
            "urgency_drivers": drivers,
            "feature_contributions": contributions,
            "model_version": self.model_version,
        }

    def _build_explanations(self, features: dict[str, float]) -> tuple[list[str], dict[str, float]]:
        drivers: list[str] = []
        contributions: dict[str, float] = {}

        corr = int(features.get("total_corroboration_count", 1))
        if corr > 1:
            drivers.append(f"corroborated_x{corr}")
            contributions["corroboration"] = round(min(12.0, 3.2 * math.log1p(corr)), 2)

        if features.get("trapped_victims_count", 0) > 0:
            drivers.append("trapped_victims")
            contributions["trapped_victims"] = round(min(20.0, 5.0 * features["trapped_victims_count"]), 2)

        if features.get("medical_trauma_count", 0) > 0:
            drivers.append("medical_trauma")
            contributions["medical_trauma"] = round(min(18.0, 4.5 * features["medical_trauma_count"]), 2)

        if features.get("infrastructure_collapse_flag", 0) > 0:
            drivers.append("infrastructure_collapse")
            contributions["infrastructure_collapse"] = 6.0

        if features.get("rising_water_flag", 0) > 0:
            drivers.append("rising_water")
            contributions["rising_water"] = 5.0

        if features.get("responder_verified_flag", 0) > 0:
            drivers.append("responder_verified")
            contributions["responder_verified"] = 5.0

        wait_mins = float(features.get("unfulfilled_time_mins", 0.0))
        if wait_mins >= 5.0:
            drivers.append(f"wait_penalty_{int(round(wait_mins))}m")
            contributions["waiting_time_penalty"] = round(min(28.0, 0.08 * compute_waiting_penalty(wait_mins)), 2)

        sev = float(features.get("severity_score", 0.0))
        contributions["severity_score"] = round(0.28 * sev, 2)
        if sev < 30.0:
            drivers.append("low_severity_dampener")
            contributions["low_severity_dampener"] = -round((30.0 - sev) * 0.25, 2)

        if not drivers:
            drivers.append("baseline_demand")

        return drivers[:5], contributions


if __name__ == "__main__":
    csv_path = settings.base_dir / "data" / "triage_train.csv"
    model_out = settings.base_dir / "data" / "urgency_lgbm.txt"
    dataset = generate_training_dataset(n_samples=2000, seed=42, output_csv=csv_path)
    metrics = train_urgency_model(dataset, model_out, seed=42)
    print(json.dumps(metrics.__dict__, indent=2))
