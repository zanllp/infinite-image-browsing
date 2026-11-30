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
const { normalizeFolderKey, resolveFolderSort } = exportsObj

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
