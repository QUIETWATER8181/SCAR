# Local read-only agent interface

Run `python -m reference.agent INPUT` from a checkout, or `python scar.pyz agent INPUT` from a bundle. A session reads exactly the host-selected file. Add `--project` to interpret a JSON document with `elements` or a timeline project. Omit it to inspect a normal artifact. Commands use one UTF-8 JSON object per line on standard input. Each response is a JSON line on standard output.

No server, URL, model key, terminal or client-selected path is required. A caller should pin an authorized file, set a maximum response size, constrain local decoding resources, and treat all returned document data as untrusted text. This program is a tool bridge, not an authentication layer.

## Conversation

1. Send `{"op":"describe"}`. Retain `source` from the reply. The session lists the available operations for the selected input.
2. Send `{"op":"search","query":"rotor"}` or `{"op":"map"}` to find a locator. A search can return a tie. Check `count` and `topTies`.
3. For every other request send `expect` equal to that literal source fingerprint. The session hashes the host-selected file again. A changed file requires another discovery call. The old cursor cannot be applied to a different result.
4. Requests may include `budget` up to the session cap, and the opaque `cursor` copied from a non-null `next` value. A cursor must be used with the same query, selection and proposal. Collect fragments by ID and concatenate by offset before decoding the original JSON object. Null `next` ends a response.

The cap defaults to 4,096 serialized UTF-8 bytes excluding the terminating newline. Minimum request budget is 128 and some row headers need more than that. `--encoding o200k_base` switches to the named tokenizer and can require an initial vocabulary download. Request bytes, prompts, reasoning, and model output formatting are separate. The cap is on messages returned to the client, not on file or process memory.

## Operations

| Operation | Extra arguments | Response |
|---|---|---|
| describe | None | Capabilities for this pinned input and current source |
| map | None | ID, title, character count, projection digest |
| search | query | Ranked excerpts with count and ties |
| read | ids, optional fields | Exact projected rows. Requested top-level fields only when fields is supplied. |
| select | paths | Named nested selections, presence flags and values |
| audit | None | Non-OK baseline checks including missing evidence |
| explain | id | One rule, current observation, watched fields |
| schema | None | Field roles, value shapes and possible references. Values omitted. |
| context | ids | Upstream closure. Roots first, then one shortest path to each input. |
| impact | ids | Downstream closure without raw values |
| preview | changes, optional suggest | Read-only transition summary, effects, baseline issues and possible alternative |
| preview-fields | paths, changes | Field-based preview of a logical document |

Only a project enables audit, explain and preview. Context, impact and schema require dependency inference. A timeline has a fixed structure and uses its own partial field edits in preview. A direct logical document uses whole-row replacement in preview and the [field selection language](SCR-2-incremental.md#2-bounded-field-selections) in preview-fields. No operation commits a write. The review identity is fixed to `agent:review`.

The following example uses a live fingerprint. Run it from a source checkout. For the wheel, import from `scar_local.agent` and supply a path to the example.

```python
from reference.agent import Session

s = Session("examples/timeline.json", project=True)
stamp = s.handle({"op": "describe"})["source"]
summary = s.handle({
    "op": "preview",
    "expect": stamp,
    "changes": {"open": {"frames": 100}},
    "budget": 512
})
print(summary["rows"][0])
```

An error line carries `error` with a short message, without returning native paths or a traceback. An unknown action, extra authority field, invalid cursor or stale fingerprint cannot write state. Errors do not end a healthy session.

## Boundaries

File snapshots can change immediately after a check. The response always names its captured input. Native writeback is out of scope. A host wishing to apply a change must return to its authoritative document, bind all influencing reads and repeat the decision. A preview, source digest or serialized selection is insufficient to authorize a write.
