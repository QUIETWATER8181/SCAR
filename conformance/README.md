# SCR-2 examples and checks

[Draft](../spec/SCR-2.md) · [Earlier SCR-1 plan](SCR-1.md) · [JSON vectors](cases/transitions.json)

Run `python -m unittest discover -s tests -v` from the repository root. The first-party checks cover the reference profile. They are not independent certification. Additional adapters have optional integration tests that report skips when dependencies are absent.

## Sequence conventions

Each vector provides a name, a given document and an ordered list of steps. Start at revision zero, with an empty undo stack and empty event history. The input may name owners, immutable rules and a boolean guard. Each vector has its own document.

- A read names a saved basis. An array of IDs selects a scoped read and null selects global scope.
- A write references a saved basis, a patch, and optional host inputs. The default writer is agent:a. An approval string represents a human decision already verified by the host for this invocation only.
- Handover specifies the current owner, target ID and recipient or null. Undo and restore are host operations.
- Compare every field named in expect exactly, including array order. Unknown expectation fields fail. Omitted fields are outside that assertion. Fields on the response are direct event fields. The runner also exposes post-step elements, owners, checks by code and ordered effectKinds. Every evaluated operation must match the last event and its revision must match the stored revision.

[Protocol tests](../tests/test_protocol.py) also exercise concurrent calls, missing vs null, exact-page reassembly, stale cursors, query ties, deletion and re-creation. [File tests](../tests/test_files.py) use temporary synthetic files. The spec, vectors and test code should change together. Report disagreements with the smallest input that demonstrates the divergence.

## Optional profiles

[Incremental tests](../tests/test_incremental.py) cover refresh, search parity, rollback, tombstones, alias isolation and source markers. [Dependency tests](../tests/test_inference.py) include transitive and cyclic links, static workbook ranges, global fallbacks and the unregistered-key counterexample. [Region tests](../tests/test_regions.py) exercise crop coordinates, OCR indexing, PDF rendering, video seeking and audio windows. Run [the controlled experiment](../reference/experiment.py) to separate policy choices from caching speed.

## Cross-runtime checks

The suite now contains 30 fixed histories. Compare 54 transitions plus generated histories with `python tools/compare_runtimes.py`. [The independent JavaScript profile](../portable/README.md) rejects unsupported features. The Python-only extensions have their own tests.

For reproducible randomized evaluation run `python -m reference.verify --seed 412 --seeds 20 --steps 1250`. Each seed runs with the optional guard off and on. The harness compares admissions, observations, previews, events, undo state after use, and full materialized states. It compares implementations of the same policy. Test separately whether the policy represents a user's intent.

[Review cases](../tests/test_review.py), [field edits](../tests/test_fields.py), [agent messages](../tests/test_agent.py), [journal recovery](../tests/test_journal.py) and [cross-file refreshes](../tests/test_linked.py) are additional implementation tests. The crash test terminates only a newly created child process operating on a temporary journal.
