"""Unified command line for the optional wheel and standalone Python archive."""
import argparse
from importlib import import_module
import sys

from . import __version__


_COMMANDS = {
    "read": ("__main__", "read a bounded map, search result, projection or diff"),
    "index": ("index", "refresh and inspect a local multi-file index"),
    "region": ("region", "read a page, pixel box, video frame or audio interval"),
    "schema": ("schema", "inspect likely undeclared references and field roles"),
    "review": ("review", "audit a document, timeline or SubRip file and preview changes"),
    "linked": ("linked", "validate cross-file relations before updating an index"),
    "agent": ("agent", "serve a fixed file as a read-only JSON Lines tool"),
    "demo": ("demo", "run an in-memory transition example"),
    "project-demo": ("project_demo", "try an index backed by synthetic inputs in a temporary directory"),
    "verify": ("verify", "compare incremental and full audits"),
}


def main():
    title = sys.argv[0]
    descriptions = "\n".join(f"  {k:14} {v[1]}" for k, v in _COMMANDS.items())
    parser = argparse.ArgumentParser(description="SCAR · local document tools",
                                     epilog=descriptions, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--version", action="version", version="SCAR " + __version__)
    parser.add_argument("command", choices=list(_COMMANDS), metavar="COMMAND")
    if len(sys.argv) == 1:
        parser.print_help()
        return
    command = parser.parse_args(sys.argv[1:2]).command
    module = import_module("." + _COMMANDS[command][0], package=__package__)
    args, sys.argv = sys.argv, [f"{title} {command}", *sys.argv[2:]]
    try:
        if command in ("demo", "project-demo"):
            argparse.ArgumentParser(description=_COMMANDS[command][1]).parse_args()
        module.main()
    except (ImportError, OSError, ValueError) as exc:
        parser.error(str(exc))
    finally:
        sys.argv = args


if __name__ == "__main__":
    main()
