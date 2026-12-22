"""A small Object-Document Mapper (ODM) for MongoDB.

Why: the whole application stores its data in MongoDB. This module gives every collection a
Python class (models/*.py) with typed fields, integer ids, relationships, unique indexes and
"foreign key" rules, plus a unit-of-work Session:

    db = Session()
    q = db.get(Question, 5)                       # find by id (identity map: one object per document)
    rows = db.query(Question).filter(Question.subject_id == 3, Question.status == "approved") \
             .order_by(Question.id.desc()).limit(20).all()
    q.status = "approved"                          # change tracking: only changed fields are $set
    db.add(Question(...)); db.commit()             # inserts get the next id from the `counters` collection

Field expressions build normal MongoDB filters, e.g. `Question.marks >= 5` -> {"marks": {"$gte": 5}},
`Question.text.ilike("%loop%")` -> case-insensitive $regex, `X.a.in_([1, 2])` -> $in.

MongoDB has no foreign keys, so the rules are enforced here when a document is deleted:
  * relationship(..., cascade=True)  -> children are deleted too
  * Field(fk=..., ondelete="CASCADE")  -> referencing documents are deleted
  * Field(fk=..., ondelete="SET NULL") -> the reference is cleared
  * Field(fk=...) (default RESTRICT)   -> delete is refused with IntegrityError while still referenced
"""
from __future__ import annotations

import copy
import re
import threading
from datetime import datetime
from typing import Any, Callable, Iterable

from pymongo import ASCENDING, DESCENDING, MongoClient, ReturnDocument
from pymongo.errors import DuplicateKeyError

from .config import settings

# ---------------------------------------------------------------- connection
_client: MongoClient | None = None
_lock = threading.Lock()


def client() -> MongoClient:
    global _client
    with _lock:
        if _client is None:
            kw = {}
            if settings.MONGODB_URI.startswith("mongodb+srv://") or "tls=true" in settings.MONGODB_URI.lower():
                # Atlas uses TLS; the python.org Python on Mac has no root certificates of its own
                try:
                    import certifi
                    kw["tlsCAFile"] = certifi.where()
                except ImportError:
                    pass
            _client = MongoClient(settings.MONGODB_URI, serverSelectionTimeoutMS=8000, tz_aware=False,
                                  appname="ai-exam-system", **kw)
    return _client


def database():
    return client()[settings.MONGODB_DB]


def reset_client() -> None:
    global _client
    with _lock:
        if _client is not None:
            _client.close()
        _client = None


class IntegrityError(Exception):
    """Duplicate unique value, or delete of a document that is still referenced."""


# ---------------------------------------------------------------- filter expressions
class Cond:
    """A MongoDB filter that can be combined with & | ~ like SQLAlchemy expressions."""

    def __init__(self, doc: dict):
        self.doc = doc

    def __and__(self, other: "Cond") -> "Cond":
        return Cond({"$and": [self.doc, _cond(other)]})

    def __or__(self, other: "Cond") -> "Cond":
        return Cond({"$or": [self.doc, _cond(other)]})

    def __invert__(self) -> "Cond":
        return Cond({"$nor": [self.doc]})

    def __bool__(self):  # guard against `if Model.x == 1:` mistakes
        raise TypeError("Filter expressions cannot be used as booleans")

    def __repr__(self):
        return f"Cond({self.doc!r})"


def _cond(c) -> dict:
    if isinstance(c, Cond):
        return c.doc
    if isinstance(c, dict):
        return c
    raise TypeError(f"Not a filter: {c!r}")


def or_(*conds) -> Cond:
    return Cond({"$or": [_cond(c) for c in conds]}) if conds else Cond({})


def and_(*conds) -> Cond:
    return Cond({"$and": [_cond(c) for c in conds]}) if conds else Cond({})


