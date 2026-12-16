# SCR-2 · Optional incremental profiles

These notes describe the 0.4 reference implementation. [The base contract](SCR-2.md) and [earlier optional profiles](SCR-2-profiles.md) still apply. Features described here are opt-in except that the Python host now selects affected rules by default. Always specify which capabilities an implementation supports.

## 1. Preview and publication

`Document.preview(who, basis, patch)` evaluates a proposal at the current locked revision. It returns `ok`, an optional rejection `code`, `rev`, `projectionRev`, IDs, scope diagnostics, effects when evaluated and optional audit work. It must not append an event, modify the revision or owner map, push an undo step, reserve an approval, or change the live dependency graph.

The report's kind is the event that **would** be recorded. A preview isn't a receipt authorizing a later write. A subsequent write repeats the full decision against live state. An approval argument is still a trusted, operation-specific host decision. Do not accept it from a model.

## 2. Bounded field selections

The host can keep complete source rows while giving the agent only a named set of values.

```json
{
  "x": {"id": "curve", "path": ["points", 0, "x"]},
  "fill": {"id": "curve", "path": ["style", "fill"]}
}
```

- `select` accepts one or more named paths. A string selects an object member. A nonnegative integer selects an existing array position. Booleans are invalid indices. Paths have 1–64 segments. Overlapping prefixes and duplicate destinations in one selection are errors.
- An absent final object key is represented with `present:false`. Missing parents and out-of-range positions are errors. Explicit null is a present value.
- The host retains the original rows and dependencies of **every** selected ID. `selection.page()` returns only the selected values. Pass any additional influencing reads, including queries, through `reads`.
- `preview_fields` and `write_fields` accept a map of selected names to `{"set": value}` or `{"remove": true}`. Removal is restricted to existing object keys. No insertion, shifting or deletion of array positions. Use a full replacement to change array structure.
- The original rows are expanded into a single ordinary replacement patch. The full conflict protocol applies at element granularity, including when the visible selected value has not changed. The local event contains the full intended patch. Do not forward the host journal or full event to a model as a compact response.

Selections are scoped to the live host instance. Re-read after restarting it. Host-only field validation errors precede proposal evaluation. Keep the original read even after the model asks for a smaller field selection if both influenced the proposed edit.

## 3. Physical and observed fields

`observations` defines virtual rows used by audit rules. An observation is keyed by a nonempty virtual ID and contains at least one field expression. IDs cannot collide with physical rows. Operations can target only physical elements. A field can be a finite numeric constant or one of these expressions.

| Form | Semantics |
|---|---|
| `["get", "id", "field"]` | Read a physical row's direct field. |
| `["get", "id", "field", fallback]` | Fallback only for an absent field on an existing row. Explicit null and an absent row are different. |
| `["via", "clip", "assetId", "frames"]` | Read the literal ID from clip.assetId, then the named field from that physical row. No file or network resolution. |
| `["literal", value]` | A constant JSON value. |
| `["add", ...]`, `["mul", ...]`, `["min", ...]`, `["max", ...]` | Between two and 32 numerical arguments. |
| `["sub", a, b]`, `["div", a, b]` | Difference and quotient. |
| `["playFrames", frames, rate]` | Divide a nonnegative integer frame count by the positive decimal rate and round up to whole occupied frames. |
| `["phaseAt", angle, speed, frames]` | Compute an angle after whole frame steps. Reduce modulo 360 before conversion to a float. |
| `["wrap", a, period]`, `["abs", a]` | Remainder in a positive period, or absolute value. |

This is a fixed data language. No evaluated code or observation-to-observation calls. Nesting is limited to 24 edges. Missing required expression data, invalid arithmetic, a missing reference or a zero divisor yields UNVERIFIED with an explanation. A direct continuous rule still follows §8 of the base contract. Where dependency inference is enabled, direct observations couple their physical inputs and `via` fields add reference edges. Hosts must register nonstandard links or use a global basis.

A separate time rule, `deadline`, observes `item.end` and `boundary.at`. Both must be finite numbers. `end > at` yields DEADLINE_MISS with `overBy = end - at`. Missing data yields UNVERIFIED. All other observations are OK. Unlike a strict interval crossing, an object assigned to finish by a deadline can miss it even when it starts after that deadline. An increase in overBy is classified as worsened for both duration-related codes.

## 4. Incremental equivalence

For each rule the engine records a set of (physical ID, literal field) reads. Numeric and boolean values, null, a missing key and a missing row remain distinguishable. A dynamic read subscribes to the reference field and its current target field, even if the target row is absent.

For a candidate, recompute every rule whose previously observed input changed. A reference rebinding always changes a watched input, so resolve its new target in the candidate. Install both new results and new watches only after acceptance. This installation is necessary even when both results are identical. Undo and restore use the same rule invalidation path. Changes to the policy require a new baseline.

Why this works for the defined observation language: a rule with unchanged direct inputs still uses the same optional defaults, pointer values, target IDs and field values. The arithmetic has no other inputs. Its result cannot change. This argument does not apply to general callbacks, implicit external state, query predicates or undeclared semantics.

- `incremental` uses affected rules and staged graph changes.
- `full` builds a complete graph when enabled and recomputes all observations.
- `verify` cross-checks the incremental graph, complete result map, effects and dynamic subscriptions before publication. Disagreement raises an error.
- Overwritten rows with stable aliases use a sparse edge update. Adding or deleting IDs, changing a projected alias, or changing a sheet name can rebind references elsewhere, so the graph is rebuilt.
- The reference still makes a shallow table copy for a proposed candidate. Graph closure can cover a whole connected component. A field-local audit is not a constant-time guarantee for the entire write.

