"""Worker agent — drafts accounting engagement packages."""
from __future__ import annotations

import json
from pathlib import Path

from agents.contracts import NormalizedRecord, WorkerInput, WorkerOutput
from llm.client import call_worker_llm
from settings import WORKER_NAME


REQUIRED_KEYS = {"engagement_id", "client_manager", "service_type", "fee_usd", "delivery_deadline", "summary"}


class EngagementWorker:
    name = WORKER_NAME
    role = "worker"
    prompt_version = "v1"

    def run(self, inp: WorkerInput, *, force_response: dict | None = None) -> WorkerOutput:
        transcript = call_worker_llm(
            inp.record,
            model=inp.model,
            prompt_version=inp.prompt_version,
            force_response=force_response,
        )
        response = transcript["response"]
        malformed = not _validate_structure(response)
        return WorkerOutput(
            delivered_fields=response,
            transcript_hash=transcript["response_hash"],
            model=transcript["model"],
            tokens_in=transcript["tokens_in"],
            tokens_out=transcript["tokens_out"],
            cost_usd=transcript["cost_usd"],
            latency_ms=transcript["latency_ms"],
            status="ok" if not malformed else "rejected",
        )


def _validate_structure(response: dict) -> bool:
    if not isinstance(response, dict):
        return False
    if set(response.keys()) != REQUIRED_KEYS:
        return False
    if not isinstance(response.get("fee_usd"), (int, float)):
        return False
    return True


def is_malformed(response: dict) -> bool:
    return not _validate_structure(response)
