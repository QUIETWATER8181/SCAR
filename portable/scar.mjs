// Portable SCR-2 subset: explicit read sets, direct rules, optional guards and undo.
// The host supplies trusted identities. No I/O, dependency inference or persistence.
function requireValue(condition, message) {
  if (!condition) throw new TypeError(message)
}
const own = (obj, key) => obj != null && Object.hasOwn(obj, key)
const get = (obj, key) => own(obj, key) ? obj[key] : undefined
const object = x => x !== null && typeof x === 'object' && !Array.isArray(x) &&
  [Object.prototype, null].includes(Object.getPrototypeOf(x))
const named = x => typeof x === 'string' && x.length > 0
const actor = who => named(who) && /^(?:agent|user):.+/u.test(who)
const copy = x => structuredClone(x)
const clean = (obj, allowed) => requireValue(object(obj) &&
  Object.keys(obj).every(k => allowed.includes(k)), 'invalid or unsupported option')

// Compare Unicode code points, including IDs outside the BMP.
function compare(x, y) {
  const a = [...x], b = [...y]
  for (let i = 0; i < Math.min(a.length, b.length); i++) {
    const d = a[i].codePointAt(0) - b[i].codePointAt(0)
    if (d) return d
  }
  return a.length - b.length
}
const sorted = iterable => [...new Set(iterable)].sort(compare)

function json(value, stack = new Set()) {
  if (value === null || ['string', 'boolean'].includes(typeof value)) return
  if (typeof value === 'number') {
    requireValue(Number.isFinite(value) && (!Number.isInteger(value) || Number.isSafeInteger(value)), 'invalid number')
    return
  }
  requireValue(!stack.has(value) && (object(value) || Array.isArray(value)), 'expected JSON')
  stack.add(value)
  if (Array.isArray(value)) {
    for (const item of value) json(item, stack)
  } else {
    for (const item of Object.values(value)) json(item, stack)
  }
  stack.delete(value)
}

function validate(elements, deleting = false) {
  requireValue(object(elements), 'object required')
  for (const [key, value] of Object.entries(elements))
    requireValue(named(key) && (object(value) || (deleting && value === null)), 'invalid element')
  json(elements)
}

function equal(a, b, epsilon = 0) {
  if (a === b) return true
  if (typeof a === 'number' && typeof b === 'number') return Math.abs(a - b) <= epsilon
  if (Array.isArray(a) && Array.isArray(b))
    return a.length === b.length && a.every((v, i) => equal(v, b[i], epsilon))
  if (!object(a) || !object(b)) return false
  const keys = Object.keys(a)
  return keys.length === Object.keys(b).length && keys.every(k => own(b, k) && equal(a[k], b[k], epsilon))
}

export function audit(elements, rules) {
  validate(elements)
  requireValue(Array.isArray(rules), 'rules must be an array')
  const result = new Map()
  for (const rule of rules) {
    const {id, mode, severity = 'warning', field, epsilon = 0} = rule
    requireValue(named(id) && !result.has(id), 'empty or duplicate rule ID')
    requireValue(['warning', 'error'].includes(severity), 'unknown severity')
    const timing = mode === 'ended' || mode === 'deadline'
    const sides = timing ? ['item', 'boundary'] : ['left', 'right']
    const inputs = sides.map(k => rule[k])
    requireValue(inputs.every(named), 'missing target')
    clean(rule, ['id', 'mode', 'severity', ...sides, ...(timing ? [] : ['field', 'epsilon'])])
    const [left, right] = inputs.map(key => get(elements, key))
    let code = 'OK', evidence = {}
    if (timing) {
      const start = get(left, 'start') ?? null
      const end = get(left, 'end') ?? null
      const at = get(right, 'at') ?? null
      evidence = mode === 'deadline' ? {end, at} : {start, end, at}
      if (!Object.values(evidence).every(Number.isFinite) || (mode === 'ended' && start > end)) {
        code = 'UNVERIFIED'
      } else if (end > at && (mode === 'deadline' || start < at)) {
        code = mode === 'deadline' ? 'DEADLINE_MISS' : 'OVER_CARRY'
        evidence.overBy = end - at
      }
    } else {
      requireValue(['continuous', 'changed'].includes(mode) && named(field), 'invalid mode or field')
      requireValue(Number.isFinite(epsilon) && epsilon >= 0, 'invalid epsilon')
      if (own(left, field)) evidence.left = copy(left[field])
      if (own(right, field)) evidence.right = copy(right[field])
      const count = Object.keys(evidence).length
      if (count !== 2) code = count && mode === 'continuous' ? 'UNDER_CARRY' : 'UNVERIFIED'
      else if (equal(evidence.left, evidence.right, epsilon)) code = mode === 'continuous' ? 'OK' : 'STAGNATION'
      else if (mode === 'continuous') code = 'UNDER_CARRY'
    }
    result.set(id, {code, severity, inputs, evidence})
  }
  return Object.fromEntries(sorted(result.keys()).map(id => [id, result.get(id)]))
}

