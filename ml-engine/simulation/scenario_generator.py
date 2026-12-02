from pathlib import Path
from crisis_sim import generate_and_save_default_artifacts, generate_scenario, save_scenario, validate_scenario

__all__ = [
    "generate_and_save_default_artifacts",
    "generate_scenario",
    "save_scenario",
    "validate_scenario",
]


def run(output_path: Path | None = None, seed: int = 42) -> Path:
    if output_path is None:
        _, sp = generate_and_save_default_artifacts()
        return sp
    scenario = generate_scenario(seed=seed)
    save_scenario(scenario, output_path)
    return output_path
