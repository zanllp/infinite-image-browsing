const assert = require('node:assert/strict')
const { readFileSync } = require('node:fs')
const { join } = require('node:path')
const { test } = require('node:test')
const { runInNewContext } = require('node:vm')
const ts = require('typescript')
const vue = require('vue')

// The watcher on folderSortResolved (the remembered sorting of the pane's folder) in hooks/index.tsx must not run
// sync: its computed reads currLocation, and Vue 3.3 triggers effects in the middle of Array.prototype.pop() (after
// deleting the last item, before setting the length), so a sync watcher would read a stack with a trailing hole and
// throw out of back(). The mechanism is reproduced with real vue reactivity and the real path helpers; the source
// assertions guard the actual code in index.tsx.
const indexSource = readFileSync(join(__dirname, '../src/page/fileTransfer/hooks/index.tsx'), 'utf8')
const pathSource = ts.transpileModule(
  readFileSync(join(__dirname, '../src/util/path.ts'), 'utf8'),
  { compilerOptions: { module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2020 } }
).outputText
const Path = {}
runInNewContext(pathSource, {
  exports: Path,
  require: (name) => {
    assert.equal(name, 'lodash-es')
    return { memoize: (fn) => fn }
  }
})
const folderSourceTs = readFileSync(join(__dirname, '../src/page/fileTransfer/folderSort.ts'), 'utf8')
const FolderSort = {}
runInNewContext(
  ts.transpileModule(folderSourceTs, { compilerOptions: { module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2020 } }).outputText,
  { exports: FolderSort, require: () => { throw new Error('unexpected require') } }
)

// Same flush option as in index.tsx, taken from the source so the test follows the code.
const watchBlock = () => {
  const start = indexSource.indexOf('watch(folderSortResolved,')
  assert.notEqual(start, -1, 'folderSortResolved watcher not found in index.tsx')
  const end = indexSource.indexOf('})', indexSource.indexOf('immediate', start))
  return { start, text: indexSource.slice(start, end + 2) }
}

