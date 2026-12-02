import numpy as np

from models.calibration import TemperatureScaler


def test_temperature_scaling_improves_or_preserves_nll() -> None:
    rng = np.random.default_rng(42)
    logits = rng.normal(0.0, 3.0, size=(200, 5))
    labels = np.argmax(logits + rng.normal(0.0, 0.5, size=(200, 5)), axis=1)

    scaler = TemperatureScaler()
    report = scaler.fit(logits, labels)
    assert report.temperature > 0.05
    assert report.after_nll <= report.before_nll + 1e-6
    probs = scaler.transform(logits)
    assert np.allclose(np.sum(probs, axis=1), 1.0, atol=1e-5)
