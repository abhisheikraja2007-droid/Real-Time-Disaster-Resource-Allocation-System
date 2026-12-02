from pathlib import Path
from typing import Any

from feedback.calibrator import FeedbackCalibrator
from feedback.override_store import OverrideStore


def generate_calibration_report(
    store: OverrideStore,
    out_path: Path | None = None,
) -> dict[str, Any]:
    calibrator = FeedbackCalibrator()
    return calibrator.write_report(store, out_path=out_path)
