// Run the portable JSON vectors with Node. Use --stdin for cross-runtime traces.
import { readFileSync } from 'node:fs'
import assert from 'node:assert/strict'
import { ScarDocument } from './scar.mjs'

const stdin = process.argv.includes('--stdin')
const input = stdin ? 0 : new URL('../conformance/cases/transitions.json', import.meta.url)
const cases = JSON.parse(readFileSync(input, 'utf8'))
const out = []
for (const {name, given, steps} of cases) {
  const d = new ScarDocument(given)
  const bases = new Map()
  const trace = []
  for (const [index, s] of steps.entries()) {
    const label = name + ' #' + index
    if ('read' in s) {
      bases.set(s.read, d.read(s.ids))
      continue
    }
    let event
    if ('write' in s) {
      const args = [s.who ?? 'agent:a', Array.isArray(s.write) ? s.write.map(k => bases.get(k)) : bases.get(s.write),
        s.patch, {approval: s.approval ?? null, pending: s.pending ?? []}]
      const prev = d.state()
      const count = d.events().length
      const p = d.preview(...args)
      assert.deepEqual(prev, d.state(), label)
      assert.equal(count, d.events().length, label)
      event = d.write(...args)
      assert.equal(event.ok, p.ok, label)
      assert.deepEqual(event.effects, p.effects, label)
      assert.equal(event.rev, p.projectionRev, label)
    } else if ('handover' in s) event = d.handover(s.who, s.handover, s.to)
    else if ('restore' in s) event = d.restore(s.restore)
    else if (s.undo === true) event = d.undo()
    else throw new TypeError('unknown step: ' + label)
    const state = d.state()
    if (event !== null) {
      assert.deepEqual(d.events().at(-1), event, label)
      const actual = {...event, elements: state.elements, owners: state.owners,
        effectKinds: (event.effects ?? []).map(e => e.kind),
        checks: Object.fromEntries(Object.entries(state.checks).map(([k, v]) => [k, v.code]))}
      for (const [k, v] of Object.entries(s.expect ?? {})) {
        assert(Object.hasOwn(actual, k), label + ' missing field ' + k)
        assert.deepEqual(actual[k], v, label + ' ' + k)
      }
    } else if (s.expect) throw new Error('missing result: ' + label)
    trace.push({event, state})
  }
  out.push({name, trace})
}

const a = new ScarDocument({elements: {a: {}}})
const b = new ScarDocument({elements: {a: {}}})
assert.throws(() => b.write('agent:x', a.read(), {a: {x: 1}}), /foreign/)
assert.throws(() => a.write('agent:x', a.read(), {a: {x: 1}}, {force: true}), /unsupported/)
assert.throws(() => a.write('agent:x', a.read(), {a: {x: NaN}}), /number/)
assert.throws(() => new ScarDocument({elements: {}, infer: true}), /unsupported/)
assert.throws(() => new ScarDocument({elements: {}, rules: [{mode: 'unknown', id: 'r'}]}))
const write = a.write('user:a', a.read(), {a: {x: 1}})
write.patch.a.x = 3
assert.equal(a.state().elements.a.x, 1)
if (stdin) process.stdout.write(JSON.stringify(out))
else console.log(JSON.stringify({cases: out.length, steps: out.reduce((n, t) => n + t.trace.length, 0)}))
