# SCOPE — Accounting Tiny CEDX

- **Candidate name:** Tanvi
- **CASE_ID (assigned live):** CEDX-0A0837
- **Industry chosen (from cedxsystems.com/workflows):** Accounting Firms
- **Tier:** Tier 2
- **Stack / language:** Python 3.11, Docker, Makefile

## Amendment (computed from CASE_ID)

```
H = sha256(CEDX-0A0837)
role R      = finance_controller
threshold T = 46000
```

- **My role R:** finance_controller
- **My threshold T:** 46000

## What I will build (the 5 governed stages)

- [x] Sources/Intake (parse feed.json + inbox PDF/email)
- [x] Orchestration (declarative normalize + exception queue, all reason codes)
- [x] Assembly (LLM structured output + abstain path)
- [x] Review (operator surface + approval state machine + CASE_ID amendment)
- [x] Delivery (branded package + append-only audit + replay)

## What I will deliberately NOT build (and why)

- **Web UI** — CLI operator + audit log is sufficient for the assignment scope.
- **Database** — JSON files and append-only audit are simpler and meet idempotency/replay requirements.
- **Real email sending** — intake only parses inbound `.eml` files from seed.
