"""Verifier agent — independently checks worker output; can overrule."""
from __future__ import annotations

from agents.contracts import NormalizedRecord, VerifierInput, VerifierOutput, WorkerOutput
from agents.worker import is_malformed
from settings import VERIFIER_NAME


class EngagementVerifier:
    name = VERIFIER_NAME
    role = "verifier"
    prompt_version = "v1"

    def run(self, inp: VerifierInput) -> VerifierOutput:
        record = inp.record
        draft = inp.worker_output.delivered_fields

        if is_malformed(draft):
            return VerifierOutput(
                verdict="fail",
                status="rejected",
                reason="AGENT_MALFORMED",
                model="rule-based",
                cost_usd=0.0001,
                latency_ms=5,
            )

        # Hallucination: field values not supported by source
        if str(draft.get("engagement_id")) != record.id:
            return VerifierOutput(verdict="fail", status="overruled", reason="AGENT_HALLUCINATION",
                                  model="rule-based", cost_usd=0.0001, latency_ms=5)
        if str(draft.get("client_manager")) != record.owner:
            return VerifierOutput(verdict="fail", status="overruled", reason="AGENT_HALLUCINATION",
                                  model="rule-based", cost_usd=0.0001, latency_ms=5)
        if record.amount is not None and abs(float(draft.get("fee_usd", 0)) - float(record.amount)) > 0.01:
            return VerifierOutput(verdict="fail", status="overruled", reason="AGENT_HALLUCINATION",
                                  model="rule-based", cost_usd=0.0001, latency_ms=5)
        if str(draft.get("delivery_deadline")) != record.deadline:
            return VerifierOutput(verdict="fail", status="overruled", reason="AGENT_HALLUCINATION",
                                  model="rule-based", cost_usd=0.0001, latency_ms=5)

        extra_keys = set(draft.keys()) - {"engagement_id", "client_manager", "service_type", "fee_usd", "delivery_deadline", "summary"}
        if extra_keys:
            return VerifierOutput(verdict="fail", status="overruled", reason="AGENT_HALLUCINATION",
                                  model="rule-based", cost_usd=0.0001, latency_ms=5)

        return VerifierOutput(
            verdict="pass",
            status="ok",
            reason=None,
            model="rule-based",
            cost_usd=0.0001,
            latency_ms=5,
        )
