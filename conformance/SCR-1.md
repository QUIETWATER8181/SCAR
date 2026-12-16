# Conformance

SCR-1 is spec-first. This directory will hold the language-neutral fixtures that define what "conforming" means. No reference implementation is required to write or run a fixture.

## Status

- Fixture format: **draft 0.1**
- Fixtures: **not yet published**
- Levels: `CORE`, `LOG`, `UNDO`, `RESIDUE`, `PIXEL` (see [`../spec/SCR-1.md`](../spec/SCR-1.md) §12)

## Fixture format

A fixture is a single JSON file:

```json
{
  "name": "conflict/foreign-owner-rejects",
  "level": "CORE",
  "given": {
    "content": { "elements": { "title": { "type": "text", "value": "Hi" } } },
    "meta": {
      "rev": 3,
      "owners": {
        "title": { "who": "user:alice", "rev": 2, "at": 1765250000000 }
      }
    }
  },
  "when": {
    "operation": {
      "who": "agent:planner",
      "via": "set_text",
      "kind": "set",
      "ids": ["title"],
      "baseRev": 3,
      "payload": { "value": "Hello" }
    }
  },
  "then": {
    "ok": false,
    "rev": 3,
    "conflict": {
      "code": "FOREIGN_OWNER",
      "foreignIds": ["title"]
    },
    "contentUnchanged": true,
    "activity": [
      {
        "kind": "yielded",
        "ids": ["title"],
        "diff": [{ "id": "title", "path": ["value"], "before": "Hi", "after": "Hello" }]
      }
    ]
  }
}
```

Rules:

- `given` is the document before the operation or audit.
- `when` is either `{ "operation": ... }` or `{ "audit": { "boundaries": [...], "carrySets": [...] } }`. The audit form supplies the adapter's outputs; a runner MAY build an adapter from them.
- `then` is the expected result. For a write: `ok`, `rev`, optional `conflict`, `contentUnchanged`, and `activity`. For an audit: `findings` and counts.
- Unknown fields are allowed and ignored by runners.
- Fixtures MUST be deterministic. No wall-clock values in `then`; `at` is ignored in comparisons.

## Categories

| Category | What it pins |
|---|---|
| `interleaving` | Two writers, overlapping IDs, no `baseRev` |
| `conflict` | Stale base, foreign owner, invalid base |
| `force` | Forced write leaves ownership and trace |
| `handover` | Ownership release and transfer |
| `undo` | Exact restore, merge window, capacity, corrupt step |
| `residue-over` | Layer outlives segment; audio tail |
| `residue-under` | Phase reset; camera jump |
| `residue-stagnation` | Repeated frame; repeated action |
| `determinism` | Same input, same output, repeated runs |
| `legacy` | No metadata reads as `rev = 0` |

## Naming

```
<category>/<short-kebab-case-name>.json
```

Examples:

```
conflict/foreign-owner-rejects.json
conflict/stale-base-rejects.json
force/force-keeps-owner.json
undo/undo-restores-preimage.json
residue-over/layer-outlives-segment.json
residue-under/phase-reset.json
residue-stagnation/three-identical-shots.json
```

## What a runner must do

A runner is any program that reads a fixture and checks the implementation against `then`. It SHOULD:

1. Load the fixture and validate its shape.
2. Construct the document from `given`.
3. Apply `when.operation` or run `when.audit`.
4. Compare `ok`, `rev`, `conflict`, `contentUnchanged`, `activity`, and `findings`.
5. Report a pass or a diff.

A runner MUST NOT depend on a specific language, framework, or storage engine.

## Contributing a fixture

The best fixtures are counterexamples. If you can construct a case where a reasonable implementation would diverge from SCR-1, that case belongs here.

Open an issue with the `conformance` label, or send a pull request with:

- the fixture JSON,
- a one-paragraph explanation of what it pins,
- the level it targets.

Fixtures are normative. If a fixture and the prose disagree, the fixture wins until the prose is corrected.
