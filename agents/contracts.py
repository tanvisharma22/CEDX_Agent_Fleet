"""Typed contracts for agent handoffs."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass
class NormalizedRecord:
    id: str
    owner: str
    deadline: str
    amount: float | None
    category: str
    version: int
    notes: str
    source_format: str
    source_version_hash: str
    raw_aliases: dict[str, str] = field(default_factory=dict)
    schema_drift: bool = False


@dataclass
class WorkerInput:
    record: NormalizedRecord
    model: str
    prompt_version: str = "v1"


@dataclass
class WorkerOutput:
    delivered_fields: dict[str, Any]
    transcript_hash: str | None = None
    model: str = ""
    tokens_in: int = 0
    tokens_out: int = 0
    cost_usd: float = 0.0
    latency_ms: float = 0.0
    retries: int = 0
    status: str = "ok"


@dataclass
class VerifierInput:
    record: NormalizedRecord
    worker_output: WorkerOutput


@dataclass
class VerifierOutput:
    verdict: str  # pass | fail | needs_human
    status: str = "ok"
    reason: str | None = None
    model: str = ""
    tokens_in: int = 0
    tokens_out: int = 0
    cost_usd: float = 0.0
    latency_ms: float = 0.0


@dataclass
class AgentSpan:
    agent: str
    status: str
    model: str | None = None
    prompt_version: str | None = None
    tokens_in: int | None = None
    tokens_out: int | None = None
    cost_usd: float | None = None
    latency_ms: float | None = None
    retries: int | None = None
    transcript_hash: str | None = None
    verdict: str | None = None
