"""Stage 1 — parse feed.json, .eml, and .pdf inbox files."""
from __future__ import annotations

import json
import re
from pathlib import Path

from pypdf import PdfReader

from pipeline.util import canon, sha256_bytes, sha256_file


def _parse_kv_text(text: str) -> dict:
    out: dict = {}
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith("--"):
            continue
        m = re.match(r"^([A-Za-z][A-Za-z0-9_ ]*?):\s*(.+)$", line)
        if m:
            key = m.group(1).strip().lower().replace(" ", "_")
            val = m.group(2).strip()
            out[key] = val
    return out


def _parse_eml(path: Path) -> dict:
    text = path.read_text(encoding="utf-8", errors="replace")
    body = text.split("\n\n", 1)[-1] if "\n\n" in text else text
    data = _parse_kv_text(body)
    if "value" in data and "amount" not in data:
        data["amount"] = data["value"]
    if "amount" in data:
        try:
            data["amount"] = float(data["amount"])
        except ValueError:
            pass
    if "version" in data:
        try:
            data["version"] = int(data["version"])
        except ValueError:
            data["version"] = 1
    return data


def _parse_pdf(path: Path) -> dict:
    reader = PdfReader(str(path))
    text = "\n".join(page.extract_text() or "" for page in reader.pages)
    data = _parse_kv_text(text)
    if "amount" in data:
        try:
            data["amount"] = float(data["amount"])
        except ValueError:
            pass
    if "version" in data:
        try:
            data["version"] = int(data["version"])
        except ValueError:
            data["version"] = 1
    return data


def canon_record(item: dict) -> bytes:
    subset = {k: item.get(k) for k in ("id", "owner", "deadline", "amount", "category", "version", "notes")}
    return canon(subset)


def intake_all(seed_dir: Path) -> list[dict]:
    """Return raw records with source metadata. No hardcoded IDs."""
    records: list[dict] = []

    feed_path = seed_dir / "feed.json"
    if feed_path.exists():
        for item in json.loads(feed_path.read_text(encoding="utf-8")):
            records.append({
                **item,
                "source_format": "feed",
                "source_path": str(feed_path),
                "source_version_hash": sha256_bytes(canon_record(item)),
            })

    inbox = seed_dir / "inbox"
    if inbox.exists():
        for eml in sorted(inbox.glob("*.eml")):
            data = _parse_eml(eml)
            records.append({
                **data,
                "source_format": "eml",
                "source_path": str(eml),
                "source_version_hash": sha256_file(eml),
            })
        for pdf in sorted(inbox.glob("*.pdf")):
            data = _parse_pdf(pdf)
            records.append({
                **data,
                "source_format": "pdf",
                "source_path": str(pdf),
                "source_version_hash": sha256_file(pdf),
            })

    return records
