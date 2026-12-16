"""Bounded, resumable context on an immutable logical snapshot."""
from hashlib import sha256
import re
import json
from .audit import wire


def size(text):
    return len(text.encode("utf-8"))


def digest(text):
    return sha256(text.encode("utf-8")).hexdigest()


class View:
    """The host keeps this object. Only a page's serialized payload goes to a model."""

    def __init__(self, source, rev, elements, ids=None, query="", since=None, changed=None, fingerprint=None,
                 previous=None, dependencies=None, *, meta=None, ordered=False):
        self._source, self._rev = source, rev
        self.fingerprint = fingerprint
        self.previous = previous[0] if previous else None
        self._meta = json.loads(wire(meta)) if meta is not None else None
        self._scope = None if ids is None else frozenset(ids)
        if self.scope is not None and (query or since is not None):
            raise ValueError("ranked and delta reads are global")
        if since is not None and (type(since) is not int or not 0 <= since <= rev):
            raise ValueError("invalid checkpoint")
        if since is not None and query:
            raise ValueError("do not filter a change feed")
        terms = sorted(set(query.casefold().split()))
        if previous:
            if self.scope is not None or query or since is not None:
                raise ValueError("file diff must be unfiltered")
            old = previous[1]
            keys = sorted(k for k in old.keys() | elements.keys()
                          if wire(old.get(k)) != wire(elements.get(k)))
        elif self.scope is not None:
            keys = list(dict.fromkeys(ids)) if ordered else sorted(self.scope)
        elif since is not None:
            keys = sorted(k for k, v in changed.items() if v > since)
        else:
            keys = list(elements)
        self._rows = []
        for pos, key in enumerate(keys):
            obj = elements.get(key)
            raw = wire(obj)
            title = str((obj or {}).get("title", key))
            text = (obj or {}).get("text", raw)
            if not isinstance(text, str):
                text = raw
            if previous:
                score = 0
                row = dict(change="removed" if obj is None else "added" if key not in old else "modified",
                           before=digest(wire(old[key])) if key in old else None,
                           after=digest(raw) if obj is not None else None)
            elif terms:
                folded = text.casefold()
                score = sum(4 * (t in title.casefold()) + (t in folded) for t in terms)
                if not score:
                    continue
                offset = min((m.start() for t in terms
                              if (m := re.search(re.escape(t), text, re.I))), default=0)
                start = max(0, offset - 48)
                row = dict(title=title[:96], offset=start, excerpt=text[start:start + 200],
                           chars=len(text), hash=digest(raw))
            elif self.scope is not None:
                score, row = 0, obj
            else:
                score = 0
                row = dict(title=title[:96], chars=len(text), hash=digest(raw))
                if since is not None:
                    row.update(lastRev=changed[key], removed=obj is None)
            self._rows.append((-score, pos, key, wire(row)))
        self.dependencies = dependencies
        if dependencies is not None:
            # Dependencies influence validation without inflating the model payload.
            self._scope = None if dependencies.reasons else dependencies.ids
        self._rows.sort()
        self.kind = ("projectionDiff" if previous else "exact" if self.scope is not None else "changes" if since is not None
                     else "search" if terms else "map")
        self._ties = sum(row[0] == self._rows[0][0] for row in self._rows) if terms else 0
        self._stamp = digest(wire([fingerprint, self.previous, rev, self.kind, query, since, self._meta, self._rows]))

    @property
    def rev(self):
        return self._rev

    @property
    def scope(self):
        return self._scope

    def page(self, budget=2048, cursor=None, measure=size):
        """Budget includes JSON framing, provenance and continuation, even on oversized rows."""
        if type(budget) is not int or budget <= 0:
            raise ValueError("invalid budget")
        index, offset = 0, 0
        if cursor is not None:
            if not isinstance(cursor, (list, tuple)) or len(cursor) != 3:
                raise ValueError("invalid cursor")
            stamp, index, offset = cursor
            if (stamp != self._stamp or type(index) is not int or type(offset) is not int
                    or not 0 <= index < len(self._rows) or not 0 <= offset < len(self._rows[index][3])):
                raise ValueError("stale or invalid cursor")
        rows = []

        def packet(items, i, off=0):
            nxt = [self._stamp, i, off] if i < len(self._rows) else None
            result = dict(rev=self.rev, kind=self.kind, count=len(self._rows), rows=items, next=nxt)
            if self._meta is not None:
                result["meta"] = self._meta.copy()
            if self.kind == "search":
                result["topTies"] = self._ties
            if self.fingerprint:
                result['source'] = self.fingerprint
            if self.previous:
                result['previous'] = self.previous
            return result

        def fits(p):
            return measure(wire(p)) <= budget

        while index < len(self._rows):
            _, _, key, raw = self._rows[index]
            if offset == 0:
                item = {"id": key, "value": json.loads(raw)}
                if fits(packet(rows + [item], index + 1)):
                    rows.append(item)
                    index += 1
                    continue
            if rows:
                break
            # Fragment offsets refer to the canonical JSON string, never UTF-8 byte positions.
            lo, hi, best = offset + 1, len(raw), None
            while lo <= hi:
                stop = (lo + hi) // 2
                frag = dict(id=key, offset=offset, fragment=raw[offset:stop], final=stop == len(raw))
                p = packet([frag], index + 1 if frag["final"] else index, 0 if frag["final"] else stop)
                if fits(p):
                    best, lo = p, stop + 1
                else:
                    hi = stop - 1
            if best is None:
                raise ValueError("budget too small for a framed fragment")
            return best
        result = packet(rows, index)
        if not fits(result):
            raise ValueError("budget too small for envelope")
        return result


def focus(elements, fingerprint, query, budget=2048, cursor=None, measure=size):
    """Only inline an entire best record if its score is unique and it fits."""
    if not query.strip():
        raise ValueError("focus requires a query")
    search = View(None, 0, elements, query=query, fingerprint=fingerprint)
    if cursor is None and search._ties == 1:
        key = search._rows[0][2]
        result = dict(source=fingerprint, kind="focus", rev=0, count=len(search._rows),
                      topTies=1, rows=[dict(id=key, value=elements[key])], next=None)
        if measure(wire(result)) <= budget:
            return result
    return search.page(budget, cursor, measure)
