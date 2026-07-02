"""Central configuration from environment variables."""
from __future__ import annotations

import hashlib
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent

CASE_ID = os.environ.get("CASE_ID", "CEDX-0A0837")
SEED_DIR = Path(os.environ.get("SEED_DIR", ROOT / "seed"))
OUT_DIR = Path(os.environ.get("OUT_DIR", ROOT / "out"))
TRANSCRIPTS_DIR = Path(os.environ.get("TRANSCRIPTS_DIR", ROOT / "transcripts"))
EVAL_TRANSCRIPTS_DIR = Path(os.environ.get("EVAL_TRANSCRIPTS_DIR", ROOT / "transcripts" / "eval"))
PIPELINE_NOW = os.environ.get("PIPELINE_NOW", "2026-06-26")
REPLAY_LLM = os.environ.get("REPLAY_LLM", "true").lower() == "true"
LLM_API_KEY = os.environ.get("LLM_API_KEY", "")
LLM_MODEL = os.environ.get("LLM_MODEL", "gpt-4o-mini")
LLM_BASE_URL = os.environ.get("LLM_BASE_URL", "https://api.openai.com/v1")
MAX_COST_USD_PER_RECORD = float(os.environ.get("MAX_COST_USD_PER_RECORD", "0.05"))
MAX_STEPS_PER_RECORD = int(os.environ.get("MAX_STEPS_PER_RECORD", "20"))
PIPELINE_VERSION = "1.0.0-accounting"

# Amendment — computed from CASE_ID (matches assignment formula)
_ROLES = ["risk_officer", "legal_counsel", "compliance", "finance_controller"]
_H = hashlib.sha256(CASE_ID.encode()).hexdigest()
AMENDMENT_ROLE = _ROLES[int(_H[0], 16) % 4]
AMENDMENT_THRESHOLD = 10000 + (int(_H[1:3], 16) % 50) * 1000

# Agent names (stable identifiers for audit roster)
ORCHESTRATOR_NAME = "pipeline_orchestrator"
WORKER_NAME = "engagement_worker"
VERIFIER_NAME = "engagement_verifier"
ROUTER_NAME = "model_router"

CHEAP_MODEL = "gpt-4o-mini"
STRONG_MODEL = "gpt-4o"
