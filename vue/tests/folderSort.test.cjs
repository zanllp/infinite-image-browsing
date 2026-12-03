const assert = require('node:assert/strict')
const { readFileSync } = require('node:fs')
const { join } = require('node:path')
const { test } = require('node:test')
const { runInNewContext } = require('node:vm')
const ts = require('typescript')

// folderSort.ts has no imports at runtime (SortMethod is type-only), so it runs as-is.
const source = ts.transpileModule(
  readFileSync(join(__dirname, '../src/page/fileTransfer/folderSort.ts'), 'utf8'),
  { compilerOptions: { module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2020 } }
).outputText
const exportsObj = {}
runInNewContext(source, { exports: exportsObj, require: () => { throw new Error('unexpected require') } })
const { applyFolderSortChoice, normalizeFolderKey, resolveFolderSort, resolveFolderSortHint, resolveFolderSortSource, resolveInheritedSort } = exportsObj

test('normalizeFolderKey', () => {
  assert.equal(normalizeFolderKey('/a/b/'), '/a/b')
  assert.equal(normalizeFolderKey('/a//b'), '/a/b')
  assert.equal(normalizeFolderKey('/'), '/')
  assert.equal(normalizeFolderKey(''), '')
  assert.equal(normalizeFolderKey('C:\\x\\y\\'), 'C:/x/y')
  assert.equal(normalizeFolderKey('C:/x'), 'C:/x')
  assert.equal(normalizeFolderKey('C:'), 'C:/')
  assert.equal(normalizeFolderKey('C:\\'), 'C:/')
})

test('resolveFolderSort: exact folder wins', () => {
  assert.equal(resolveFolderSort({ '/a/b': 'name-asc' }, '/a/b/', 'date-desc'), 'name-asc')
})

test('resolveFolderSort: inherits from parent and grandparent', () => {
  assert.equal(resolveFolderSort({ '/a': 'name-asc' }, '/a/b/c', 'date-desc'), 'name-asc')
  assert.equal(resolveFolderSort({ '/a': 'name-asc' }, '/a/b', 'date-desc'), 'name-asc')
})

test('resolveFolderSort: nearest ancestor wins over a farther one', () => {
  const map = { '/a': 'name-asc', '/a/b': 'size-desc' }
  assert.equal(resolveFolderSort(map, '/a/b/c', 'date-desc'), 'size-desc')
  assert.equal(resolveFolderSort(map, '/a/x', 'date-desc'), 'name-asc')
})

test('resolveFolderSort: root entry applies to everything', () => {
  assert.equal(resolveFolderSort({ '/': 'shuffle' }, '/a/b', 'date-desc'), 'shuffle')
  assert.equal(resolveFolderSort({ '/': 'shuffle' }, '/', 'date-desc'), 'shuffle')
})

test('resolveFolderSort: no entry falls back', () => {
  assert.equal(resolveFolderSort({}, '/a/b', 'date-desc'), 'date-desc')
  assert.equal(resolveFolderSort({ '/x': 'shuffle' }, '/a/b', 'date-desc'), 'date-desc')
  assert.equal(resolveFolderSort({ '/a/bc': 'shuffle' }, '/a/b', 'date-desc'), 'date-desc')
  assert.equal(resolveFolderSort({}, '', 'date-desc'), 'date-desc')
})

test('resolveFolderSort: Windows paths', () => {
  assert.equal(resolveFolderSort({ 'C:/a': 'name-asc' }, 'C:\\a\\b\\', 'date-desc'), 'name-asc')
  assert.equal(resolveFolderSort({ 'C:/': 'shuffle' }, 'C:/a/b', 'date-desc'), 'shuffle')
  assert.equal(resolveFolderSort({ 'C:/': 'shuffle' }, 'C:', 'date-desc'), 'shuffle')
  assert.equal(resolveFolderSort({ 'C:/a': 'name-asc' }, 'D:/a', 'date-desc'), 'date-desc')
  assert.equal(resolveFolderSort({ '/': 'shuffle' }, 'C:/a', 'date-desc'), 'date-desc')
})

