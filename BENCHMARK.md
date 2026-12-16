# Context cost experiment

Run `python -m reference.benchmark` from the repository root with tiktoken. Observed locally with Python 3.12 and tiktoken 0.14.0, o200k_base, ordinary encoding. No inference call. [Source](reference/benchmark.py).

The baseline sends the complete decoded text once. Search + read counts one 1,024-byte search page, selection of the first result, every 2,048-byte exact page, and compact JSON request arguments including fingerprint and cursors. Focus counts a single 2,048-byte request and response if the highest-ranked row is unique and entirely fits. All counts exclude tool schemas, path, chat framing, reasoning and output. These are input-cost measurements, not bill estimates or quality scores.

| Source and query | Full tokens | Search + read tokens | Focus tokens | Verification |
|---|---:|---:|---:|---|
| SCR-1.md, foreignIds | 7,442 | 1,358 | fallback | Retrieved §7.2 containing INVALID_BASE |
| 1-row CSV, 设备0000 | 13 | 301 | 103 | Correct, both retrieval paths cost more |
| 400-row CSV, 设备0399 | 5,200 | 307 | 106 | Exact row contained 库存=1399 |
| Same CSV, 库存 | 5,200 | 518 | fallback | **Wrong first result**. All rows tie, refine the query |
| 300-layer JSON, layer-0226 | 5,105 | 349 | 126 | Exact element contained 段落226 |

The last four inputs are synthetic. The experiment verifies a target substring in the selected projection. It does not measure comprehension. A fallback still costs a search response. Where focus declines to inline a result, no successful one-call cost is claimed. Hashes, line endings and tokenizer versions can shift counts. The reference normalizes line endings only for the text baseline.

Use a direct read for tiny files. Use focus for a known distinctive identifier. Treat broad questions, totals and exhaustive reviews as broader tasks. Search can miss dependencies and a top match can be wrong. Model tokens, local parsing time and binary media processing costs must be measured separately.

## Does hashing alone suffice?

Run `python -m reference.experiment`. In this controlled comparison, each content-hash check compares values from read time with values immediately before submission. The target check hashes only proposed targets. The whole-document check hashes all content without authority metadata. The declared check hashes the complete, correct dependency set supplied by the experiment designer, including targets. All three only check freshness. The reference column additionally applies an ownership revision fence and an error-level boundary guard. These are policy choices, not inherent limitations of hash functions.

| Scenario | Target hash | Whole content | Declared hashes | Inferred links + guard | Expected under this policy |
|---|---|---|---|---|---|
| No intervening change | Allow | Allow | Allow | Allow | Allow |
| Target changed | Stop | Stop | Stop | Stop | Stop |
| Only an unrelated note changed | Allow | Stop | Allow | Allow | Allow |
| Upstream price changed | Allow | Stop | Stop | Stop | Stop |
| Price changed and reverted | Allow | Allow | Allow | Stop | Stop |
| Cut moves and creates an overrun | Allow | Allow | Allow | Stop | Stop |
| Cut and end move together | Allow | Allow | Allow | Allow | Allow |
| Ownership released after read | Allow | Allow | Allow | Stop | Stop |
| Undeclared custom link | Allow | Stop | Stop | **Allow in error** | Stop |

The last row deliberately violates the host's assumption that the reference schema is complete. Registering `privateField` in `link_fields` changes the verdict to STALE_REV. A full, correctly declared hash set already works for simple value freshness. For a pure calculation, accepting a reverted input may be desirable. SCR-2 chooses to fence intervening edits and ownership changes. A cache could hash versions and policy metadata too. Computing the dependency closure, choosing what history matters and evaluating a candidate are the additional work. These nine examples test behavior and give no population-wide accuracy estimate.

## Incremental project experiment

Local Python 3.12, SQLite 3.53.1 with trigram FTS5. The synthetic inputs are a 5,000-row CSV and a one-record JSON file referring to a row. The script compares the same query and asserts identical result rows. Timings below are one local run in milliseconds. File-system cache, SQLite build and hardware affect them.

| Operation | ms | Protocol-level record writes |
|---|---:|---:|
| Initial index population, one run | 409.21 | 5,001 |
| Refresh unchanged files, median of five | 4.60 | 0 |
| Reproject and search without an index, median of five | 32.35 | 0 |
| Query the open local index, median of five | 1.04 | 0 |
| Refresh after changing one CSV row, one run | 74.47 | 1 |

Indexed search does not check live files. The separate refresh includes hashing. Refreshing a changed CSV reparses that entire file and can cost more than a single direct search. Initial population excludes database creation. Command startup, OCR, dependency analysis and model calls are outside the timing loop. The write counter refers to changed projected records, excluding the source catalog, inverted index entries and physical storage pages. Repeated queries against a stable snapshot are the intended use.

## 0.4 · Depth of validation

### Incremental equivalence

Workloads use Python 3.12.16 on a local Windows machine. The source of the test is [verify.py](reference/verify.py). The comparison evaluates the same policy both ways. Full evaluation does not use the incremental rule-selection index. Both paths share the underlying rule semantics.

