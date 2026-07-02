"""Model router — cheap by default, escalate when needed."""
from __future__ import annotations

from agents.contracts import NormalizedRecord
from settings import CHEAP_MODEL, STRONG_MODEL


def select_model(record: NormalizedRecord, *, escalate: bool = False) -> str:
    if escalate:
        return STRONG_MODEL
    if record.amount and record.amount > 20000:
        return STRONG_MODEL
    notes = record.notes.lower()
    if any(w in notes for w in ("complex", "unclear", "ambiguous", "large")):
        return STRONG_MODEL
    return CHEAP_MODEL
