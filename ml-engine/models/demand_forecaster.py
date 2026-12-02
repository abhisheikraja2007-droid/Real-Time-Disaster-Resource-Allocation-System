from datetime import datetime, timezone
import json
from pathlib import Path
from typing import Any

import lightgbm as lgb
import numpy as np
import pandas as pd
from sklearn.metrics import mean_absolute_error, mean_squared_error

from config import settings
from forecasting.feature_builder import FORECAST_FEATURE_COLUMNS

BASE_DIR = Path(__file__).resolve().parent.parent
ARTIFACTS_DIR = BASE_DIR / "models" / "artifacts" / "forecasting"
EVAL_REPORT_PATH = BASE_DIR / "data" / "reports" / "forecast_evaluation.json"
CAL_REPORT_PATH = BASE_DIR / "data" / "reports" / "quantile_calibration.json"

RESOURCES = ["medical", "food_water", "rescue", "shelter"]
HORIZONS = [60, 120]
QUANTILES = [0.50, 0.85]

MONOTONE_CONSTRAINTS = [
    1 if col in ("sos_rate_15m", "rainfall_rate_mm_hr", "neighbor_urgency_mean") else 0
    for col in FORECAST_FEATURE_COLUMNS
]


def pinball_loss(y_true: np.ndarray, y_pred: np.ndarray, q: float) -> float:
    err = y_true - y_pred
    return float(np.mean(np.maximum(q * err, (q - 1.0) * err)))


def train_quantile_models(dataset_csv: Path | None = None, seed: int = 42) -> dict[str, Any]:
    csv_path = dataset_csv or (BASE_DIR / "data" / "forecast_train.csv")
    df = pd.read_csv(csv_path)

    train_df = df[df["split"] == "train"]
    val_df = df[df["split"] == "val"]
    test_df = df[df["split"] == "test"]

    x_tr = train_df[FORECAST_FEATURE_COLUMNS]
    x_va = val_df[FORECAST_FEATURE_COLUMNS]
    x_te = test_df[FORECAST_FEATURE_COLUMNS]

    ARTIFACTS_DIR.mkdir(parents=True, exist_ok=True)
    eval_metrics: dict[str, Any] = {}
    cal_metrics: dict[str, Any] = {}

    for res in RESOURCES:
        for h in HORIZONS:
            target_col = f"target_{res}_{h}m"
            y_tr = train_df[target_col].to_numpy()
            y_va = val_df[target_col].to_numpy()
            y_te = test_df[target_col].to_numpy()

            preds_by_q: dict[float, np.ndarray] = {}
            for q in QUANTILES:
                model = lgb.LGBMRegressor(
                    objective="quantile",
                    alpha=q,
                    n_estimators=220,
                    learning_rate=0.03,
                    max_depth=5,
                    num_leaves=15,
                    min_child_samples=30,
                    feature_fraction=0.8,
                    bagging_fraction=0.8,
                    bagging_freq=1,
                    lambda_l1=1.0,
                    lambda_l2=2.0,
                    random_state=seed,
                    n_jobs=1,
                    verbose=-1,
                )
                model.fit(
                    x_tr,
                    y_tr,
                    eval_set=[(x_va, y_va)],
                    callbacks=[lgb.early_stopping(stopping_rounds=20, verbose=False)],
                )
                model_file = ARTIFACTS_DIR / f"lgbm_{res}_{h}m_q{int(q * 100)}.txt"
                model.booster_.save_model(str(model_file))
                preds_by_q[q] = np.maximum(0.0, model.predict(x_te))

            p50 = preds_by_q[0.50]
            p85_raw = preds_by_q[0.85]
            crossing_rate = float(np.mean(p85_raw < p50))
            p85 = np.maximum(p50, p85_raw)

            # Simple baseline: 60m observed demand scaled to horizon
            base_col = f"{res}_demand_60m"
            baseline_pred = test_df[base_col].to_numpy() * (h / 60.0)
            baseline_mae = float(mean_absolute_error(y_te, baseline_pred))

            mae_50 = float(mean_absolute_error(y_te, p50))
            rmse_50 = float(np.sqrt(mean_squared_error(y_te, p50)))
            wape_50 = float(np.sum(np.abs(y_te - p50)) / max(1e-6, np.sum(np.abs(y_te))))

            key = f"{res}_{h}m"
            eval_metrics[key] = {
                "p50_mae": round(mae_50, 4),
                "p50_rmse": round(rmse_50, 4),
                "p50_wape": round(wape_50, 4),
                "baseline_mae": round(baseline_mae, 4),
                "p85_pinball_loss": round(pinball_loss(y_te, p85, 0.85), 4),
            }
            cal_metrics[key] = {
                "p50_empirical_coverage": round(float(np.mean(y_te <= p50)), 4),
                "p85_empirical_coverage": round(float(np.mean(y_te <= p85)), 4),
                "raw_quantile_crossing_rate": round(crossing_rate, 4),
            }

    meta = {
        "model_version": "phase4_lgbm_quantile_v1",
        "trained_at": datetime.now(timezone.utc).isoformat(),
        "feature_columns": FORECAST_FEATURE_COLUMNS,
        "resources": RESOURCES,
        "horizons": HORIZONS,
        "quantiles": QUANTILES,
        "provenance": "synthetic_simulation",
        "seed": seed,
    }
    (ARTIFACTS_DIR / "metadata.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")
    EVAL_REPORT_PATH.parent.mkdir(parents=True, exist_ok=True)
    EVAL_REPORT_PATH.write_text(json.dumps(eval_metrics, indent=2), encoding="utf-8")
    CAL_REPORT_PATH.write_text(json.dumps(cal_metrics, indent=2), encoding="utf-8")
    return {"eval": eval_metrics, "calibration": cal_metrics}