test('index.tsx: folderSortResolved watcher is not sync', () => {
  const { text } = watchBlock()
  assert.doesNotMatch(text, /flush:\s*['"]sync['"]/)
  assert.match(text, /immediate:\s*true/)
})

test('index.tsx: folderSortResolved watcher is declared before the walker watcher', () => {
  const walkerWatch = indexSource.indexOf('watch([() => props.value.mode')
  assert.notEqual(walkerWatch, -1, 'walker watcher not found in index.tsx')
  assert.ok(watchBlock().start < walkerWatch)
})

test('pop() in a loop (back()) does not throw through the currLocation watcher', async () => {
  const flush = /flush:\s*['"]sync['"]/.test(watchBlock().text) ? 'sync' : 'pre'
  const stack = vue.ref([{ curr: '/' }, { curr: '/a' }, { curr: '/b' }, { curr: '/c' }])
  // as in index.tsx (scanned mode)
  const currLocation = vue.computed(() => stack.value.length === 1
    ? '/'
    : Path.join(...stack.value.map(v => v.curr)))
  const seen = []
  vue.watch(currLocation, loc => { seen.push(loc) }, { immediate: true, flush })
  seen.length = 0

  assert.doesNotThrow(() => {
    while (stack.value.length > 2) stack.value.pop()
  })
  await vue.nextTick()
  assert.equal(stack.value.length, 2)
  assert.equal(Object.keys(stack.value).length, 2, 'no hole left in the stack')
  assert.equal(seen.at(-1), currLocation.value)
  assert.equal(currLocation.value, Path.join('/', '/a'))
})

// Two panes as in index.tsx: one sortMethod ref per pane, the remembered-sorting watcher as declared there, and the
// setter of userSortMethod. Shared reactive global store, like useGlobalStore.
const fallback = 'created-time-desc'
const makeGlobal = (folderSortMethods = {}) => vue.reactive({
  rememberSortPerFolder: true,
  defaultSortingMethod: fallback,
  folderSortMethods
})
const makePane = (global, location = '/a') => {
  const currLocation = vue.ref(location)
  const images = vue.ref(undefined)
  const sortMethod = vue.ref(global.defaultSortingMethod)
  const folderSortResolved = vue.computed(() => {
    if (images.value || !currLocation.value || !global.rememberSortPerFolder) return undefined
    return FolderSort.resolveFolderSort(global.folderSortMethods, currLocation.value, global.defaultSortingMethod)
  })
  vue.watch(folderSortResolved, (method) => {
    if (method !== undefined) sortMethod.value = method
  }, { immediate: true })
  const pick = (method) => {
    sortMethod.value = method
    const key = FolderSort.normalizeFolderKey(currLocation.value)
    if (global.rememberSortPerFolder && !images.value && key) {
      FolderSort.applyFolderSortChoice(global.folderSortMethods, key, method, global.defaultSortingMethod)
    }
  }
  return { currLocation, images, sortMethod, pick }
}

test('two panes on the same folder: a change in one is followed by the other', async () => {
  const global = makeGlobal()
  const a = makePane(global, '/a')
  const b = makePane(global, '/a')
  b.pick('name-asc')
  await vue.nextTick()
  assert.equal(b.sortMethod.value, 'name-asc')
  assert.equal(a.sortMethod.value, 'name-asc')
  a.pick('date-desc')
  await vue.nextTick()
  assert.equal(a.sortMethod.value, 'date-desc')
  assert.equal(b.sortMethod.value, 'date-desc')
})

test('a pick triggers one sortMethod change per pane (one walker build each in walk mode)', async () => {
  const global = makeGlobal()
  const a = makePane(global, '/a')
  const b = makePane(global, '/a')
  const changes = { a: 0, b: 0 }
  vue.watch(a.sortMethod, () => { changes.a++ })
  vue.watch(b.sortMethod, () => { changes.b++ })
  a.pick('name-desc')
  await vue.nextTick()
  assert.deepEqual(changes, { a: 1, b: 1 })
})

test('"Apply to all folders" (map replaced by {}) moves open panes to the default', async () => {
  const global = makeGlobal({ '/a': 'name-asc' })
  const a = makePane(global, '/a')
  const b = makePane(global, '/a')
  assert.equal(a.sortMethod.value, 'name-asc')
  global.folderSortMethods = {}
  await vue.nextTick()
  assert.equal(a.sortMethod.value, fallback)
  assert.equal(b.sortMethod.value, fallback)
})

test('changing the folder loads the remembered sorting of the new folder', async () => {
  const global = makeGlobal({ '/b': 'size-desc' })
  const a = makePane(global, '/a')
  a.currLocation.value = '/b'
  await vue.nextTick()
  assert.equal(a.sortMethod.value, 'size-desc')
  a.currLocation.value = '/c'
  await vue.nextTick()
  assert.equal(a.sortMethod.value, fallback)
})

test('search results (images set) keep the pane method when the map changes', async () => {
  const global = makeGlobal({ '/a': 'name-asc' })
  const a = makePane(global, '/a')
  a.images.value = []
  a.pick('shuffle')
  global.folderSortMethods = { '/a': 'size-asc' }
  await vue.nextTick()
  assert.equal(a.sortMethod.value, 'shuffle')
  a.images.value = undefined
  await vue.nextTick()
  assert.equal(a.sortMethod.value, 'size-asc')
})

test('with remembered sorting off, nothing follows; switching it on again applies the map', async () => {
  const global = makeGlobal({ '/a': 'name-asc' })
  const a = makePane(global, '/a')
  const b = makePane(global, '/a')
  global.rememberSortPerFolder = false
  await vue.nextTick()
  b.pick('size-desc')
  await vue.nextTick()
  assert.equal(a.sortMethod.value, 'name-asc')
  assert.equal(b.sortMethod.value, 'size-desc')
  global.folderSortMethods = { '/a': 'date-asc' }
  await vue.nextTick()
  assert.equal(a.sortMethod.value, 'name-asc')
  assert.equal(b.sortMethod.value, 'size-desc')
  global.rememberSortPerFolder = true
  await vue.nextTick()
  assert.equal(a.sortMethod.value, 'date-asc')
  assert.equal(b.sortMethod.value, 'date-asc')
})
