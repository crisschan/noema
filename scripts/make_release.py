"""Build a portable release archive for Noema.

Usage: `uv run python scripts/make_release.py`
Output: `dist/noema-<version>.zip` plus `dist/noema-<version>.zip.sha256`

The archive contains the runtime, the domain documents, the dependency lock file, the
WorkBuddy/CodeBuddy project assets, the user guide and the knowledge base (`data/`). Tests,
other docs, specs and the local virtual environment are excluded; the target machine runs `uv sync` itself.
"""

from __future__ import annotations

import hashlib
import shutil
import sys
import tempfile
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DIST = ROOT / "dist"

INCLUDE_DIRS = ["runtime", "tools", "adapters", "domain", ".codebuddy", "data"]
INCLUDE_FILES = ["pyproject.toml", "uv.lock", "LICENSE"]
EXCLUDE_DIR_NAMES = {"__pycache__", ".pytest_cache", "index"}
EXCLUDE_SUFFIXES = {".pyc", ".tmp"}

INSTALL_MD = """# Noema 安装说明（macOS / Linux）

## 1. 前提条件

- 已安装 `uv`（https://docs.astral.sh/uv/ 的安装命令：`curl -LsSf https://astral.sh/uv/install.sh | sh`）
- `uv` 会自动下载所需的 Python 3.12，无需单独安装 Python

检查：在终端运行 `uv --version` 能输出版本号。

## 2. 安装

把压缩包解压到一个固定目录（路径中不要有中文或空格），然后在解压后的目录运行：

```bash
./setup.sh
```

`setup.sh` 做两件事：安装依赖；根据当前目录生成 WorkBuddy 的工具服务配置 `.workbuddy/mcp.json`。

如果系统提示没有执行权限，改用 `bash setup.sh`。

## 3. 接入 WorkBuddy

1. 用 WorkBuddy 打开解压后的目录。
2. 侧边栏「插件」→「MCP 服务器」，确认 `noema` 为绿色。
3. 在对话里说「用 noema 搜索 atomic」，能返回一条样例知识即接通。

日常使用方法见 USER_GUIDE.md。

如果显示红色：确认 `uv --version` 在终端可用；或编辑 `.workbuddy/mcp.json`，把 `command` 的 `uv` 改成 `which uv` 输出的绝对路径。

## 4. 日常使用

- 查询：直接提问，例如「用 noema 查一下原子替换」。
- 新增知识：「把某个文件创建为 Source」→「基于它写一条 Evidence」→「创建一个 Knowledge 候选」→「提交候选」。候选提交前 AI 应先征得你的同意。
- 知识库就是目录里的 `data/`，备份时复制整个 `data/` 即可。

## 5. 迁移到别的位置或电脑

移动目录后，在新位置重新运行 `bash setup.sh`，刷新 `.workbuddy/mcp.json` 里的路径。

## Windows

没有 `setup.sh` 时，在解压目录手动执行：

```powershell
uv sync --frozen
uv run python -m adapters.workbuddy install --target .codebuddy --project-root .
```
"""

SETUP_SH = """#!/usr/bin/env bash
# Noema setup: install dependencies and generate the WorkBuddy MCP config for this location.
set -euo pipefail
cd "$(dirname "$0")"
echo "[1/2] Installing dependencies ..."
uv sync --frozen
echo "[2/2] Generating .workbuddy/mcp.json ..."
uv run python -m adapters.workbuddy install --target .codebuddy --project-root . >/dev/null
echo "Done. Open this folder in WorkBuddy and check that the 'noema' MCP server is connected."
echo "Project path: $(pwd)"
"""

RELEASE_NOTES = """# Noema {version}

构建日期：{date}
依据规格：neoma-spec 1.1.0

包含：33 个 Tools、Domain Harness（Constitution / Rules / Skill / Roles / Workflow Guidance / Prompts / Schemas）、
WorkBuddy stdio MCP server、知识库目录 data/（含一条样例知识）。

安装见 INSTALL.md，使用方法见 USER_GUIDE.md。
"""


def _copy_tree(src: Path, dst: Path) -> None:
    for item in src.iterdir():
        if item.name in EXCLUDE_DIR_NAMES or item.name.startswith(".tmp-"):
            continue
        if item.is_dir():
            _copy_tree(item, dst / item.name)
        elif item.suffix not in EXCLUDE_SUFFIXES:
            dst.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(item, dst / item.name)


def build() -> list[Path]:
    version = _version()
    name = f"noema-{version}"
    if not DIST.is_dir():
        DIST.mkdir()
    with tempfile.TemporaryDirectory() as tmp:
        stage = Path(tmp) / name
        stage.mkdir()
        for d in INCLUDE_DIRS:
            if (ROOT / d).is_dir():
                _copy_tree(ROOT / d, stage / d)
        for f in INCLUDE_FILES:
            shutil.copyfile(ROOT / f, stage / f)
        shutil.copyfile(ROOT / "docs" / "user-guide.md", stage / "USER_GUIDE.md")
        (stage / "INSTALL.md").write_text(INSTALL_MD, encoding="utf-8")
        (stage / "setup.sh").write_text(SETUP_SH, encoding="utf-8")
        (stage / "setup.sh").chmod(0o755)
        (stage / "RELEASE_NOTES.md").write_text(
            RELEASE_NOTES.format(version=version, date=__import__("datetime").date.today().isoformat()), encoding="utf-8")

        zip_path = DIST / f"{name}.zip"
        with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as zf:
            for path in sorted(stage.rglob("*")):
                if path.is_file():
                    zf.write(path, path.relative_to(stage.parent).as_posix())
    digest = hashlib.sha256(zip_path.read_bytes()).hexdigest()
    sha_path = DIST / f"{zip_path.name}.sha256"
    sha_path.write_text(f"{digest}  {zip_path.name}\n", encoding="utf-8")
    return [zip_path, sha_path]


def _version() -> str:
    import tomllib
    return tomllib.loads((ROOT / "pyproject.toml").read_text())["project"]["version"]


if __name__ == "__main__":
    for path in build():
        print(f"{path}  ({path.stat().st_size:,} bytes)")
    sys.exit(0)