class DemandForecaster:
    def __init__(self, artifacts_dir: Path | None = None) -> None:
        self.artifacts_dir = artifacts_dir or ARTIFACTS_DIR
        self.models: dict[tuple[str, int, float], lgb.Booster] = {}
        self.loaded = False
        self.fallback_active = True
        self.model_version = "fallback_trend_baseline"

    def load(self) -> None:
        meta_file = self.artifacts_dir / "metadata.json"
        if not meta_file.exists():
            self.loaded = False
            self.fallback_active = True
            return
        loaded_models: dict[tuple[str, int, float], lgb.Booster] = {}
        for res in RESOURCES:
            for h in HORIZONS:
                for q in QUANTILES:
                    p = self.artifacts_dir / f"lgbm_{res}_{h}m_q{int(q * 100)}.txt"
                    if not p.exists():
                        self.loaded = False
                        self.fallback_active = True
                        return
                    loaded_models[(res, h, q)] = lgb.Booster(model_file=str(p))

        self.models = loaded_models
        self.loaded = True
        self.fallback_active = False
        meta = json.loads(meta_file.read_text(encoding="utf-8"))
        self.model_version = str(meta.get("model_version", "phase4_lgbm_quantile_v1"))

    def predict(
        self,
        features: dict[str, float],
        resources: list[str] | None = None,
        horizons: list[int] | None = None,
    ) -> dict[str, dict[str, float]]:
        res_list = resources or RESOURCES
        hor_list = horizons or HORIZONS
        row = np.array([[float(features.get(col, 0.0)) for col in FORECAST_FEATURE_COLUMNS]], dtype=np.float32)

        outputs: dict[str, dict[str, float]] = {}
        for res in res_list:
            res_out: dict[str, float] = {}
            for h in hor_list:
                if self.loaded and (res, h, 0.50) in self.models and (res, h, 0.85) in self.models:
                    p50 = max(0.0, float(self.models[(res, h, 0.50)].predict(row)[0]))
                    p85_raw = max(0.0, float(self.models[(res, h, 0.85)].predict(row)[0]))
                    p85 = max(p50, p85_raw)
                else:
                    # Explicit documented persistence/trend fallback
                    recent_60 = float(features.get(f"{res}_demand_60m", 0.0))
                    accel = max(0.0, float(features.get("sos_accel_15m_vs_60m", 0.0)))
                    p50 = max(0.0, recent_60 * (h / 60.0) * (1.0 + 0.5 * accel))
                    p85 = max(p50, p50 * 1.4 + 2.0)

                res_out[f"p50_{h}m"] = round(p50, 2)
                res_out[f"p85_{h}m"] = round(p85, 2)
            outputs[res] = res_out
        return outputs


if __name__ == "__main__":
    from forecasting.dataset_builder import generate_forecast_dataset
    generate_forecast_dataset()
    res = train_quantile_models()
    print(json.dumps(res, indent=2))
