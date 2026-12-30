"""Repository Tests (§28.2): atomic writes, single writer, ID registry, input path safety."""

from __future__ import annotations

import json
import threading
from pathlib import Path

import pytest

from runtime import ids
from runtime.errors import ToolError
from runtime.repository import Repository


def test_atomic_write_and_replace(tmp_path: Path):
    repo = Repository(tmp_path / "data")
    with repo.write():
        repo.write_bytes("system", "x.json", data=b'{"a": 1}')
        repo.write_bytes("system", "x.json", data=b'{"a": 2}')
    assert repo.read_bytes("system", "x.json") == b'{"a": 2}'
    assert not list((tmp_path / "data" / "system").glob(".tmp-*"))  # temp files cleaned up


def test_write_requires_single_writer_section(tmp_path: Path):
    repo = Repository(tmp_path / "data")
    with pytest.raises(RuntimeError):
        repo.write_bytes("system", "y.json", data=b"1")


def test_failed_write_cleans_temp_and_leaves_old_file(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    repo = Repository(tmp_path / "data")
    with repo.write():
        repo.write_bytes("system", "x.json", data=b"old")
    import os
    monkeypatch.setattr(os, "replace", lambda *a, **k: (_ for _ in ()).throw(OSError("disk")))
    with pytest.raises(ToolError) as exc:
        with repo.write():
            repo.write_bytes("system", "x.json", data=b"new")
    assert exc.value.code == "STORAGE_ERROR"
    assert repo.read_bytes("system", "x.json") == b"old"
    assert not list((tmp_path / "data" / "system").glob(".tmp-*"))


def test_concurrent_writers_serialize_and_never_lose_updates(tmp_path: Path):
    repo = Repository(tmp_path / "data")
    def worker(n: int) -> list[str]:
        out = []
        for _ in range(25):
            with repo.write():
                allocated = ids.allocate(repo, "K")
                repo.write_json("knowledge", f"{allocated}.json", data={"n": n})
                out.append(allocated)
        return out
    threads = [threading.Thread(target=worker, args=(i,)) for i in range(4)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    allocated = ids.read_registry(repo)["K"]
    assert allocated == 100
    files = repo.list_names("knowledge")
    assert len(files) == 100


def test_readers_never_see_half_written_file(tmp_path: Path):
    repo = Repository(tmp_path / "data")
    payload = json.dumps({"k": "x" * 200_000}).encode()
    with repo.write():
        repo.write_bytes("system", "big.json", data=b'{"k": ""}')
    stop = threading.Event()
    bad = []

    def reader() -> None:
        while not stop.is_set():
            try:
                json.loads(repo.read_bytes("system", "big.json"))
            except ValueError:
                bad.append(1)

    r = threading.Thread(target=reader)
    r.start()
    for _ in range(50):
        with repo.write():
            repo.write_bytes("system", "big.json", data=payload)
            repo.write_bytes("system", "big.json", data=b'{"k": ""}')
    stop.set()
    r.join()
    assert not bad


def test_write_lock_timeout_is_concurrency_conflict(tmp_path: Path):
    repo = Repository(tmp_path / "data")
    errors: list[ToolError] = []

    def blocked() -> None:
        try:
            with repo.write(timeout=0.05):
                pass
        except ToolError as exc:
            errors.append(exc)

    with repo.write():
        other = threading.Thread(target=blocked)
        other.start()
        other.join(timeout=5)
    assert len(errors) == 1 and errors[0].code == "CONCURRENCY_CONFLICT"


def test_missing_registry_with_existing_objects_refuses_allocation(tmp_path: Path):
    """A lost registry is never silently reset: IDs must not be reused, so allocation stops."""
    repo = Repository(tmp_path / "data")
    with repo.write():
        first = ids.allocate(repo, "S")
        (repo.root / "sources" / first).mkdir()
        repo.remove_file(*ids.REGISTRY_PATH)
        with pytest.raises(ToolError) as exc:
            ids.allocate(repo, "S")
        assert exc.value.code == "ID_REGISTRY_CORRUPTED"
        report = ids.rebuild(repo)
        assert report["last_allocated"]["S"] == 1
        assert ids.allocate(repo, "S") == "S-000002"


def test_registry_rebuild_covers_all_namespaces_and_deletion_records(tmp_path: Path):
    repo = Repository(tmp_path / "data")
    (repo.root / "sources" / "S-000007").mkdir()
    (repo.root / "evidence" / "E-000003.md").write_text("x")
    (repo.root / "knowledge" / "K-000009.md").write_text("x")
    (repo.root / "candidates" / "C-000002.json").write_text("{}")
    (repo.root / "workflows" / "W-000004.json").write_text("{}")
    (repo.root / "system" / "deletion_records" / "knowledge" / "K-000012.json").write_text("{}")
    (repo.root / "system" / "deletion_records" / "sources" / "S-000009.json").write_text("{}")
    with repo.write():
        report = ids.rebuild(repo)
    assert report["last_allocated"] == {"S": 9, "E": 3, "K": 12, "C": 2, "W": 4}


def test_corrupt_registry_blocks_allocation(tmp_path: Path):
    repo = Repository(tmp_path / "data")
    for bad in ('{"version": 1, "last_allocated": {"S": 1}}', 'not json', '{"version": 1, "last_allocated": {"S": -1, "E": 0, "K": 0, "C": 0, "W": 0}}'):
        (repo.root / "system" / "id_registry.json").write_text(bad)
        with pytest.raises(ToolError) as exc:
            with repo.write():
                ids.allocate(repo, "S")
        assert exc.value.code == "ID_REGISTRY_CORRUPTED"


def test_duplicate_ids_stop_automatic_recovery(tmp_path: Path):
    repo = Repository(tmp_path / "data")
    (repo.root / "sources" / "S-000001").mkdir()
    (repo.root / "system" / "deletion_records" / "sources" / "S-000001.json").write_text("{}")
    (repo.root / "sources" / "S-000001" / "source.yaml").write_text("id: S-000001")
    (repo.root / "system" / "deletion_records" / "sources" / "S-000002.json").write_text("{}")
    with pytest.raises(ToolError) as exc:
        with repo.write():
            ids.rebuild(repo)
    assert exc.value.code == "REPOSITORY_INCONSISTENT"


def test_input_path_safety(tmp_path: Path):
    repo = Repository(tmp_path / "data")
    good = tmp_path / "ok.txt"
    good.write_text("hello")
    assert repo.safe_input_path(str(good)) == good.resolve()
    (repo.root / "inside.txt").write_text("x")
    for bad in (str(repo.root / "inside.txt"), str(tmp_path / "missing.txt"), str(tmp_path), "/dev/null"):
        with pytest.raises(ToolError) as exc:
            repo.safe_input_path(bad)
        assert exc.value.code in ("INVALID_ARGUMENT", "SOURCE_FILE_NOT_FOUND")
    link = tmp_path / "link.txt"
    link.symlink_to(repo.root / "inside.txt")
    with pytest.raises(ToolError):
        repo.safe_input_path(str(link))  # symlink escaping into the repository is rejected
    big = tmp_path / "big.txt"
    big.write_bytes(b"0" * (50 * 1024 * 1024 + 1))
    with pytest.raises(ToolError) as exc:
        repo.safe_input_path(str(big))
    assert exc.value.code == "INVALID_ARGUMENT"


def test_temp_dirs_are_hidden_from_listings(tmp_path: Path):
    repo = Repository(tmp_path / "data")
    with repo.write():
        tmp = repo.create_dir_atomically("sources", "S-000001")
        assert repo.list_dirs("sources") == []
        repo.commit_dir(tmp, "sources", "S-000001")
    assert [p.name for p in repo.list_dirs("sources")] == ["S-000001"]
