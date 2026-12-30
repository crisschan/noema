"""Seed `data/` with non-private sample knowledge through the Tools (never by writing files directly).

Usage: `uv run python scripts/seed_sample.py [--data-dir DIR]`
"""

from __future__ import annotations

import argparse
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from runtime.repository import Repository  # noqa: E402
from tools.base import Context, invoke  # noqa: E402

SAMPLE = """# Atomic file replacement

Writers write to a temporary file in the same directory, verify it, then rename it over the target.
Readers therefore never observe a half-written file.
"""

SAMPLE_BODY = """Evidence body: atomic replacement protects readers from partial files.
"""


def call(ctx: Context, name: str, params: dict) -> dict:
    result = invoke(name, params, ctx)
    if not result["success"]:
        raise SystemExit(f"{name} failed: {result['error']}")
    return result["data"]


def seed(ctx: Context) -> dict[str, str]:
    with tempfile.NamedTemporaryFile("w", suffix=".md", delete=False, encoding="utf-8") as fh:
        fh.write(SAMPLE)
        path = fh.name
    source = call(ctx, "create_source", {"source_type": "file", "title": "Atomic file replacement (sample)",
                                          "file": {"path": path, "original_filename": "atomic-replacement.md", "media_type": "text/markdown"}})["source"]["id"]
    evidence = call(ctx, "create_evidence", {
        "source_ref": source, "evidence_type": "TEXT", "extraction_method": "EXTRACTED",
        "provenance": [{"content_type": "TEXT", "locator": {"scheme": "MD_SECTION", "value": {"heading_path": ["Atomic file replacement"]}},
                        "content": "Readers therefore never observe a half-written file."}],
        "content": SAMPLE_BODY})["evidence"]["id"]
    candidate = call(ctx, "create_candidate", {"operation": "CREATE", "target_knowledge_id": None, "proposed_knowledge": {
        "type": "FACT", "title": "Writers replace files atomically", "tags": ["repository", "storage"], "evidence_refs": [evidence],
        "content": "Repository writers use a temporary file, verify it, then atomically rename it over the target."}})["candidate"]["id"]
    call(ctx, "submit_candidate_for_review", {"id": candidate})
    call(ctx, "review_candidate", {"id": candidate, "decision": "APPROVE", "comment": "sample approval"})
    knowledge = call(ctx, "commit_candidate", {"id": candidate})["result"]["knowledge_id"]
    return {"source": source, "evidence": evidence, "candidate": candidate, "knowledge": knowledge}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--data-dir", default=None)
    args = parser.parse_args(argv)
    ctx = Context(Repository(args.data_dir) if args.data_dir else None)
    ids = seed(ctx)
    print("seeded sample data:", ids)
    return 0


if __name__ == "__main__":
    sys.exit(main())
