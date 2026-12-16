"""python -m reference FILE [--query WORDS | --id ID ...] [--budget BYTES]"""
import argparse
import json
import sys
from .audit import wire
from .context import View, size, focus
from .files import project


def main():
    p = argparse.ArgumentParser(description="Read a bounded, source-bound SCAR context page")
    p.add_argument("path")
    mode = p.add_mutually_exclusive_group()
    mode.add_argument("--against", help="Compare projections to an earlier local file")
    mode.add_argument("--focus", help="Inline the best record only if untied and within budget")
    mode.add_argument("--query", default="")
    mode.add_argument("--id", action="append", dest="ids")
    p.add_argument("--budget", type=int, default=2048)
    p.add_argument("--encoding", help="Optional tiktoken encoding. Budget counts tokens instead of bytes.")
    p.add_argument("--expect", help="Required raw SHA-256 on follow-up exact reads")
    p.add_argument("--cursor", type=json.loads, help="JSON value of next from the previous response")
    args = p.parse_args()
    stamp, rows = project(args.path)
    if args.expect is not None and stamp != args.expect:
        p.error("source has changed, refresh the map")
    if args.ids and not args.expect:
        p.error("pass --expect with the source fingerprint from map or search")
    measure = size
    if args.encoding:
        import tiktoken
        encoding = tiktoken.get_encoding(args.encoding)
        measure = lambda text: len(encoding.encode_ordinary(text))
    if args.focus is not None:
        result = focus(rows, stamp, args.focus, args.budget, args.cursor, measure)
    else:
        previous = project(args.against) if args.against else None
        view = View(None, 0, rows, ids=args.ids, query=args.query, fingerprint=stamp, previous=previous)
        result = view.page(args.budget, args.cursor, measure)
    sys.stdout.buffer.write(wire(result).encode("utf-8"))


if __name__ == "__main__":
    main()
