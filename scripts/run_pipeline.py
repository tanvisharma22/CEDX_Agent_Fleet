#!/usr/bin/env python3
"""Main pipeline entry — runs full 5-stage multi-agent fleet."""
from __future__ import annotations

import json
import sys
from pathlib import Path

# Ensure project root on path
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from agents.contracts import AgentSpan
from agents.orchestrator import PipelineOrchestrator
from pipeline.audit_log import AuditLog
from pipeline.delivery import compute_package_hash, write_package_record
from pipeline.detectors import compute_outlier_threshold, detect_data_issues
from pipeline.intake import intake_all
from pipeline.normalize import dedupe_versions, load_field_mapping, normalize_record
from pipeline.util import now_iso, sha256_obj
from settings import (
    AMENDMENT_ROLE,
    AMENDMENT_THRESHOLD,
    CASE_ID,
    ORCHESTRATOR_NAME,
    OUT_DIR,
    PIPELINE_NOW,
    PIPELINE_VERSION,
    ROOT as SETTINGS_ROOT,
    SEED_DIR,
    TRANSCRIPTS_DIR,
    VERIFIER_NAME,
    WORKER_NAME,
    CHEAP_MODEL,
    STRONG_MODEL,
)


def agent_roster() -> list[dict]:
    return [
        {
            "name": ORCHESTRATOR_NAME,
            "role": "orchestrator",
            "models": [CHEAP_MODEL, STRONG_MODEL],
            "prompt_version": "v1",
            "can_call": [WORKER_NAME, VERIFIER_NAME],
        },
        {
            "name": WORKER_NAME,
            "role": "worker",
            "models": [CHEAP_MODEL, STRONG_MODEL],
            "prompt_version": "v1",
            "can_call": [],
        },
        {
            "name": VERIFIER_NAME,
            "role": "verifier",
            "models": ["rule-based"],
            "prompt_version": "v1",
            "can_call": [],
        },
    ]


def _span_dict(agent: str, status: str, **kw) -> dict:
    d = {"agent": agent, "status": status}
    d.update(kw)
    return d


