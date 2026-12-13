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
const { resolveTopicSearchParams, topicSearchResultParamsDiffer, createDebouncedSave, createCacheQueryGuard, createScheduledCachedReload } =
  mod.exports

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

// Review finding 2: only the newest cache query's answer may be adopted.
test('a late cache answer after a newer query is dropped', () => {
  const guard = createCacheQueryGuard()
  const seqOld = guard.start() // query for the old values
  const seqNew = guard.start() // query for the new values starts later
  assert.equal(guard.isLatest(seqOld), false)
  assert.equal(guard.isLatest(seqNew), true)
})

test('invalidate drops pending answers; a query started after it is latest again', () => {
  const guard = createCacheQueryGuard()
  const seq = guard.start()
  guard.invalidate() // e.g. refresh() started a clustering job
  assert.equal(guard.isLatest(seq), false)
  const seq2 = guard.start()
  assert.equal(guard.isLatest(seq2), true)
})

// Second review findings 1 and 2: a value change drops the running cache
// query and ends its loading state before the signature comparison decides
// about a new check — but only while its values are no longer the current
// ones (a live check found that dropping them unconditionally also kills the
// initial query: the watcher fires for the remembered values the page just
// loaded, their signature equals the running query's, and no new check starts).
// The fake load mirrors loadCached(): it registers a query number, remembers
// the query values, adopts an answer only while it is the newest, and clears
// the loading state only for the newest query. The fake onInvalidate mirrors
// the component's helper that refresh() and the schedule call.
const cacheState = (sig) => ({
  guard: createCacheQueryGuard(),
  currentSig: sig,
  lastCachedSig: sig,
  displayedSig: sig,
  runningSig: '',
  cacheLoading: false,
  queries: 0,
  running: []
})

const makeCacheReload = (t, state) => {
  // Mirrors loadCached(): starts a query for the current values. The initial
  // query when the page opens is started directly (not through the factory)
  // and uses the same path.
  const startQuery = () => {
    state.queries += 1
    const seq = state.guard.start()
    const sig = state.currentSig
    state.runningSig = sig
    state.cacheLoading = true
    state.running.push({
      seq,
      answer: (hit) => {
        // loadCached() adopts only the newest query's answer; its finally
        // clears the loading state only for the newest query.
        if (!state.guard.isLatest(seq)) return
        state.lastCachedSig = sig
        state.cacheLoading = false
        if (hit) state.displayedSig = sig
      }
    })
  }
  const reload = createScheduledCachedReload({
    getSignature: () => state.currentSig,
    getLastCachedSig: () => state.lastCachedSig,
    getRunningSig: () => state.runningSig,
    load: startQuery,
    onInvalidate: () => {
      state.guard.invalidate()
      state.cacheLoading = false
    },
    setTimer: t.setTimer,
    clearTimer: t.clearTimer
  })
  return Object.assign(reload, { startQuery })
}

test('returning to the displayed values drops the running query instead of adopting its late answer', async () => {
  const t = fakeTimers()
  const sig = (th) => JSON.stringify([th, 2])
  const state = cacheState(sig(0.9))
  const reload = makeCacheReload(t, state)

  state.currentSig = sig(0.91)
  reload.schedule() // check for 0.91 pending
  assert.equal(t.hasPending(), true)
  await t.flush() // timer fired: the query for 0.91 is running
  assert.equal(state.queries, 1)
  assert.equal(state.cacheLoading, true)

  // Maintainer's flow: back to the displayed values while the query runs.
  state.currentSig = sig(0.9)
  reload.schedule()
  // No new check starts (the displayed values were the last cached ones), the
  // running query is dropped and its loading state ends.
  assert.equal(t.hasPending(), false)
  assert.equal(state.queries, 1)
  assert.equal(state.cacheLoading, false)

  // The late answer for 0.91 is not adopted: cards and field stay 0.9.
  state.running[0].answer(true)
  assert.equal(state.lastCachedSig, sig(0.9))
  assert.equal(state.displayedSig, sig(0.9))
})

