#!/usr/bin/env python3
"""Print agent_trace for one record."""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
AUDIT = ROOT / "out" / "audit.json"


def main():
    record_id = None
    for arg in sys.argv[1:]:
        if arg.startswith("ID="):
            record_id = arg.split("=", 1)[1]
        elif not arg.startswith("-"):
            record_id = arg
    if not record_id:
        print("Usage: make trace ID=REC-001")
        sys.exit(1)

    if not AUDIT.exists():
        print(f"audit not found: {AUDIT}")
        sys.exit(1)

    audit = json.loads(AUDIT.read_text(encoding="utf-8"))
    for rec in audit.get("records", []):
        if rec.get("id") == record_id:
            print(f"=== Agent trace for {record_id} ===")
            print(f"status: {rec.get('status')}  reason: {rec.get('reason_code')}")
            for i, span in enumerate(rec.get("agent_trace", []), 1):
                parts = [f"  [{i}] {span.get('agent')}", f"status={span.get('status')}"]
                if span.get("model"):
                    parts.append(f"model={span['model']}")
                if span.get("cost_usd") is not None:
                    parts.append(f"cost=${span['cost_usd']:.6f}")
                if span.get("verdict"):
                    parts.append(f"verdict={span['verdict']}")
                if span.get("transcript_hash"):
                    parts.append(f"transcript={span['transcript_hash'][:20]}...")
                print(" | ".join(parts))
            print(f"\nApproval trail:")
            for t in rec.get("approval_trail", []):
                print(f"  {t.get('state')} by {t.get('actor')} @ {t.get('ts')}")
            sys.exit(0)

    print(f"Record {record_id} not found in audit")
    sys.exit(1)


if __name__ == "__main__":
    main()
