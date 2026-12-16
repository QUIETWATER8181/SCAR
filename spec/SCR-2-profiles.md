# Optional SCR-2 reference profiles

These implementation notes extend the [SCR-2 draft](SCR-2.md) without changing its minimum READ or CORE contract. Profiles are experimental. A host declares input coverage and authority. Examples use synthetic data.

## PROJECT · local snapshots

```sh
python -m reference.project_demo
python -m reference.index local.scar.db sync --add spec spec/SCR-2.md --add cases conformance/cases/transitions.json
python -m reference.index local.scar.db read --query STALE_REV
python -m reference.index local.scar.db read --catalog
python -m reference.index local.scar.db read --since 0
```

Use an explicit database outside public source trees. It stores extracted content and may include private data. Paste the returned project source fingerprint into `--expect` for an exact read, e.g. `read --id "cases#key:0" --expect HASH`. A non-null cursor is scoped to the same response and project version. A separately named database can share the same fingerprint for identical inputs. This fingerprint is a consistency check, never a credential.

- Aliases contain 1–64 ASCII letters, digits, underscores or hyphens. Locators are `alias#id`, split at the first #. Supply named files on sync. Omitted aliases retain the last indexed snapshot. Use `sync --drop NAME` to remove one from the active set. Updates operate only on the database.
- One successful changing batch advances the index revision once. Refresh hashes the supplied bytes even if length and modification time match. Equal source hash, suffix, adapter revision and selection skip extraction. Changed files are reprojected in full. Only changed, moved, added or removed records are written. A failed extraction rolls back the database transaction. External files can change independently, so this provides no filesystem transaction. Reads see the last successful sync. Supply all relevant files again before relying on current state.
- A catalog marker `alias#@source` identifies the raw input and projection profile. The change feed carries a marker even when no selected value changed. Per-record revisions include removals. A change feed summarizes the most recent update to each locator. Row and page numbers may shift across snapshots.
- Use a fresh database or re-add a dropped alias after an OCR engine, language pack or library change. The caller controls these dependencies. Do not share index databases. Reuse an index with the same SQLite features. FTS5 trigram accelerates long substring candidates when available. A scan handles shorter terms and configurations without that tokenizer. The regular ranker verifies matches.
- Scope queries materialize the project's active projection graph in memory. They return a complete set or a budget error. `read` and the one-file CLI support byte or token budgets. A sync summary is local administrative output. Search, change and scope calls do not authorize an edit.

## LINKS · static dependencies

Opt in on logical documents with `Document(elements, infer=True)`. The host still owns the completeness of this schema. Only named fields have reference semantics. Unrecognized fields are data. When the schema is not known to cover the relevant inputs, pass a global read to `write`. Omitting an input may admit an invalid proposal.

| Shape | Reference semantics |
|---|---|
| `$ref`, `parentId`, `sourceId`, `assetId`, `maskId`, `targetId` | One string ID. Null means absent. Additional single-ID keys can be declared via `link_fields=["privateField"]` or `scope --link-field privateField`. |
| `inputIds`, `childrenIds`, `dependsOn` | Lists of string IDs. The traversal includes nested groups and terminates on cycles. |
| Explicit boundary rules | Pair both inputs to a rule in a logical document. A rule can depend on a moved cut even when its subject is untouched. |
| Project files | Within one alias, resolve the literal locator, JSON root key or unique item ID. Cross-file targets use the exact `alias#locator`. No reference triggers an external file read. |
| Workbook rows | Direct A1 references, bounded rectangular ranges and named sheets in projected XLSX formulas produce row dependencies. Columns within the same row share one ID. Supported functions include SUM, MIN, MAX, AVERAGE, COUNT, COUNTA, ABS, ROUND, IF, AND and OR. The extractor does not run formulas. |

A static dependency closure contains the roots and every reachable input. In a logical document, `view.dependencies.describe()` shows the set and fallback reasons. `view.page()` includes just the requested values. For a proposed write use the union of the captured read closure, current closure and proposed closure of the known roots and targets. This protects newly introduced references. Each relevant last-change revision must be no newer than the oldest participating read. Approval, foreign ownership and pending writes use the core precedence rules. Undo and restore rebuild inferred dependencies.

Dynamic keys such as `draw`, `script`, `expression`, `formula`, `dynamic` and `query`, unresolved references, ambiguity and unsupported workbook formulas cause global revision checks. Whole-column, external and named ranges, indirect functions and ranges beyond 4,096 row visits per formula are outside this profile. An unresolved link does not automatically make a current proposal invalid. A separate validator is needed to forbid dangling references.

For the index, `scope "scene#key:label"` lists upstream objects. `scope "prices#row:2" --impact` lists possible downstream consumers. Both include their roots. Global warnings indicate that the graph may be incomplete. A project database and a logical Document have independent revision spaces. An adapter must reconcile stable identities before transferring state. Do not pass a file locator or an index revision as a write permit.

## REGION · selected evidence

```sh
python -m reference.region slide.png --box 20 30 920 220 --ocr windows
python -m reference.region paper.pdf --page 2 --box 0 0 500 300
python -m reference.region clip.mp4 --at 4.2 --box 0 0 640 360
python -m reference.region clip.mp4 --audio 2 12
```

Spatial boxes are integer left, top, right, bottom with exclusive right and bottom edges. They refer to raw first-frame pixels for still images, rendered pixels at 144 dpi for one-based PDF pages and decoded pixels for video. Video seeks use seconds on the first video stream. The report records the requested time, without a frame-accurate presentation timestamp guarantee.

Palette entries and crop hashes describe observed pixels. Alpha is composited on white. Optional OCR runs only on the selected pixels. Each recognized line carries a box in the parent coordinate system. The search text joins Chinese characters separated by spaces while retaining the raw lines. Engines depend on installed languages. Neither color nor text recognition establishes object identity.

Audio selection uses the first audio stream, decoded to 16 kHz signed 16-bit mono PCM. Runs aggregate adjacent 100 ms windows with RMS above or below −50 dBFS. Partial windows use available samples. Maximum request length is 60 seconds. A quiet segment is a signal-level classification, with no claim about speech, music, or intent.

To index a selection, supply it whenever refreshing that alias. For example, in Python use `idx.sync({"scan": path}, selections={"scan": {"page": 2, "ocr": "windows"}})`. The CLI equivalent is `sync --add scan paper.pdf --region scan '{"page":2,"ocr":"windows"}'` in a shell supporting literal single quotes. Its locator is `scan#@region`. Use distinct aliases for more than one region. Without a selection the next refresh reverts to the standard projection. OCR can take time and is disabled unless requested.

## Tests

Run `python -m unittest discover -s tests -v`. Optional integrations may skip. For the native Windows OCR test set `SCAR_TEST_WINDOWS_OCR=1` on a machine with Chinese OCR and Microsoft YaHei. The comparison harness is `python -m reference.experiment`. Read the [measurements](../BENCHMARK.md) before generalizing from these small samples.
