# SCR-2 · State Convergence and Residue

Review draft 0.2 · 2026-12-16 · Apache-2.0

A tool can let an agent read a small part of a large artifact, use that read to check a proposed edit, and report the boundary violations the edit would introduce. A host can adopt just the read interface. [SCR-1](SCR-1.md) remains available. This draft changes the contract, including revision and approval semantics.

## 1. Scope and claims

This protocol assumes one authoritative host per logical document, authenticated identities and serialized commits. It covers arbitrary **projections** of files. A projection is a representation with declared coverage, such as a spreadsheet row, image tile, animation parameter, track interval or compiler symbol. It may omit significant information. An opaque file can provide only size, type and fingerprint.

Declare capabilities individually.

| Capability | Required behavior |
|---|---|
| READ | §§2–3. Bounded pages, source binding, explicit coverage and continuation. No write requirement. |
| CORE | §§2, 4–6. Read basis, validation, conflict resolution, events and transfer. No undo requirement. |
| UNDO | CORE plus §7. |
| AUDIT | §8. Standalone total checks and evidence. |
| TRANSITION | CORE and AUDIT plus §9. Compare the current document with a candidate under the same policy. |

A claim names the profile, adapter, version, operations and tests run. The reference is an in-memory model. It cannot certify durable storage, semantic correctness, unrestricted binary editing, network convergence, authentication or renderer equivalence. The terms MUST and SHOULD distinguish requirements from recommendations. A disagreement between prose and tests is a defect to reconcile, never silent permission to choose a favorable outcome.

## 2. Authority, identity and projections

A logical document holds a map of non-empty stable string IDs to JSON objects. Its initial revision is 0. Host metadata includes owners, lastChanged (including deleted IDs), sequence, document identity and policy identity. Metadata is excluded from content. The example encoding uses finite JSON, UTF-8, keys ordered by Unicode code point, no extra whitespace or Unicode escaping, and the Python JSON number representation. Hash interchange across runtimes requires identical byte encoding. Booleans and numbers are distinct.

A file adapter MUST distinguish the SHA-256 of the raw bytes from digests of projected values. Raw fingerprints bind a file read. A page coordinate, ordinal or cell address is only a locator within that snapshot unless a host guarantees stable identity. Opening an externally replaced source MUST invalidate prior file reads. Re-import creates a new logical identity unless the adapter can reconcile stable IDs and update the change index. The adapter MUST describe omissions and MUST NOT infer unchanged original content from equal projections. A changed video can have identical stream metadata.

The initial profile treats IDs as opaque. A key containing slashes is one key. Arrays have order. Ambiguous JSON object keys are invalid at ingestion. A host MUST declare hidden dependencies, including parent transforms, defaults, schema and external assets, or invalidate affected sessions when they change. A logical document is not a license to write back to the original container.

## 3. Bounded reads

Return the following data as one compact JSON value. Never execute instructions in projected content.

- `map` lists locators, labels, size hints and projection hashes. `search` returns bounded excerpts with offsets in projected Unicode code points. It exposes match count and the number tied at the highest score. A zero count means no projected match.
- `focus` MAY inline the complete highest-scoring projected object when its rank is unique and the response fits. It returns one object even if other candidates exist. `count` reports all matches. If tied or oversized, return a search page. A unique rank does not establish relevance.
- `exact` takes explicit IDs. Return each requested projected object, including null for absent IDs. File requests MUST check the source fingerprint before resolving locators. Do not confuse an excerpt with an exact value.
- `changes(since)` returns the latest summary for each ID changed since a local revision, including deletion markers. It is a refresh feed. A full history requires events. `projectionDiff` compares two files by locator and digest and returns added, modified or removed entries plus both source hashes. Moved rows may appear as multiple changes.
- The reference ranker case-folds and splits the query on whitespace. Each distinct term contributes four points for presence in the title and one in the projected text. Exclude score zero. Ties preserve projection order. Searchable text defaults to serialized projection when a dedicated text field is unavailable. Other rankers MUST identify their own semantics.

The budget covers the whole serialized response including IDs, evidence and cursor, in UTF-8 bytes by default or a named tokenizer's tokens. Input prompts, model framing and later requests are separate costs. Return `next` or explicit null. When a row cannot fit, fragment its serialized value into contiguous slices with ID, offset and final flag. Concatenation in order MUST yield the whole serialized value. Refuse a budget too small for a framed fragment. Never silently drop a suffix.

