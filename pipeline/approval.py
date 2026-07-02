"""Stage 4 — approval state machine + CASE_ID amendment."""
from __future__ import annotations

from agents.contracts import NormalizedRecord
from pipeline.util import now_iso
from settings import AMENDMENT_ROLE, AMENDMENT_THRESHOLD


def needs_finance_controller(record: NormalizedRecord) -> bool:
    if record.amount is None:
        return False
    return record.amount >= AMENDMENT_THRESHOLD


def build_approval_trail(
    record: NormalizedRecord,
    *,
    auto_approve: bool = True,
    finance_approved: bool = True,
) -> list[dict]:
    """Build approval trail for demo auto-approval path."""
    trail = [
        {"state": "draft", "actor": "system", "ts": now_iso(), "reason": None},
        {"state": "in_review", "actor": "operator_cli", "ts": now_iso(), "reason": None},
    ]
    if needs_finance_controller(record):
        if finance_approved:
            trail.append({
                "state": "approved",
                "actor": AMENDMENT_ROLE,
                "ts": now_iso(),
                "reason": f"amount>={AMENDMENT_THRESHOLD}",
            })
        else:
            trail.append({
                "state": "blocked",
                "actor": AMENDMENT_ROLE,
                "ts": now_iso(),
                "reason": f"missing {AMENDMENT_ROLE} approval",
            })
            return trail

    if auto_approve:
        trail.append({
            "state": "approved",
            "actor": "operator_cli",
            "ts": now_iso(),
            "reason": "standard approval",
        })
    return trail


def is_approved(trail: list[dict]) -> bool:
    states = [t["state"] for t in trail]
    if "blocked" in states:
        return False
    if "approved" not in states:
        return False
    return True


def can_deliver(record: NormalizedRecord, trail: list[dict]) -> tuple[bool, str | None]:
    if not is_approved(trail):
        return False, "not approved"
    if needs_finance_controller(record):
        fc = any(t.get("actor") == AMENDMENT_ROLE and t.get("state") == "approved" for t in trail)
        if not fc:
            return False, f"missing {AMENDMENT_ROLE} approval"
    return True, None
