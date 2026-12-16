"""Targeted retrieval cost including search, all exact pages and minimal request arguments."""
import tempfile
from pathlib import Path

from .audit import wire
from .context import View, size, focus
from .files import project


def trial(path, query, needle, measure):
    stamp, rows = project(path)
    # Text formats only. Use decoded source as baseline, without message framing.
    baseline = path.read_text(encoding="utf8")
    search = View(None, 0, rows, query=query, fingerprint=stamp)
    page = search.page(1024)
    messages = [wire({"query": query, "budget": 1024}), wire(page)]
    top = page["rows"][0]["id"] if page["rows"] else None
    found = False
    if top is not None:
        exact = View(None, 0, rows, ids=[top], fingerprint=stamp)
        cursor = None
        payload = ""
        while True:
            request = {"id": top, "expect": stamp, "budget": 2048}
            if cursor:
                request["cursor"] = cursor
            page = exact.page(2048, cursor)
            messages.extend([wire(request), wire(page)])
            item = page["rows"][0]
            payload += item["fragment"] if "fragment" in item else wire(item["value"])
            cursor = page["next"]
            if not cursor:
                break
        found = needle in payload
    fast = focus(rows, stamp, query, 2048)
    fast_cost = "-"
    if fast["kind"] == "focus":
        assert needle in wire(fast["rows"][0]["value"])
        fast_cost = str(measure(wire({"focus": query, "budget": 2048})) + measure(wire(fast)))
    print(f"{path.name:12} {query:15} {str(found):5} {size(baseline):7} {sum(map(size,messages)):7}"
          f" {measure(baseline):7} {sum(map(measure,messages)):7} {fast_cost:>6} {top}")
    return found


def main():
    import tiktoken
    enc = tiktoken.get_encoding("o200k_base")
    count = lambda s: len(enc.encode_ordinary(s))
    print("file         query           hit     fullB  routeB   fullT  routeT focusT top")
    spec = Path(__file__).resolve().parents[1] / "spec/SCR-1.md"
    def check(path, query, target, expected=True):
        if trial(path, query, target, count) != expected:
            raise AssertionError(f"unexpected retrieval outcome for {query}")

    check(spec, "foreignIds", "INVALID_BASE")
    with tempfile.TemporaryDirectory() as folder:
        folder = Path(folder)
        for n in (1, 400):
            p = folder / f"{n}.csv"
            p.write_bytes("".join(f"记录{i:04},设备{i:04},库存={1000+i}\n" for i in range(n)).encode())
            check(p, f"设备{n-1:04}", f"库存={999+n}")
        # An ambiguous query retrieves the wrong row. Do not claim a saving here.
        check(p, "库存", "库存=1399", False)
        p = folder / "layers.json"
        p.write_bytes(wire({"layers": [{"id": f"layer-{i:04}", "text": f"段落{i}", "end": i + 1}
                                       for i in range(300)]}).encode())
        check(p, "layer-0226", "段落226")


if __name__ == "__main__":
    main()
