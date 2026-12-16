"""Explicit, local projection snapshots. Run python -m reference.index --help."""
import argparse
from contextlib import contextmanager
from hashlib import sha256
import json
from pathlib import Path
import re
import sqlite3
import sys

from .audit import wire
from .context import View, digest, size
from .dependencies import Graph
from .files import project_bytes

APP_ID = 0x53434152
SCHEMA = 1
ADAPTER = "projection/3"
_SCHEMA = """
CREATE TABLE state(rev INTEGER, search TEXT);
CREATE TABLE sources(name TEXT PRIMARY KEY, stamp TEXT, profile TEXT, rev INTEGER);
CREATE TABLE records(
    rowid INTEGER PRIMARY KEY, id TEXT UNIQUE, source TEXT, pos INTEGER, body TEXT, folded TEXT, rev INTEGER
);
CREATE INDEX by_source ON records(source, pos);
CREATE INDEX by_rev ON records(rev);
"""


def _name(value):
    if not isinstance(value, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,64}", value):
        raise ValueError("asset names use letters, digits, underscores or hyphens")
    return value


def _hash(path):
    h = sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def _fold(key, obj, body):
    title = str(obj.get("title", key))
    text = obj.get("text", body)
    return (title + "\n" + (text if isinstance(text, str) else body)).casefold()