export function delta(before, after) {
  const keys = sorted(Object.keys(before))
  requireValue(equal(keys, sorted(Object.keys(after))), 'policy changed')
  const changes = []
  for (const rule of keys) {
    const a = before[rule], b = after[rule]
    if (equal(a, b) || (a.code === 'OK' && b.code === 'OK')) continue
    let kind
    if (b.code === 'UNVERIFIED') kind = a.code === b.code ? 'unverified' : 'lostCoverage'
    else if (b.code === 'OK') kind = a.code === 'UNVERIFIED' ? 'verified' : 'resolved'
    else if (['UNVERIFIED', 'OK'].includes(a.code)) kind = 'introduced'
    else if (a.code === b.code && ['OVER_CARRY', 'DEADLINE_MISS'].includes(b.code) &&
             b.evidence.overBy > a.evidence.overBy) kind = 'worsened'
    else kind = 'updated'
    changes.push({rule, kind, before: copy(a), after: copy(b)})
  }
  return changes
}

export class ScarDocument {
  #elements
  #owners
  #guard
  #rules
  #checks
  #rev = 0
  #changed = new Map()
  #receipts = new WeakSet()
  #history = []
  #stack = []

  constructor(options) {
    clean(options, ['elements', 'owners', 'guard', 'rules'])
    const {elements, owners = {}, rules = [], guard = false} = options
    validate(elements)
    requireValue(typeof guard === 'boolean', 'expected guard boolean')
    requireValue(object(owners) && Object.entries(owners).every(([k, who]) => own(elements, k) && actor(who)),
                 'bad initial ownership')
    this.#elements = copy(elements)
    this.#owners = new Map(Object.entries(owners))
    this.#guard = guard
    this.#rules = copy(rules)
    this.#checks = audit(elements, rules)
  }