def run_pipeline(*, skip_delivery_write: bool = False, idempotent: bool = True) -> dict:
    print(f"AMENDMENT: role={AMENDMENT_ROLE} threshold={AMENDMENT_THRESHOLD}")
    print(f"CASE_ID: {CASE_ID}")
    print(f"Stage 1: Intake from {SEED_DIR}")

    config_dir = SETTINGS_ROOT / "config"
    mapping = load_field_mapping(config_dir)
    rev_map = {}
    for canonical, aliases in mapping.get("canonical", {}).items():
        for alias in aliases:
            rev_map[alias.lower()] = canonical

    raw_records = intake_all(SEED_DIR)
    normalized_all = []
    for raw in raw_records:
        rec, _ = normalize_record(raw, rev_map)
        normalized_all.append(rec)

    active, superseded = dedupe_versions(normalized_all)
    amounts = [r.amount for r in active if r.amount is not None]
    outlier_ceiling = compute_outlier_threshold(amounts)

    audit_log = AuditLog()
    audit_log.append("system", "pipeline_start", None, case_id=CASE_ID)

    orchestrator = PipelineOrchestrator()
    all_records: list[dict] = []
    exception_queue: list[dict] = []
    latencies: list[float] = []
    total_cost = 0.0

    # Superseded records
    for rec in superseded:
        entry = {
            "id": rec.id,
            "version": rec.version,
            "source_format": rec.source_format,
            "source_version_hash": rec.source_version_hash,
            "status": "superseded",
            "reason_code": "SUPERSEDED_VERSION",
            "reason_class": "B",
            "agent_trace": [_span_dict(ORCHESTRATOR_NAME, "ok")],
            "approval_trail": [],
            "delivered_fields": None,
            "delivered_fields_hash": None,
            "transcript_hash": None,
        }
        all_records.append(entry)
        audit_log.append(ORCHESTRATOR_NAME, "superseded", rec.id)

    print(f"Stage 2: Orchestration ({len(active)} active records)")
    for rec in active:
        audit_log.append(ORCHESTRATOR_NAME, "intake_record", rec.id)

        reason, rclass = detect_data_issues(rec, PIPELINE_NOW, outlier_ceiling)
        class_b = []
        if rec.schema_drift:
            class_b.append("SCHEMA_DRIFT")

        if reason:
            entry = {
                "id": rec.id,
                "version": rec.version,
                "source_format": rec.source_format,
                "source_version_hash": rec.source_version_hash,
                "status": "exception",
                "reason_code": reason,
                "reason_class": rclass,
                "agent_trace": [_span_dict(ORCHESTRATOR_NAME, "routed")],
                "approval_trail": [{"state": "blocked", "actor": ORCHESTRATOR_NAME, "ts": now_iso(), "reason": reason}],
                "delivered_fields": None,
                "delivered_fields_hash": None,
                "transcript_hash": None,
            }
            all_records.append(entry)
            exception_queue.append({"id": rec.id, "reason_code": reason, "reason_class": rclass})
            audit_log.append(ORCHESTRATOR_NAME, "exception_routed", rec.id, reason=reason)
            continue

        print(f"  Stage 3-4: Processing {rec.id}")
        result = orchestrator.process_record(rec)
        all_records.append(result)

        for span in result.get("agent_trace", []):
            if span.get("cost_usd"):
                total_cost += span["cost_usd"]
            if span.get("latency_ms"):
                latencies.append(span["latency_ms"])

        if result["status"] == "exception":
            exception_queue.append({
                "id": rec.id,
                "reason_code": result.get("reason_code"),
                "reason_class": result.get("reason_class"),
            })
            audit_log.append(ORCHESTRATOR_NAME, "exception_routed", rec.id, reason=result.get("reason_code"))
        elif result["status"] == "delivered" and not skip_delivery_write:
            pkg_path = OUT_DIR / "engagement_packages" / f"{rec.id}.json"
            if idempotent and pkg_path.exists():
                audit_log.append("delivery", "idempotent_skip", rec.id)
            else:
                write_package_record(OUT_DIR, rec.id, result["delivered_fields"])
                audit_log.append("delivery", "delivered", rec.id)

    delivered_count = sum(1 for r in all_records if r["status"] == "delivered")
    processed = len([r for r in all_records if r["status"] != "superseded"])
    avg_cost = total_cost / max(processed, 1)
    latencies_sorted = sorted(latencies) if latencies else [0]
    p95_idx = min(int(len(latencies_sorted) * 0.95), len(latencies_sorted) - 1)
    p95 = latencies_sorted[p95_idx] if latencies_sorted else 0

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    exception_path = OUT_DIR / "exception_queue.json"
    exception_path.write_text(json.dumps(exception_queue, indent=2), encoding="utf-8")

    audit_bundle = {
        "case_id": CASE_ID,
        "pipeline_version": PIPELINE_VERSION,
        "generated_at": now_iso(),
        "seed_dir": str(SEED_DIR),
        "pipeline_now": PIPELINE_NOW,
        "amendment": {"role": AMENDMENT_ROLE, "threshold": AMENDMENT_THRESHOLD},
        "agents": agent_roster(),
        "cost": {
            "total_usd": round(total_cost, 6),
            "avg_usd_per_record": round(avg_cost, 6),
            "p95_latency_ms": round(p95, 2),
            "records": processed,
            "projected_usd_per_10k": round(avg_cost * 10000, 2),
        },
        "output_package_hash": compute_package_hash(OUT_DIR),
        "records": all_records,
        "events": audit_log.to_list(),
    }

    audit_path = OUT_DIR / "audit.json"
    audit_path.write_text(json.dumps(audit_bundle, indent=2), encoding="utf-8")

    print(f"Stage 5: Delivery complete — {delivered_count} delivered, {len(exception_queue)} exceptions")
    print(f"  audit: {audit_path}")
    print(f"  exceptions: {exception_path}")
    return audit_bundle


def main():
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    TRANSCRIPTS_DIR.mkdir(parents=True, exist_ok=True)
    run_pipeline()
    return 0


if __name__ == "__main__":
    sys.exit(main())