def _like_regex(pattern: str) -> str:
    out = []
    for ch in pattern:
        out.append(".*" if ch == "%" else "." if ch == "_" else re.escape(ch))
    return "^" + "".join(out) + "$"


class Field:
    """A document field. On the class it builds filters; on an instance it holds the value."""

    def __init__(self, default: Any = None, *, pk: bool = False, fk: str | None = None,
                 ondelete: str | None = None, unique: bool = False, index: bool = False,
                 onupdate: Callable | None = None):
        self.default = default
        self.pk = pk
        self.fk = fk                # "collection.field" this field points to
        self.ondelete = (ondelete or "RESTRICT").upper()
        self.unique = unique
        self.index = index
        self.onupdate = onupdate
        self.name = ""
        self.owner: type | None = None

    def __set_name__(self, owner, name):
        self.name = name
        self.owner = owner

    def __get__(self, obj, owner=None):
        if obj is None:
            return self
        return obj.__dict__.get(self.name)

    def __set__(self, obj, value):
        obj.__dict__[self.name] = value

    @property
    def key(self) -> str:
        return "_id" if self.pk else self.name

    def make_default(self):
        d = self.default
        return d() if callable(d) else copy.deepcopy(d)

    # comparisons -> filters
    def __eq__(self, other):  # type: ignore[override]
        return Cond({self.key: other})

    def __ne__(self, other):  # type: ignore[override]
        return Cond({self.key: {"$ne": other}})

    def __lt__(self, other):
        return Cond({self.key: {"$lt": other}})

    def __le__(self, other):
        return Cond({self.key: {"$lte": other}})

    def __gt__(self, other):
        return Cond({self.key: {"$gt": other}})

    def __ge__(self, other):
        return Cond({self.key: {"$gte": other}})

    __hash__ = object.__hash__

    def in_(self, values: Iterable) -> Cond:
        return Cond({self.key: {"$in": list(values)}})

    def notin_(self, values: Iterable) -> Cond:
        return Cond({self.key: {"$nin": list(values)}})

    def is_(self, value) -> Cond:
        return Cond({self.key: value})

    def isnot(self, value) -> Cond:
        return Cond({self.key: {"$ne": value}})

    is_not = isnot

    def like(self, pattern: str) -> Cond:
        return Cond({self.key: {"$regex": _like_regex(pattern), "$options": "s"}})

    def ilike(self, pattern: str) -> Cond:
        return Cond({self.key: {"$regex": _like_regex(pattern), "$options": "is"}})

    def contains_text(self, text: str) -> Cond:
        return Cond({self.key: {"$regex": re.escape(text), "$options": "i"}})

    def desc(self):
        return (self.key, DESCENDING)

    def asc(self):
        return (self.key, ASCENDING)


# ---------------------------------------------------------------- relationships
class _RelList(list):
    """List of related documents; append/remove keep the database in step (like an ORM collection)."""

    def __init__(self, items, owner, rel: "relationship"):
        super().__init__(items)
        self._owner = owner
        self._rel = rel

    def append(self, child):
        setattr(child, self._rel.fk, self._owner.id)
        sess = self._owner._session
        if sess is not None:
            sess.add(child)
        super().append(child)

    def remove(self, child):
        super().remove(child)
        sess = self._owner._session
        if self._rel.cascade and sess is not None:
            sess.delete(child)
        else:
            setattr(child, self._rel.fk, None)


