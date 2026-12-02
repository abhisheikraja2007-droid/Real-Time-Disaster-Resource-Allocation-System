import json
from pathlib import Path
from typing import Any

import numpy as np
import torch
from transformers import AutoModelForSequenceClassification, AutoTokenizer

from models.calibration import TemperatureScaler

HUMAID_TO_OPERATIONAL: dict[str, dict[str, Any]] = {
    "injured_or_dead_people": {"signal": "medical", "actionable": True, "source": "human_label_mapped"},
    "rescue_volunteering_or_donation_effort": {"signal": "rescue", "actionable": True, "source": "human_label_mapped"},
    "requests_or_urgent_needs": {"signal": "food_water", "actionable": True, "source": "human_label_mapped"},
    "infrastructure_and_utility_damage": {"signal": "infrastructure_hazard", "actionable": True, "source": "human_label_mapped"},
    "displaced_people_and_evacuations": {"signal": "shelter", "actionable": True, "source": "human_label_mapped"},
    "missing_or_found_people": {"signal": "rescue", "actionable": True, "source": "human_label_mapped"},
    "caution_and_advice": {"signal": "advisory", "actionable": True, "source": "human_label_mapped"},
    "other_relevant_information": {"signal": "informational", "actionable": True, "source": "human_label_mapped"},
    "sympathy_and_support": {"signal": "non_actionable", "actionable": False, "source": "human_label_mapped"},
    "not_humanitarian": {"signal": "non_actionable", "actionable": False, "source": "human_label_mapped"},
    "dont_know_cant_judge": {"signal": "uncertain", "actionable": False, "source": "human_label_mapped"},
}


class DebertaDisasterClassifier:
    def __init__(self, checkpoint_dir: Path) -> None:
        self.checkpoint_dir = checkpoint_dir
        self.classifier_type = "deberta_v3_small_calibrated"
        self.loaded = False
        self.device = "cpu"
        self.temperature = 1.0
        self.id2label: dict[int, str] = {}
        self.label2id: dict[str, int] = {}
        self.metadata: dict[str, Any] = {}
        self._tokenizer: Any = None
        self._model: Any = None
        self._scaler = TemperatureScaler(1.0)

    def load(self, device: str | None = None) -> None:
        if self.loaded:
            return
        if not self.checkpoint_dir.exists():
            raise FileNotFoundError(f"DeBERTa checkpoint not found at {self.checkpoint_dir}")

        target_device = device or ("cuda" if torch.cuda.is_available() else "cpu")
        self._tokenizer = AutoTokenizer.from_pretrained(str(self.checkpoint_dir))
        self._model = AutoModelForSequenceClassification.from_pretrained(str(self.checkpoint_dir))
        self._model.to(target_device)
        self._model.eval()
        self.device = target_device

        meta_path = self.checkpoint_dir / "training_metadata.json"
        if meta_path.exists():
            self.metadata = json.loads(meta_path.read_text(encoding="utf-8"))
            self.temperature = float(self.metadata.get("temperature", 1.0))
            self._scaler = TemperatureScaler(self.temperature)

        self.id2label = {int(k): str(v) for k, v in self._model.config.id2label.items()}
        self.label2id = {str(k): int(v) for k, v in self._model.config.label2id.items()}
        self.loaded = True

    def predict_logits(self, texts: list[str], batch_size: int = 16, max_length: int = 128) -> np.ndarray:
        if not texts:
            return np.zeros((0, len(self.id2label)), dtype=np.float32)
        if not self.loaded or self._model is None or self._tokenizer is None:
            raise RuntimeError("DebertaDisasterClassifier is not loaded")

        all_logits: list[np.ndarray] = []
        with torch.no_grad():
            for start in range(0, len(texts), batch_size):
                batch = texts[start : start + batch_size]
                enc = self._tokenizer(
                    batch,
                    padding=True,
                    truncation=True,
                    max_length=max_length,
                    return_tensors="pt",
                )
                enc = {k: v.to(self.device) for k, v in enc.items()}
                out = self._model(**enc)
                all_logits.append(out.logits.detach().cpu().numpy().astype(np.float32))
        return np.vstack(all_logits)

    def predict_humaid(self, texts: list[str]) -> list[dict[str, Any]]:
        logits = self.predict_logits(texts)
        if len(logits) == 0:
            return []
        probs = self._scaler.transform(logits)
        results: list[dict[str, Any]] = []
        for idx in range(len(texts)):
            row_probs = probs[idx]
            pred_id = int(np.argmax(row_probs))
            label = self.id2label[pred_id]
            conf = float(row_probs[pred_id])
            op = HUMAID_TO_OPERATIONAL.get(label, {"signal": "informational", "actionable": True})
            results.append(
                {
                    "humaid_label": label,
                    "confidence": round(conf, 4),
                    "operational_signal": op["signal"],
                    "actionable": op["actionable"],
                    "label_probs": {self.id2label[i]: round(float(row_probs[i]), 4) for i in range(len(row_probs))},
                }
            )
        return results

    def predict(self, texts: list[str]) -> list[dict[str, float]]:
        humaid_preds = self.predict_humaid(texts)
        mapped: list[dict[str, float]] = []
        for item in humaid_preds:
            lp = item["label_probs"]
            mapped.append(
                {
                    "medical": round(lp.get("injured_or_dead_people", 0.0), 4),
                    "food_water": round(lp.get("requests_or_urgent_needs", 0.0), 4),
                    "rescue": round(
                        min(
                            1.0,
                            lp.get("rescue_volunteering_or_donation_effort", 0.0)
                            + lp.get("missing_or_found_people", 0.0),
                        ),
                        4,
                    ),
                    "shelter": round(lp.get("displaced_people_and_evacuations", 0.0), 4),
                }
            )
        return mapped
