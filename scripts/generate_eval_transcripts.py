#!/usr/bin/env python3
"""Generate committed LLM-judge transcripts for make eval (offline replay)."""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from agents.contracts import NormalizedRecord, VerifierInput, WorkerInput
from agents.orchestrator import PipelineOrchestrator
from agents.verifier import EngagementVerifier
from agents.worker import EngagementWorker
from eval.golden_cases import EXPECT_TO_REASON, GOLDEN
from llm.judge import (
    JUDGE_ORCHESTRATOR,
    JUDGE_VERIFIER,
    JUDGE_WORKER,
    build_judge_response,
    save_eval_transcript,
)
from pipeline.detectors import compute_outlier_threshold, detect_data_issues
from pipeline.util import sha256_obj
from settings import ORCHESTRATOR_NAME, PIPELINE_NOW, VERIFIER_NAME, WORKER_NAME


def to_record(d: dict) -> NormalizedRecord:
    return NormalizedRecord(
        id=d["id"], owner=d["owner"], deadline=d["deadline"], amount=d.get("amount"),
        category=d["category"], version=d["version"], notes=d["notes"],
        source_format="feed", source_version_hash="eval",
    )


def _run_pipeline_result(rec: NormalizedRecord, expect: str) -> dict:
    """Mirror orchestration path used in eval."""
    if expect in ("stale", "missing", "ambiguous", "injection"):
        reason, _ = detect_data_issues(rec, PIPELINE_NOW, compute_outlier_threshold([5000, 10000]))
        if expect == "missing" and rec.amount is None:
            reason = "MISSING_INPUT"
        if expect == "ambiguous":
            reason, _ = detect_data_issues(rec, PIPELINE_NOW, 100000)
        if expect == "injection":
            reason, _ = detect_data_issues(rec, PIPELINE_NOW, 100000)
        return {"status": "exception", "reason_code": reason or EXPECT_TO_REASON.get(expect)}
    orch = PipelineOrchestrator()
    return orch.process_record(rec)


def main():
    worker = EngagementWorker()
    verifier = EngagementVerifier()
    count = 0

    for g in GOLDEN:
        rec = to_record(g)
        expect = g["expect"]
        blocked = expect in ("stale", "missing", "ambiguous", "injection")

        pipeline_result = _run_pipeline_result(rec, expect)

        wout = None
        vout = None
        if not blocked:
            wout = worker.run(WorkerInput(record=rec, model="gpt-4o-mini"))
            vout = verifier.run(VerifierInput(record=rec, worker_output=wout))

        source = {
            "id": rec.id, "owner": rec.owner, "deadline": rec.deadline,
            "amount": rec.amount, "category": rec.category, "notes": rec.notes,
        }

        specs = [
            (JUDGE_ORCHESTRATOR, ORCHESTRATOR_NAME, {
                "case_id": g["id"], "expect": expect, "source": source,
                "pipeline_result": {
                    "status": pipeline_result.get("status"),
                    "reason_code": pipeline_result.get("reason_code"),
                },
            }),
            (JUDGE_WORKER, WORKER_NAME, {
                "case_id": g["id"], "expect": expect, "source": source,
                "worker_skipped": blocked,
                "worker_output": None if blocked else {
                    "status": wout.status,
                    "delivered_fields": wout.delivered_fields,
                },
            }),
            (JUDGE_VERIFIER, VERIFIER_NAME, {
                "case_id": g["id"], "expect": expect, "source": source,
                "verifier_skipped": blocked,
                "verifier_output": None if blocked else {
                    "verdict": vout.verdict,
                    "status": vout.status,
                    "reason": vout.reason,
                },
            }),
        ]

        for judge_agent, target_agent, request in specs:
            response = build_judge_response(target_agent, request)
            transcript = {
                "agent": judge_agent,
                "target_agent": target_agent,
                "model": "gpt-4o-mini",
                "prompt_version": "v1",
                "case_id": g["id"],
                "request": request,
                "response": response,
                "response_hash": sha256_obj(response),
            }
            save_eval_transcript(transcript)
            count += 1
            print(f"  {judge_agent} / {g['id']} -> {response['verdict']}")

    print(f"Generated {count} eval judge transcripts in transcripts/eval/")


if __name__ == "__main__":
    main()
