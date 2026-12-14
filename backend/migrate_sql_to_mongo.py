"""One-time move of the old SQL data (exported as JSON, one file per table) into MongoDB.

    python migrate_sql_to_mongo.py migration_dump            # import (refuses if MongoDB already has users)
    python migrate_sql_to_mongo.py migration_dump --replace  # wipe the MongoDB collections first

Every row keeps its old id (it becomes the document `_id`), so links between records and the
id counters stay correct. Dates and binary files are restored to real MongoDB types.
"""
import base64  # noqa: F401  (kept for older dumps)
import json
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from app import models  # noqa: E402,F401  (registers every collection)
from app.odm import BY_COLLECTION, database, ensure_indexes, sync_counters  # noqa: E402


def restore(value):
    if isinstance(value, dict):
        if set(value) == {"$date"}:
            return datetime.fromisoformat(value["$date"])
        if set(value) == {"$bytes"}:
            return bytes.fromhex(value["$bytes"])
        return {k: restore(v) for k, v in value.items()}
    if isinstance(value, list):
        return [restore(v) for v in value]
    return value


def main(folder: str, replace: bool = False) -> None:
    db = database()
    src = Path(folder)
    if db["users"].count_documents({}) and not replace:
        sys.exit("MongoDB already has data. Run again with --replace to overwrite it.")
    total = 0
    for file in sorted(src.glob("*.json")):
        name = file.stem
        model = BY_COLLECTION.get(name)
        if model is None:
            print(f"skip {name} (no collection)")
            continue
        pk = model.pk_field()
        rows = json.loads(file.read_text())
        docs = []
        for row in rows:
            row = {k: restore(v) for k, v in row.items()}
            row["_id"] = row.pop(pk.name)
            docs.append(row)
        if replace:
            db[name].delete_many({})
        if docs:
            db[name].insert_many(docs, ordered=False)
        total += len(docs)
        print(f"{name:22} {len(docs):6}")
    ensure_indexes()
    sync_counters()
    print(f"Done: {total} documents imported into MongoDB database '{db.name}'.")


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    main(sys.argv[1], replace="--replace" in sys.argv)
