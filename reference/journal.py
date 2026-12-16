"""SQLite event journal for a single logical document.

The host authenticates writers. The database stores private content, including
rejected proposals. This file format is distinct from the read-only index.
"""
from contextlib import contextmanager
from hashlib import sha256
import json
from pathlib import Path
import sqlite3
from threading import RLock
from uuid import uuid4

from .audit import wire
from .context import View
from .core import Document

APP_ID = 0x53434A52
SCHEMA = 1


class JournalError(RuntimeError):
    """The store cannot establish a complete and consistent event history."""


def _encode(obj):
    # Preserve insertion order: tied search results follow the original document order.
    return json.dumps(obj, ensure_ascii=False, allow_nan=False, separators=(",", ":"))


def _chain(previous, raw):
    return sha256((previous + "\n" + raw).encode("utf8")).hexdigest()


def _connect(path):
    db = sqlite3.connect(Path(path).resolve(strict=True).as_uri() + "?mode=rw", uri=True,
                         timeout=10, isolation_level=None, check_same_thread=False)
    db.execute("PRAGMA synchronous=FULL")
    return db


def _replay(doc, body):
    """Rebuild accepted content, owners and pre-images. Do not replay rejected work."""
    entry = body.get("event")
    if not isinstance(entry, dict) or entry.get("seq") != len(doc._events) + 1:
        raise JournalError("history sequence is not contiguous")
    kind = entry.get("kind")
    if kind == "yielded":
        if (entry.get("ok") is not False or entry.get("rev") != doc._rev or
                not {"who", "code", "patch", "baseRev", "ids", "staleIds", "foreignIds"} <= entry.keys()):
            raise JournalError("invalid rejection entry")
        doc._events.append(entry)
        return
    if entry.get("ok") is not True or entry.get("rev") != doc._rev + 1:
        raise JournalError("invalid accepted revision")
    if kind == "write":
        # Revalidate the committed result at its original predecessor. The old
        # read set and pending queue were admission inputs, not replay instructions.
        basis = View(doc._source, doc._rev, {})
        result = doc.write(entry["who"], basis, entry["patch"], approval=entry["approval"])
        if not result["ok"]:
            raise JournalError("an accepted edit no longer passes the stored policy")
        for key in ("baseRev", "readIds", "globalReasons"):
            result.pop(key, None)
            if key in entry:
                result[key] = entry[key]
    elif kind == "handover" and len(entry["ids"]) == 1:
        result = doc.handover(entry["who"], entry["ids"][0], entry["to"])
    elif kind == "restore":
        merged = doc._elements.copy()
        for key, value in entry["patch"].items():
            if value is None:
                merged.pop(key, None)
            else:
                merged[key] = value
        order = body.get("order", [])
        if set(order) != merged.keys() or len(order) != len(merged):
            raise JournalError("invalid restore ordering")
        result = doc.restore({key: merged[key] for key in order})
    elif kind == "undo":
        result = doc.undo()
    else:
        raise JournalError("unknown event type")
    if wire(entry) != wire(result):
        raise JournalError("event diverges from deterministic replay")
    doc._events[-1] = entry