test('resolveFolderSort: trailing slashes in map keys are not needed', () => {
  // Keys are written by normalizeFolderKey; a lookup with a trailing slash still finds them.
  assert.equal(resolveFolderSort({ '/a/b': 'name-desc' }, '/a/b/', 'date-desc'), 'name-desc')
})

test('resolveInheritedSort: skips the folder\'s own entry', () => {
  assert.equal(resolveInheritedSort({ '/a/b': 'size-desc' }, '/a/b/', 'date-desc'), 'date-desc')
  assert.equal(resolveInheritedSort({ '/a': 'name-asc', '/a/b': 'size-desc' }, '/a/b', 'date-desc'), 'name-asc')
})

test('resolveInheritedSort: ancestor entry, fallback without one, root', () => {
  assert.equal(resolveInheritedSort({ '/a': 'name-asc' }, '/a/b/c', 'date-desc'), 'name-asc')
  assert.equal(resolveInheritedSort({}, '/a/b', 'date-desc'), 'date-desc')
  assert.equal(resolveInheritedSort({ '/': 'shuffle' }, '/', 'date-desc'), 'date-desc')
  assert.equal(resolveInheritedSort({ '/': 'shuffle' }, '/a', 'date-desc'), 'shuffle')
  assert.equal(resolveInheritedSort({}, '', 'date-desc'), 'date-desc')
})

test('resolveInheritedSort: Windows paths', () => {
  assert.equal(resolveInheritedSort({ 'C:/': 'shuffle' }, 'C:', 'date-desc'), 'date-desc')
  assert.equal(resolveInheritedSort({ 'C:/': 'shuffle' }, 'C:/a', 'date-desc'), 'shuffle')
  assert.equal(resolveInheritedSort({ 'C:/a': 'name-asc', 'C:/a/b': 'size-desc' }, 'C:\\a\\b\\', 'date-desc'), 'name-asc')
  assert.equal(resolveInheritedSort({ 'C:/a': 'name-asc' }, 'C:\\a\\', 'date-desc'), 'date-desc')
})

test('applyFolderSortChoice: a pick other than the inherited one is saved', () => {
  const map = { '/a': 'name-asc' }
  applyFolderSortChoice(map, '/a/b/', 'size-desc', 'date-desc')
  assert.equal(map['/a/b'], 'size-desc')
  assert.equal(resolveFolderSort(map, '/a/b', 'date-desc'), 'size-desc')
})

test('applyFolderSortChoice: picking the inherited method removes the own entry', () => {
  const map = { '/a': 'name-asc', '/a/b': 'size-desc' }
  applyFolderSortChoice(map, '/a/b', 'name-asc', 'date-desc')
  assert.equal(Object.prototype.hasOwnProperty.call(map, '/a/b'), false)
  assert.equal(resolveFolderSort(map, '/a/b', 'date-desc'), 'name-asc')
  // the folder follows later changes of its parent again
  map['/a'] = 'name-desc'
  assert.equal(resolveFolderSort(map, '/a/b', 'date-desc'), 'name-desc')
})

test('applyFolderSortChoice: an inherited pick leaves no entry behind', () => {
  const map = {}
  applyFolderSortChoice(map, '/a', 'date-desc', 'date-desc')
  assert.deepEqual(Object.keys(map), [])
  applyFolderSortChoice(map, '/a', 'name-asc', 'date-desc')
  applyFolderSortChoice(map, '/a', 'date-desc', 'date-desc')
  assert.deepEqual(Object.keys(map), [])
})

test('applyFolderSortChoice: a pick equal to the inherited method adds no entry', () => {
  const map = { '/a': 'name-asc' }
  applyFolderSortChoice(map, '/a/b', 'name-asc', 'date-desc')
  assert.deepEqual(Object.keys(map), ['/a'])
})

test('applyFolderSortChoice: Windows paths and trailing slashes', () => {
  const map = { 'C:/a': 'name-asc' }
  applyFolderSortChoice(map, 'C:\\a\\b\\', 'size-desc', 'date-desc')
  assert.equal(map['C:/a/b'], 'size-desc')
  applyFolderSortChoice(map, 'C:/a/b/', 'name-asc', 'date-desc')
  assert.equal(Object.prototype.hasOwnProperty.call(map, 'C:/a/b'), false)
  applyFolderSortChoice(map, '', 'size-desc', 'date-desc')
  assert.equal(Object.prototype.hasOwnProperty.call(map, ''), false)
})

