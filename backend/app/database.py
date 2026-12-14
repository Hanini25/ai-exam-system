"""Database access: MongoDB through the small ODM in app/odm.py.

`get_db` gives each API request its own Session (unit of work); `SessionLocal()` makes one for scripts.
"""
from .odm import IntegrityError, Session, SessionLocal, database, ensure_indexes, get_db, sync_counters  # noqa: F401