class relationship:
    """Link to other documents.

    many=True  : children whose `fk` field equals this document's id (one-to-many)
    uselist=False with fk on the child : one child (one-to-one, e.g. Question.answer_key)
    local=<field> : parent referenced by this document's field (many-to-one, e.g. Question.unit)
    """

    def __init__(self, target: str, *, fk: str | None = None, local: str | None = None, many: bool = False,
                 order_by: str | tuple | list | None = None, cascade: bool = False):
        self.target = target
        self.fk = fk
        self.local = local
        self.many = many
        self.order_by = order_by
        self.cascade = cascade
        self.name = ""

    def __set_name__(self, owner, name):
        self.name = name
        owner.__relations__ = {**getattr(owner, "__relations__", {}), name: self}

    @property
    def model(self) -> type["Document"]:
        return REGISTRY[self.target]

    def __get__(self, obj, owner=None):
        if obj is None:
            return self
        sess = obj._session or Session.current_or_new()
        if self.local:  # many-to-one
            ref = getattr(obj, self.local)
            return sess.get(self.model, ref) if ref is not None else None
        cache = obj.__dict__.setdefault("_rel_cache", {})
        if self.name in cache:
            return cache[self.name]
        if obj.id is None:
            value = _RelList([], obj, self) if self.many else None
        else:
            q = sess.query(self.model).filter({self.fk: obj.id})
            if self.many:
                if self.order_by:
                    orders = self.order_by if isinstance(self.order_by, list) else [self.order_by]
                    q = q.order_by(*[(o, ASCENDING) if isinstance(o, str) else o for o in orders])
                value = _RelList(q.all(), obj, self)
            else:
                value = q.first()
        cache[self.name] = value
        return value


# ---------------------------------------------------------------- documents
REGISTRY: dict[str, type["Document"]] = {}
BY_COLLECTION: dict[str, type["Document"]] = {}


class Document:
    __collection__: str = ""
    __indexes__: list = []          # extra (compound) indexes: [(["a", "b"], {"unique": True}), ...]
    __id_type__: type = int         # int ids come from the counters collection; str ids are given
    __relations__: dict = {}

    def __init_subclass__(cls, **kw):
        super().__init_subclass__(**kw)
        if cls.__collection__:
            REGISTRY[cls.__name__] = cls
            BY_COLLECTION[cls.__collection__] = cls

    def __init__(self, **values):
        self.__dict__["_session"] = None
        for f in self.fields().values():
            self.__dict__[f.name] = f.make_default()
        for k, v in values.items():
            if k not in self.fields() and k not in self.__relations__:
                raise TypeError(f"{type(self).__name__} has no field '{k}'")
            setattr(self, k, v)

    # --- metadata
    @classmethod
    def fields(cls) -> dict[str, Field]:
        cached = cls.__dict__.get("_fields_cache")
        if cached is None:
            cached = {}
            for klass in reversed(cls.__mro__):
                for k, v in vars(klass).items():
                    if isinstance(v, Field):
                        cached[k] = v
            cls._fields_cache = cached
        return cached

    @classmethod
    def pk_field(cls) -> Field:
        return next(f for f in cls.fields().values() if f.pk)

    @classmethod
    def collection(cls):
        return database()[cls.__collection__]

    @property
    def id(self):
        return self.__dict__.get(self.pk_field().name)

    @property
    def _session(self) -> "Session | None":
        return self.__dict__.get("_session")

    # --- conversion
    def to_doc(self) -> dict:
        doc = {}
        for f in self.fields().values():
            doc[f.key] = self.__dict__.get(f.name)
        return doc

    @classmethod
    def from_doc(cls, doc: dict) -> "Document":
        obj = cls.__new__(cls)
        obj.__dict__["_session"] = None
        for f in cls.fields().values():
            obj.__dict__[f.name] = doc[f.key] if f.key in doc else f.make_default()
        return obj

    def as_dict(self) -> dict:
        return {f.name: self.__dict__.get(f.name) for f in self.fields().values()}

    def __repr__(self):
        return f"<{type(self).__name__} {self.id}>"


