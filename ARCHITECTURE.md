# ARCHITECTURE — Accounting Tiny CEDX Agent Fleet

**CASE_ID:** CEDX-0A0837

## Agent topology

```
                    ┌─────────────────────────────────────┐
                    │     pipeline_orchestrator           │
                    │  role: orchestrator                 │
                    │  can_call: [worker, verifier]       │
                    └──────────┬──────────────────────────┘
                               │
              ┌────────────────┼────────────────┐
              ▼                                 ▼
   ┌──────────────────────┐         ┌──────────────────────┐
   │  engagement_worker   │         │ engagement_verifier  │
   │  role: worker        │────────▶│ role: verifier       │
   │  can_call: []        │  draft  │ can_call: []         │
   └──────────────────────┘         └──────────────────────┘
              │                                 │
              └──────── model_router ───────────┘
                    (cheap default, escalate on retry)
```

## Agents

| Name | Role | File | can_call | Models |
|------|------|------|----------|--------|
| `pipeline_orchestrator` | orchestrator | `agents/orchestrator.py` | worker, verifier | gpt-4o-mini, gpt-4o |
| `engagement_worker` | worker | `agents/worker.py` | — | gpt-4o-mini, gpt-4o |
| `engagement_verifier` | verifier | `agents/verifier.py` | — | rule-based |

## Typed contracts

Defined in `agents/contracts.py`:

- **WorkerInput** → `NormalizedRecord` + model + prompt_version
- **WorkerOutput** → `delivered_fields` (JSON), transcript_hash, cost metadata
- **VerifierInput** → source record + WorkerOutput
- **VerifierOutput** → verdict (`pass` | `fail` | `needs_human`), status, reason

## Five governed stages

| Stage | Module | Description |
|-------|--------|-------------|
| 1 Intake | `pipeline/intake.py` | Parse feed.json, .eml, .pdf |
| 2 Orchestration | `pipeline/normalize.py`, `pipeline/detectors.py` | Declarative normalize + exception queue |
| 3 Assembly | `agents/worker.py`, `llm/` | Worker drafts engagement package via LLM |
| 4 Review | `agents/verifier.py`, `pipeline/approval.py` | Verifier overrules worker; approval SM |
| 5 Delivery | `pipeline/delivery.py`, `pipeline/audit_log.py` | Branded package + append-only audit |

## Verifier overrules Worker

When Worker output does not match source (wrong fee, invented fields), Verifier returns `verdict: fail`, `status: overruled`, `reason: AGENT_HALLUCINATION`. Orchestrator retries with escalated model; if still bad, routes to exception queue. Logged in `agent_trace`.

## Budget and router

- **Router:** `llm/router.py` — cheap model by default; escalates on retry or high complexity.
- **Budget:** `llm/budgets.py` — per-record cost/step ceiling; raises `BUDGET_EXCEEDED`.

## Amendment gate

Records with `amount >= 46000` require `finance_controller` approval in `approval_trail` before delivery (`pipeline/approval.py`).

## Outputs

- `out/engagement_packages/*.json` — delivered engagement packages
- `out/audit.json` — full audit bundle with agent_trace, cost, events
- `out/exception_queue.json` — blocked records
- `transcripts/*.json` — committed LLM transcripts for REPLAY_LLM
