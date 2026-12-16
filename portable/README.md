# Independent JavaScript profile

[scar.mjs](scar.mjs) is a dependency-free ES module. Use a runtime with private class fields, structuredClone, Object.hasOwn and Array.at. Node is needed only for the included test driver.

```js
import { ScarDocument } from './scar.mjs'

const project = new ScarDocument({
  elements: { input: { value: 2 }, result: { value: 4 } }
})
const read = project.read(['input', 'result'])
project.write('user:author', project.read(['input']), { input: { value: 3 } })
const report = project.preview('agent:a', read, { result: { value: 8 } })
console.log(report.code, report.staleIds)
```

Each read includes the revision, explicit IDs and copies of the requested values. A null set is global. Keep the returned receipt on the host. Multiple reads can be passed as an array. Do not grant a model direct access to the write, handover or approval arguments. A host remains responsible for verifying the actor and one-time approval.

Implemented here:

- Global and explicit-set read bases, ownership, approval, pending edits and rejected intent.
- Whole-row writes, handover, undo and restore.
- Direct ended, deadline, continuous and changed rules. Full recomputation, optional guard and preview.
- Standalone `audit(elements, rules)` and `delta(previous, candidate)`.

The module deliberately rejects unsupported constructor options. It does not implement the Python inference graph, derived observations, incremental checks, disk journal, native file projections or agent adapter.

Use plain JSON values with unique scalar keys and finite, interoperable numbers. JS numbers cannot preserve an integer vs decimal representation such as 1 vs 1.0 or the sign of serialized zero. Avoid mixed representations, unpaired surrogates and integers outside the JS safe range. Cross-runtime checks compare decoded decisions, observations and history. There is no cross-language cryptographic hash compatibility claim.

From the repository root:

```sh
node portable/check.mjs
python tools/compare_runtimes.py --seeds 100 --steps 100
```

The JavaScript checker runs the shared JSON histories and tests mutation isolation. The Python comparison runs both implementations on the same data and checks each complete event and post-transition state.
