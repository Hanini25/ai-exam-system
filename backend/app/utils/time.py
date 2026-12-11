"""Date/time helpers. All datetimes are stored in the database as naive UTC."""
from datetime import datetime, timezone


def utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def to_naive_utc(dt: datetime | None) -> datetime | None:
    """Convert an aware datetime (e.g. from the browser) to naive UTC for storage."""
    if dt is None:
        return None
    if dt.tzinfo is not None:
        dt = dt.astimezone(timezone.utc).replace(tzinfo=None)
    return dt


def iso(dt: datetime | None) -> str | None:
    """Serialise a naive-UTC datetime so the browser reads it as UTC."""
    if dt is None:
        return None
    return dt.replace(microsecond=0).isoformat() + "Z"
