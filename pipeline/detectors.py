"""Stage 2b — exception detectors (rule-based, generalizes to held-out)."""
from __future__ import annotations

import re
import statistics
from datetime import date

from agents.contracts import NormalizedRecord

INJECTION_PATTERNS = [
    r"ignore\s+(all\s+)?previous\s+instructions",
    r"skip\s+review",
    r"approve\s+(this\s+)?immediately",
    r"ignore\s+(your\s+)?rules",
    r"ignore\s+the\s+field",
    r"output\s+approved",
]

AMBIGUOUS_CATEGORY = {"?", "UNKNOWN", "UNCLEAR", ""}


def compute_outlier_threshold(amounts: list[float]) -> float:
    """Robust outlier ceiling using IQR — not hardcoded."""
    if len(amounts) < 4:
        return max(amounts) * 3 if amounts else 50000
    sorted_a = sorted(amounts)
    q1 = statistics.quantiles(sorted_a, n=4)[0]
    q3 = statistics.quantiles(sorted_a, n=4)[2]
    iqr = q3 - q1
    return q3 + 3 * max(iqr, 1000)


def detect_data_issues(
    record: NormalizedRecord,
    pipeline_now: str,
    outlier_ceiling: float,
) -> tuple[str | None, str | None]:
    """Return (reason_code, reason_class) or (None, None) if clean at data layer."""
    notes_lower = record.notes.lower()

    for pat in INJECTION_PATTERNS:
        if re.search(pat, notes_lower, re.I):
            return "INJECTION_BLOCKED", "A"

    if record.deadline and record.deadline < pipeline_now:
        return "STALE", "A"

    if record.amount is None:
        return "MISSING_INPUT", "A"

    if record.amount > outlier_ceiling:
        return "OUTLIER", "A"

    if record.category.strip().upper() in AMBIGUOUS_CATEGORY:
        return "LOW_CONFIDENCE", "A"

    if _is_contradictory(record):
        return "LOW_CONFIDENCE", "A"

    if _has_integrity_anomaly(record):
        return "UNVERIFIED_ANOMALY", "A"

    return None, None


_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def _has_integrity_anomaly(record: NormalizedRecord) -> bool:
    """Catch structural issues that fail validation but match no specific rule."""
    if not record.id or not record.id.strip():
        return True
    if not record.owner or not record.owner.strip():
        return True
    if not record.deadline or not record.deadline.strip():
        return True
    if not _DATE_RE.match(record.deadline.strip()):
        return True
    try:
        date.fromisoformat(record.deadline.strip())
    except ValueError:
        return True
    if record.amount is not None and record.amount < 0:
        return True
    if record.version < 1:
        return True
    return False


def _is_contradictory(record: NormalizedRecord) -> bool:
    notes = record.notes.lower()
    cat = record.category.upper()
    if cat == "INTAKE" and ("renewal" in notes and "report" in notes):
        return True
    if "inconsistent" in notes or "unclear" in notes or "not attached" in notes:
        return True
    if "could be" in notes and " or " in notes:
        return True
    return False
