from dataclasses import dataclass
import numpy as np
from scipy.optimize import minimize


def softmax(logits: np.ndarray) -> np.ndarray:
    shifted = logits - np.max(logits, axis=1, keepdims=True)
    exp = np.exp(shifted)
    return exp / np.sum(exp, axis=1, keepdims=True)


def compute_nll(probs: np.ndarray, labels: np.ndarray) -> float:
    eps = 1e-12
    p = np.clip(probs[np.arange(len(labels)), labels], eps, 1.0)
    return float(-np.mean(np.log(p)))


def compute_brier_score(probs: np.ndarray, labels: np.ndarray) -> float:
    one_hot = np.zeros_like(probs)
    one_hot[np.arange(len(labels)), labels] = 1.0
    return float(np.mean(np.sum((probs - one_hot) ** 2, axis=1)))


def compute_ece(probs: np.ndarray, labels: np.ndarray, n_bins: int = 15) -> float:
    confidences = np.max(probs, axis=1)
    predictions = np.argmax(probs, axis=1)
    accuracies = (predictions == labels).astype(np.float64)

    bin_boundaries = np.linspace(0.0, 1.0, n_bins + 1)
    ece = 0.0
    for i in range(n_bins):
        lo, hi = bin_boundaries[i], bin_boundaries[i + 1]
        if i == 0:
            mask = (confidences >= lo) & (confidences <= hi)
        else:
            mask = (confidences > lo) & (confidences <= hi)
        if np.any(mask):
            bin_acc = float(np.mean(accuracies[mask]))
            bin_conf = float(np.mean(confidences[mask]))
            ece += (float(np.sum(mask)) / len(labels)) * abs(bin_acc - bin_conf)
    return float(ece)


@dataclass
class CalibrationReport:
    temperature: float
    before_ece: float
    after_ece: float
    before_brier: float
    after_brier: float
    before_nll: float
    after_nll: float


class TemperatureScaler:
    def __init__(self, temperature: float = 1.0) -> None:
        self.temperature = float(temperature)

    def fit(self, val_logits: np.ndarray, val_labels: np.ndarray) -> CalibrationReport:
        before_probs = softmax(val_logits)
        before_nll = compute_nll(before_probs, val_labels)
        before_brier = compute_brier_score(before_probs, val_labels)
        before_ece = compute_ece(before_probs, val_labels)

        def loss_fn(t_arr: np.ndarray) -> float:
            t = max(0.05, float(t_arr[0]))
            return compute_nll(softmax(val_logits / t), val_labels)

        res = minimize(loss_fn, x0=np.array([1.0]), bounds=[(0.05, 10.0)], method="L-BFGS-B")
        self.temperature = round(float(res.x[0]), 6)

        after_probs = self.transform(val_logits)
        return CalibrationReport(
            temperature=self.temperature,
            before_ece=round(before_ece, 5),
            after_ece=round(compute_ece(after_probs, val_labels), 5),
            before_brier=round(before_brier, 5),
            after_brier=round(compute_brier_score(after_probs, val_labels), 5),
            before_nll=round(before_nll, 5),
            after_nll=round(compute_nll(after_probs, val_labels), 5),
        )

    def transform(self, logits: np.ndarray) -> np.ndarray:
        return softmax(logits / max(0.05, self.temperature))
