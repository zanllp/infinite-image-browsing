const assert = require('node:assert/strict')
const { readFileSync } = require('node:fs')
const { join } = require('node:path')
const { test } = require('node:test')
const { runInNewContext } = require('node:vm')
const ts = require('typescript')

// The parameter priority (last chosen values -> environment defaults -> hardcoded
// fallbacks) and the "result belongs to other values" check live in pure functions
// next to the component. Transpile them like the other logic tests and cover the
// rules without mounting TopicSearch.
const source = ts.transpileModule(
  readFileSync(join(__dirname, '../src/page/TopicSearch/topicSearchParams.ts'), 'utf8'),
  { compilerOptions: { module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2020 } }
).outputText
const mod = { exports: {} }
runInNewContext(source, { exports: mod.exports })
const { resolveTopicSearchParams, topicSearchResultParamsDiffer, createDebouncedSave } = mod.exports

// Objects created inside the VM context have another realm's prototype, which
// deepStrictEqual rejects; spread them into host objects before comparing.
const resolved = (saved, defaults) => ({ ...resolveTopicSearchParams(saved, defaults) })

test('saved values win over environment defaults and fallbacks', () => {
  assert.deepEqual(
    resolved({ threshold: 0.75, min_cluster_size: 5 }, { threshold: 0.6, min_cluster_size: 3 }),
    { threshold: 0.75, minClusterSize: 5 }
  )
})

test('without saved values the environment defaults apply', () => {
  assert.deepEqual(resolved(null, { threshold: 0.6, min_cluster_size: 3 }), { threshold: 0.6, minClusterSize: 3 })
  assert.deepEqual(resolved(undefined, { threshold: 0.6, min_cluster_size: 3 }), { threshold: 0.6, minClusterSize: 3 })
  assert.deepEqual(resolved({}, { threshold: 0.8, min_cluster_size: 4 }), { threshold: 0.8, minClusterSize: 4 })
})

test('without saved and environment values the hardcoded fallbacks apply', () => {
  assert.deepEqual(resolved(null, null), { threshold: 0.9, minClusterSize: 2 })
  assert.deepEqual(resolved({}, {}), { threshold: 0.9, minClusterSize: 2 })
  // a single unusable field falls through independently
  assert.deepEqual(resolved({ threshold: 'abc' }, { min_cluster_size: 4 }), { threshold: 0.9, minClusterSize: 4 })
})

test('unusable stored values fall through to the next level', () => {
  assert.deepEqual(
    resolved({ threshold: null, min_cluster_size: '' }, { threshold: 0.6, min_cluster_size: 3 }),
    { threshold: 0.6, minClusterSize: 3 }
  )
  assert.deepEqual(resolved({ threshold: 'abc', min_cluster_size: 'xyz' }, null), { threshold: 0.9, minClusterSize: 2 })
})

test('stored values outside the input range are clamped, not rejected', () => {
  assert.deepEqual(resolved({ threshold: 0.2, min_cluster_size: 0 }, null), { threshold: 0.5, minClusterSize: 1 })
  assert.deepEqual(resolved({ threshold: 1.5, min_cluster_size: 999 }, null), { threshold: 0.99, minClusterSize: 50 })
})

test('numeric strings are accepted', () => {
  assert.deepEqual(resolved({ threshold: '0.8', min_cluster_size: '7' }, null), { threshold: 0.8, minClusterSize: 7 })
})

test('a result with matching parameters does not differ', () => {
  const current = { threshold: 0.9, minClusterSize: 2 }
  assert.equal(topicSearchResultParamsDiffer({ threshold: 0.9, min_cluster_size: 2 }, current), false)
  // float representation noise stays within the tolerance
  assert.equal(topicSearchResultParamsDiffer({ threshold: 0.9 + 1e-10, min_cluster_size: 2 }, current), false)
})

test('a result computed with other parameters differs', () => {
  assert.equal(
    topicSearchResultParamsDiffer({ threshold: 0.75, min_cluster_size: 2 }, { threshold: 0.9, minClusterSize: 2 }),
    true
  )
  assert.equal(
    topicSearchResultParamsDiffer({ threshold: 0.9, min_cluster_size: 3 }, { threshold: 0.9, minClusterSize: 2 }),
    true
  )
})

