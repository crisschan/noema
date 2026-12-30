"""File Repository access module. Every read/write of `data/` goes through this class.

- Single writer: all mutations run inside `repo.write()` (process-wide, keyed by root).
- Atomic replacement: temp file in the same directory → write → fsync → verify → `os.replace`.
- Readers never observe half-written files because `os.replace` is atomic.
"""

from __future__ import annotations
import json
import os
import stat
import threading
import uuid
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Iterator

from runtime import config, errors

_LOCKS: dict[str, threading.RLock] = {}
_LOCKS_GUARD = threading.Lock()


def _lock_for(root: str) -> threading.RLock:
    with _LOCKS_GUARD:
        if root not in _LOCKS:
            _LOCKS[root] = threading.RLock()
        return _LOCKS[root]


def _fsync_dir(path: Path) -> None:
    try:
        fd = os.open(str(path), os.O_RDONLY)
    except OSError:
        return
    try:
        os.fsync(fd)
    except OSError:
        pass
    finally:
        os.close(fd)


class Repository:
    DIRS = (
        "sources", "evidence", "knowledge", "candidates", "workflows",
        "system/deletion_records/sources", "system/deletion_records/evidence",
        "system/deletion_records/knowledge",
    )

    def __init__(self, root: Path | str):
        self.root = Path(root).expanduser().resolve()
        self._lock = _lock_for(str(self.root))
        self._depth = threading.local()
        self.ensure_layout()

    # -- layout -------------------------------------------------------------------
    def ensure_layout(self) -> None:
        for d in self.DIRS:
            (self.root / d).mkdir(parents=True, exist_ok=True)

    def path(self, *parts: str) -> Path:
        p = self.root.joinpath(*parts)
        if not self.contains_resolved(p):
            raise errors.fail("INTERNAL_ERROR", "Path escapes the repository.")
        return p

    def relative(self, path: Path) -> str:
        return path.resolve().relative_to(self.root).as_posix()

    def contains_resolved(self, candidate: Path) -> bool:
        rp = Path(candidate).resolve()
        return rp == self.root or self.root in rp.parents

    # -- single writer -----------------------------------------------------------
    @contextmanager
    def write(self, timeout: float = 30.0) -> Iterator[None]:
        acquired = self._lock.acquire(timeout=timeout)
        if not acquired:
            raise errors.fail("CONCURRENCY_CONFLICT", "Another write operation is still in progress.")
        depth = getattr(self._depth, "depth", 0)
        self._depth.depth = depth + 1
        try:
            yield
        finally:
            self._depth.depth = depth
            self._lock.release()

    def _require_writer(self) -> None:
        if getattr(self._depth, "depth", 0) == 0:
            raise RuntimeError("repository mutation outside repo.write()")

    # -- reads -------------------------------------------------------------------
    def exists(self, *parts: str) -> bool:
        return self.path(*parts).exists()

    def read_bytes(self, *parts: str) -> bytes:
        return self.path(*parts).read_bytes()

    def read_json(self, *parts: str) -> Any:
        raw = self.read_bytes(*parts)
        try:
            return json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise ValueError("file is not valid JSON") from exc

    def list_names(self, *parts: str) -> list[str]:
        d = self.path(*parts)
        if not d.is_dir():
            return []
        return sorted(p.name for p in d.iterdir() if not p.name.startswith("."))

    def list_dirs(self, *parts: str) -> list[Path]:
        return [p for p in (self.path(*parts)).iterdir() if p.is_dir() and not p.name.startswith(".")]

    # -- writes ------------------------------------------------------------------
    def write_bytes(self, *parts: str, data: bytes) -> None:
        self._require_writer()
        target = self.path(*parts)
        target.parent.mkdir(parents=True, exist_ok=True)
        tmp = target.parent / f".tmp-{uuid.uuid4().hex}"
        try:
            with open(tmp, "wb") as fh:
                fh.write(data)
                fh.flush()
                os.fsync(fh.fileno())
            if tmp.read_bytes() != data:
                raise errors.storage_error("verifying a temporary file")
            os.replace(tmp, target)
        except errors.ToolError:
            raise
        except OSError:
            raise errors.storage_error("writing a file")
        finally:
            if tmp.exists():
                try:
                    tmp.unlink()
                except OSError:
                    pass
        _fsync_dir(target.parent)

    def write_json(self, *parts: str, data: Any) -> None:
        text = json.dumps(data, ensure_ascii=False, indent=2) + "\n"
        self.write_bytes(*parts, data=text.encode("utf-8"))

    def remove_file(self, *parts: str) -> None:
        self._require_writer()
        target = self.path(*parts)
        try:
            target.unlink()
        except FileNotFoundError:
            return
        except OSError:
            raise errors.storage_error("deleting a file")
        _fsync_dir(target.parent)

    def remove_tree(self, *parts: str) -> None:
        """Remove an empty directory tree (never recursively deletes files)."""
        self._require_writer()
        target = self.path(*parts)
        for sub in sorted(target.rglob("*"), key=lambda p: -len(p.parts)):
            if sub.is_dir():
                sub.rmdir()
        target.rmdir()

    def create_dir_atomically(self, *parts: str) -> Path:
        """Create a directory under a temporary name; call `commit_dir` to publish it."""
        self._require_writer()
        target = self.path(*parts)
        target.parent.mkdir(parents=True, exist_ok=True)
        tmp = target.parent / f".tmp-{uuid.uuid4().hex}"
        tmp.mkdir()
        return tmp

    def commit_dir(self, tmp: Path, *parts: str) -> Path:
        """Publish a temporary directory under its final name (atomic rename)."""
        self._require_writer()
        target = self.path(*parts)
        if target.exists():
            raise errors.fail("RESOURCE_CONFLICT", "Target already exists.", object=os.path.basename(target))
        os.rename(tmp, target)
        _fsync_dir(target.parent)
        return target

    # -- untrusted input paths ---------------------------------------------------
    def safe_input_path(self, raw: str) -> Path:
        """Validate a Host-provided path. It is only ever used for reading."""
        try:
            p = Path(raw).expanduser()
            if not p.is_absolute():
                p = (Path.cwd() / p)
            rp = Path(os.path.realpath(str(p)))
            st = os.stat(str(rp), follow_symlinks=False)
        except (OSError, ValueError, TypeError):
            raise errors.fail("SOURCE_FILE_NOT_FOUND", "Input file does not exist or is not accessible.")
        if not stat.S_ISREG(st.st_mode):
            raise errors.fail("INVALID_ARGUMENT", "Input path must be a regular file.")
        if not os.access(str(rp), os.R_OK):
            raise errors.fail("SOURCE_FILE_NOT_FOUND", "Input file is not readable.")
        if st.st_size > config.MAX_INPUT_BYTES:
            raise errors.fail("INVALID_ARGUMENT", "Input file exceeds the maximum allowed size.", max_bytes=config.MAX_INPUT_BYTES)
        if self.contains_resolved(rp):
            raise errors.fail("INVALID_ARGUMENT", "Input path must not point inside the repository.")
        return rp