class Index:
    """One explicit project per SQLite file. No discovery or background file access."""

    def __init__(self, db, *, trigram=True):
        self.path = Path(db).resolve()
        self.db = sqlite3.connect(self.path, isolation_level=None, timeout=8)
        try:
            with self._transaction(write=True):
                app = self.db.execute("PRAGMA application_id").fetchone()[0]
                version = self.db.execute("PRAGMA user_version").fetchone()[0]
                if app == 0 and not version and not self.db.execute("SELECT 1 FROM sqlite_master").fetchone():
                    self._init(trigram)
                elif (app, version) != (APP_ID, SCHEMA):
                    raise ValueError("expected a compatible SCAR database")
                self.engine = self.db.execute("SELECT search FROM state").fetchone()[0]
        except Exception:
            self.close()
            raise

    def _init(self, trigram):
        for stmt in _SCHEMA.split(";"):
            if stmt.strip():
                self.db.execute(stmt)
        engine = "scan"
        if trigram:
            try:
                self.db.execute("CREATE VIRTUAL TABLE grams USING fts5(folded, tokenize='trigram case_sensitive 1')")
                engine = "trigram"
            except sqlite3.OperationalError as exc:
                if "tokenizer" not in str(exc) and "no such module" not in str(exc):
                    raise
        self.db.execute("INSERT INTO state VALUES(0,?)", (engine,))
        self.db.execute(f"PRAGMA application_id={APP_ID}")
        self.db.execute(f"PRAGMA user_version={SCHEMA}")

    @contextmanager
    def _transaction(self, write=False, *, preview=False):
        self.db.execute("BEGIN IMMEDIATE" if write else "BEGIN")
        try:
            yield
            if preview:
                self.db.rollback()
            else:
                self.db.commit()
        except BaseException:
            self.db.rollback()
            raise

    def close(self):
        self.db.close()

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.close()

    def _version(self):
        rev = self.db.execute("SELECT rev FROM state").fetchone()[0]
        files = self.db.execute("SELECT name,stamp,profile FROM sources ORDER BY name").fetchall()
        return rev, digest(wire([rev, files]))

    def _record(self, name, key, pos, obj, rev):
        existing = self.db.execute("SELECT rowid,body,pos FROM records WHERE id=?", (key,)).fetchone()
        body = wire(obj) if obj is not None else None
        if existing and existing[1:] == (body, pos):
            return 0
        if self.engine == "trigram" and existing and existing[1] is not None:
            self.db.execute("DELETE FROM grams WHERE rowid=?", (existing[0],))
        folded = _fold(key, obj, body) if obj is not None else None
        self.db.execute("""INSERT INTO records(id,source,pos,body,folded,rev) VALUES(?,?,?,?,?,?)
                         ON CONFLICT(id) DO UPDATE SET body=excluded.body,folded=excluded.folded,
                         pos=excluded.pos,rev=excluded.rev""", (key, name, pos, body, folded, rev))
        if self.engine == "trigram" and body is not None:
            self.db.execute("INSERT INTO grams(rowid,folded) SELECT rowid,folded FROM records WHERE id=?", (key,))
        return 1

    def sync(self, files, *, drop=(), selections=None):
        """Hash every supplied file. Reproject changed sources. Apply a single atomic delta."""
        with self._transaction(write=True):
            return self._sync(files, drop=drop, selections=selections)

    def _sync(self, files, *, drop=(), selections=None):
        drop, selections = set(drop), selections or {}
        if drop.intersection(files) or selections.keys() - files.keys():
            raise ValueError("conflicting sources or selection without source")
        for name in set(files) | drop:
            _name(name)
        parsed, reused, removed, writes = [], [], [], 0
        rev, _ = self._version()
        new = rev + 1
        for name in sorted(set(files) | drop):
            existing = self.db.execute("SELECT stamp,profile FROM sources WHERE name=?", (name,)).fetchone()
            if name in drop:
                if not existing or existing[0] is None:
                    raise ValueError("unknown active source: " + name)
                rows, stamp, profile = {}, None, None
                removed.append(name)
            else:
                path = Path(files[name]).resolve(strict=True)
                if not path.is_file() or path.samefile(self.path):
                    raise ValueError("expected a regular input file distinct from the database")
                ext, selection = path.suffix.lower(), selections.get(name)
                profile = wire([ADAPTER, ext, selection])
                stamp = _hash(path)
                if selection is not None and not isinstance(selection, dict):
                    raise ValueError("expected an object describing the region")
                if existing == (stamp, profile):
                    reused.append(name)
                    continue
                raw = path.read_bytes()
                if sha256(raw).hexdigest() != stamp:
                    raise ValueError("input changed during refresh")
                rows = project_bytes(ext, raw)
                if selection is not None:
                    from .region import inspect_region
                    rows["@region"] = inspect_region(raw, ext, **selection)
                parsed.append(name)
            old = {r[0] for r in self.db.execute(
                "SELECT id FROM records WHERE source=? AND body IS NOT NULL", (name,))}
            for pos, (locator, obj) in enumerate(rows.items()):
                key = name + "#" + locator
                old.discard(key)
                writes += self._record(name, key, pos, obj, new)
            for key in sorted(old):
                writes += self._record(name, key, -1, None, new)
            self.db.execute("INSERT OR REPLACE INTO sources VALUES(?,?,?,?)", (name, stamp, profile, new))
        if parsed or removed:
            self.db.execute("UPDATE state SET rev=?", (new,))
        rev, stamp = self._version()
        return dict(rev=rev, source=stamp, parsed=parsed, reused=reused, removed=removed,
                    recordsWritten=writes, engine=self.engine)

    def _match(self, query):
        terms = sorted(set(query.casefold().split()))
        if not terms:
            return "1", []
        if len(terms) > 64 or any("\0" in term for term in terms):
            raise ValueError("invalid search or too many terms")
        if self.engine == "trigram" and all(len(t) >= 3 for t in terms):
            match = " OR ".join('"' + t.replace('"', '""') + '"' for t in terms)
            return "rowid IN (SELECT rowid FROM grams WHERE grams MATCH ?)", [match]
        return " OR ".join(["instr(folded,?)>0"] * len(terms)), terms

    def _catalog(self):
        return {n + "#@source": {"sha256": h, "profile": json.loads(p), "lastRev": r}
                for n, h, p, r in self.db.execute(
                    "SELECT name,stamp,profile,rev FROM sources WHERE stamp IS NOT NULL ORDER BY name")}

    def _elements(self, query="", ids=None):
        where, args = self._match(query)
        if ids is not None:
            result = {key: json.loads(body) for key in set(ids)
                      for body, in self.db.execute("SELECT body FROM records WHERE id=? AND body IS NOT NULL", (key,))}
            if any(key.endswith("#@source") for key in ids):
                result.update((k, v) for k, v in self._catalog().items() if k in ids)
            return result
        sql = f"SELECT id,body FROM records WHERE body IS NOT NULL AND ({where}) ORDER BY source,pos"
        return {key: json.loads(body) for key, body in self.db.execute(sql, args)}

    def _changes(self, since):
        # Source markers also cover projection-invisible edits and removed sources.
        changes = {n + "#@source": ({"sha256": h} if h is not None else None, r)
                   for n, h, r in self.db.execute("SELECT name,stamp,rev FROM sources WHERE rev>?", (since,))}
        for key, body, rev in self.db.execute("SELECT id,body,rev FROM records WHERE rev>?", (since,)):
            changes[key] = (json.loads(body) if body is not None else None, rev)
        return changes

    def view(self, *, query="", ids=None, since=None, expect=None, catalog=False):
        if sum((bool(query), ids is not None, since is not None, catalog)) > 1:
            raise ValueError("select exactly one read mode")
        with self._transaction():
            rev, stamp = self._version()
            if expect is not None and expect != stamp:
                raise ValueError("index changed, refresh the read")
            if since is not None:
                changes = self._changes(since)
                return View(None, rev, {k: x for k, (x, _) in changes.items() if x is not None},
                            since=since, changed={k: r for k, (_, r) in changes.items()}, fingerprint=stamp)
            if catalog:
                data = self._catalog()
                return View(None, rev, data, ids=list(data), fingerprint=stamp)
            data = self._elements(query, ids)
            return View(None, rev, data, ids=ids, query=query, fingerprint=stamp)

    def scope(self, ids, *, downstream=False, expect=None, link_fields=(), literal_fields=None):
        with self._transaction():
            rev, stamp = self._version()
            if expect is not None and stamp != expect:
                raise ValueError("stale project fingerprint")
            data, catalog = self._elements(), self._catalog()
            graph = Graph({**data, **catalog}, namespaced=True, link_fields=link_fields,
                          literal_fields=literal_fields)
            for key in data:
                source = key.partition("#")[0] + "#@source"
                if catalog[source]["profile"][1] in (".py", ".ts", ".js"):
                    graph.errors.setdefault(key, set()).add("code requires host analysis")
            scope = graph.closure(ids, downstream=downstream)
            return dict(rev=rev, source=stamp, **scope.describe())


