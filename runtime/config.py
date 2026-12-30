"""Implementation parameters fixed before coding (neoma-spec 1.1.0 §32 / Appendix B).

Changing a value here is allowed only if the behaviour contract in the spec is unchanged.
"""

from __future__ import annotations

import os
from pathlib import Path

# --- Pagination -----------------------------------------------------------------
MAX_LIST_LIMIT = 200  # single constant controlling every list/batch upper bound

# --- Batch ----------------------------------------------------------------------
MAX_BATCH_SIZE = 50

# --- Search defaults ------------------------------------------------------------
DEFAULT_SEARCH_LIMIT = 10
MAX_SEARCH_LIMIT = MAX_LIST_LIMIT

# --- Source input ---------------------------------------------------------------
MAX_INPUT_BYTES = 50 * 1024 * 1024  # 50 MiB per source input file
MAX_TEXT_CHARS = 5_000_000  # text source content

# Accepted media types (MIME) for source creation. Any other value is rejected
# with SOURCE_TYPE_UNSUPPORTED.
ACCEPTED_MEDIA_TYPES: frozenset[str] = frozenset(
    {
        "text/plain",
        "text/markdown",
        "text/html",
        "text/csv",
        "application/json",
        "application/pdf",
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        "application/vnd.openxmlformats-officedocument.presentationml.presentation",
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    }
)

# Media types for which deterministic text extraction can succeed. Everything
# else in ACCEPTED_MEDIA_TYPES yields extraction status UNSUPPORTED.
EXTRACTABLE_MEDIA_TYPES: frozenset[str] = frozenset(
    {"text/plain", "text/markdown", "text/html", "text/csv", "application/json"}
)

# Suffix used for the persisted original file (original.<ext>).
MEDIA_TYPE_SUFFIX: dict[str, str] = {
    "text/plain": "txt",
    "text/markdown": "md",
    "text/html": "html",
    "text/csv": "csv",
    "application/json": "json",
    "application/pdf": "pdf",
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document": "docx",
    "application/vnd.openxmlformats-officedocument.presentationml.presentation": "pptx",
    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet": "xlsx",
}

# --- Timeouts (seconds) ---------------------------------------------------------
TIMEOUTS: dict[str, int] = {
    "default_read": 30,
    "default_write": 60,
    "create_source": 300,
    "search_knowledge": 120,
    "commit_candidate": 120,
    "delete_source": 120,
    "delete_evidence": 120,
}

# --- Logging --------------------------------------------------------------------
LOG_EXECUTION_DEFAULT = True
LOG_AUDIT_DEFAULT = True


def default_data_dir() -> Path:
    """Repository root: `NOEMA_DATA_DIR` if set, else `<project>/data`."""
    env = os.environ.get("NOEMA_DATA_DIR")
    if env:
        return Path(env)
    return Path(__file__).resolve().parent.parent / "data"
