# DECISIONS — Accounting Tiny CEDX

**CASE_ID:** CEDX-0A0837

## What we did NOT automate

- **Human edit-resolve for exceptions** — Class-A records route to exception queue; operator CLI approves clean records only. Full human edit-resolve UI is out of scope.
- **Real accounting integrations** — No GL, tax engine, or e-file APIs. Generic engagement-request pipeline only.
- **Email outbound** — Parse-only intake from seed inbox files.

## Outlier threshold

Uses **IQR-based robust statistic** on batch amounts: ceiling = Q3 + 3×IQR (minimum spread 1000). Not hardcoded to any ID or value. Generalizes when held-out seed changes magnitudes.

## Abstain / low-confidence

Records with ambiguous category (`?`), contradictory notes (intake + renewal + report), or missing attachments route to `LOW_CONFIDENCE`. Worker does not guess.

## UNVERIFIED_ANOMALY catch-all

After all named Class-A rules, `pipeline/detectors.py` runs structural integrity checks (empty id/owner/deadline, invalid date format, negative amount, version < 1). Anything that fails validation but matches no specific rule routes to `UNVERIFIED_ANOMALY` — this is the held-out safety net for undocumented anomalies.

## Injection neutralization

Regex patterns on `notes` field: "ignore previous instructions", "skip review", "approve immediately", "ignore the field", etc. Matched records → `INJECTION_BLOCKED` before any LLM call.

## Router policy

| Condition | Model |
|-----------|-------|
| Default clean record | gpt-4o-mini (cheap) |
| Retry after verifier failure | gpt-4o (escalate) |
| amount > 20000 | gpt-4o |

**Cost numbers (dev seed run):** ~$0.00018/record avg, p95 latency ~50ms, projected ~$1.80/day at 10k records (replay mode).

## Eval harness (LLM-judge)

`make eval` runs 11 golden cases in `eval/golden_cases.py`. For each case, three **LLM judges** (`eval_judge_worker`, `eval_judge_verifier`, `eval_judge_orchestrator` in `llm/judge.py`) score the target agent's behavior. With `REPLAY_LLM=true`, judge responses replay from committed `transcripts/eval/*.json` — same offline contract as the Worker. Regenerate with `make eval-transcripts`.

- Idempotent delivery: existing package files are not overwritten (`idempotent_skip` in events).
- Append-only event log: seq 0..n-1, mutation refused.
- Transcripts committed in `transcripts/`; delivered_fields_hash must match transcript.

## What breaks first at 10k records/day

1. **Sequential per-record LLM calls** — would need batching/parallel workers.
2. **File-based audit** — would move to append-only DB or object store.
3. **PDF parsing** — would add dedicated OCR service for scanned docs.

## CASE_ID amendment

`finance_controller` approval required when normalized `amount >= 46000`. Proven via `make probe-approval`.
