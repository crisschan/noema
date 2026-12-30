"""Command-line entry points for index management (explicit; never run automatically)."""

from __future__ import annotations

import argparse
import json
import sys

from runtime import config, diagnostics, ids, indexing
from runtime.repository import Repository


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m runtime")
    parser.add_argument("command", choices=["rebuild", "remove", "status", "rebuild-id-registry", "diagnose"])
    args = parser.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")  # keep Chinese intact when piped or redirected
    repo = Repository(config.default_data_dir())
    try:
        if args.command == "rebuild-id-registry":
            with repo.write():
                report = ids.rebuild(repo)
        elif args.command == "rebuild":
            with repo.write():
                report = indexing.rebuild(repo)
        elif args.command == "remove":
            with repo.write():
                indexing.remove(repo)
                report = {"removed": True}
        elif args.command == "diagnose":
            report = diagnostics.repository_diagnostics(repo)
        else:
            fresh = indexing.load(repo) is not None
            report = {"exists": indexing.exists(repo), "fresh": fresh}
    except Exception as exc:  # CLI surface: report the failure type only
        print(json.dumps({"success": False, "error": {"code": "INTERNAL_ERROR", "message": "Command failed.", "details": {"exception_type": type(exc).__name__}}}))
        return 1
    print(json.dumps({"success": True, "data": report}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