A successful write retains the pre-image through unchanged row sharing, original touched values, and the previous key order for deletions. Arbitrary restores retain the prior full map. Undo restores the global top, including membership and order. Current owners survive. This optimization reduces retained memory for narrow edits, not the size of a large replacement patch.

## 5. Timeline adapter

The [example](../examples/timeline.json) uses integer frames relative to each shot's start. Each globally unique ID names a shot, asset, cue or motion sample. IDs starting with @ are reserved. Shot order defines the topology. The timeline compiler derives the following obligations.

- A caption's end is its local start plus duration. A sound ends at start plus the ceiling of asset frames divided by playback rate, plus integer tail frames. Rates and angles use the shortest round-trip decimal representation of the parsed JSON numbers. A cue's allowed extent is the sum of shot lengths from its own shot through its declared inclusive `through` shot, defaulting to its own shot.
- For the same subject sampled on consecutive shots, compare outgoing phase plus angular speed times shot length to the incoming phase. Angles use degrees and speed uses degrees per frame. Compare the signed shortest displacement in [−180,180) to zero with a tolerance of 0.000001 degree. `reset:true` on the incoming sample opts out. Unmatched subjects do not create an obligation.
- `changeLayout:true` explicitly requires a different layout from the previous shot. The comparison is over declared JSON, not rendered composition.

A timeline changes file contains shallow field edits keyed by ID. The adapter constructs whole-row replacements. Structural changes to identity, type, shot assignment, through-shot, subject or intent require a new compilation. The review may propose shortening a caption, moving a sound earlier, or propagating an incoming phase. It never replaces a requested field with a different value. The entire alternative is submitted to the same preview and independently evaluated across all rules. It is omitted unless every result is OK. A passing alternative still needs editorial judgment.

## 6. SubRip adapter

Read UTF-8 SubRip cues with unique numeric IDs and millisecond timing. Supply a JSON map of named cut positions in integer milliseconds plus optional exact pairs in `allow`. Each pair is scoped to one cue and one cut. Parse failures are errors. Do not infer that every line break or cut implies a violation.

For each cue, binary-search the first cut strictly after the start, then enumerate cut times strictly before the end. Compile the union of baseline and candidate crossings, excluding explicit allowances. All excluded pairs are either intentional or known noncrossings on both sides. Limit enumeration to 100,000 crossings per snapshot. Trimming suggestions must keep positive duration and must pass another complete sweep with the proposed cut positions. No native subtitle file is modified.

## 7. Bound project refreshes

[Example policy](../examples/linked.json). Each bound row uses either an exact `alias#locator` or a unique match. A match specifies a source alias, locator prefix, path and expected value. Resolve matches independently on both snapshots. A missing key or more than one match makes that binding unavailable. Exact locators require stable identity or an explicit host guarantee.

Each field selects a string/integer path and an optional conversion. `exact` preserves the value. `trim` strips surrounding whitespace from a string. `number` accepts a finite JSON number or its decimal JSON representation and rejects booleans. The policy materializes only these values, then applies the ordinary observation plan.

All bound sources must be supplied. Stage them inside one index transaction. A preview always rolls back. Commit requires a matching receipt, re-evaluated observations, no unresolved bindings, no UNVERIFIED rule, and no failing error rule. Warnings may remain. The receipt covers the two project fingerprints, policy, resolved values, locators, issues and result map. A receipt is a consistency check, never a credential. The host still owns permissions.

Only the index can be committed. A general unguarded `Index.sync` is still available to its host. Native files stay outside the SQLite transaction. A final fingerprint check reduces the race window but cannot guarantee concurrent filesystem changes are atomic.

## 8. Local event journal

`Journal.create` creates a new database exclusively. The initial configuration plus ordered, checksummed events are the durable source for reconstructing a document. A stable application ID and schema distinguish this database from the project index. Treat journals and indexes as private.

A mutation obtains a local SQLite write transaction, catches up on committed events, evaluates under one lock and appends the event and new history head together. A failed transaction discards the speculative memory copy. The next call reconstructs from committed state. A restart rebuilds the index, owners, observations, undo history and activity. Rejected intent is retained and never automatically executed. A gap, mismatched checksum, incompatible schema or replay discrepancy fails opening. Cached sessions validate newly appended records, not every old byte on each call.

The checksum chain detects accidental changes. It provides no external proof against an actor able to rewrite the database. The profile stores full proposal payloads locally, has no compaction guarantee and replays the complete journal on a cold open. No replication, encryption, distributed consensus, authentication service or multi-document transaction is implied.

## 9. Field coverage

The earlier links profile assumes unrecognized fields are data. An optional conservative mode makes that assumption explicit. Set `infer=True` and supply `literal_fields`, including an empty list to start with no trusted literals. Every nested object key in the affected closure must be a known link, dynamic field or declared literal. An unclassified name triggers a global revision check. This includes newly introduced keys in a candidate. Dynamic fields cannot be reclassified as literals. Names are global in this profile. Split incompatible schemas or use the global basis where the same name has different meanings.

The local `schema` command counts field names, shapes and exact string references to other element IDs. It inspects strings and direct string members of arrays. It reports potential links before other unknowns, returns no raw values and never automatically promotes a coincidence to a dependency. Inspect results before sharing because names can themselves identify private fields. Expressions, identifiers assembled at runtime and external state can still escape discovery.

Run `python -m reference.schema examples/private-link.json`. The example's pullFrom field is intentionally unknown. Changing the upstream price leaves a label-only hash unchanged. A global check stops that stale edit but can also stop an unrelated edit. Registering `link_fields=["pullFrom"]` lets this host check only the declared input and target for that case. See [coverage tests](../tests/test_schema.py). For indexed records use `scope --strict` with repeated `--literal-field` options, accounting for adapter wrapper fields as well as the logical payload.
