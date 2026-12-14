"""Moves ALL data of the system (every collection, including stored files) from the current MongoDB
(e.g. the local server on this Mac) to MongoDB Atlas in the cloud, then switches the app to the cloud.

Safe by design: the local data is never changed or deleted, the cloud copy is checked
(document counts must match) before the app switches, and the old link is kept in .env as a backup.
"""
from __future__ import annotations

import re
import time
from urllib.parse import urlsplit

from pymongo import MongoClient

from ..config import ENV_FILE, settings
from ..odm import BY_COLLECTION, database

BATCH = 500


def is_mongo(url: str) -> bool:
    return (url or "").strip().startswith(("mongodb://", "mongodb+srv://"))


def describe(url: str) -> dict:
    """Safe description for the screen (never shows the password)."""
    url = (url or "").strip()
    parts = urlsplit(url)
    host = parts.hostname or ""
    local = host in ("localhost", "127.0.0.1", "::1", "") and not url.startswith("mongodb+srv://")
    provider = "MongoDB Atlas" if ("mongodb.net" in host or url.startswith("mongodb+srv://")) else None
    label = "MongoDB on this computer" if local else f"Cloud – {provider or 'MongoDB server'}"
    return {"kind": "mongodb", "label": label, "host": host or None, "cloud": not local,
            "database": settings.MONGODB_DB}


def clean_link(text: str) -> str:
    """Accepts the link however it was copied: plain, in quotes, or inside a mongosh command / .env line."""
    m = re.search(r"mongodb(?:\+srv)?://[^\s'\"`]+", text or "")
    if m:
        return m.group(0)
    if "http://" in (text or "") or "https://" in (text or ""):
        raise ValueError("That is a web address (https://…), not the database link. In MongoDB Atlas open "
                         "your cluster → Connect → Drivers and copy the link that starts with mongodb+srv://")
    return (text or "").strip()


def _client(url: str) -> MongoClient:
    kw = {"serverSelectionTimeoutMS": 10000}
    if url.startswith("mongodb+srv://") or "tls=true" in url:
        try:
            import certifi
            kw["tlsCAFile"] = certifi.where()
        except ImportError:
            pass
    return MongoClient(url, **kw)


def test(url: str) -> dict:
    """Connects to the other MongoDB and reports whether it already holds this system's data."""
    url = clean_link(url)
    if not is_mongo(url):
        raise ValueError("Please paste a MongoDB link. It starts with mongodb+srv:// (Atlas: Connect → Drivers).")
    cl = _client(url)
    try:
        t0 = time.monotonic()
        info = cl.server_info()
        ms = round((time.monotonic() - t0) * 1000)
        users = cl[settings.MONGODB_DB]["users"].count_documents({})
        return {"ok": True, "server": f"MongoDB {info.get('version', '')}", "ms": ms, "has_data": users > 0,
                "existing_users": users, **describe(url)}
    finally:
        cl.close()


def counts(db=None) -> dict[str, int]:
    db = db if db is not None else database()
    names = set(db.list_collection_names())
    return {name: db[name].estimated_document_count() for name in BY_COLLECTION if name in names}


def backfill_files() -> int:
    """Files saved only on disk are put in the database first, so the cloud copy contains every file."""
    from pathlib import Path

    from ..models import ExportedFile, FileBlob, ScriptCheck, SyllabusVersion
    from ..odm import Session
    from .script_service import SCRIPT_DIR
    db = Session()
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
    """Copies every collection (with the id counters), then checks the counts."""
    url = clean_link(url)
    files_added = backfill_files()
    if test(url)["has_data"] and not overwrite:
        raise ValueError("This cloud database already has data. Tick 'Replace the data in the cloud' "
                         "to overwrite it with the data from this computer.")
    src = database()
    cl = _client(url)
    try:
        dst = cl[settings.MONGODB_DB]
        copied = {}
        for name in list(BY_COLLECTION) + ["counters"]:
            dst.drop_collection(name)
            n = 0
            batch = []
            for doc in src[name].find():
                batch.append(doc)
                if len(batch) >= (5 if name == "file_blobs" else BATCH):
                    dst[name].insert_many(batch)
                    n += len(batch)
                    batch = []
            if batch:
                dst[name].insert_many(batch)
                n += len(batch)
            copied[name] = n
        diff = {k: (v, dst[k].count_documents({})) for k, v in copied.items() if dst[k].count_documents({}) != v}
        if diff:
            raise RuntimeError(f"Copy check failed for {list(diff)}. Nothing was switched; please try again.")
        return {"tables": len(copied), "rows": sum(copied.values()), "by_table": copied, "files_added": files_added}
    finally:
        cl.close()


def switch_env(new_url: str, old_url: str) -> None:
    """Writes the cloud link into backend/.env and keeps the old link as LOCAL_MONGODB_URI (backup)."""
    lines = ENV_FILE.read_text().splitlines() if ENV_FILE.exists() else []
    out, seen_backup = [], False
    for line in lines:
        key = line.split("=", 1)[0].strip()
        if key == "MONGODB_URI":
            continue
        if key == "LOCAL_MONGODB_URI":
            seen_backup = True
        out.append(line)
    if not seen_backup and not describe(old_url)["cloud"]:
        out.append(f"LOCAL_MONGODB_URI={old_url}")
    out.append(f"MONGODB_URI={new_url}")
    ENV_FILE.write_text("\n".join(out) + "\n")


def switch_back_env() -> str | None:
    """Uses the local MongoDB again (the cloud data is kept)."""
    lines = ENV_FILE.read_text().splitlines() if ENV_FILE.exists() else []
    local = next((ln.split("=", 1)[1].strip() for ln in lines if ln.startswith("LOCAL_MONGODB_URI=")), None)
    if not local:
        return None
    out = [ln for ln in lines if not ln.startswith("MONGODB_URI=")]
    out.append(f"MONGODB_URI={local}")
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
