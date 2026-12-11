"""Stores files on disk AND in the database (table file_blobs).

On the Mac the disk copy is used; on free cloud hosting (Render) the disk is wiped on every restart,
so files are read back from the database instead. Keys are the unique file names.
"""
from pathlib import Path

from sqlalchemy.orm import Session

from ..models import FileBlob


def save(db: Session, path: Path, data: bytes) -> None:
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
    except OSError:
        pass  # the database copy is enough
    db.merge(FileBlob(key=path.name, data=data))


def read(db: Session, path: str | Path | None) -> bytes | None:
    if not path:
        return None
    p = Path(path)
    if p.exists():
        return p.read_bytes()
    blob = db.get(FileBlob, p.name)
    return blob.data if blob else None


def delete(db: Session, path: str | Path | None) -> None:
    if not path:
        return
    p = Path(path)
    p.unlink(missing_ok=True)
    blob = db.get(FileBlob, p.name)
    if blob:
        db.delete(blob)