# ---------------------------------------------------------------- query
class Query:
    def __init__(self, session: "Session", model: type[Document]):
        self.session = session
        self.model = model
        self._filters: list[dict] = []
        self._sort: list[tuple[str, int]] = []
        self._skip = 0
        self._limit = 0

    def _clone(self) -> "Query":
        q = Query(self.session, self.model)
        q._filters, q._sort, q._skip, q._limit = list(self._filters), list(self._sort), self._skip, self._limit
        return q

    def filter(self, *conds) -> "Query":
        q = self._clone()
        q._filters.extend(_cond(c) for c in conds if c is not None)
        return q

    def filter_by(self, **kw) -> "Query":
        doc = {}
        for k, v in kw.items():
            f = self.model.fields()[k]
            doc[f.key] = v
        return self.filter(doc)

    def order_by(self, *orders) -> "Query":
        q = self._clone()
        if len(orders) == 1 and orders[0] is None:
            q._sort = []
            return q
        for o in orders:
            if isinstance(o, Field):
                q._sort.append((o.key, ASCENDING))
            elif isinstance(o, tuple):
                q._sort.append(o)
            elif isinstance(o, str):
                desc = o.startswith("-")
                name = o.lstrip("-")
                f = self.model.fields().get(name)
                q._sort.append((f.key if f else name, DESCENDING if desc else ASCENDING))
        return q

    def limit(self, n: int) -> "Query":
        q = self._clone()
        q._limit = int(n)
        return q

    def offset(self, n: int) -> "Query":
        q = self._clone()
        q._skip = int(n)
        return q

    @property
    def mongo_filter(self) -> dict:
        if not self._filters:
            return {}
        if len(self._filters) == 1:
            return self._filters[0]
        return {"$and": self._filters}

    def _cursor(self, projection=None):
        cur = self.model.collection().find(self.mongo_filter, projection)
        if self._sort:
            cur = cur.sort(self._sort)
        if self._skip:
            cur = cur.skip(self._skip)
        if self._limit:
            cur = cur.limit(self._limit)
        return cur

    def all(self) -> list:
        return [self.session._adopt(self.model, d) for d in self._cursor()]

    def __iter__(self):
        return iter(self.all())

    def first(self):
        rows = self.limit(1).all()
        return rows[0] if rows else None

    def one_or_none(self):
        rows = self.limit(2).all()
        if len(rows) > 1:
            raise ValueError("More than one row found")
        return rows[0] if rows else None

    def count(self) -> int:
        kwargs = {}
        if self._skip:
            kwargs["skip"] = self._skip
        if self._limit:
            kwargs["limit"] = self._limit
        return self.model.collection().count_documents(self.mongo_filter, **kwargs)

    def ids(self) -> list:
        return [d["_id"] for d in self._cursor({"_id": 1})]

    def values(self, *field_names: str) -> list[tuple]:
        """Only some fields, e.g. .values("unit_id") -> [(1,), (2,)] (like a column query)."""
        keys = [self.model.fields()[n].key for n in field_names]
        return [tuple(d.get(k) for k in keys) for d in self._cursor({k: 1 for k in keys})]

    def distinct(self, field_name: str) -> list:
        key = self.model.fields()[field_name].key
        return self.model.collection().distinct(key, self.mongo_filter)

    def count_by(self, field_name: str) -> dict:
        """{value: count} grouped by one field (aggregation pipeline)."""
        key = self.model.fields()[field_name].key
        pipeline = [{"$match": self.mongo_filter}, {"$group": {"_id": f"${key}", "n": {"$sum": 1}}}]
        return {r["_id"]: r["n"] for r in self.model.collection().aggregate(pipeline)}

    def delete(self, synchronize_session=False) -> int:
        """Bulk delete (no cascades, like SQL `DELETE ... WHERE`)."""
        self.session.flush()
        ids = self.ids()
        n = self.model.collection().delete_many({"_id": {"$in": ids}}).deleted_count if ids else 0
        for i in ids:
            self.session._forget(self.model, i)
        return n

    def update(self, values: dict, synchronize_session=False) -> int:
        """Bulk update: values may use Field objects or names as keys."""
        self.session.flush()
        sets = {}
        for k, v in values.items():
            f = k if isinstance(k, Field) else self.model.fields()[k]
            sets[f.key] = v
        ids = self.ids()
        if not ids:
            return 0
        n = self.model.collection().update_many({"_id": {"$in": ids}}, {"$set": sets}).modified_count
        for i in ids:  # keep already-loaded objects in step
            obj = self.session._identity.get((self.model, i))
            if obj is not None:
                for f in self.model.fields().values():
                    if f.key in sets:
                        obj.__dict__[f.name] = sets[f.key]
                self.session._snapshots[(self.model, i)] = copy.deepcopy(obj.to_doc())
        return n