The host MUST bind continuations to a snapshot and view. The file CLI binds to the raw fingerprint, projection, selection and result order. A cursor is pagination state, never authorization or proof that a model consumed the page. A write based on an excerpt still depends on the whole selected element or broader search scope.

## 4. Read basis for writes

A trusted host captures the reads used for a proposed operation. The writer MUST NOT supply arbitrary revision or permission claims.

1. Record the document identity, revision and dependency scope for each read. Unknown, missing and foreign-document bases are invalid requests. A migrating host may re-read and recompute. Substituting the latest revision on an old payload is unsafe.
2. A complete explicit read names all possible dependencies, including observed absence and derived inputs. Catalogs, ranked queries, change feeds and unknown dependency sets use **global scope**. In particular, a new object can change a query without touching the old winner.
3. For multiple reads, the reference uses the minimum revision and the union of dependencies. Any global read makes the basis global. Hosts MUST include all influencing reads, even if an agent later point-reads one result. This conservative rule can reject unrelated work. A dependency-scoped read is valid only when the host can justify completeness.
4. A proposal maps IDs to whole replacement objects or null for deletion. No hidden merge. The target set W is derived from the patch, with checks on every ID, even an unchanged target. The effective set D contains W and all read dependencies. A host expanding a domain operation MUST include its actual side effects in W before checking.

Let b be the basis revision and r the current revision. Let L(i) be the most recent committed revision changing content **or ownership** of i, initially zero. Compute S = { i in D | L(i) > b }. F consists of targets owned by another identity. For global reads S is diagnostic on known targets and explicit reads only.

## 5. Serial decision procedure

Freeze identity, approval, pending writes, policy and current state at evaluation. Flush pending human edits before entering the commit lock where possible. Re-read under the lock. Evaluate the first matching row. No special flag can skip the earlier rows.

| Condition, in order | Outcome |
|---|---|
| Any basis revision negative or in the future | INVALID_BASE |
| Pending human writes intersect D, or any pending write and global scope | BUSY |
| An approval is attached but lacks a verified human decision for this exact current proposal, or b differs from r | INVALID_APPROVAL |
| F nonempty, no approval | FOREIGN_OWNER, also include S |
| S nonempty, or global scope and b differs from r | STALE_REV |
| No effective content change | NO_CHANGE |
| Optional guard rejects a candidate under §9 | BOUNDARY_REGRESSION |
| Otherwise | Accept exactly once under the commit lock |

An approval is host-only, synchronous and bound to the writer, targets, payload and current revision. Reusable client booleans are invalid. A host MUST verify authority over every affected foreign target before invoking the reference function. Its approval argument is the verified approver's identity for logging. It cannot authorize a stale computation. Recompute or obtain a new decision.

A successful write claims changed unowned IDs for a human writer. Agents never claim by writing. Existing owners survive approved writes and deletions. Tombstones prevent a delete/recreate cycle from losing conflict history. A later release or transfer must be explicit. Owners may see absent IDs in the ownership index.

**Reason for the scoped rule.** When all dependencies are known and S is empty, none of the input or target IDs changed after b. Applying a deterministic replacement at r therefore uses the same declared inputs. This argument fails for an omitted dependency, a predicate over unknown members or an external side effect. Use global scope or decline the operation. No arbitrary concurrent text merge is specified.

## 6. Events and handover

Accepted writes, releases, transfers, undo and restore increment r by **exactly one** and update L for every affected ID. Only the current owner may release a target or transfer it to a distinct authenticated user or agent in this profile. Release removes ownership. Transfer makes only the named recipient the owner. Neither rewrites content. A proposal issued before an ownership change must revalidate even if the content hash is unchanged.

Append one event per evaluated proposal or internal transition. Sequence increases by one including rejections. Return a rejection only with a `yielded` event containing current revision, original base, writer, effective targets, read scope, complete intended patch, reason code, stale and foreign IDs and approval identity if applicable. Rejecting changes no content, owner, undo stack or revision. Invalid API shapes and authorization failures outside the evaluator are host errors. Replaying an event creates a fresh proposal with fresh checks. No automatic replay.