test('a value change while a query is running ends its loading state', async () => {
  const t = fakeTimers()
  const sig = (th) => JSON.stringify([th, 2])
  const state = cacheState(sig(0.9))
  const reload = makeCacheReload(t, state)

  state.currentSig = sig(0.91)
  reload.schedule()
  await t.flush() // the query for 0.91 is running
  assert.equal(state.cacheLoading, true)

  // Another value change drops the running query immediately: the loading
  // state ends before the new check starts.
  state.currentSig = sig(0.92)
  reload.schedule()
  assert.equal(state.cacheLoading, false)
  assert.equal(t.hasPending(), true) // check for 0.92 pending
  await t.flush()
  assert.equal(state.queries, 2)

  // The late answer for 0.91 is dropped, the one for 0.92 is adopted.
  state.running[0].answer(true)
  assert.equal(state.displayedSig, sig(0.9))
  state.running[1].answer(true)
  assert.equal(state.displayedSig, sig(0.92))
  assert.equal(state.cacheLoading, false)
})

test('a new value starts a check after the delay and its answer is adopted', async () => {
  const t = fakeTimers()
  const sig = (th) => JSON.stringify([th, 2])
  const state = cacheState(sig(0.9))
  const reload = makeCacheReload(t, state)

  state.currentSig = sig(0.89)
  reload.schedule()
  assert.equal(t.hasPending(), true)
  assert.equal(state.queries, 0) // nothing runs before the delay
  await t.flush()
  assert.equal(state.queries, 1)
  assert.equal(state.cacheLoading, true)

  state.running[0].answer(true)
  assert.equal(state.lastCachedSig, sig(0.89))
  assert.equal(state.displayedSig, sig(0.89))
  assert.equal(state.cacheLoading, false)

  // The values are cached now: another schedule starts no new check.
  reload.schedule()
  assert.equal(t.hasPending(), false)
  assert.equal(state.queries, 1)
})

test('a pending check is cancelled when the values return before it starts', async () => {
  const t = fakeTimers()
  const sig = (th) => JSON.stringify([th, 2])
  const state = cacheState(sig(0.9))
  const reload = makeCacheReload(t, state)

  state.currentSig = sig(0.91)
  reload.schedule() // check for 0.91 pending
  // Back to the displayed values before the check starts: the pending timer
  // is cancelled, so no check runs for the abandoned values.
  state.currentSig = sig(0.9)
  reload.schedule()
  assert.equal(t.hasPending(), false)
  await t.flush()
  assert.equal(state.queries, 0)

  // A later change starts its check again.
  state.currentSig = sig(0.92)
  reload.schedule()
  await t.flush()
  assert.equal(state.queries, 1)
  assert.equal(state.cacheLoading, true)
})

test('the initial query for remembered values survives a watcher-triggered schedule', async () => {
  const t = fakeTimers()
  const sig = (th) => JSON.stringify([th, 2])
  const state = cacheState(sig(0.9))
  const reload = makeCacheReload(t, state)

  // Opening the page with remembered values 0.89: loadParamsFromBackend sets
  // values and last cached signature; loadCached() starts query 1 directly
  // for them. The values differ from the hardcoded defaults, so the watcher
  // fires a microtask later and calls schedule().
  state.currentSig = sig(0.89)
  state.lastCachedSig = sig(0.89)
  state.displayedSig = '' // no result displayed yet
  reload.startQuery()
  assert.equal(state.queries, 1)
  assert.equal(state.cacheLoading, true)

  // The schedule must not drop the running query: its values are the current
  // ones, and they are the last cached ones — no new check, loading continues.
  reload.schedule()
  assert.equal(t.hasPending(), false)
  assert.equal(state.queries, 1)
  assert.equal(state.cacheLoading, true)

  // Its answer is adopted: the cached result shows, the spinner ends.
  state.running[0].answer(true)
  assert.equal(state.displayedSig, sig(0.89))
  assert.equal(state.cacheLoading, false)
})
