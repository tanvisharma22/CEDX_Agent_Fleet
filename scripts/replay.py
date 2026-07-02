#!/usr/bin/env python3
"""Reconstruct data lineage for one delivered record from audit log alone."""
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
        print("Usage: make replay ID=REC-001")
        sys.exit(1)

    audit = json.loads(AUDIT.read_text(encoding="utf-8"))
    rec = next((r for r in audit.get("records", []) if r.get("id") == record_id), None)
    if not rec:
        print(f"Record {record_id} not found")
        sys.exit(1)

    print(f"=== Lineage for {record_id} ===")
    print(f"source_format: {rec.get('source_format')}")
    print(f"source_version_hash: {rec.get('source_version_hash')}")
    print(f"transcript_hash: {rec.get('transcript_hash')}")
    print(f"delivered_fields_hash: {rec.get('delivered_fields_hash')}")
    print(f"delivered_fields: {json.dumps(rec.get('delivered_fields'), indent=2)}")

    events = [e for e in audit.get("events", []) if e.get("record_id") == record_id]
    print(f"\nEvents ({len(events)}):")
    for e in events:
        print(f"  seq={e['seq']} {e['action']} by {e['actor']} @ {e['ts']}")

    sys.exit(0)


if __name__ == "__main__":
    main()