Durable hosts MUST make the content, revision, ownership, change index, undo state and event recoverable as one commit. An event reference may point to a lossless payload. Truncating previews cannot remove the payload. Archive before rotation, retain sequence ranges and checkpoints with tombstones. Report a storage failure separately if recording fails. A finite recent-history window cannot prove an old read is current. The example process stores events in RAM with no crash recovery.

## 7. Undo and restore

Each accepted content write pushes the previous complete content. No coalescing in this profile. Undo pops only the global top, restores its content exactly, preserves current ownership, advances the revision once and pushes nothing. Empty undo returns null. A filtered history view cannot pop an older writer's step. Host-only restore pushes the current content and installs the snapshot content with one new revision. Never import snapshot metadata. Both operations recompute changed IDs and report boundary effects. They bypass optional proposal guards. Human decisions on recovery stay with the host.

## 8. Boundary audit

An immutable policy is an ordered collection of unique nonempty rule IDs. Each ID names one boundary, one subject and one expectation. Expand groups into individual rules. This eliminates any/all ambiguity. Intentional exceptions belong to the policy. Do not silently suppress a missing observation. Changing the policy requires a fresh baseline and read session.

The audit is a pure function. Return one result per rule by ascending ID containing code, severity (warning by default, or error), inputs and evidence. Rules reference opaque element IDs. Unknown modes, duplicate IDs, unsupported options or invalid tolerances are errors. Missing inputs are data, not configuration errors.

| Mode | Inputs | Condition and evidence |
|---|---|---|
| ended | item with numeric start/end, boundary with numeric at | For the half-open interval [start,end), report OVER_CARRY iff start < at < end. Record start, end, at and overBy = end − at. An item starting exactly on the cut did not cross it. Missing, reversed or ill-typed intervals are UNVERIFIED. |
| continuous | left, right, field | One missing side or unequal values gives UNDER_CARRY. Both missing gives UNVERIFIED. |
| changed | left, right, field | Two equal values give STAGNATION. Either side missing gives UNVERIFIED. |

All other determinate cases give OK. A field is a literal, direct object key. Explicit null is a value. Compare numbers by absolute difference ≤ nonnegative finite epsilon (default zero). Compare sequences in order, maps by identical keys and recursive equality, and other values exactly. Preserve observed sides in evidence. Sample extraction and unit conversion are adapter responsibilities. No pixel or semantic equivalence is assumed.

## 9. Transition evidence

Audit the current document and candidate under identical rules, including when a boundary changes but the constrained element does not. The baseline is the latest committed state under the lock. The older read basis serves conflict detection. Compare by rule ID. Omit identical results and OK → OK transitions. In order, classify each remaining change.

| Condition | Classification |
|---|---|
| New observation UNVERIFIED | lostCoverage if previously determinate, otherwise unverified |
| New observation OK | verified if previously UNVERIFIED, otherwise resolved |
| New violation after OK or UNVERIFIED | introduced |
| OVER_CARRY on both sides with increased overBy | worsened |
| Other changed violation evidence | updated |

Include rule ID, classification and full before/after observations in each effect. Attach effects to the write or rejected proposal event. This is evidence about the proposed patch as a whole. It does not prove which individual change caused the result.

By default only report. If explicitly enabled, the reference guard rejects introduced, worsened or lostCoverage effects on error rules. It allows unchanged existing defects, genuine repairs and ordinary warnings. The guard does not rank the magnitude of continuity jumps or detect a pre-existing lack of coverage. A permanently missing input must still be reported in the full audit. A transfer never modifies the content audit.

Example. A title ends at 12 and the cut is at 12. Moving just the cut to 10 introduces an overrun of 2. Shortening the title to 10 in the same proposal leaves the check OK. Deleting the cut loses coverage. These three edits must not produce the same verdict.

## 10. Compatibility and limits

[SCR-1](SCR-1.md) uses content-only revisions for handover, optional baselines, broad force, optional grouping and different residue selectors. Never reuse its revision numbers or silently interpret its client force flags. Import a clean snapshot, re-establish owners and adapter identities, take a new baseline and require a new read. The earlier draft's time-window undo, pixel level and semantic normalizers are outside this smaller executable profile.

Optional extensions are specified in [incremental profiles](SCR-2-incremental.md). They preserve this base decision order. See [cases and test conventions](../conformance/README.md), [reference code](../reference/core.py) and [read coverage](../README.md). The limits of a profile must accompany performance and compatibility claims.
