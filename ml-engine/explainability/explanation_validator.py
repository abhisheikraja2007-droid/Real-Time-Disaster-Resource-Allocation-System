import math

from explainability.reason_codes import validate_reason_codes
from schemas import DecisionExplanation


def validate_explanation(explanation: DecisionExplanation) -> DecisionExplanation:
    validate_reason_codes(explanation.reason_codes)
    if explanation.confidence is not None and not math.isfinite(explanation.confidence):
        raise ValueError("Explanation confidence must be finite")
    for factor in explanation.contributing_factors:
        contrib = factor.get("contribution")
        if isinstance(contrib, (int, float)) and not math.isfinite(float(contrib)):
            raise ValueError(f"Non-finite contribution in factor {factor.get('feature')}")
    if not explanation.summary.strip():
        raise ValueError("Explanation summary cannot be empty")
    return explanation
