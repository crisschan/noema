"""Generate `docs/conformance-report.md` from an actual Conformance run.

Usage: `uv run python scripts/make_reports.py`
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from adapters.host_contract.conformance import certify  # noqa: E402
from adapters.workbuddy import WorkBuddyAdapter  # noqa: E402
from runtime import DOMAIN_AGENT_VERSION, SPEC_VERSION  # noqa: E402

TARGET = Path(__file__).resolve().parent.parent / "docs" / "conformance-report.md"


def render(report: dict) -> str:
    lines = [
        "# Host Conformance Report — WorkBuddy Desktop Workbench Reference Adapter", "",
        f"- 规格：neoma-spec {SPEC_VERSION}；Domain Agent {DOMAIN_AGENT_VERSION}；Adapter {report['adapter_version']}",
        f"- 结果：**{'通过' if report['certified'] else '未通过'}**（Conformance {'通过' if report['qualified'] else '未通过'}；Domain Acceptance {'通过' if report['domain_acceptance']['passed'] else '未通过'}，{report['domain_acceptance']['tools']} 个 Tools）",
        "- 本报告由 `uv run python scripts/make_reports.py` 基于实际运行生成。", "",
        "| 检查项 | 结果 | 说明 |", "|---|---|---|",
    ]
    for check in report["checks"]:
        details = {k: v for k, v in check["details"].items() if v not in (None, [], {}, False)}
        lines.append(f"| {check['name']} | {'通过' if check['passed'] else '未通过'} | {details or '—'} |")
    lines += ["", "## 能力声明", ""]
    for cap, status in sorted(report.get("capabilities", {}).items()) or []:
        lines.append(f"- {cap}: {status}")
    return "\n".join(lines) + "\n"


def main() -> int:
    report = certify(WorkBuddyAdapter())
    report["capabilities"] = WorkBuddyAdapter().manifest()["capabilities"]
    TARGET.write_text(render(report), encoding="utf-8")
    print(f"wrote {TARGET} (certified={report['certified']})")
    return 0 if report["certified"] else 1


if __name__ == "__main__":
    sys.exit(main())