# ---------------------------------------------------------------- session (unit of work)
def next_id(collection: str) -> int:
    doc = database()["counters"].find_one_and_update(
        {"_id": collection}, {"$inc": {"seq": 1}}, upsert=True, return_document=ReturnDocument.AFTER)
    return int(doc["seq"])


class Session:
    _local = threading.local()

    def __init__(self):
        self._identity: dict[tuple, Document] = {}
        self._snapshots: dict[tuple, dict] = {}
        self._new: list[Document] = []
        self._deleted: list[Document] = []

    # a session for relationship loads on objects created outside any session
    @classmethod
    def current_or_new(cls) -> "Session":
        s = getattr(cls._local, "session", None)
        if s is None:
            s = cls._local.session = Session()
        return s

    # --- identity map
    def _adopt(self, model: type[Document], doc: dict) -> Document:
        key = (model, doc["_id"])
        obj = self._identity.get(key)
        if obj is not None:
            return obj
        obj = model.from_doc(doc)
        obj.__dict__["_session"] = self
        self._identity[key] = obj
        self._snapshots[key] = copy.deepcopy(obj.to_doc())
        return obj

    def _forget(self, model, pk):
        self._identity.pop((model, pk), None)
        self._snapshots.pop((model, pk), None)

    # --- API (same names as SQLAlchemy's Session)
    def query(self, model: type[Document]) -> Query:
        return Query(self, model)

    def get(self, model: type[Document], pk):
        if pk is None:
            return None
        if model.__id_type__ is int:
            try:
                pk = int(pk)
            except (TypeError, ValueError):
                return None
        obj = self._identity.get((model, pk))
        if obj is not None:
            return obj
        doc = model.collection().find_one({"_id": pk})
        return self._adopt(model, doc) if doc else None

    def add(self, obj: Document) -> None:
        if obj._session is self and (obj.id is not None and (type(obj), obj.id) in self._identity):
            return
        if obj in self._new:
            return
        obj.__dict__["_session"] = self
        self._new.append(obj)

    def add_all(self, objs: Iterable[Document]) -> None:
        for o in objs:
            self.add(o)

    def merge(self, obj: Document) -> Document:
        """Insert or replace by primary key."""
        existing = self.get(type(obj), obj.id) if obj.id is not None else None
        if existing is None:
            self.add(obj)
            return obj
        for f in type(obj).fields().values():
            existing.__dict__[f.name] = obj.__dict__.get(f.name)
        return existing

    def delete(self, obj: Document) -> None:
        if obj in self._new:
            self._new.remove(obj)
            return
        if obj not in self._deleted:
            self._deleted.append(obj)

    def refresh(self, obj: Document) -> None:
        self.flush()
        doc = type(obj).collection().find_one({"_id": obj.id})
        if doc is None:
            return
        for f in type(obj).fields().values():
            obj.__dict__[f.name] = doc.get(f.key, f.make_default())
        obj.__dict__.pop("_rel_cache", None)
        self._snapshots[(type(obj), obj.id)] = copy.deepcopy(obj.to_doc())

    def expire_all(self) -> None:
        for obj in self._identity.values():
            obj.__dict__.pop("_rel_cache", None)

    def expunge_all(self) -> None:
        self._identity.clear()
        self._snapshots.clear()

    def flush(self) -> None:
        # 1) inserts
        new, self._new = self._new, []
        for obj in new:
            model = type(obj)
            pkf = model.pk_field()
            if obj.__dict__.get(pkf.name) is None:
                if model.__id_type__ is not int:
                    raise IntegrityError(f"{model.__name__} needs a '{pkf.name}' value")
                obj.__dict__[pkf.name] = next_id(model.__collection__)
            doc = obj.to_doc()
            try:
                model.collection().insert_one(doc)
            except DuplicateKeyError as exc:
                obj.__dict__[pkf.name] = None if model.__id_type__ is int else obj.id
                raise IntegrityError(_dup_message(exc)) from exc
            key = (model, obj.id)
            self._identity[key] = obj
            self._snapshots[key] = copy.deepcopy(doc)
            obj.__dict__["_session"] = self
        # 2) updates (only changed fields)
        for key, obj in list(self._identity.items()):
            if obj in self._deleted:
                continue
            model = type(obj)
            old = self._snapshots.get(key, {})
            doc = obj.to_doc()
            changed = {k: v for k, v in doc.items() if k != "_id" and old.get(k) != v}
            if not changed:
                continue
            for f in model.fields().values():
                if f.onupdate and f.key not in changed:
                    val = f.onupdate()
                    obj.__dict__[f.name] = val
                    changed[f.key] = val
            try:
                model.collection().update_one({"_id": obj.id}, {"$set": changed})
            except DuplicateKeyError as exc:
                raise IntegrityError(_dup_message(exc)) from exc
            self._snapshots[key] = copy.deepcopy(obj.to_doc())
        # 3) deletes (with cascade / set-null / restrict rules)
        deleted, self._deleted = self._deleted, []
        for obj in deleted:
            self._check_delete(obj)  # refuse BEFORE anything is changed (MongoDB cannot undo partial deletes)
            self._delete_now(obj)
        # relationship lists may now be out of date
        self.expire_all()

    def _check_delete(self, obj: Document) -> None:
        """Dry run of _delete_now: walks the same cascade tree and raises IntegrityError if any record
        that is not itself being deleted still points at it with a RESTRICT rule. Changes nothing."""
        doomed: set = set()
        todo = [(type(obj), obj.id)]
        while todo:  # 1) everything that would be deleted (the object + its cascades)
            model, oid = todo.pop()
            if (model, oid) in doomed or oid is None:
                continue
            doomed.add((model, oid))
            for rel in model.__relations__.values():
                if rel.cascade and rel.fk and not rel.local:
                    child = rel.model
                    key = child.fields()[rel.fk].key if rel.fk in child.fields() else rel.fk
                    todo += [(child, d["_id"]) for d in child.collection().find({key: oid}, {"_id": 1})]
            for other in REGISTRY.values():
                for f in other.fields().values():
                    if f.fk and f.fk.split(".")[0] == model.__collection__ and f.ondelete == "CASCADE":
                        todo += [(other, d["_id"]) for d in other.collection().find({f.key: oid}, {"_id": 1})]
        for model, oid in doomed:  # 2) RESTRICT references from records that stay
            for other in REGISTRY.values():
                for f in other.fields().values():
                    if not f.fk or f.fk.split(".")[0] != model.__collection__ or f.ondelete in ("CASCADE", "SET NULL"):
                        continue
                    for d in other.collection().find({f.key: oid}, {"_id": 1}).limit(50):
                        if (other, d["_id"]) not in doomed:
                            raise IntegrityError(f"{model.__name__} {oid} is still used by {other.__collection__} "
                                                 f"({other.__name__})")

    def _delete_now(self, obj: Document, seen: set | None = None) -> None:
        seen = seen if seen is not None else set()
        model = type(obj)
        key = (model, obj.id)
        if key in seen or obj.id is None:
            return
        seen.add(key)
        # ORM cascades (relationship(..., cascade=True))
        for rel in model.__relations__.values():
            if rel.cascade and rel.fk and not rel.local:
                for child in self.query(rel.model).filter({rel.fk: obj.id}).all():
                    self._delete_now(child, seen)
        # foreign-key rules of every collection that points here
        for other in REGISTRY.values():
            for f in other.fields().values():
                if not f.fk or f.fk.split(".")[0] != model.__collection__:
                    continue
                q = {f.key: obj.id}
                if f.ondelete == "CASCADE":
                    for child in self.query(other).filter(q).all():
                        self._delete_now(child, seen)
                elif f.ondelete == "SET NULL":
                    other.collection().update_many(q, {"$set": {f.key: None}})
                    for o in list(self._identity.values()):
                        if type(o) is other and o.__dict__.get(f.name) == obj.id:
                            o.__dict__[f.name] = None
                            self._snapshots[(other, o.id)][f.key] = None
                else:
                    remaining = [d["_id"] for d in other.collection().find(q, {"_id": 1}).limit(50)]
                    remaining = [r for r in remaining if (other, r) not in seen]
                    if remaining:
                        raise IntegrityError(f"{model.__name__} {obj.id} is still used by "
                                             f"{other.__collection__} ({len(remaining)} record(s))")
        model.collection().delete_one({"_id": obj.id})
        self._forget(model, obj.id)

    def commit(self) -> None:
        self.flush()

    def rollback(self) -> None:
        """Forget pending inserts/deletes and undo unsaved changes of loaded objects."""
        self._new.clear()
        self._deleted.clear()
        for key, obj in list(self._identity.items()):
            snap = self._snapshots.get(key)
            if snap is None:
                continue
            for f in type(obj).fields().values():
                obj.__dict__[f.name] = copy.deepcopy(snap.get(f.key))
            obj.__dict__.pop("_rel_cache", None)

    def close(self) -> None:
        self._new.clear()
        self._deleted.clear()
        self.expunge_all()


