"""Stage 5 — write branded engagement packages."""
from __future__ import annotations

import json
from pathlib import Path

from pipeline.util import sha256_file, sha256_obj


def write_package_record(out_dir: Path, record_id: str, fields: dict) -> Path:
    pkg_dir = out_dir / "engagement_packages"
    pkg_dir.mkdir(parents=True, exist_ok=True)
    path = pkg_dir / f"{record_id}.json"
    path.write_text(json.dumps(fields, indent=2), encoding="utf-8")
    return path


def compute_package_hash(out_dir: Path) -> str:
    pkg_dir = out_dir / "engagement_packages"
    if not pkg_dir.exists():
        return sha256_obj({})
    parts = []
    for f in sorted(pkg_dir.glob("*.json")):
        parts.append(f.name + ":" + sha256_file(f).split(":")[-1])
    return sha256_obj(parts)