test('resolveFolderSortSource: reports the entry the method comes from', () => {
  const own = resolveFolderSortSource({ '/a': 'name-asc', '/a/b': 'size-desc' }, '/a/b/', 'date-desc')
  assert.equal(own.method, 'size-desc')
  assert.equal(own.from, '/a/b')
  const inherited = resolveFolderSortSource({ '/a': 'name-asc' }, '/a/b/c', 'date-desc')
  assert.equal(inherited.method, 'name-asc')
  assert.equal(inherited.from, '/a')
  const fallback = resolveFolderSortSource({ '/x': 'shuffle' }, '/a/b', 'date-desc')
  assert.equal(fallback.method, 'date-desc')
  assert.equal(fallback.from, null)
  const root = resolveFolderSortSource({ '/': 'shuffle' }, '/a', 'date-desc')
  assert.equal(root.method, 'shuffle')
  assert.equal(root.from, '/')
  const win = resolveFolderSortSource({ 'C:/': 'shuffle' }, 'C:\\a\\b', 'date-desc')
  assert.equal(win.method, 'shuffle')
  assert.equal(win.from, 'C:/')
})

test('resolveFolderSortHint: null when the method equals the fallback', () => {
  assert.equal(resolveFolderSortHint({ '/a': 'date-desc' }, '/a', 'date-desc', 'date-desc'), null)
  assert.equal(resolveFolderSortHint({}, '/a', 'date-desc', 'date-desc'), null)
})

test('resolveFolderSortHint: null without an entry (fallback in use)', () => {
  assert.equal(resolveFolderSortHint({}, '/a', 'name-asc', 'date-desc'), null)
})

test('resolveFolderSortHint: null when the pane method is not what the map gives', () => {
  assert.equal(resolveFolderSortHint({ '/a': 'name-asc' }, '/a', 'size-desc', 'date-desc'), null)
})

test('resolveFolderSortHint: own entry', () => {
  const hint = resolveFolderSortHint({ '/a': 'name-asc' }, '/a/', 'name-asc', 'date-desc')
  assert.equal(hint.method, 'name-asc')
  assert.equal(hint.from, '/a')
  assert.equal(hint.own, true)
})

test('resolveFolderSortHint: inherited from an ancestor', () => {
  const hint = resolveFolderSortHint({ '/a': 'name-asc' }, '/a/b/c', 'name-asc', 'date-desc')
  assert.equal(hint.from, '/a')
  assert.equal(hint.own, false)
})

test('resolveFolderSortHint: inherited from the root and on Windows', () => {
  const root = resolveFolderSortHint({ '/': 'shuffle' }, '/a', 'shuffle', 'date-desc')
  assert.equal(root.from, '/')
  assert.equal(root.own, false)
  const win = resolveFolderSortHint({ 'C:/a': 'name-asc' }, 'C:\\a\\b\\', 'name-asc', 'date-desc')
  assert.equal(win.from, 'C:/a')
  assert.equal(win.own, false)
  const winOwn = resolveFolderSortHint({ 'C:/a': 'name-asc' }, 'C:\\a\\', 'name-asc', 'date-desc')
  assert.equal(winOwn.own, true)
})

test('resolveFolderSortHint in a computed: a new, nearer entry is noticed', async () => {
  // the hint of a pane must follow entries that other panes add to the shared map
  const vue = require('vue')
  const map = vue.reactive({ '/a': 'name-asc' })
  const hint = vue.computed(() => resolveFolderSortHint(map, '/a/b', 'name-asc', 'date-desc'))
  assert.equal(hint.value.from, '/a')
  map['/a/b'] = 'size-desc'
  assert.equal(hint.value, null)
  delete map['/a/b']
  assert.equal(hint.value.from, '/a')

  const empty = vue.reactive({})
  const fromRoot = vue.computed(() => resolveFolderSortHint(empty, '/x', 'name-asc', 'date-desc'))
  assert.equal(fromRoot.value, null)
  empty['/'] = 'name-asc'
  assert.equal(fromRoot.value.from, '/')
})
