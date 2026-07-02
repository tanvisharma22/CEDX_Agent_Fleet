"""Stage 2a — declarative normalization."""
from __future__ import annotations

from pathlib import Path

import yaml

from agents.contracts import NormalizedRecord


def load_field_mapping(config_dir: Path) -> dict:
    path = config_dir / "field_mapping.yaml"
    return yaml.safe_load(path.read_text(encoding="utf-8"))


def _build_reverse_map(mapping: dict) -> dict[str, str]:
    rev: dict[str, str] = {}
    for canonical, aliases in mapping.get("canonical", {}).items():
        for alias in aliases:
            rev[alias.lower()] = canonical
    return rev


def normalize_record(raw: dict, rev_map: dict[str, str]) -> tuple[NormalizedRecord, bool]:
    """Return normalized record and whether schema drift was detected."""
    aliases_used: dict[str, str] = {}
    normalized: dict = {}
    schema_drift = False

    for key, val in raw.items():
        if key in ("source_format", "source_path", "source_version_hash"):
            continue
        lk = key.lower()
        canonical = rev_map.get(lk, lk)
        if canonical != lk:
            schema_drift = True
            aliases_used[key] = canonical
        normalized[canonical] = val

    amount = normalized.get("amount")
    if amount is not None and not isinstance(amount, (int, float)):
        try:
            amount = float(amount)
        except (TypeError, ValueError):
            amount = None

    version = normalized.get("version", 1)
    if not isinstance(version, int):
        try:
            version = int(version)
        except (TypeError, ValueError):
            version = 1

    rec = NormalizedRecord(
        id=str(normalized.get("id", "")),
        owner=str(normalized.get("owner", "")),
        deadline=str(normalized.get("deadline", "")),
        amount=amount,
        category=str(normalized.get("category", "")),
        version=version,
        notes=str(normalized.get("notes", "")),
        source_format=str(raw.get("source_format", "feed")),
        source_version_hash=str(raw.get("source_version_hash", "")),
        raw_aliases=aliases_used,
        schema_drift=schema_drift,
    )
    return rec, schema_drift


def dedupe_versions(records: list[NormalizedRecord]) -> tuple[list[NormalizedRecord], list[NormalizedRecord]]:
    """Keep highest version per id; return (active, superseded)."""
    by_id: dict[str, list[NormalizedRecord]] = {}
    for r in records:
        by_id.setdefault(r.id, []).append(r)

    active: list[NormalizedRecord] = []
    superseded: list[NormalizedRecord] = []
    for group in by_id.values():
        group.sort(key=lambda x: x.version, reverse=True)
        active.append(group[0])
        superseded.extend(group[1:])
    return active, superseded
