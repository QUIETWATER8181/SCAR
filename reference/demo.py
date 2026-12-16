"""Run from the repository root with python -m reference.demo."""
from .audit import wire
from .core import Document


def main():
    d = Document({"cut": {"at": 12}, "title": {"start": 5, "end": 12}, "note": {"v": 0}},
                 rules=[dict(id="end-title", mode="ended", item="title", boundary="cut", severity="error")],
                 guard=True)
    local = d.read(["cut", "title"])
    ranked = d.read(query="end")
    print("Read", wire(local.page()))
    d.write("user:editor", d.read(["note"]), {"note": {"v": 1}})
    print("Search depended on the whole document", wire(d.write("agent:a", ranked, {"cut": {"at": 14}})))
    print("Scoped read still valid, but an earlier cut breaks a rule",
          wire(d.write("agent:a", local, {"cut": {"at": 10}})))
    print("Repair both in one proposal", wire(d.write("agent:a", local, {
        "cut": {"at": 10}, "title": {"start": 5, "end": 10}})))
    print("Changed since read", wire(d.read(since=local.rev).page()))


if __name__ == "__main__":
    main()