def _options(parser, *, pageable=True):
    parser.add_argument("--budget", type=int, default=2048, help="Maximum serialized bytes or named tokens")
    parser.add_argument("--encoding", help="Optional tiktoken encoding")
    parser.add_argument("--expect", help="Project fingerprint from a previous read")
    if pageable:
        parser.add_argument("--cursor", type=json.loads)


def run(args):
    if args.action == "sync":
        files, selections = dict(args.add), dict(args.region)
        if not files and not args.drop:
            raise ValueError("supply --add or --drop")
        if len(files) != len(args.add) or len(selections) != len(args.region):
            raise ValueError("duplicate alias")
        with Index(args.database) as index:
            return index.sync(files, drop=args.drop, selections={k: json.loads(v) for k, v in selections.items()})
    if not Path(args.database).is_file():
        raise ValueError("sync the database first")
    measure = size
    if args.encoding:
        import tiktoken
        enc = tiktoken.get_encoding(args.encoding)
        measure = lambda text: len(enc.encode_ordinary(text))
    with Index(args.database) as index:
        if args.action == "scope":
            if args.literal_field and not args.strict:
                raise ValueError("--literal-field requires --strict")
            scope = index.scope(args.ids, downstream=args.impact, expect=args.expect, link_fields=args.link_field,
                                literal_fields=args.literal_field if args.strict else None)
            # Scope is a set: never silently return just a subset of it.
            if measure(wire(scope)) > args.budget:
                raise ValueError("scope too large, increase budget or use the host API")
            return scope
        if args.ids and not args.expect:
            raise ValueError("exact indexed reads require --expect from a prior page")
        view = index.view(query=args.query, ids=args.ids, since=args.since,
                          expect=args.expect, catalog=args.catalog)
        return view.page(args.budget, args.cursor, measure)


def main():
    p = argparse.ArgumentParser(description="SCAR explicit project index")
    p.add_argument("database")
    cmds = p.add_subparsers(dest="action", required=True)
    sync = cmds.add_parser("sync", help="Add or refresh only the named inputs")
    sync.add_argument("--add", action="append", nargs=2, default=[], metavar=("NAME", "FILE"))
    sync.add_argument("--region", action="append", nargs=2, default=[], metavar=("NAME", "JSON"))
    sync.add_argument("--drop", action="append", default=[], metavar="NAME")
    read = cmds.add_parser("read")
    _options(read)
    modes = read.add_mutually_exclusive_group()
    modes.add_argument("--query", default="")
    modes.add_argument("--id", action="append", dest="ids")
    modes.add_argument("--since", type=int)
    modes.add_argument("--catalog", action="store_true")
    scope = cmds.add_parser("scope")
    _options(scope, pageable=False)
    scope.add_argument("--link-field", action="append", default=[])
    scope.add_argument("--strict", action="store_true", help="unclassified names force a global basis")
    scope.add_argument("--literal-field", action="append", default=[])
    scope.add_argument("ids", nargs="+")
    scope.add_argument("--impact", action="store_true")
    args = p.parse_args()
    try:
        result = run(args)
    except (ValueError, TypeError, OSError, sqlite3.Error) as exc:
        p.error(str(exc))
    sys.stdout.buffer.write(wire(result).encode("utf-8"))


if __name__ == "__main__":
    main()
