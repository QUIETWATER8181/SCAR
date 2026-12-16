"""Run a complete local index and dependency example against temporary files."""
from pathlib import Path
import tempfile
from .audit import wire
from .core import Document
from .index import Index


def main():
    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory)
        sheet = root / "table.csv"
        scene = root / "scene.json"
        scene.write_bytes(wire({"label": {"$ref": "prices#row:2"}}).encode())
        sheet.write_bytes(b"sku,price\nSKU007,60\nSKU008,70\n")
        with Index(root / "demo.scar.db") as idx:
            paths = dict(design=scene, prices=sheet)
            first = idx.sync(paths)
            print("Initial build", wire(first))
            print("Repeated sync", wire(idx.sync(paths)))
            print("Across files", wire(idx.view(query="SKU007").page()))
            label = "design#key:label"
            deps = idx.scope([label], expect=first["source"])
            print("Inputs", wire(deps))
            page = idx.view(ids=deps["ids"], expect=deps["source"]).page()
            print("Exact values", wire(page))
            sheet.write_bytes(b"sku,price\nSKU007,63\nSKU008,70\n")
            print("Refresh", wire(idx.sync(paths)))
            print("Change feed", wire(idx.view(since=first["rev"]).page()))
            print("Potential impact", wire(idx.scope(["prices#row:2"], downstream=True)))

    # Independent in-memory document. No file is modified by Document.write.
    d = Document({"price": {"v": 60}, "label": {"sourceId": "price", "text": "60"}}, infer=True)
    basis = d.read(["label"])
    d.write("user:author", d.read(["price"]), {"price": {"v": 63}})
    print("Stale computation", wire(d.write("agent:a", basis, {"label": {"sourceId": "price", "text": "$60"}})))


if __name__ == "__main__":
    main()
