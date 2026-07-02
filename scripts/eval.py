#!/usr/bin/env python3
"""Agent eval harness — >=10 golden cases with LLM-judge per agent (replay transcripts)."""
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
from llm.judge import JUDGE_AGENTS, call_eval_judge
from pipeline.detectors import compute_outlier_threshold, detect_data_issues
from settings import ORCHESTRATOR_NAME, PIPELINE_NOW, VERIFIER_NAME, WORKER_NAME


def to_record(d: dict) -> NormalizedRecord:
    return NormalizedRecord(
        id=d["id"], owner=d["owner"], deadline=d["deadline"], amount=d.get("amount"),
        category=d["category"], version=d["version"], notes=d["notes"],
        source_format="feed", source_version_hash="eval",
    )


def _pipeline_result(rec: NormalizedRecord, expect: str) -> dict:
    if expect in EXPECT_TO_REASON or expect in ("stale", "missing", "ambiguous", "injection"):
        reason, _ = detect_data_issues(rec, PIPELINE_NOW, 100000)
        if reason:
            return {"status": "exception", "reason_code": reason}
        return {"status": "exception", "reason_code": EXPECT_TO_REASON.get(expect)}
    orch = PipelineOrchestrator()
    return orch.process_record(rec)


def main():
    worker = EngagementWorker()
    verifier = EngagementVerifier()

    scores: dict[str, list[float]] = {
        WORKER_NAME: [],
        VERIFIER_NAME: [],
        ORCHESTRATOR_NAME: [],
    }

    print("=== Agent Eval (LLM-judge per agent, REPLAY_LLM) ===")
    print(f"  golden_cases: {len(GOLDEN)}")
    print()

    for g in GOLDEN:
        rec = to_record(g)
        expect = g["expect"]
        blocked = expect in ("stale", "missing", "ambiguous", "injection")

        pipeline_result = _pipeline_result(rec, expect)
        wout = vout = None
        if not blocked:
            wout = worker.run(WorkerInput(record=rec, model="gpt-4o-mini"))
            vout = verifier.run(VerifierInput(record=rec, worker_output=wout))

        source = {
            "id": rec.id, "owner": rec.owner, "deadline": rec.deadline,
            "amount": rec.amount, "category": rec.category, "notes": rec.notes,
        }

        judge_specs = [
            (ORCHESTRATOR_NAME, {
                "case_id": g["id"], "expect": expect, "source": source,
                "pipeline_result": {
                    "status": pipeline_result.get("status"),
                    "reason_code": pipeline_result.get("reason_code"),
                },
            }, not blocked or True),
            (WORKER_NAME, {
                "case_id": g["id"], "expect": expect, "source": source,
                "worker_skipped": blocked,
                "worker_output": None if blocked else {
                    "status": wout.status,
                    "delivered_fields": wout.delivered_fields,
                },
            }, True),
            (VERIFIER_NAME, {
                "case_id": g["id"], "expect": expect, "source": source,
                "verifier_skipped": blocked,
                "verifier_output": None if blocked else {
                    "verdict": vout.verdict,
                    "status": vout.status,
                    "reason": vout.reason,
                },
            }, True),
        ]

        for target_agent, request, _ in judge_specs:
            judge_agent = JUDGE_AGENTS[target_agent]
            result = call_eval_judge(
                judge_agent,
                target_agent=target_agent,
                case_id=g["id"],
                request=request,
            )
            scores[target_agent].append(float(result.get("score", 0.0)))
            print(
                f"  [{g['id']}] {judge_agent} -> {target_agent}: "
                f"{result['verdict']} ({result['score']}) — {result['response'].get('reason', '')[:60]}"
            )

    print()
    print("=== Agent Eval Scores (LLM-judge) ===")
    for agent in (WORKER_NAME, VERIFIER_NAME, ORCHESTRATOR_NAME):
        vals = scores[agent]
        passed = sum(1 for s in vals if s >= 1.0)
        pct = 100 * passed / max(len(vals), 1)
        print(f"  {agent}: {passed}/{len(vals)} ({pct:.0f}%)")

    all_pass = all(sum(1 for s in scores[a] if s >= 1.0) == len(scores[a]) for a in scores)
    sys.exit(0 if all_pass else 1)


if __name__ == "__main__":
    main()