class Journal:
    """Share a journal among local sessions. Every call catches up before evaluating."""

    @classmethod
    def create(cls, path, elements, rules=(), owners=None, guard=False, *, infer=False,
               link_fields=(), observations=None, audit_mode="incremental", literal_fields=None):
        if isinstance(link_fields, str):
            raise ValueError("link_fields must be a sequence of names")
        config = dict(elements=elements, rules=list(rules), owners=owners, guard=guard,
                      infer=infer, link_fields=list(link_fields), observations=observations, literal_fields=literal_fields)
        Document(**config, audit_mode=audit_mode)  # Validate before creating any file.
        raw = _encode({"id": uuid4().hex, "config": config})
        header = _chain("SCR-2/JOURNAL/1", raw)
        path = Path(path)
        with path.open("xb"):
            pass
        db = _connect(path)
        try:
            db.execute("BEGIN IMMEDIATE")
            db.execute(f"PRAGMA application_id={APP_ID}")
            db.execute(f"PRAGMA user_version={SCHEMA}")
            db.execute("CREATE TABLE origin(id INTEGER PRIMARY KEY CHECK(id=1),body TEXT,checksum TEXT)")
            db.execute("CREATE TABLE head(id INTEGER PRIMARY KEY CHECK(id=1),seq INTEGER,checksum TEXT)")
            db.execute("CREATE TABLE events(seq INTEGER PRIMARY KEY,body TEXT NOT NULL,checksum TEXT NOT NULL)")
            db.execute("INSERT INTO origin VALUES(1,?,?)", (raw, header))
            db.execute("INSERT INTO head VALUES(1,0,?)", (header,))
            db.commit()
        finally:
            db.close()
        return cls(path, audit_mode=audit_mode)

    def __init__(self, path, *, audit_mode="incremental"):
        self.path = Path(path).resolve(strict=True)
        self._lock, self._identity = RLock(), object()
        self._mode, self._doc, self._origin = audit_mode, None, None
        self._db = _connect(self.path)
        try:
            if (self._db.execute("PRAGMA application_id").fetchone()[0] != APP_ID or
                    self._db.execute("PRAGMA user_version").fetchone()[0] != SCHEMA):
                raise JournalError("expected a compatible SCAR document journal")
            with self._transaction():
                pass
        except BaseException:
            self.close()
            raise

    def close(self):
        with self._lock:
            self._db.close()

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.close()

    def _catch_up(self):
        origin = self._db.execute("SELECT checksum FROM origin WHERE id=1").fetchone()
        head = self._db.execute("SELECT seq,checksum FROM head WHERE id=1").fetchone()
        if not origin or not head or (self._origin is not None and self._origin != origin[0]):
            raise JournalError("missing or replaced journal header")
        if self._doc is None:
            raw = self._db.execute("SELECT body FROM origin WHERE id=1").fetchone()[0]
            if _chain("SCR-2/JOURNAL/1", raw) != origin[0]:
                raise JournalError("original state checksum mismatch")
            self._origin = self._checksum = origin[0]
            self._doc = Document(**json.loads(raw)["config"], audit_mode=self._mode)
            self._doc._source = self._identity
        known = len(self._doc._events)
        if head[0] < known:
            raise JournalError("journal was rewound")
        for seq, raw, checksum in self._db.execute(
                "SELECT seq,body,checksum FROM events WHERE seq>? ORDER BY seq", (known,)):
            if seq != len(self._doc._events) + 1 or _chain(self._checksum, raw) != checksum:
                raise JournalError(f"event integrity failure near {seq}")
            _replay(self._doc, json.loads(raw))
            self._checksum = checksum
        if head != (len(self._doc._events), self._checksum):
            raise JournalError("history does not match the committed head")

    @contextmanager
    def _transaction(self, write=False):
        with self._lock:
            self._db.execute("BEGIN IMMEDIATE" if write else "BEGIN")
            try:
                self._catch_up()
                yield
                self._db.commit()
            except BaseException:
                # No live read observes speculative state. Recover from the committed log.
                self._doc = None
                self._db.rollback()
                raise

    def _call(self, method, *args, write=False, **kwargs):
        with self._transaction(write):
            result = getattr(self._doc, method)(*args, **kwargs)
            if write and result is not None:
                body = {"event": result}
                if method == "restore":
                    body["order"] = list(self._doc._elements)
                raw = _encode(body)
                checksum = _chain(self._checksum, raw)
                seq = result["seq"]
                self._db.execute("INSERT INTO events VALUES(?,?,?)", (seq, raw, checksum))
                self._db.execute("UPDATE head SET seq=?,checksum=? WHERE id=1", (seq, checksum))
                self._checksum = checksum
        return result

    def read(self, ids=None, *, query="", since=None):
        return self._call("read", ids, query=query, since=since)

    @property
    def revision(self):
        with self._transaction():
            return self._doc.revision

    def select(self, fields):
        return self._call("select", fields)

    def preview_fields(self, who, selection, changes, *, reads=(), approval=None, pending=()):
        return self._call("preview_fields", who, selection, changes, reads=reads,
                          approval=approval, pending=pending)

    def write_fields(self, who, selection, changes, *, reads=(), approval=None, pending=()):
        return self._call("write_fields", who, selection, changes, reads=reads, approval=approval,
                          pending=pending, write=True)

    def state(self):
        return self._call("state")

    def events(self):
        return self._call("events")

    def explain(self, rule_id):
        return self._call("explain", rule_id)

    def preview(self, who, basis, patch, *, approval=None, pending=()):
        return self._call("preview", who, basis, patch, approval=approval, pending=pending)

    def write(self, who, basis, patch, *, approval=None, pending=()):
        return self._call("write", who, basis, patch, approval=approval, pending=pending, write=True)

    def handover(self, who, key, to=None):
        return self._call("handover", who, key, to, write=True)

    def undo(self):
        return self._call("undo", write=True)

    def restore(self, elements):
        return self._call("restore", elements, write=True)
