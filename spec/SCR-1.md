# SCR-1: State Convergence and Residue

| | |
|---|---|
| Status | Draft 0.1 |
| Identifier | SCR-1 |
| Date | 2026-12-16 |
| License | Apache-2.0 |
| Keyword convention | RFC 2119 / RFC 8174 |

## Contents

- [Abstract](#abstract)
- [1. Scope](#1-scope)
- [2. Non-goals](#2-non-goals)
- [3. Conformance language](#3-conformance-language)
- [4. Terms](#4-terms)
- [5. Document model](#5-document-model)
- [6. Operation model](#6-operation-model)
- [7. Convergence protocol](#7-convergence-protocol)
- [8. Provenance log](#8-provenance-log)
- [9. Undo model](#9-undo-model)
- [10. Residue model](#10-residue-model)
- [11. Residue audit](#11-residue-audit)
- [12. Conformance](#12-conformance)
- [13. Security and limitations](#13-security-and-limitations)
- [14. Versioning](#14-versioning)
- [Appendix A: Minimal shapes](#appendix-a-minimal-shapes)
- [Appendix B: Conflict examples](#appendix-b-conflict-examples)
- [Appendix C: Residue examples](#appendix-c-residue-examples)
- [Appendix D: Open questions](#appendix-d-open-questions)

## Abstract

SCR-1 defines a document state model, a write protocol, a provenance log, an undo model, and a residue audit model for persistent documents edited by multiple writers, especially humans and AI agents. It is designed for settings where automatic merging is undesirable or insufficient, and where every rejected write must remain inspectable. The specification is domain-agnostic: a domain adapter supplies boundaries and carry rules; the core supplies convergence and residue semantics.

## 1. Scope

SCR-1 specifies:

1. The separation of document content from concurrency metadata.
2. A monotonic revision and an optimistic concurrency protocol.
3. Element-level ownership and a human-first conflict policy.
4. An append-only activity log shared by all writers.
5. An exact, pre-image-based undo model.
6. A residue model based on boundaries and carry sets.
7. A deterministic residue audit algorithm and a finding schema.
8. Conformance levels and fixture categories.

## 2. Non-goals

SCR-1 does not define:

- real-time character-level collaboration or automatic merging (CRDT/OT);
- network transport, presence, cursors, or authentication mechanisms;
- rendering, media encoding, or user interface;
- a universal aesthetic or semantic quality metric;
- cross-document transactions;
- distributed consensus or Byzantine fault tolerance.

## 3. Conformance language

The key words **MUST**, **MUST NOT**, **REQUIRED**, **SHALL**, **SHALL NOT**, **SHOULD**, **SHOULD NOT**, **RECOMMENDED**, **MAY**, and **OPTIONAL** are to be interpreted as described in RFC 2119 and RFC 8174.

An implementation conforms to SCR-1 at a declared level if it satisfies all normative requirements of that level and passes the corresponding fixtures.

## 4. Terms

- **Document** — a persistent JSON value with stable element identifiers, plus concurrency metadata.
- **Content** — the part of the document that carries domain meaning and affects rendering or interpretation.
- **Metadata** — revision, ownership, timestamps, and format identifiers.
- **Element** — an addressable node in the document: an object, layer, track, clip, shape, or any domain unit with an ID.
- **Writer** — an authenticated identity that submits operations. Recommended form: `user:<id>`, `agent:<id>`, or `system`.
- **Operation** — a proposed mutation of the document.
- **Revision (`rev`)** — a non-negative integer that orders accepted writes.
- **Base revision (`baseRev`)** — the revision an operation was computed against.
- **Owner** — a writer that has claimed an element. Only a human writer creates ownership.
- **Accepted** — the operation passed the conflict check and advanced the revision.
- **Rejected** — the operation did not advance the revision; a conflict was returned.
- **Yielded** — a record of a rejected operation's intended change.
- **Activity entry** — an append-only record of an accepted, rejected, handover, undo, or restore event.
- **Boundary** — a typed point at which continuity or termination is asserted.
- **Carry set** — a set of rules describing what must be continuous, ended, or changed across a boundary.
- **Residue** — a violation of a carry rule at a boundary.
- **Scar** — a residue finding that requires a decision.
- **Finding** — a structured residue report.

## 5. Document model

### 5.1 Content and metadata

A document consists of:

- `content` — the domain payload. It MUST be a JSON value and MUST contain stable element identifiers.
- `meta` — concurrency metadata: `format`, `rev`, `owners`, `updatedAt`.

The content and metadata MAY be stored in separate files. If they are stored together, metadata MUST be excluded from:

- the content hash used for caching or change detection;
- any render or export fingerprint;
- any deterministic replay hash.

**Rationale.** Metadata changes at the frequency of human interaction, not at the frequency of content change. Mixing the two makes every metadata write look like a content change.

### 5.2 Revisions

- `rev` is a non-negative integer.
- Missing metadata is equivalent to `rev = 0` and `owners = {}`.
- Every accepted write increments `rev` by exactly 1.
- A no-op is either rejected before the write path or accepted and counted as a write; the choice MUST be consistent.
- Rejected writes do not change `rev`.
- Metadata-only operations (for example, handover) do not increment `rev`.
- `rev` is the only ordering primitive. Wall-clock timestamps are informational.

### 5.3 Ownership

`owners` maps an element ID to `{who, rev, at}`.

- Only a human writer may create or refresh ownership.
- An agent write MUST NOT change ownership.
- Ownership persists until an explicit handover.
- Ownership is per element ID, not per field. Field-level ownership is out of scope for SCR-1.
- An element with no owner is writable by any writer, subject to revision checks.
- A different writer — human or agent — is foreign to the owner. A host that wants all humans to share ownership MAY map them to one `user` identity.
- A human claims an element by writing it. An agent-created element is unowned until a human writes it.

### 5.4 Element identity

- IDs MUST be stable across writes.
- Renaming an ID is a remove plus an add, not a rename.
- Implementations SHOULD use opaque IDs, not array indices.
- If an element is moved, its ID SHOULD remain stable and its parent path SHOULD change.

### 5.5 Canonical form

For hashing and comparison, content MUST be serialized in a canonical form:

- object keys sorted lexicographically;
- arrays in declared order;
- no insignificant whitespace;
- numbers in a single normalized representation.

The canonical form is implementation-defined but MUST be deterministic.

## 6. Operation model

### 6.1 Shape

```
Operation = {
  who: string,
  via: string,
  kind: string,
  ids: string[],
  fields?: string[],
  baseRev?: number,
  why?: string,
  force?: boolean,
  payload: JsonValue
}
```

### 6.2 Rules

- **O1.** `ids` MUST include every top-level element the operation may mutate.
- **O2.** `baseRev` is OPTIONAL. If absent or null, no optimistic check is performed; the write still increments `rev`.
- **O3.** `who` MUST be authenticated by the host. An agent MUST NOT claim a human identity.
- **O4.** An operation is applied atomically: either all declared changes are applied, or none.
- **O5.** `via` SHOULD be a stable, low-cardinality identifier — a tool name or a UI action bucket — not free-form prose.
- **O6.** `why` is OPTIONAL human-readable intent. It MUST NOT be used for authorization.
- **O7.** An operation MUST NOT mutate an element it did not declare. Undeclared mutation is a protocol violation.

### 6.3 Write path

A conforming implementation MUST have a single write choke point:

```
read -> validate -> apply -> persist content -> advance rev -> append activity -> broadcast
```

No writer may bypass the choke point. An agent that writes the content file directly is in violation, even if the resulting JSON is valid.

### 6.4 Read

A host SHOULD expose a read operation:

```
read(document) -> { rev, owners, recent: ActivityEntry[] }
```

- Read MUST NOT change state.
- A writer SHOULD read before writing and use the returned `rev` as `baseRev`.
- `recent` SHOULD contain the last N entries; N is implementation-defined.

## 7. Convergence protocol

### 7.1 Invariants

- **C1. Single source of truth.** Content has exactly one authoritative location.
- **C2. Monotonic revision.** Every accepted write increments `rev` by exactly 1; no accepted write reuses a revision.
- **C3. Deterministic application.** For a given initial content and a given accepted operation sequence, the resulting content is identical across conforming implementations.
- **C4. Human-first ownership.** If any declared ID is owned by a writer other than `who`, the operation MUST be rejected unless `force` is true.
- **C5. Rejection is recorded.** Every rejected operation MUST produce a `yielded` activity entry containing the intended change. It MUST NOT be silently dropped.
- **C6. Exact undo.** Undo restores the pre-image exactly. Undo MUST NOT change ownership, MUST NOT create a new undo step, and MUST increment `rev`.
- **C7. Flush before check.** Before conflict evaluation, the host SHOULD flush pending human writes and use the flushed revision.

### 7.2 Conflict decision

Before applying an operation with `baseRev`:

1. If `baseRev` is greater than the current `rev`, reject with `INVALID_BASE`.
2. If `baseRev` is less than the current `rev`, compute `staleIds`: declared IDs whose last content change revision is greater than `baseRev`.
3. Compute `foreignIds`: declared IDs whose owner exists and whose `who` differs from the operation's `who`.
4. Apply the decision table.

| `baseRev` | `foreignIds` | `force` | Result |
|---|---|---|---|
| absent | empty | any | accept |
| absent | non-empty | false | reject `FOREIGN_OWNER` |
| absent | non-empty | true | accept `FORCED_OVERWRITE` |
| equal | empty | any | accept |
| equal | non-empty | false | reject `FOREIGN_OWNER` |
| equal | non-empty | true | accept `FORCED_OVERWRITE` |
| stale | empty | false | reject `STALE_REV` |
| stale | empty | true | accept `FORCED_OVERWRITE` |
| stale | non-empty | false | reject `FOREIGN_OWNER` (details include `staleIds`) |
| stale | non-empty | true | accept `FORCED_OVERWRITE` |

If `baseRev` is absent, `staleIds` is not computed, but `foreignIds` is still computed.

An implementation MUST be able to resolve, for each declared ID, the revision of its last content change. This MAY be maintained as an index or derived from the activity log. A derived implementation MUST use the same definition of "content change" as the write path.

```
function apply(doc, op):
  if op.baseRev is not null:
    if op.baseRev > doc.rev: return reject("INVALID_BASE")
    stale = idsChangedAfter(doc, op.baseRev, op.ids)
  else:
    stale = []
  foreign = idsOwnedByOther(doc, op.ids, op.who)
  if foreign is non-empty and not op.force:
    return reject("FOREIGN_OWNER", stale, foreign)
  if stale is non-empty and not op.force:
    return reject("STALE_REV", stale, foreign)
  next = mutate(doc, op)          // atomic; only declared IDs
  next.rev = doc.rev + 1
  if isHuman(op.who):
    setOwners(next, op.ids, op.who)
  appendActivity(op, next.rev, forced = op.force)
  return accept(next)
```

`isHuman` is defined by the host. `system` is not human. `setOwners` MUST NOT be called for an agent or for a system operation.

Every `reject` MUST append a `yielded` activity entry before returning (C5).

### 7.3 Conflict response

```
{
  ok: false,
  rev: number,
  conflict: {
    code: "STALE_REV" | "FOREIGN_OWNER" | "INVALID_BASE",
    currentRev: number,
    staleIds: string[],
    foreignIds: string[],
    hint: string
  }
}
```

`hint` SHOULD be actionable: re-read the document, narrow the operation, ask the owner, or use `force`.

### 7.4 Force

- `force: true` bypasses `STALE_REV` and `FOREIGN_OWNER`.
- A forced write MUST produce an activity entry with `forced: true` and the intended diff.
- Force MUST NOT clear ownership.
- Force SHOULD require an explicit human decision. An agent MUST NOT self-authorize force unless its host grants that capability and records the grant.

### 7.5 Handover

- `handover(ids, to?)` removes ownership for `ids`, or transfers it to `to`.
- It MUST produce a `handover` activity entry.
- Only the current owner or a host-authorized administrator may hand over.
- Handover does not change content and does not increment `rev`.
- After handover, the element is unowned or owned by `to`, and writable by agents.

### 7.6 Flush

- Before conflict evaluation, the host SHOULD flush pending human writes.
- If the flush completes, use the flushed `rev`.
- If the flush does not complete within a bounded time, proceed with the current `rev` and set `flushTimeout: true` on the activity entry.
- A false conflict caused by a timeout is acceptable; a blocked writer is not.

### 7.7 Internal operations

`undo`, `restore`, and `handover` are host-internal operations.

- They MAY bypass `baseRev` and ownership checks.
- They MUST be authenticated as `system` and MUST NOT be exposed to agents as ordinary operations.
- `undo` and `restore` increment `rev`; `handover` does not.
- Internal operations MUST be logged like any other operation.

## 8. Provenance log

### 8.1 Format

The log is append-only JSON Lines. One entry per event. Entries MUST NOT be rewritten, reordered, or deleted.

### 8.2 Entry

```
{
  seq: number,
  rev: number,
  at: number,
  who: string,
  via: string,
  kind: string,
  ids: string[],
  fields?: string[],
  why?: string,
  baseRev?: number,
  diff?: DiffEntry[],
  turn?: number,
  forced?: boolean,
  flushTimeout?: boolean,
  diffOmitted?: number
}
```

- `seq` is monotonic per document.
- `rev` is the document revision after the event; for rejected events, the current revision.
- `at` is informational wall-clock time in milliseconds.
- `kind` includes at least: `set`, `add`, `remove`, `reorder`, `yielded`, `handover`, `undo`, `restore`. A forced write uses its normal `kind` plus `forced: true`.
- `diff` is an array of `{id, path, before?, after?}`. A missing `before` means the field did not exist; a missing `after` means it was removed. `path` is an array of strings and numbers.
- Diff budget: RECOMMENDED defaults are 40 entries, 4000 characters total, and 240 characters per value. Overflow increments `diffOmitted`.

### 8.3 Yielded

A rejected operation MUST produce a `yielded` entry containing:

- the intended diff;
- the conflict code;
- the target IDs;
- the writer and the intent.

A `yielded` entry does not change the document and does not create an undo step. It exists so rejected work can be reviewed, recovered, or replayed.

### 8.4 Rotation

A log file SHOULD rotate at a bounded size and keep one previous file. The RECOMMENDED default is 4 MB. Rotation MUST NOT silently drop unread entries. If the log cannot be appended, the host SHOULD surface a warning rather than fail the content write.

## 9. Undo model

### 9.1 Pre-images

Each undo step stores the full content before the write, compressed. The step is identified by a monotonic step ID.

### 9.2 Merge window

- Steps with the same `via` within a merge window are merged. The RECOMMENDED default window is 1.5 seconds.
- The merged step keeps the earliest pre-image and the union of `ids`.
- A merge MUST NOT cross a different `via`, a handover, or a forced write.

### 9.3 Capacity

- The RECOMMENDED default capacity is 200 steps per document.
- When full, the oldest step is evicted.
- `yielded` entries do not consume capacity.

### 9.4 Undo procedure

```
step = stack.pop()
if step is missing or corrupt:
  drop index
  return null
write(step.preImage, {
  who: "system",
  via: "undo",
  // host-internal: do not record a new undo step; do not touch owners
  internal: { undo: false, keepOwners: true }
})
rev += 1
append activity(kind: "undo", ...)
```

The `internal` flags are host-internal and are not part of the public `Operation` shape.

- Undo MUST restore the pre-image exactly.
- Undo MUST NOT change ownership.
- Undo MUST NOT push a new undo step.
- Undo MUST increment `rev`.
- Redo is out of scope for SCR-1.

### 9.5 Corrupt steps

A corrupt step MUST be dropped from the index and MUST NOT block further undo.

### 9.6 Scope of undo

- SCR-1 defines one canonical undo stack per document.
- An undo step records `who` and `via`.
- A host MAY expose a per-writer view or restrict undo to the current writer's steps. If it does, it MUST still preserve the canonical stack and MUST document the behavior.
- A host SHOULD show whose step will be undone before performing a destructive undo.

### 9.7 Restore

A host MAY restore a document from a snapshot.

- Restore MUST write the snapshot content atomically.
- Restore MUST advance `rev` to a value greater than the current `rev`.
- Restore MUST log a `restore` activity entry with `who: "system"`.
- The entry SHOULD include a diff between the pre-restore and post-restore content.
- Restore MUST NOT change ownership.
- Restore MAY create an undo step; if it does, the step MUST be marked as a restore.

## 10. Residue model

### 10.1 Boundary

A boundary is a typed point at which continuity or termination is asserted.

```
Boundary = {
  id: string,
  type: string,        // "segment" | "time" | "session" | "undo" | "export" | custom
  at?: number,         // optional logical time
  scope?: string,      // optional element or group scope
  intentional?: boolean,
  meta?: JsonValue
}
```

Boundaries are supplied by a domain adapter. The core does not assume a timeline, a page, or a scene graph.

### 10.2 Carry rule

```
CarryRule = {
  id: string,
  selector: Selector,
  fields: string[],          // [] = whole element
  mode: "continuous" | "ended" | "changed",
  tolerance: Tolerance,
  severity: "error" | "warning" | "info",
  rationale?: string
}
```

`fields` are relative JSON Pointers (RFC 6901) from the element root; an empty array means the whole element.

```
Selector = {
  ids?: string[],
  role?: string,
  path?: string,
  match?: "all" | "any"    // default "any"
}
```

`ids` are exact element IDs. `role` is domain-defined. `path` is a JSON Pointer (RFC 6901) prefix; it selects elements whose canonical path starts with the given pointer. A selector SHOULD use exactly one of `ids`, `role`, or `path`. If more than one is present, they are ANDed.

```
Tolerance =
  | { kind: "exact" }
  | { kind: "epsilon", value: number }
  | { kind: "semantic", name: string }
  | { kind: "pixel", value: number }
```

A rule MUST declare exactly one tolerance. An implementation MUST reject a rule with an unknown tolerance kind.

### 10.3 Semantics

For a boundary `b` and a rule `r`:

- `before = project(view(b, "before"), r.selector, r.fields)`
- `after = project(view(b, "after"), r.selector, r.fields)`

| Mode | Condition | Finding |
|---|---|---|
| `continuous` | `before` or `after` is missing, or not equal within tolerance | `UNDER_CARRY` |
| `ended` | `after` is active | `OVER_CARRY` |
| `changed` | `before` and `after` are equal within tolerance | `STAGNATION` |

`view(b, side)` and `isActive(element, b)` are supplied by the domain adapter. For a timeline document, `isActive` typically means `start <= b.at < end` and the element is not hidden.

`project` returns a map from matched element ID to either the whole element (when `fields` is empty) or an object containing the selected field paths. Volatile fields — timestamps, caches, derived values — SHOULD be excluded by the domain adapter. For multiple matches, `match: "all"` requires every match to satisfy the rule; `match: "any"` requires at least one.

**Zero matches.** If a selector matches no elements:

- with `match: "any"` (the default), the rule is skipped and counted as `skipped`;
- with `match: "all"`, `continuous` emits `UNDER_CARRY`; `ended` and `changed` emit nothing.

### 10.4 Finding

```
Finding = {
  code: "OVER_CARRY" | "UNDER_CARRY" | "STAGNATION",
  boundary: { id: string, type: string, at?: number },
  ruleId: string,
  severity: "error" | "warning" | "info",
  ids: string[],
  expected: JsonValue,
  actual: JsonValue,
  evidence?: JsonValue,
  suggestion?: string
}
```

### 10.5 The three failure modes

- **Over-carry (residue proper).** State that should have ended remains active. Examples: a layer that outlives its segment; an audio tail that crosses a cut; a temporary marker that is never removed.
- **Under-carry (discontinuity).** State that should have continued is missing or reset. Examples: a phase reset between continuous shots; a camera jump; a parameter reinitialized.
- **Stagnation.** State that should have changed did not. Examples: three identical frames; a repeated action; a narrative beat that does not advance.

Residue is relative, not absolute. The same document can be scar-free under one carry set and scarred under another. The audit reports violations of the declared rules, not violations of a universal aesthetic.

A **scar** is any finding that requires a decision. Not every scar is an error. An intentional match cut can be scar-free by declaration; an intentional jump cut can be marked `intentional`.

### 10.6 Domain adapter

The core audit depends on a small domain adapter:

```
DomainAdapter = {
  boundaries(document): Boundary[],
  carryRules(boundary): CarryRule[],
  view(document, boundary, side): View,
  isActive(element, boundary): boolean,
  project(view, selector, fields): Projection,
  normalize(value, tolerance): JsonValue
}
```

- `boundaries` enumerates the points to audit.
- `carryRules` returns the rules for a boundary.
- `view` returns the state on one side of the boundary.
- `isActive` decides whether an element is active at the boundary.
- `project` selects and projects the state named by a rule.
- `normalize` applies a named semantic normalizer.

The adapter MUST be deterministic. It MUST NOT mutate the document.

A timeline adapter, for example, defines boundaries at cuts, `isActive` by `start <= at < end`, and carry rules for layers, camera, and audio.

## 11. Residue audit

### 11.1 Signature

```
audit(document, adapter, options?) -> AuditResult

AuditResult = {
  findings: Finding[],
  suppressed: number,
  skipped: number
}

options = {
  suppressRules?: string[],
  suppressIds?: string[],
  includeEvidence?: boolean
}
```

The adapter supplies boundaries, carry rules, views, activity checks, projection, and normalization (see §10.6).

The function MUST be pure: it MUST NOT mutate the document, write files, read the wall clock, or use randomness.

### 11.2 Procedure

1. Call `adapter.boundaries(document)`; preserve the returned order; tie-break by `id`.
2. For each boundary, call `adapter.carryRules(boundary)`.
3. Resolve the `before` and `after` views via `adapter.view`.
4. For each rule, project via `adapter.project`; compare via `adapter.normalize` and the rule's tolerance.
5. Emit findings.
6. Apply suppressions and count them.
7. Sort findings by boundary order, then severity (`error` > `warning` > `info`), then `ruleId`.

### 11.3 Tolerances

- `exact` — canonical JSON deep equality.
- `epsilon` — numeric leaves within `value`; non-numeric leaves exact.
- `semantic` — a named normalizer. The implementation MUST document the normalizer. Examples: color normalization, whitespace normalization, unit conversion.
- `pixel` — rendered frame difference at or below `value`. This requires a renderer and is an optional conformance level.

### 11.4 Suppression and false positives

- A boundary MAY be marked `intentional: true`.
- A rule MAY be suppressed by rule ID (`options.suppressRules`) or by element ID (`options.suppressIds`).
- Suppressed findings MUST be counted, not silently dropped.
- The audit SHOULD include the before/after projections as evidence (`options.includeEvidence`) so a human can judge.
- The audit MUST NOT rewrite the document. It reports; a human or an agent decides.

## 12. Conformance

### 12.1 Levels

| Level | Requires |
|---|---|
| `CORE` | document model, operation model, C1–C7 |
| `LOG` | `CORE` + provenance log |
| `UNDO` | `CORE` + undo model |
| `RESIDUE` | `CORE` + residue model + audit |
| `PIXEL` | `RESIDUE` + pixel tolerance |

`CORE` requires the minimal `yielded` record of §8.3 so that C5 is testable; `LOG` requires the full provenance-log format of §8. An implementation at `CORE` MAY use a private record format, but it MUST expose the information required by §8.3.

### 12.2 Fixtures

Fixtures are JSON documents:

```
{
  "name": string,
  "level": "CORE" | "LOG" | "UNDO" | "RESIDUE" | "PIXEL",
  "given": { "content": ..., "meta": ... },
  "when": ...,
  "then": ...
}
```

The full fixture format, including the `when` and `then` shapes, is defined in [`../conformance/README.md`](../conformance/README.md).

Categories:

- `interleaving` — two writers, overlapping IDs, no `baseRev`.
- `conflict` — stale base, foreign owner, invalid base.
- `force` — forced write leaves ownership and trace.
- `handover` — ownership release and transfer.
- `undo` — exact restore, merge window, capacity, corrupt step.
- `residue-over` — a layer outlives its segment; an audio tail crosses a cut.
- `residue-under` — a phase reset; a camera jump.
- `residue-stagnation` — a repeated frame; a repeated action.
- `determinism` — same input, same output, repeated runs.
- `legacy` — a document with no metadata is read as `rev = 0`.

A conforming implementation MUST pass all fixtures for its declared level. Fixtures are normative; prose is explanatory.

## 13. Security and limitations

- The host MUST authenticate writers. Agents MUST NOT self-assert a human identity.
- Metadata storage MUST be writable only by the host. Agents MUST NOT modify ownership directly.
- The protocol does not guarantee semantic correctness. Residue audit is heuristic.
- The protocol does not define transport, encryption, or access control beyond writer identity.
- Wall-clock timestamps are informational; `rev` is the ordering primitive.
- Cross-document transactions are out of scope.
- A forced write is an exception, not a transfer; ownership remains with the original owner.

## 14. Versioning

- `SCR-1` is a stable identifier. Breaking changes require `SCR-2`.
- Implementations MAY version independently.
- A document SHOULD declare `format: "scar-doc/1"`.
- Draft versions use `0.x`; `1.0` is stable.

## Appendix A: Minimal shapes

Document:

```
{
  "content": {
    "elements": {
      "title": { "type": "text", "value": "Hello" }
    }
  },
  "meta": {
    "format": "scar-doc/1",
    "rev": 12,
    "updatedAt": 1765250000000,
    "owners": {
      "title": { "who": "user:alice", "rev": 11, "at": 1765249990000 }
    }
  }
}
```

Activity entry:

```
{
  "seq": 42,
  "rev": 12,
  "at": 1765250000123,
  "who": "agent:planner",
  "via": "set_text",
  "kind": "set",
  "ids": ["title"],
  "fields": ["value"],
  "baseRev": 11,
  "diff": [{ "id": "title", "path": ["value"], "before": "Hi", "after": "Hello" }]
}
```

Finding:

```
{
  "code": "OVER_CARRY",
  "boundary": { "id": "cut-3", "type": "time", "at": 12.5 },
  "ruleId": "layer-must-end",
  "severity": "warning",
  "ids": ["caption-2"],
  "expected": { "active": false },
  "actual": { "active": true, "end": 14.0 },
  "evidence": { "segmentEnd": 12.5 },
  "suggestion": "End the layer at the boundary or mark it as intentional."
}
```

## Appendix B: Conflict examples

| Scenario | `baseRev` | Owner | `force` | Result |
|---|---|---|---|---|
| Agent writes an unowned element after re-reading | current | none | false | accept |
| Agent writes a human-owned element | current | human | false | reject `FOREIGN_OWNER` |
| Agent writes a human-owned element after the human hands it over | current | none | false | accept |
| Agent writes with an old base, no owner | stale | none | false | reject `STALE_REV` |
| Agent writes with an old base, no owner, explicit force | stale | none | true | accept `FORCED_OVERWRITE` |
| Agent writes with an old base, human owner, explicit force | stale | human | true | accept `FORCED_OVERWRITE`; owner unchanged |
| Agent writes with a future base | future | any | any | reject `INVALID_BASE` |

## Appendix C: Residue examples

**Over-carry.** A caption layer starts at 10s and ends at 14s. The segment ends at 12.5s. The carry rule says every caption must end at or before the segment boundary. The audit reports `OVER_CARRY` at `cut-3`.

**Under-carry.** Two continuous shots show the same rotating object. The first shot ends at phase 1.2 rad; the second starts at phase 0. The carry rule says `phase` must be continuous. The audit reports `UNDER_CARRY` at the cut.

**Stagnation.** Three consecutive shots show the same layout with the same subject and no new evidence. The carry rule says the subject must change or the layout must change across each boundary. The audit reports `STAGNATION` at the second and third boundaries.

## Appendix D: Open questions

1. How should semantic equality be standardized across domains?
2. Should ownership be hierarchical — a group owns its children?
3. How should undo interact with a forced write by another writer?
4. Should `yielded` entries be automatically replayable, or always require a human decision?
5. How should boundaries be declared for non-temporal documents, such as a slide deck or a CAD assembly?
6. What is the minimal renderer contract for pixel tolerance?
7. Should the activity log be content-addressed for tamper evidence?
8. Should there be a compact binary form of the activity log for large documents?
