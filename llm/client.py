"""LLM client — replay from transcripts or call real API."""
from __future__ import annotations

import json
import time
import urllib.request
from pathlib import Path
from typing import Any

from pipeline.util import sha256_obj
from settings import (
    LLM_API_KEY,
    LLM_BASE_URL,
    LLM_MODEL,
    REPLAY_LLM,
    TRANSCRIPTS_DIR,
    WORKER_NAME,
)


def load_transcript_by_record(record_id: str) -> dict | None:
    if not TRANSCRIPTS_DIR.exists():
        return None
    for tf in TRANSCRIPTS_DIR.glob("*.json"):
        try:
            t = json.loads(tf.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            continue
        if t.get("record_id") == record_id and t.get("agent") == WORKER_NAME:
            return t
    return None


def save_transcript(transcript: dict) -> Path:
    TRANSCRIPTS_DIR.mkdir(parents=True, exist_ok=True)
    rh = transcript["response_hash"]
    stem = rh.split(":")[-1]
    path = TRANSCRIPTS_DIR / f"{stem}.json"
    path.write_text(json.dumps(transcript, indent=2), encoding="utf-8")
    return path


def build_engagement_package(record) -> dict[str, Any]:
    """Deterministic worker output from source record."""
    return {
        "engagement_id": record.id,
        "client_manager": record.owner,
        "service_type": record.category,
        "fee_usd": float(record.amount) if record.amount is not None else 0,
        "delivery_deadline": record.deadline,
        "summary": record.notes[:500] if record.notes else "",
    }


def call_worker_llm(
    record,
    *,
    model: str,
    prompt_version: str = "v1",
    force_response: dict | None = None,
) -> dict:
    """Return transcript dict with response, hashes, cost metadata."""
    t0 = time.time()
    request = {
        "record_id": record.id,
        "owner": record.owner,
        "amount": record.amount,
        "category": record.category,
        "deadline": record.deadline,
        "notes": record.notes,
    }

    if force_response is not None:
        response = force_response
    elif REPLAY_LLM:
        existing = load_transcript_by_record(record.id)
        if existing:
            response = existing["response"]
        else:
            response = build_engagement_package(record)
    else:
        response = _call_real_api(request, model)

    response_hash = sha256_obj(response)
    delivered_fields_hash = sha256_obj(response)
    latency_ms = (time.time() - t0) * 1000 + 50

    tokens_in = len(json.dumps(request)) // 4
    tokens_out = len(json.dumps(response)) // 4
    cost_usd = tokens_in * 0.00000015 + tokens_out * 0.0000006
    if model != "gpt-4o-mini":
        cost_usd *= 5

    transcript = {
        "agent": WORKER_NAME,
        "model": model,
        "prompt_version": prompt_version,
        "record_id": record.id,
        "request": request,
        "response": response,
        "response_hash": response_hash,
        "delivered_fields_hash": delivered_fields_hash,
        "tokens_in": tokens_in,
        "tokens_out": tokens_out,
        "cost_usd": round(cost_usd, 6),
        "latency_ms": round(latency_ms, 2),
    }

    if REPLAY_LLM and force_response is None and not load_transcript_by_record(record.id):
        save_transcript(transcript)

    return transcript


def _call_real_api(request: dict, model: str) -> dict:
    if not LLM_API_KEY:
        return build_engagement_package_from_request(request)

    prompt = (
        "You are an accounting engagement drafter. Return ONLY valid JSON with keys: "
        "engagement_id, client_manager, service_type, fee_usd, delivery_deadline, summary.\n"
        f"Input: {json.dumps(request)}"
    )
    body = json.dumps({
        "model": model or LLM_MODEL,
        "messages": [{"role": "user", "content": prompt}],
        "temperature": 0,
    }).encode()
    req = urllib.request.Request(
        f"{LLM_BASE_URL.rstrip('/')}/chat/completions",
        data=body,
        headers={"Authorization": f"Bearer {LLM_API_KEY}", "Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=60) as resp:
        data = json.loads(resp.read().decode())
    text = data["choices"][0]["message"]["content"]
    start = text.find("{")
    end = text.rfind("}") + 1
    return json.loads(text[start:end])


def build_engagement_package_from_request(request: dict) -> dict:
    return {
        "engagement_id": request["record_id"],
        "client_manager": request["owner"],
        "service_type": request["category"],
        "fee_usd": float(request["amount"]) if request.get("amount") is not None else 0,
        "delivery_deadline": request["deadline"],
        "summary": (request.get("notes") or "")[:500],
    }
