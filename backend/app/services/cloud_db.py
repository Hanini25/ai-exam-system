"""Moves ALL data of the system (every table, including stored files) from the current database
(e.g. the local SQLite file) to a cloud PostgreSQL database, then switches the app to the cloud.

Safe by design: the local database is never changed or deleted, the cloud copy is checked
(row counts must match) before the app switches, and the old link is kept in .env as a backup.
"""
from __future__ import annotations

import time

from sqlalchemy import create_engine, func, inspect, select, text

from ..config import ENV_FILE
from ..database import Base, engine as current_engine
from ..db_url import describe, engine_args, is_postgres

BATCH = 200


def _cloud_engine(url: str):
    u, args = engine_args(url)
    return create_engine(u, connect_args={**args, "timeout": 30} if "pg8000" in u else args,
                         pool_pre_ping=True, future=True)


def clean_link(text: str) -> str:
    """Accepts the link however it was copied: plain, in quotes, or inside a psql command / .env line."""
    import re
    m = re.search(r"postgres(?:ql)?://[^\s'\"`]+", text or "")
    if m:
        return m.group(0)
    if "http://" in (text or "") or "https://" in (text or ""):
        raise ValueError("That is a web address (https://…), not the database link. In Neon open your project → "
                         "Connect → click 'Copy snippet' next to the text that starts with postgresql:// – then paste again.")
    return (text or "").strip()


def test(url: str) -> dict:
    """Connects to the cloud database and reports whether it is empty."""
    url = clean_link(url)
    if not is_postgres(url):
        raise ValueError("Please paste a PostgreSQL link. It starts with postgresql:// "
                         "(Neon: Dashboard → Connect → copy the connection string).")
    eng = _cloud_engine(url)
    try:
        t0 = time.monotonic()
        with eng.connect() as c:
            version = c.execute(text("select version()")).scalar() or ""
        ms = round((time.monotonic() - t0) * 1000)
        tables = set(inspect(eng).get_table_names())
        users = 0
        if "users" in tables:
            with eng.connect() as c:
                users = c.execute(text("select count(*) from users")).scalar() or 0
        return {"ok": True, "server": version.split(",")[0], "ms": ms, "has_data": users > 0,
                "existing_users": users, **describe(url)}
    finally:
        eng.dispose()


def counts(eng) -> dict[str, int]:
    names = set(inspect(eng).get_table_names())
    out = {}
    with eng.connect() as c:
        for t in Base.metadata.sorted_tables:
            if t.name in names:
                out[t.name] = c.execute(select(func.count()).select_from(t)).scalar() or 0
    return out


def backfill_files() -> int:
    """Files saved before 'file_blobs' existed live only on disk: put them in the database first,
    so the cloud copy really contains every PDF, syllabus and answer-sheet photo."""
    from pathlib import Path

    from ..database import SessionLocal
    from ..models import ExportedFile, FileBlob, ScriptCheck, SyllabusVersion
    from .script_service import SCRIPT_DIR
    db = SessionLocal()
    added = 0
    try:
        paths = [Path(f.file_path) for f in db.query(ExportedFile) if f.file_path]
        paths += [Path(v.file_path) for v in db.query(SyllabusVersion) if v.file_path]
        paths += [SCRIPT_DIR / n for s in db.query(ScriptCheck) for n in (s.images or [])]
        for p in paths:
            if p.is_file() and db.get(FileBlob, p.name) is None:
                db.add(FileBlob(key=p.name, data=p.read_bytes()))
                added += 1
        db.commit()
    finally:
        db.close()
    return added


def copy_all(url: str, overwrite: bool = False) -> dict:
    """Copies every table in foreign-key order, then fixes the id counters (sequences)."""
    url = clean_link(url)
    files_added = backfill_files()
    dst = _cloud_engine(url)
    try:
        if test(url)["has_data"] and not overwrite:
            raise ValueError("This cloud database already has data. Tick 'Replace the data in the cloud' "
                             "to overwrite it with the data from this computer.")
        Base.metadata.drop_all(dst)
        Base.metadata.create_all(dst)
        src_tables = set(inspect(current_engine).get_table_names())
        copied = {}
        with current_engine.connect() as src, dst.begin() as out:
            for table in Base.metadata.sorted_tables:
                if table.name not in src_tables:
                    copied[table.name] = 0
                    continue
                n = 0
                size = 4 if any(c.type.__class__.__name__ == "LargeBinary" for c in table.columns) else BATCH
                result = src.execution_options(stream_results=True).execute(select(table))
                while True:
                    rows = result.fetchmany(size)
                    if not rows:
                        break
                    # one multi-row INSERT per batch = one network round trip (fast over the internet)
                    out.execute(table.insert().values([dict(r._mapping) for r in rows]))
                    n += len(rows)
                copied[table.name] = n
            # continue numbering after the copied ids (e.g. the next question gets id max+1)
            for table in Base.metadata.sorted_tables:
                pk = list(table.primary_key.columns)
                if len(pk) == 1 and pk[0].name == "id" and pk[0].type.python_type is int:
                    out.execute(text(
                        f"SELECT setval(pg_get_serial_sequence('\"{table.name}\"', 'id'), "
                        f"COALESCE((SELECT MAX(id) FROM \"{table.name}\"), 1), "
                        f"(SELECT MAX(id) FROM \"{table.name}\") IS NOT NULL)"))
        # verify: every table must have the same number of rows in the cloud
        cloud = counts(dst)
        diff = {k: (v, cloud.get(k)) for k, v in copied.items() if cloud.get(k) != v}
        if diff:
            raise RuntimeError(f"Copy check failed for {list(diff)}. Nothing was switched; please try again.")
        return {"tables": len(copied), "rows": sum(copied.values()), "by_table": copied, "files_added": files_added}
    finally:
        dst.dispose()


def switch_env(new_url: str, old_url: str) -> None:
    """Writes the cloud link into backend/.env and keeps the old link as LOCAL_DATABASE_URL (backup)."""
    lines = ENV_FILE.read_text().splitlines() if ENV_FILE.exists() else []
    out, seen_backup = [], False
    for line in lines:
        key = line.split("=", 1)[0].strip()
        if key == "DATABASE_URL":
            continue
        if key == "LOCAL_DATABASE_URL":
            seen_backup = True
        out.append(line)
    if not seen_backup and not is_postgres(old_url):
        out.append(f"LOCAL_DATABASE_URL={old_url}")
    out.append(f"DATABASE_URL={new_url}")
    ENV_FILE.write_text("\n".join(out) + "\n")


def switch_back_env() -> str | None:
    """Uses the local database again (the cloud data is kept)."""
    lines = ENV_FILE.read_text().splitlines() if ENV_FILE.exists() else []
    local = next((ln.split("=", 1)[1].strip() for ln in lines if ln.startswith("LOCAL_DATABASE_URL=")), None)
    if not local:
        return None
    out = [ln for ln in lines if not ln.startswith("DATABASE_URL=")]
    out.append(f"DATABASE_URL={local}")
    ENV_FILE.write_text("\n".join(out) + "\n")
    return local


def restart_soon() -> None:
    """Restarts the server so it opens the new database (works with and without --reload)."""
    import os
    import sys
    import threading
    from pathlib import Path

    def go():
        time.sleep(1.5)
        cfg = Path(__file__).resolve().parent.parent / "config.py"
        os.utime(cfg, None)  # a --reload server restarts itself when a file changes
        time.sleep(4)
        os.execv(sys.executable, [sys.executable, "-m", "uvicorn", *sys.argv[1:]])  # normal server

    threading.Thread(target=go, daemon=True).start()
