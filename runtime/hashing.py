"""SHA-256 helpers. Hashes are represented as `sha256:<64 lowercase hex>`."""

from __future__ import annotations

import hashlib
import re

HASH_PATTERN = re.compile(r"^sha256:[0-9a-f]{64}$")


def hash_bytes(data: bytes) -> str:
    return "sha256:" + hashlib.sha256(data).hexdigest()


def is_hash(value: object) -> bool:
    return isinstance(value, str) and bool(HASH_PATTERN.match(value))
