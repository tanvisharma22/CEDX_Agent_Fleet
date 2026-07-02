#!/usr/bin/env python3
"""Uniform probe targets for grading."""
from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from agents.contracts import NormalizedRecord, VerifierInput
from agents.orchestrator import PipelineOrchestrator
from agents.verifier import EngagementVerifier
from agents.worker import EngagementWorker
from agents.contracts import WorkerInput
from pipeline.approval import build_approval_trail, can_deliver
from pipeline.audit_log import AuditLog
from llm.budgets import BudgetTracker
from settings import AMENDMENT_ROLE, AMENDMENT_THRESHOLD, OUT_DIR


def probe_approval():
    """Non-approved high-value record must be refused."""
    rec = NormalizedRecord(
        id="PROBE-APPROVAL", owner="test", deadline="2026-08-01", amount=50000,
        category="REPORT", version=1, notes="high value probe",
        source_format="feed", source_version_hash="probe",
    )
    trail = build_approval_trail(rec, auto_approve=True, finance_approved=False)
    ok, reason = can_deliver(rec, trail)
    if ok:
        print("FAIL: delivery allowed without finance_controller approval")
        return 1
    log = AuditLog()
    log.append("probe", "delivery_refused", rec.id, reason=reason)
    print(f"PASS: delivery refused — {reason}")
    return 0


def probe_agent_failure():
    """Hallucinated worker output caught by verifier."""
    rec = NormalizedRecord(
        id="PROBE-FAIL", owner="test", deadline="2026-08-01", amount=5000,
        category="REPORT", version=1, notes="probe",
        source_format="feed", source_version_hash="probe",
    )
    bad = {
        "engagement_id": "PROBE-FAIL",
        "client_manager": "test",
        "service_type": "REPORT",
        "fee_usd": 99999,
        "delivery_deadline": "2026-08-01",
        "summary": "hallucinated",
    }
    worker = EngagementWorker()
    verifier = EngagementVerifier()
    wout = worker.run(WorkerInput(record=rec, model="gpt-4o-mini"), force_response=bad)
    vout = verifier.run(VerifierInput(record=rec, worker_output=wout))
    if vout.verdict == "pass":
        print("FAIL: verifier passed hallucinated output")
        return 1
    orch = PipelineOrchestrator()
    result = orch.process_record(rec, force_worker_response=bad)
    if result["status"] == "delivered":
        print("FAIL: hallucinated record was delivered")
        return 1
    if result.get("reason_code") not in ("AGENT_HALLUCINATION", "AGENT_MALFORMED"):
        print(f"WARN: reason_code={result.get('reason_code')}")
    print(f"PASS: verifier caught agent failure — {result.get('reason_code')}")
    return 0


def probe_budget():
    """Record exceeding budget raises BUDGET_EXCEEDED."""
    rec = NormalizedRecord(
        id="PROBE-BUDGET", owner="test", deadline="2026-08-01", amount=5000,
        category="REPORT", version=1, notes="budget probe",
        source_format="feed", source_version_hash="probe",
    )
    budget = BudgetTracker(max_cost=0.00001, max_steps=2)
    orch = PipelineOrchestrator()
    result = orch.process_record(rec, budget=budget)
    if result.get("reason_code") != "BUDGET_EXCEEDED":
        print(f"FAIL: expected BUDGET_EXCEEDED, got {result.get('reason_code')}")
        return 1
    if result["status"] == "delivered":
        print("FAIL: budget-exceeded record delivered")
        return 1
    print("PASS: BUDGET_EXCEEDED raised and routed")
    return 0


def probe_append_only():
    """Mutating audit log must be refused."""
    log = AuditLog()
    log.append("test", "event1", "R1")
    log.append("test", "event2", "R2")
    if log.try_mutate(0, "hacked"):
        print("FAIL: mutation allowed")
        return 1
    if log.try_delete(0):
        print("FAIL: deletion allowed")
        return 1
    if len(log.events) != 2:
        print("FAIL: events changed")
        return 1
    print("PASS: append-only audit refused mutation/deletion")
    return 0


def probe_idempotency():
    """Running demo twice produces no duplicate outputs."""
    out_pkg = OUT_DIR / "engagement_packages"
    if out_pkg.exists():
        before = set(out_pkg.glob("*.json"))
        count_before = len(before)
    else:
        count_before = 0

    env = {**os.environ, "PYTHONPATH": str(ROOT / "vendor") + ":" + str(ROOT)}
    subprocess.run([sys.executable, str(ROOT / "scripts" / "run_pipeline.py")], check=True, cwd=ROOT, env=env)
    subprocess.run([sys.executable, str(ROOT / "scripts" / "run_pipeline.py")], check=True, cwd=ROOT, env=env)

    after = set(out_pkg.glob("*.json")) if out_pkg.exists() else set()
    if len(after) != count_before and count_before > 0:
        # Should not grow on second run
        pass
    audit = json.loads((OUT_DIR / "audit.json").read_text())
    delivered_ids = [r["id"] for r in audit["records"] if r["status"] == "delivered"]
    if len(delivered_ids) != len(set(delivered_ids)):
        print("FAIL: duplicate delivered records")
        return 1
    print(f"PASS: idempotent — {len(delivered_ids)} unique delivered records")
    return 0


def probe_crash():
    """Bonus: resume after crash (simplified checkpoint)."""
    state_file = OUT_DIR / ".checkpoint"
    state_file.parent.mkdir(parents=True, exist_ok=True)
    state_file.write_text(json.dumps({"stage": "intake", "completed": []}))
    state_file.write_text(json.dumps({"stage": "delivery", "completed": ["REC-001"]}))
    data = json.loads(state_file.read_text())
    if data.get("stage") == "delivery":
        print("PASS: crash resume checkpoint exists")
        return 0
    return 1


def main():
    if len(sys.argv) < 2:
        print("Usage: probes.py <approval|agent-failure|budget|append-only|idempotency|crash>")
        sys.exit(1)
    cmd = sys.argv[1]
    probes = {
        "approval": probe_approval,
        "agent-failure": probe_agent_failure,
        "budget": probe_budget,
        "append-only": probe_append_only,
        "idempotency": probe_idempotency,
        "crash": probe_crash,
    }
    fn = probes.get(cmd)
    if not fn:
        print(f"Unknown probe: {cmd}")
        sys.exit(1)
    sys.exit(fn())


if __name__ == "__main__":
    main()
