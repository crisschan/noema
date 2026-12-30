"""Time helpers. All timestamps are ISO 8601 with an explicit numeric timezone offset."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

LOCAL_TZ = timezone(timedelta(hours=8))  # Asia/Shanghai fixed offset; V1 single-user deployment


def now() -> datetime:
    return datetime.now(LOCAL_TZ)


def iso(dt: datetime | None = None) -> str:
    return (dt or now()).isoformat()


def parse(value: str) -> datetime:
    """Parse an ISO 8601 timestamp; raise ValueError if invalid or timezone-naive."""
    dt = datetime.fromisoformat(value)
    if dt.tzinfo is None:
        raise ValueError("timestamp must carry a timezone")
    return dt
