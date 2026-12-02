from dataclasses import dataclass
import re
from typing import Any

from models.nlp_models import EmergencyClassifier
from schemas import DemandVector, VulnerabilityFlag

_NUMBER_WORDS: dict[str, int] = {
    "one": 1, "two": 2, "three": 3, "four": 4, "five": 5,
    "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10,
    "eleven": 11, "twelve": 12, "fifteen": 15, "twenty": 20,
    "thirty": 30, "forty": 40, "fifty": 50, "hundred": 100,
    "several": 6, "few": 3, "many": 12, "multiple": 4,
}

_DISTANCE_TIME_RE = re.compile(
    r"\b\d+(?:\.\d+)?\s*(?:km|kms|m|meters|hrs|hours|mins|minutes|sec|seconds|am|pm)\b",
    re.I,
)

_PEOPLE_QTY_RE = re.compile(
    r"(?:around|about|over|more than|nearly|approx\.?)?\s*(\d+|"
    + "|".join(_NUMBER_WORDS.keys())
    + r")\s+(?:people|ppl|persons|person|victims|victim|residents|patients|patient|families|family|children|kids|elderly|injured|trapped|stranded|casualties)\b",
    re.I,
)

_VULN_PATTERNS: dict[str, tuple[re.Pattern[str], float]] = {
    "trapped_victims": (re.compile(r"\b(trap|trapped|stuck|rubble|stranded|terrace|roof)\w*", re.I), 0.96),
    "medical_trauma": (re.compile(r"\b(bleed|bleeding|injur|casualt|heart|insulin|critical|ambulance|doctor|medic)\w*", re.I), 0.92),
    "children_elderly": (re.compile(r"\b(child|children|kids|infant|baby|elderly|senior|pregnant)\w*", re.I), 0.90),
    "rising_water": (re.compile(r"\b(flood|flooded|water\s*ris|submerg|embankment|waterlogging|drown|boat)\w*", re.I), 0.93),
    "infrastructure_collapse": (re.compile(r"\b(collapse|collasp|rubble|bridge|wall\s*fell|building\s*down|structural)\w*", re.I), 0.94),
}

_CRITICAL_SHORT_RE = re.compile(r"\b(help+|fire|trapped|sos|flood|ambulance|rescue|emergency|dying)\b", re.I)
_SPAM_RE = re.compile(r"^(?:test|testing|hello|hi|asdf|qwerty|ping|ok|123+|check|lol|haha)[!.\s]*$", re.I)

_MED_RE = re.compile(r"\b(medic|ambulance|injur|blood|doctor|hospital|bleed|heart|insulin|casualt)\w*", re.I)
_FW_RE = re.compile(r"\b(food|water|hungry|thirst|ration|drink|milk|starv)\w*", re.I)
_RES_RE = re.compile(r"\b(trap|trapped|stuck|flood|rubble|collapse|collasp|rescue|boat|drown|missing|fire)\w*", re.I)
_SH_RE = re.compile(r"\b(shelter|homeless|evacuat|camp|bed|displac)\w*", re.I)


@dataclass
class ExtractionOutput:
    demand_vector: DemandVector
    vulnerability_flags: dict[str, VulnerabilityFlag]
    severity: str
    severity_score: float
    confidence: float
    is_actionable: bool
    extracted_quantity: int | None


def _parse_quantity_token(tok: str) -> int:
    low = tok.lower().strip()
    if low.isdigit():
        return min(500, max(1, int(low)))
    return _NUMBER_WORDS.get(low, 1)


def extract_people_quantity(text: str) -> int | None:
    cleaned = _DISTANCE_TIME_RE.sub(" ", text)
    matches = _PEOPLE_QTY_RE.findall(cleaned)
    if not matches:
        return None
    quantities = [_parse_quantity_token(m) for m in matches]
    return max(quantities) if quantities else None