```sh
python -m reference.verify --seed 412 --seeds 20 --steps 1250
python tools/compare_runtimes.py --seeds 100 --steps 100
```

- Twenty seeds, two guard settings and 1,250 steps each gave 50,000 state-machine steps. There were 39,276 write attempts, 13,056 accepted writes, 2,288 boundary rejections, 3,400 handovers, 2,988 restores, 4,334 successful undos and two empty undos. Other rejections include stale reads, busy targets, ownership, approval and no-op checks.
- Incremental and full decisions, materialized states and event traces agreed. Among proposals that reached the rule evaluator, 27,819 rule evaluations were needed instead of 184,128 (84.9% fewer). This counter excludes undo and restore, graph construction, verification-only full passes, and pre-audit rejections.
- Python and the separate JavaScript evaluator agreed on 30 shared vectors (54 transitions) plus 10,000 generated transitions in the common explicit-input profile. Generated tests cover a synthetic subset of portable values. This does not certify arbitrary adapters.
- The undo test independently compares a full-snapshot stack with sparse pre-images across six deterministic sequences of 300 operations followed by drains. The journal tests include simultaneous sessions, an injected storage error, history corruption, and terminating a temporary child between event insertion and transaction commit. These exercises do not cover power loss, all filesystems or hostile modification.

### Warm point-edit timings

Each run starts with N independent item/cut pairs. The benchmark alternates one cut between frame 8 and frame 9. It times the scoped read and write, skips the first iteration and takes the median of 11. Example command: `python -m reference.verify --steps 0 --benchmark 5000 --runs 11`.

| Independent rules | Full recomputation (ms) | Incremental (ms) | Rules selected |
|---:|---:|---:|---:|
| 100 | 2.9686 | 0.1729 | 1 |
| 1,000 | 28.6703 | 0.1703 | 1 |
| 5,000 | 151.0706 | 0.2608 | 1 |
| 10,000 | 384.8626 | 0.3222 | 1 |

This is a favorable sparse case. Full mode rebuilds the graph and evaluates every rule. Startup, initial compilation, file parsing, durable I/O, repairs, UI work and network latency are excluded. Dense edits or connected projects can approach full recomputation. The numbers are sample timings, not guaranteed service latencies.

### Field selection and editing cost

`python tools/measure_cost.py` runs two local agent paths over the same synthetic curve: describe, read or select, then preview. It includes compact JSON arguments and replies, the source fingerprint and the proposed replacement or field edit. It also applies both proposals locally and compares complete resulting states. It assumes a known ID and field address. The figures use tiktoken 0.14.0, o200k_base and ordinary encoding. The large test cap is 32,768 tokens so each request is complete. There is no model call, message framing or search for an unknown path.

| Points in the element | Whole row (request + reply) | Selected field (request + reply) |
|---:|---:|---:|
| 0 | 113 + 343 = 456 | 135 + 362 = 497 |
| 32 | 247 + 479 = 726 | 137 + 365 = 502 |
| 2,048 | 9,361 + 9,599 = 18,960 | 139 + 368 = 507 |

The requirement was to change a label position while preserving the points. A tiny record costs less to exchange as a whole. The large reduction depends on the untouched payload and does not apply to tasks requiring those points.

The same script uses tracemalloc to compare 200 narrow edits on a table of 10,000 elements. Retained traced allocations were 41,567,840 bytes for a stack of shallow whole tables and 308,680 bytes for the sparse version. This deliberately isolates the table-history structures and the current replacement table. It excludes the initial table, full event log and the rest of the process. Deletions keep prior key order and restores keep an old map. Both can cost substantially more.

### Sparse and dense edits against the earlier distribution

For a direct before/after control, the same workload in [edit_profile.py](tools/edit_profile.py) ran against the previous local 0.3 archive and this Python host in separate isolated processes. There are 5,000 independent pairs. Each timing is the median of seven warmed reads plus writes, one event per batch. All changed cuts produce effects. The benchmark verifies that effect count instead of silently timing a no-op. Initialization, decoding, native file saves and long-lived journal cost are excluded.

| Cut positions changed per batch | 0.3 median ms | 0.4 median ms |
|---:|---:|---:|
| 1 | 173.048 | 0.364 |
| 500 | 223.815 | 27.959 |
| 5,000 | 746.692 | 343.150 |

The previous host differs from full mode in this release. In particular, the old host made an additional deep copy of event data. The dense case benefits from reducing that copying. It cannot benefit from skipping unaffected rules when every rule changes. Treat these as workload-specific observations.

### Independent semantic controls

The differential evaluator shares the rule formulas, so a matching pair can still be wrong. A separate arithmetic check caught a false overrun when 21 frames at 0.7× evaluated to slightly more than 30 frames in binary floating point. The timeline adapter now counts occupied frames using the decimal rate. [Independent tests](tests/test_semantics.py) compare 4,900 frame/rate combinations against integer arithmetic, 1,000 long rotation samples against decimal arithmetic and 300 generated timeline edits against direct physical constraints. The offline lab contains 69 cut positions and 137 total proposal states. Browser checks at 320, 360, 650 and 1,152 pixels compare the displayed state and trace geometry.
