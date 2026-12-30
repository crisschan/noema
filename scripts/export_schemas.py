"""Export every Tool / object schema to `domain/schemas/` as formal deliverable assets.

Usage: `uv run python scripts/export_schemas.py`
`tests/test_schemas.py` verifies the files on disk match this source of truth.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from runtime import DOMAIN_AGENT_VERSION, SPEC_VERSION, schemas  # noqa: E402

TARGET = Path(__file__).resolve().parent.parent / "domain" / "schemas"


def export() -> list[Path]:
    TARGET.mkdir(parents=True, exist_ok=True)
    written = []
    for rel, doc in schemas.exported_documents().items():
        path = TARGET / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(doc, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        written.append(path)
    manifest = {
        "spec_version": SPEC_VERSION, "domain_agent_version": DOMAIN_AGENT_VERSION,
        "schema_dialect": "https://json-schema.org/draft/2020-12/schema",
        "tools": list(schemas.TOOL_NAMES), "error_codes": list(schemas.ALL_ERROR_CODES),
    }
    (TARGET / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return written


if __name__ == "__main__":
    files = export()
    print(f"exported {len(files)} schema files to {TARGET}")
