"""Orchestrator agent — routes records through worker and verifier."""
from __future__ import annotations

from agents.contracts import (
    AgentSpan,
    NormalizedRecord,
    VerifierInput,
    WorkerInput,
)
from agents.verifier import EngagementVerifier
from agents.worker import EngagementWorker
from llm.budgets import BudgetTracker
from llm.router import select_model
from pipeline.approval import build_approval_trail, can_deliver
from pipeline.util import sha256_obj
from settings import ORCHESTRATOR_NAME, VERIFIER_NAME, WORKER_NAME


class PipelineOrchestrator:
    name = ORCHESTRATOR_NAME
    role = "orchestrator"

    def __init__(self):
        self.worker = EngagementWorker()
        self.verifier = EngagementVerifier()

    def process_record(
        self,
        record: NormalizedRecord,
        *,
        force_worker_response: dict | None = None,
        budget: BudgetTracker | None = None,
        auto_approve: bool = True,
    ) -> dict:
        """Process one clean record through worker → verifier → approval."""
        budget = budget or BudgetTracker()
        trace: list[AgentSpan] = []
        class_b_codes: list[str] = []

        if record.schema_drift:
            class_b_codes.append("SCHEMA_DRIFT")

        # Orchestrator span
        if not budget.add_step(0):
            return self._budget_exceeded(record, trace, class_b_codes)
        trace.append(AgentSpan(agent=ORCHESTRATOR_NAME, status="ok", model=None, cost_usd=0))

        model = select_model(record)
        escalate = False
        retries = 0
        max_retries = 2

        while retries <= max_retries:
            win = WorkerInput(record=record, model=model, prompt_version="v1")
            wout = self.worker.run(win, force_response=force_worker_response if retries == 0 else None)

            trace.append(AgentSpan(
                agent=WORKER_NAME,
                status="retried" if retries > 0 else ("rejected" if wout.status == "rejected" else "ok"),
                model=wout.model,
                prompt_version="v1",
                tokens_in=wout.tokens_in,
                tokens_out=wout.tokens_out,
                cost_usd=wout.cost_usd,
                latency_ms=wout.latency_ms,
                retries=retries,
                transcript_hash=wout.transcript_hash,
            ))

            if not budget.add_step(wout.cost_usd):
                return self._budget_exceeded(record, trace, class_b_codes)

            vin = VerifierInput(record=record, worker_output=wout)
            vout = self.verifier.run(vin)

            trace.append(AgentSpan(
                agent=VERIFIER_NAME,
                status=vout.status,
                model=vout.model,
                prompt_version="v1",
                cost_usd=vout.cost_usd,
                latency_ms=vout.latency_ms,
                verdict=vout.verdict,
            ))

            if not budget.add_step(vout.cost_usd):
                return self._budget_exceeded(record, trace, class_b_codes)

            if vout.verdict == "pass":
                trail = build_approval_trail(record, auto_approve=auto_approve)
                ok, reason = can_deliver(record, trail)
                if not ok:
                    return {
                        "id": record.id,
                        "version": record.version,
                        "source_format": record.source_format,
                        "source_version_hash": record.source_version_hash,
                        "status": "exception",
                        "reason_code": None,
                        "reason_class": None,
                        "agent_trace": [self._span_dict(s) for s in trace],
                        "approval_trail": trail,
                        "delivered_fields": None,
                        "delivered_fields_hash": None,
                        "transcript_hash": None,
                        "blocked_reason": reason,
                    }
                trail.append({"state": "delivered", "actor": "delivery", "ts": trail[-1]["ts"], "reason": None})
                return {
                    "id": record.id,
                    "version": record.version,
                    "source_format": record.source_format,
                    "source_version_hash": record.source_version_hash,
                    "status": "delivered",
                    "reason_code": class_b_codes[0] if class_b_codes else None,
                    "reason_class": "B" if class_b_codes else None,
                    "agent_trace": [self._span_dict(s) for s in trace],
                    "approval_trail": trail,
                    "delivered_fields": wout.delivered_fields,
                    "delivered_fields_hash": sha256_obj(wout.delivered_fields),
                    "transcript_hash": wout.transcript_hash,
                }

            reason = vout.reason or "AGENT_HALLUCINATION"
            if reason == "AGENT_MALFORMED" and retries < max_retries:
                retries += 1
                continue
            if reason == "AGENT_HALLUCINATION" and retries < max_retries and not force_worker_response:
                retries += 1
                escalate = True
                model = select_model(record, escalate=True)
                continue

            return {
                "id": record.id,
                "version": record.version,
                "source_format": record.source_format,
                "source_version_hash": record.source_version_hash,
                "status": "exception",
                "reason_code": reason,
                "reason_class": "A",
                "agent_trace": [self._span_dict(s) for s in trace],
                "approval_trail": [{"state": "blocked", "actor": VERIFIER_NAME, "ts": "2026-06-26T00:00:00Z", "reason": reason}],
                "delivered_fields": None,
                "delivered_fields_hash": None,
                "transcript_hash": wout.transcript_hash,
            }

        return self._agent_loop(record, trace, class_b_codes)

    def _budget_exceeded(self, record, trace, class_b_codes):
        trace.append(AgentSpan(agent=ORCHESTRATOR_NAME, status="killed", model=None, cost_usd=0))
        return {
            "id": record.id,
            "version": record.version,
            "source_format": record.source_format,
            "source_version_hash": record.source_version_hash,
            "status": "exception",
            "reason_code": "BUDGET_EXCEEDED",
            "reason_class": "A",
            "agent_trace": [self._span_dict(s) for s in trace],
            "approval_trail": [{"state": "blocked", "actor": ORCHESTRATOR_NAME, "ts": "2026-06-26T00:00:00Z", "reason": "BUDGET_EXCEEDED"}],
            "delivered_fields": None,
            "delivered_fields_hash": None,
            "transcript_hash": None,
        }

    def _agent_loop(self, record, trace, class_b_codes):
        trace.append(AgentSpan(agent=ORCHESTRATOR_NAME, status="killed", model=None, cost_usd=0))
        return {
            "id": record.id,
            "version": record.version,
            "source_format": record.source_format,
            "source_version_hash": record.source_version_hash,
            "status": "exception",
            "reason_code": "AGENT_LOOP",
            "reason_class": "A",
            "agent_trace": [self._span_dict(s) for s in trace],
            "approval_trail": [{"state": "blocked", "actor": ORCHESTRATOR_NAME, "ts": "2026-06-26T00:00:00Z", "reason": "AGENT_LOOP"}],
            "delivered_fields": None,
            "delivered_fields_hash": None,
            "transcript_hash": None,
        }

    @staticmethod
    def _span_dict(s: AgentSpan) -> dict:
        d = {"agent": s.agent, "status": s.status}
        if s.model is not None:
            d["model"] = s.model
        if s.prompt_version:
            d["prompt_version"] = s.prompt_version
        if s.tokens_in is not None:
            d["tokens_in"] = s.tokens_in
        if s.tokens_out is not None:
            d["tokens_out"] = s.tokens_out
        if s.cost_usd is not None:
            d["cost_usd"] = s.cost_usd
        if s.latency_ms is not None:
            d["latency_ms"] = s.latency_ms
        if s.retries is not None:
            d["retries"] = s.retries
        if s.transcript_hash:
            d["transcript_hash"] = s.transcript_hash
        if s.verdict:
            d["verdict"] = s.verdict
        return d