def detect_vulnerabilities(text: str) -> dict[str, VulnerabilityFlag]:
    flags: dict[str, VulnerabilityFlag] = {}
    for name, (pattern, base_conf) in _VULN_PATTERNS.items():
        found = pattern.findall(text)
        unique_terms = list(dict.fromkeys(t.lower() for t in found))
        if unique_terms:
            conf = min(0.99, base_conf + 0.01 * (len(unique_terms) - 1))
            flags[name] = VulnerabilityFlag(
                detected=True,
                confidence=round(conf, 3),
                evidence_terms=unique_terms,
            )
        else:
            flags[name] = VulnerabilityFlag(
                detected=False,
                confidence=0.05,
                evidence_terms=[],
            )
    return flags


def assess_actionability(text: str, clf_scores: dict[str, float] | None = None) -> tuple[bool, float]:
    stripped = text.strip()
    if not stripped or len(stripped) < 2:
        return False, 0.05
    if _SPAM_RE.match(stripped):
        return False, 0.12

    has_critical_short = bool(_CRITICAL_SHORT_RE.search(stripped))
    has_domain_hit = bool(
        _MED_RE.search(stripped)
        or _FW_RE.search(stripped)
        or _RES_RE.search(stripped)
        or _SH_RE.search(stripped)
    )
    max_clf = max(clf_scores.values(), default=0.0) if clf_scores else 0.0

    if has_critical_short or has_domain_hit:
        conf = max(0.75, max_clf)
        return True, round(min(0.99, conf), 4)

    if max_clf >= 0.35:
        return True, round(max_clf, 4)

    return False, round(max(0.15, max_clf), 4)


class ResourceExtractor:
    def __init__(self, classifier: EmergencyClassifier | None = None) -> None:
        self.classifier = classifier

    def extract(
        self,
        text: str,
        corroboration_count: int = 1,
        clf_scores: dict[str, float] | None = None,
    ) -> ExtractionOutput:
        if clf_scores is None and self.classifier is not None and self.classifier.loaded:
            clf_scores = self.classifier.predict([text])[0]

        actionable, confidence = assess_actionability(text, clf_scores)
        vuln_flags = detect_vulnerabilities(text)

        if not actionable or confidence < 0.35:
            return ExtractionOutput(
                demand_vector=DemandVector(),
                vulnerability_flags=vuln_flags,
                severity="non_actionable",
                severity_score=0.0,
                confidence=confidence,
                is_actionable=False,
                extracted_quantity=None,
            )

        qty = extract_people_quantity(text)
        unit = qty if qty is not None else 2

        med_hit = bool(_MED_RE.search(text)) or (clf_scores or {}).get("medical", 0.0) >= 0.5
        fw_hit = bool(_FW_RE.search(text)) or (clf_scores or {}).get("food_water", 0.0) >= 0.5
        res_hit = bool(_RES_RE.search(text)) or (clf_scores or {}).get("rescue", 0.0) >= 0.5
        sh_hit = bool(_SH_RE.search(text)) or (clf_scores or {}).get("shelter", 0.0) >= 0.5

        if not (med_hit or fw_hit or res_hit or sh_hit):
            res_hit = True

        demand = DemandVector(
            medical=unit if med_hit else 0,
            food_water=unit if fw_hit else 0,
            rescue=unit if res_hit else 0,
            shelter=unit if sh_hit else 0,
        )

        sev_score = 25.0
        if vuln_flags["trapped_victims"].detected:
            sev_score += 28.0
        if vuln_flags["medical_trauma"].detected:
            sev_score += 22.0
        if vuln_flags["infrastructure_collapse"].detected:
            sev_score += 20.0
        if vuln_flags["rising_water"].detected:
            sev_score += 15.0
        if vuln_flags["children_elderly"].detected:
            sev_score += 10.0
        if qty is not None:
            sev_score += min(20.0, qty * 0.5)
        sev_score += min(12.0, (corroboration_count - 1) * 4.0)
        sev_score = round(min(100.0, sev_score), 2)

        if sev_score >= 80.0:
            severity = "critical"
        elif sev_score >= 60.0:
            severity = "high"
        elif sev_score >= 38.0:
            severity = "moderate"
        else:
            severity = "low"

        return ExtractionOutput(
            demand_vector=demand,
            vulnerability_flags=vuln_flags,
            severity=severity,
            severity_score=sev_score,
            confidence=confidence,
            is_actionable=True,
            extracted_quantity=qty,
        )
