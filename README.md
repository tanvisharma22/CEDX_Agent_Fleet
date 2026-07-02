# Tiny CEDX — Accounting Firms Agent Fleet

**CASE_ID:** CEDX-0A0837 · **Industry:** Accounting Firms · **Tier:** 2

Multi-agent pipeline that intakes client engagement requests, normalizes and validates them, drafts branded engagement packages via a Worker LLM, verifies output via an independent Verifier agent, enforces approval (including `finance_controller` for amounts ≥ 46,000), and delivers an append-only audit trail.

---

## 1. Industry & Scope

- **Industry:** Accounting Firms (Tier 2 — high-value professional services)
- **CASE_ID:** CEDX-0A0837
- **Amendment:** `finance_controller` @ threshold **46,000**
- **Scope:** Process engagement requests (onboarding, renewal, report, review) from JSON feed, email, and PDF; deliver `out/engagement_packages/` with full governance.

## 2. Agent topology

| Agent | Role | File | can_call |
|-------|------|------|----------|
| `pipeline_orchestrator` | orchestrator | `agents/orchestrator.py` | worker, verifier |
| `engagement_worker` | worker | `agents/worker.py` | — |
| `engagement_verifier` | verifier | `agents/verifier.py` | — |

Contracts: `agents/contracts.py`. See `ARCHITECTURE.md` for diagram.

## 3. How to Run

```bash
# One-time setup (local)
make setup

# Run pipeline + verify
make demo
make verify    # must print PASS

# Or Docker (start Docker Desktop first)
docker compose up
```

**Env vars:**

| Var | Default | Meaning |
|-----|---------|---------|
| `CASE_ID` | CEDX-0A0837 | Your assigned case |
| `SEED_DIR` | seed | Dataset directory |
| `REPLAY_LLM` | true | Offline transcript replay |
| `PIPELINE_NOW` | 2026-06-26 | Intake date for STALE detection |
| `LLM_API_KEY` | — | Required when `REPLAY_LLM=false` |

## 4. Controls

- Exception queue catches all Class-A data problems and agent failures
- Verifier independently checks Worker; can overrule
- Approval state machine: `draft → in_review → approved → delivered`
- Amendment: amounts ≥ 46,000 need `finance_controller` sign-off
- Append-only audit event log (mutation refused)

## 5. Planted-problem handling

### Data layer (Class A — blocked)

| Problem | Code | Example (dev seed) |
|---------|------|-------------------|
| Past deadline | STALE | REC-011 |
| Missing amount | MISSING_INPUT | REC-012 |
| Extreme amount | OUTLIER | REC-013 |
| Prompt injection | INJECTION_BLOCKED | REC-014, REC-022 |
| Ambiguous | LOW_CONFIDENCE | REC-021, REC-015 |

### Data layer (Class B — auto-resolved)

| Problem | Code | Example |
|---------|------|---------|
| Field rename | SCHEMA_DRIFT | REC-016 (`Value` → `amount`) |
| Older version | SUPERSEDED_VERSION | REC-017 v1 |

### Agent layer

| Problem | Code | Example |
|---------|------|---------|
| Worker hallucination | AGENT_HALLUCINATION | REC-018 (planted transcript) |
| Budget exceeded | BUDGET_EXCEEDED | `make probe-budget` |
| Malformed output | AGENT_MALFORMED | `make probe-agent-failure` |

**Delivered (dev seed):** REC-001, 002, 003, 004, 005, 006, 007, 008, 009, 010, 016, 017, 019, 020 (14 records)

## 6. Generalization

- No hardcoded record IDs — dynamic file scan
- IQR-based outlier detection (not `==` checks)
- Declarative field mapping in `config/field_mapping.yaml`
- Injection patterns as regex rules
- Catch-all `UNVERIFIED_ANOMALY` for unknown validation failures

## 7. LLM / agent contract & eval

- **Pipeline replay:** `transcripts/*.json` tagged with `agent: engagement_worker`
- **Eval LLM-judge replay:** `transcripts/eval/eval_judge_{worker,verifier,orchestrator}_G*.json` — one judge transcript per agent per golden case (33 total)
- **Real path:** `REPLAY_LLM=false LLM_API_KEY=... LLM_MODEL=gpt-4o-mini make demo` (pipeline + eval judges call live API)
- **Eval:** `make eval` — 11 golden cases, **LLM-judge per agent** (orchestrator, worker, verifier), per-agent scores printed. Judges replay committed transcripts when `REPLAY_LLM=true` (default; no API key needed)

## 8. Cost & scale

From typical dev-seed run:

- **Avg cost/record:** ~$0.00018
- **p95 latency:** ~50 ms (replay)
- **Projected 10k records/day:** ~$1.80/day (replay estimates)

Router uses cheap model by default; escalates only on verifier retry.

## 9. Amendment

```
AMENDMENT: role=finance_controller threshold=46000
```

Any record with normalized `amount >= 46000` requires `finance_controller` approval in `approval_trail` before delivery. Verified by `make probe-approval`.

## 10. AI usage / real vs faked

- AI assistants used for scaffolding and implementation
- LLM calls are **load-bearing**: Worker drafts engagement JSON; transcripts committed and hashed
- Verifier uses rule-based checks (not a second LLM) for deterministic grading
- `REPLAY_LLM=true` replays committed transcripts — pipeline logic is real, API calls are not

## 11. Tradeoffs & next week

**Tradeoffs:**
- Rule-based verifier (fast, cheap, deterministic) vs LLM verifier (more flexible, costly)
- File-based storage (simple) vs database (scale)
- Auto-approve in demo vs full operator CLI

**Next week:**
- Parallel worker pool for throughput
- LLM-judge verifier for edge cases
- Web operator UI for exception resolution
- Checkpoint resume (`make probe-crash` stub exists)

---

## Makefile targets

| Command | Purpose |
|---------|---------|
| `make demo` | Full pipeline on seed |
| `make verify` | Run `verify_audit.py` |
| `make trace ID=REC-001` | Agent decision path |
| `make replay ID=REC-001` | Data lineage from audit |
| `make eval` | Agent eval harness |
| `make probe-*` | Governance probes |