def _dup_message(exc: DuplicateKeyError) -> str:
    details = getattr(exc, "details", None) or {}
    return f"Duplicate value: {details.get('keyValue') or str(exc)[:200]}"


def SessionLocal() -> Session:  # noqa: N802  (same name as before, used by scripts)
    return Session()


def get_db():
    """FastAPI dependency: one session per request."""
    db = Session()
    try:
        yield db
    finally:
        db.close()


# ---------------------------------------------------------------- schema setup
def ensure_indexes() -> None:
    for model in REGISTRY.values():
        coll = model.collection()
        for f in model.fields().values():
            if f.pk:
                continue
            if f.unique:
                coll.create_index([(f.key, ASCENDING)], unique=True,
                                  partialFilterExpression={f.key: {"$type": ["string", "number"]}},
                                  name=f"uniq_{f.key}")
            elif f.index or f.fk:
                coll.create_index([(f.key, ASCENDING)], name=f"idx_{f.key}")
        for keys, opts in model.__indexes__:
            spec = [(k[1:], DESCENDING) if k.startswith("-") else (k, ASCENDING) for k in keys]
            coll.create_index(spec, name="_".join(k.strip("-") for k in keys), **opts)


def sync_counters() -> None:
    """Make every id counter at least the highest id in its collection (after imports)."""
    for model in REGISTRY.values():
        if model.__id_type__ is not int:
            continue
        top = model.collection().find_one(sort=[("_id", DESCENDING)], projection={"_id": 1})
        if top and isinstance(top["_id"], int):
            database()["counters"].update_one({"_id": model.__collection__},
                                              [{"$set": {"seq": {"$max": [{"$ifNull": ["$seq", 0]}, top["_id"]]}}}],
                                              upsert=True)


def utc_naive(dt: datetime | None) -> datetime | None:
    if dt is not None and dt.tzinfo is not None:
        from datetime import timezone
        return dt.astimezone(timezone.utc).replace(tzinfo=None)
    return dt
