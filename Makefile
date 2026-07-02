SEED_DIR ?= seed
CASE_ID ?= CEDX-0A0837
export PYTHONPATH := $(CURDIR)

# Use project venv when present (run: python3 -m venv .venv && .venv/bin/pip install -r requirements.txt)
PYTHON := $(if $(wildcard .venv/bin/python),.venv/bin/python,python3)

.PHONY: setup demo verify trace eval eval-transcripts replay probe-approval probe-agent-failure probe-budget \
        probe-append-only probe-idempotency probe-crash transcripts clean

setup:
	python3 -m venv .venv
	.venv/bin/pip install -r requirements.txt

transcripts:
	$(PYTHON) scripts/generate_transcripts.py

demo: transcripts
	CASE_ID=$(CASE_ID) SEED_DIR=$(SEED_DIR) REPLAY_LLM=true $(PYTHON) scripts/run_pipeline.py

verify:
	$(PYTHON) verify_audit.py --audit out/audit.json --transcripts transcripts --schema audit.schema.json

trace:
	$(PYTHON) scripts/trace.py ID=$(ID)

eval-transcripts:
	$(PYTHON) scripts/generate_eval_transcripts.py

eval: eval-transcripts
	$(PYTHON) scripts/eval.py

replay:
	$(PYTHON) scripts/replay.py ID=$(ID)

probe-approval:
	$(PYTHON) scripts/probes.py approval

probe-agent-failure:
	$(PYTHON) scripts/probes.py agent-failure

probe-budget:
	$(PYTHON) scripts/probes.py budget

probe-append-only:
	$(PYTHON) scripts/probes.py append-only

probe-idempotency:
	$(PYTHON) scripts/probes.py idempotency

probe-crash:
	$(PYTHON) scripts/probes.py crash

clean:
	rm -rf out
