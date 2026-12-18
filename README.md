# SCAR · State Convergence and Residue

[中文说明](README.zh-CN.md) · [Specification](spec/SCR-2.md) · [Examples](examples/) · [Measurements](BENCHMARK.md) · [Apache-2.0](LICENSE) · [Operator learning experiments](research/)

An agent editing a project needs to know **what to read, when a proposal has gone stale, and what the edit would break**. SCAR provides a local reference implementation for those decisions.

For example, moving a cut can leave a caption and sound playing too long while resetting the next shot's motion. None of those three objects has to change for the proposal to create a problem. SCAR compares the proposed state with the current state before accepting the edit.

## Try the example

Open [the offline lab](demo/scar-lab.html) locally, or run the following from a checkout with Python 3.10+. The core requires only the standard library.

```sh
python -m reference.review examples/timeline.json --changes examples/shorten.json --verify
python -m reference.review examples/captions.srt --cuts examples/cuts.json
python -m reference.project_demo
```

The first proposal shortens a 120-frame shot to 100 frames. It triggers four of eight rules and introduces three findings. The response includes a five-object alternative with the requested cut preserved. The alternative has been checked against all eight rules. No input file is edited.

**Distribution options.** If you have the release bundle, run `python scar.pyz --help` and use commands such as `python scar.pyz review examples/timeline.json --changes examples/shorten.json`. For a Python integration, install the local wheel or use `python -m pip install .` from a checkout. Import from `scar_local` in the installed package, or `reference` in a source tree. JavaScript users can import the [standalone ES module](portable/README.md).

## Keep large inputs in the host

```python
from scar_local import Document

project = Document({
    "price": {"value": 60},
    "label": {"sourceId": "price", "style": {"x": 12}, "text": "60"},
}, infer=True)
selection = project.select({"x": {"id": "label", "path": ["style", "x"]}})
print(selection.page())  # Only the requested field goes to the agent.
project.write("user:editor", project.read(["price"]), {"price": {"value": 63}})
result = project.preview_fields("agent:layout", selection, {"x": {"set": 40}})
assert result["code"] == "STALE_REV" and result["staleIds"] == ["price"]
```

This example assumes the label depends on the price. Choosing a field bounds the payload. Validation still covers the element and its declared dependencies. A namespaced reference, indexed lookup or incoming approval is not permission to bypass the host. Missing or unrecognized inputs can make a scoped check unsafe. Use a global basis whenever the relevant dependencies are unknown. With inference enabled, supply `literal_fields` to make unclassified field names trigger a global check. See the [coverage profile](spec/SCR-2-incremental.md#9-field-coverage).

## What is implemented

| Task | Entry point | Behavior |
|---|---|---|
| Locate and read | `python -m reference FILE` | Map, search, one-record focus, exact reads, bounded continuation and projection diffs |
| Inspect a local region | `python -m reference.region` | Image box, selected PDF page, video frame or audio activity window |
| Keep a project index | `python -m reference.index` | SQLite snapshots, source fingerprints, incremental refresh, search, change feed and dependency scope |
| Check the reference schema | `python -m reference.schema` | Inventory unclassified fields and possible ID references without printing values |
| Review a proposal | `python -m reference.review` | Generic documents, ordered timelines and SubRip timing changes |
| Check multiple files | `python -m reference.linked` | Compare named fields across formats before confirming a new index snapshot |
| Connect an agent | `python -m reference.agent` | [Read-only JSON Lines](spec/agent-interface.md) on a host-selected input |
| Host logical writes | `Document` or `Journal` | Version checks, explicit ownership, retained rejected work, observation deltas and exact content undo |
| Test behavior | `python -m reference.verify` | Deterministic differential checks and replayable workload sizes |

For a full demonstration with no model or external service, follow the [local walkthrough](examples/README.md).

## Read coverage

| Files | Addressable data | Limits and optional dependency |
|---|---|---|
| Markdown, plain text, source and subtitle text | Heading and line blocks | UTF-8. Dedicated timing review accepts numbered SubRip files. |
| JSON | Root entries and named arrays of objects with unique IDs | Host selection can read nested fields inside a projected row. |
| CSV, TSV, ZIP | Rows or member directory | No archive extraction. |
| DOCX | Paragraphs, table rows | python-docx. No general rendering. |
| PPTX | Slide shapes, geometry, text, tables | python-pptx. No embedded group traversal. |
| XLSX | Nonempty rows, formula strings, static dependency ranges | openpyxl. No formula recalculation. |
| PDF | Page text and renderable selected pages | pypdf for text, pypdfium2 and Pillow for selected pixels. |
| PNG, JPEG, GIF, WebP, BMP | First-frame regions, colors, pixel digests and optional OCR | Pillow. No general scene recognition. |
| PCM WAV | One-second windows and 16-bit peaks | Signal measurements only. |
| Audio and video containers | Stream metadata, selected video frames, audio activity | Local ffprobe and FFmpeg, limited to supported formats and seekable inputs. No transcription. |
| Other files | Extension, byte count, fingerprint | Opaque. |

Install only the needed optional packages using [the dependency list](requirements-optional.txt). Local OCR is opt-in. Byte budgets cover the complete serialized response. A named tiktoken encoding can enforce a token budget instead. Its first vocabulary download can require network access. An index avoids repeated parsing on unchanged inputs. Refresh still hashes supplied files and reparses a changed file in full.

## Trust and guarantees

This is a review draft and a reference implementation. Hosts must authenticate users, verify each approval, identify stable entities, track all influencing reads, resolve pending edits and contain untrusted inputs. Keep indexes and journals private. They can retain sensitive content including rejected patches. Run file decoders in an appropriate trusted or isolated environment.

The journal serializes one logical document locally. Project index commits affect the index alone. Neither module provides a distributed merge service or native file editor. The boundary guard only covers declared observations. A clean check cannot establish semantic correctness outside the policy. The [measurement notes](BENCHMARK.md) include counterexamples to automatic inference and cases where compact reads cost more.

## Contracts and tests

- [SCR-2](spec/SCR-2.md) defines the core. [Earlier optional profiles](spec/SCR-2-profiles.md) describe file indexing, links and region reads. [Incremental profiles](spec/SCR-2-incremental.md) define field selection, derived observations, previews, timelines, linked reviews and persistence. [SCR-1](spec/SCR-1.md) is the historical draft.
- [Conformance cases](conformance/README.md) include 30 portable histories. The JavaScript implementation covers the explicit-dependency subset. Run `node portable/check.mjs` or `python tools/compare_runtimes.py` to compare runtimes.
- Run `python -m unittest discover -s tests -v`. Optional adapters may skip when dependencies are absent. Run `python tools/build_lab.py --check` to verify the offline lab against the engine.
- Build a local archive with `python tools/package.py .tmp/release --wheel`. Validate it with `python tools/check_release.py .tmp/release`. The wheel build uses the installed pip, setuptools and wheel packages.

[Why SCAR](essay/why-scar.md) · [How to contribute](CONTRIBUTING.md) · [Changes](CHANGELOG.md)