test('a missing result never differs; missing parameter fields do', () => {
  const current = { threshold: 0.9, minClusterSize: 2 }
  assert.equal(topicSearchResultParamsDiffer(null, current), false)
  // empty results from the backend may lack min_cluster_size -> treated as differing
  assert.equal(topicSearchResultParamsDiffer({ threshold: 0.9 }, current), true)
  assert.equal(topicSearchResultParamsDiffer({}, current), true)
})

// Review finding 1: the debounced save cancels the pending timer before it
// compares with the saved state and stores exactly the values its timer was
// created with. Fake timers keep the race deterministic.
const fakeTimers = () => {
  let pending = null
  return {
    setTimer: (fn) => {
      pending = fn
      return pending
    },
    clearTimer: () => {
      pending = null
    },
    hasPending: () => pending !== null,
    flush: async () => {
      const fn = pending
      pending = null
      if (fn) fn()
      // let the save promise chain settle
      await new Promise((r) => setTimeout(r, 0))
    }
  }
}

const makeSaver = (t, state) =>
  createDebouncedSave({
    getValue: () => state.current,
    signature: (v) => JSON.stringify([v.threshold, v.minClusterSize]),
    save: (v) => {
      state.saved.push({ ...v })
    },
    getLastSavedSig: () => state.lastSavedSig,
    setLastSavedSig: (sig) => {
      state.lastSavedSig = sig
    },
    setTimer: t.setTimer,
    clearTimer: t.clearTimer
  })

test('the maintainer save flow ends with the last chosen values stored', async () => {
  const t = fakeTimers()
  const state = { current: { threshold: 0.9, minClusterSize: 2 }, saved: [], lastSavedSig: JSON.stringify([0.9, 2]) }
  const saver = makeSaver(t, state)

  state.current = { threshold: 0.89, minClusterSize: 2 }
  saver.schedule() // pending save for 0.89
  state.current = { threshold: 0.9, minClusterSize: 2 }
  saver.schedule() // "Default" within the delay: cancels the timer, already saved
  assert.equal(t.hasPending(), false)
  await t.flush()
  assert.deepEqual(state.saved, [])

  state.current = { threshold: 0.89, minClusterSize: 2 }
  saver.schedule() // 0.89 again: must be stored now
  assert.equal(t.hasPending(), true)
  await t.flush()
  assert.deepEqual(state.saved, [{ threshold: 0.89, minClusterSize: 2 }])
  assert.equal(state.lastSavedSig, JSON.stringify([0.89, 2]))
})

test('returning to the saved value cancels a pending save of another value', async () => {
  const t = fakeTimers()
  const state = { current: { threshold: 0.9, minClusterSize: 2 }, saved: [], lastSavedSig: JSON.stringify([0.9, 2]) }
  const saver = makeSaver(t, state)

  state.current = { threshold: 0.89, minClusterSize: 2 }
  saver.schedule() // timer for 0.89
  state.current = { threshold: 0.88, minClusterSize: 2 }
  saver.schedule() // replaces it with a timer for 0.88
  state.current = { threshold: 0.9, minClusterSize: 2 }
  saver.schedule() // back to the saved value: cancels the timer, nothing to save
  assert.equal(t.hasPending(), false)
  await t.flush()
  assert.deepEqual(state.saved, [])
  assert.equal(state.lastSavedSig, JSON.stringify([0.9, 2]))
})

test('the save timer stores the values it was created with, not later ones', async () => {
  const t = fakeTimers()
  const state = { current: { threshold: 0.9, minClusterSize: 2 }, saved: [], lastSavedSig: '' }
  const saver = makeSaver(t, state)

  state.current = { threshold: 0.89, minClusterSize: 2 }
  saver.schedule() // captures 0.89
  state.current = { threshold: 0.85, minClusterSize: 2 } // changed without scheduling
  await t.flush()
  assert.deepEqual(state.saved, [{ threshold: 0.89, minClusterSize: 2 }])
  assert.equal(state.lastSavedSig, JSON.stringify([0.89, 2]))
})