  state() {
    return copy({elements: this.#elements, owners: Object.fromEntries(this.#owners), rev: this.#rev,
      lastChanged: Object.fromEntries(this.#changed), checks: this.#checks})
  }

  events() { return copy(this.#history) }

  read(ids = null) {
    requireValue(ids === null || (Array.isArray(ids) && ids.every(named)), 'expected IDs or null')
    const scope = ids === null ? null : Object.freeze(sorted(ids))
    const values = Object.fromEntries((scope ?? Object.keys(this.#elements)).map(k =>
      [k, copy(get(this.#elements, k) ?? null)]))
    const result = Object.freeze({rev: this.#rev, ids: scope, values})
    this.#receipts.add(result)
    return result
  }

  #decide(who, basis, patch, options) {
    requireValue(actor(who), 'invalid writer')
    clean(options, ['approval', 'pending'])
    const {approval = null, pending = []} = options
    requireValue(Array.isArray(pending) && pending.every(named), 'invalid pending set')
    const reads = Array.isArray(basis) ? basis : [basis]
    requireValue(reads.length && reads.every(v => this.#receipts.has(v)), 'foreign or missing basis')
    validate(patch, true)
    const targets = sorted(Object.keys(patch))
    requireValue(targets.length, 'empty patch')
    const baseRev = Math.min(...reads.map(v => v.rev))
    const global = reads.some(v => v.ids === null)
    const deps = sorted([...targets, ...reads.flatMap(v => v.ids ?? [])])
    const staleIds = deps.filter(k => (this.#changed.get(k) ?? 0) > baseRev)
    const foreignIds = targets.filter(k => this.#owners.has(k) && this.#owners.get(k) !== who)
    const trace = {who, baseRev, readIds: global ? null : deps, patch: copy(patch), approval}
    const reject = code => ({event: {kind: 'yielded', ok: false, code, ids: targets, staleIds, foreignIds, ...trace}})
    if (pending.some(k => global || deps.includes(k))) return reject('BUSY')
    if (approval !== null && (!actor(approval) || !approval.startsWith('user:') || baseRev !== this.#rev))
      return reject('INVALID_APPROVAL')
    if (foreignIds.length && approval === null) return reject('FOREIGN_OWNER')
    if (staleIds.length || (global && baseRev !== this.#rev)) return reject('STALE_REV')
    const proposed = new Map(Object.entries(this.#elements))
    for (const [key, value] of Object.entries(trace.patch))
      if (value === null) proposed.delete(key)
      else proposed.set(key, value)
    const ids = targets.filter(k => !equal(get(this.#elements, k), proposed.get(k)))
    if (!ids.length) return reject('NO_CHANGE')
    const elements = Object.fromEntries(proposed)
    const checks = audit(elements, this.#rules)
    const effects = delta(this.#checks, checks)
    if (this.#guard && effects.some(e => e.after.severity === 'error' &&
        ['introduced', 'worsened', 'lostCoverage'].includes(e.kind)))
      return {event: {...reject('BOUNDARY_REGRESSION').event, effects}}
    const owners = new Map(this.#owners)
    if (who.startsWith('user:')) for (const key of ids) if (!owners.has(key)) owners.set(key, who)
    return {event: {kind: 'write', ok: true, ids, effects, ...trace}, elements, owners, checks}
  }

  #publish({event, elements, owners, checks}) {
    if (event.ok) {
      if (event.kind === 'undo') this.#stack.pop()
      else if (event.kind !== 'handover') this.#stack.push(this.#elements)
      this.#rev++
      this.#elements = elements
      this.#owners = owners
      this.#checks = checks
      for (const k of event.ids) this.#changed.set(k, this.#rev)
    }
    const entry = {seq: this.#history.length + 1, rev: this.#rev, ...event}
    this.#history.push(copy(entry))
    return copy(entry)
  }

  preview(who, basis, patch, options = {}) {
    const {event} = this.#decide(who, basis, patch, options)
    const {patch: ignoredPatch, approval: ignoredApproval, ...report} = event
    return copy({...report, preview: true, rev: this.#rev, projectionRev: this.#rev + Number(report.ok)})
  }

  write(who, basis, patch, options = {}) { return this.#publish(this.#decide(who, basis, patch, options)) }

  handover(who, key, to = null) {
    requireValue(actor(who) && this.#owners.get(key) === who && who !== to && (to === null || actor(to)),
                 'invalid transfer')
    const owners = new Map(this.#owners)
    if (to === null) owners.delete(key)
    else owners.set(key, to)
    return this.#publish({event: {kind: 'handover', ids: [key], ok: true, effects: [], who, to},
      elements: this.#elements, owners, checks: this.#checks})
  }

  #replace(kind, elements) {
    validate(elements)
    const keys = sorted([...Object.keys(elements), ...Object.keys(this.#elements)])
    const ids = keys.filter(k => !equal(get(elements, k), get(this.#elements, k)))
    const patch = Object.fromEntries(ids.map(k => [k, get(elements, k) ?? null]))
    const checks = audit(elements, this.#rules)
    const effects = delta(this.#checks, checks)
    return this.#publish({event: {kind, ids, ok: true, effects, who: 'system', patch},
      elements, owners: this.#owners, checks})
  }

  restore(elements) { return this.#replace('restore', copy(elements)) }
  undo() { return this.#stack.length ? this.#replace('undo', this.#stack.at(-1)) : null }
}
