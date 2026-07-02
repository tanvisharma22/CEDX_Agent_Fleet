#!/usr/bin/env python3
"""Pre-generate committed transcripts for REPLAY_LLM mode."""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from agents.contracts import NormalizedRecord
from llm.client import build_engagement_package, save_transcript
from pipeline.intake import intake_all
from pipeline.normalize import dedupe_versions, load_field_mapping, normalize_record
from pipeline.detectors import compute_outlier_threshold, detect_data_issues
from settings import PIPELINE_NOW, SEED_DIR, TRANSCRIPTS_DIR, WORKER_NAME
from pipeline.util import sha256_obj


# Planted agent-failure sample: REC-018 gets hallucinated fee in transcript
AGENT_FAILURE_RECORD = "REC-018"


def make_transcript(record: NormalizedRecord, *, bad: bool = False) -> dict:
    if bad:
        response = build_engagement_package(record)
        response["fee_usd"] = 99999.0  # hallucinated — not in source
    else:
        response = build_engagement_package(record)
    request = {
        "record_id": record.id,
        "owner": record.owner,
        "amount": record.amount,
        "category": record.category,
        "deadline": record.deadline,
        "notes": record.notes,
    }
    response_hash = sha256_obj(response)
    return {
        "agent": WORKER_NAME,
        "model": "gpt-4o-mini",
        "prompt_version": "v1",
        "record_id": record.id,
        "request": request,
        "response": response,
        "response_hash": response_hash,
        "delivered_fields_hash": sha256_obj(response),
        "tokens_in": 120,
        "tokens_out": 80,
        "cost_usd": 0.0001,
        "latency_ms": 45.0,
    }


def main():
    TRANSCRIPTS_DIR.mkdir(parents=True, exist_ok=True)
    config_dir = ROOT / "config"
    mapping = load_field_mapping(config_dir)
    rev_map = {}
    for canonical, aliases in mapping.get("canonical", {}).items():
        for alias in aliases:
            rev_map[alias.lower()] = canonical

    raw = intake_all(SEED_DIR)
    normalized = [normalize_record(r, rev_map)[0] for r in raw]
    active, _ = dedupe_versions(normalized)
    amounts = [r.amount for r in active if r.amount is not None]
    ceiling = compute_outlier_threshold(amounts)

    count = 0
    for rec in active:
        reason, _ = detect_data_issues(rec, PIPELINE_NOW, ceiling)
        if reason:
            continue
        bad = rec.id == AGENT_FAILURE_RECORD
        t = make_transcript(rec, bad=bad)
        save_transcript(t)
        count += 1
        print(f"  transcript: {rec.id}" + (" [AGENT_FAILURE sample]" if bad else ""))

    print(f"Generated {count} transcripts in {TRANSCRIPTS_DIR}")


if __name__ == "__main__":
    main()
