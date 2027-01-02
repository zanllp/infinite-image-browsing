const assert = require('node:assert/strict')
const { readFileSync } = require('node:fs')
const { join } = require('node:path')
const { test } = require('node:test')
const { runInNewContext } = require('node:vm')
const ts = require('typescript')

const source = ts.transpileModule(
  readFileSync(join(__dirname, '../src/page/fileTransfer/fileSort.ts'), 'utf8'),
  { compilerOptions: { module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2020 } }
).outputText
const exportsObj = {}
runInNewContext(source, {
  exports: exportsObj,
  require: (name) => {
    if (name === '@/i18n') return { t: (key) => key }
    if (name === 'lodash-es') return { shuffle: (values) => values.slice() }
    if (name === 'vue3-ts-util') return {}
    throw new Error(`unexpected require: ${name}`)
  }
})
const { SortMethod, sortFiles, sortMethods } = exportsObj

const date = '2024-01-01 00:00:00'
const createdTime = '2024-01-01 00:00:00'
const file = (name, { type = 'file', mtime, ctime, date: fileDate = date, created_time: fileCreatedTime = createdTime } = {}) => ({
  name,
  type,
  date: fileDate,
  created_time: fileCreatedTime,
  mtime,
  ctime,
  bytes: 0,
  fullpath: `/${name}`,
  size: '-',
  is_under_scanned_path: true
})
const names = (files) => Array.from(files, (item) => item.name)

for (const [method, rawKey] of [
  [SortMethod.DATE_ASC, 'mtime'],
  [SortMethod.DATE_DESC, 'mtime'],
  [SortMethod.CREATED_TIME_ASC, 'ctime'],
  [SortMethod.CREATED_TIME_DESC, 'ctime']
]) {
  test(`${method} compares raw timestamps within one displayed second`, () => {
    const older = file('older', { [rawKey]: 1.1 })
    const newer = file('newer', { [rawKey]: 1.2 })
    const ascending = method.endsWith('asc')
    const sorted = sortFiles(ascending ? [newer, older] : [older, newer], method)
    assert.deepEqual(names(sorted), ascending ? ['older', 'newer'] : ['newer', 'older'])
  })

  test(`${method} uses raw values before display strings when all raw values exist`, () => {
    const displayKey = rawKey === 'mtime' ? 'date' : 'created_time'
    const lower = file('lower', { [rawKey]: 1, [displayKey]: '2024-01-02 00:00:00' })
    const higher = file('higher', { [rawKey]: 2, [displayKey]: '2024-01-01 00:00:00' })
    const ascending = method.endsWith('asc')
    const sorted = sortFiles(ascending ? [higher, lower] : [lower, higher], method)
    assert.deepEqual(names(sorted), ascending ? ['lower', 'higher'] : ['higher', 'lower'])
  })

  test(`${method} breaks exact timestamp ties by name in the selected direction`, () => {
    const first = file('a.txt', { [rawKey]: 1.1 })
    const second = file('b.txt', { [rawKey]: 1.1 })
    const ascending = method.endsWith('asc')
    const sorted = sortFiles(ascending ? [second, first] : [first, second], method)
    assert.deepEqual(names(sorted), ascending ? ['a.txt', 'b.txt'] : ['b.txt', 'a.txt'])
  })

  test(`${method} falls back to display strings when raw values are missing`, () => {
    const earlier = file('earlier', { date: '2024-01-01 00:00:00', created_time: '2024-01-01 00:00:00' })
    const later = file('later', { date: '2024-01-01 00:00:01', created_time: '2024-01-01 00:00:01' })
    const ascending = method.endsWith('asc')
    const sorted = sortFiles(ascending ? [later, earlier] : [earlier, later], method)
    assert.deepEqual(names(sorted), ascending ? ['earlier', 'later'] : ['later', 'earlier'])
  })

  test(`${method} breaks display-string ties by name without raw values`, () => {
    const first = file('a.txt')
    const second = file('b.txt')
    const ascending = method.endsWith('asc')
    const sorted = sortFiles(ascending ? [second, first] : [first, second], method)
    assert.deepEqual(names(sorted), ascending ? ['a.txt', 'b.txt'] : ['b.txt', 'a.txt'])
  })

  test(`${method} breaks name ties when display values are missing`, () => {
    const first = { ...file('a.txt'), date: undefined, created_time: undefined }
    const second = { ...file('b.txt'), date: undefined, created_time: undefined }
    const ascending = method.endsWith('asc')
    const sorted = sortFiles(ascending ? [second, first] : [first, second], method)
    assert.deepEqual(names(sorted), ascending ? ['a.txt', 'b.txt'] : ['b.txt', 'a.txt'])
  })

  test(`${method} sorts display-only entries by string in a mixed list`, () => {
    const displayKey = rawKey === 'mtime' ? 'date' : 'created_time'
    const rawItem = file('raw', { [rawKey]: 0, [displayKey]: '2024-01-01 00:00:00' })
    const earlier = file('earlier', { [displayKey]: '2023-12-31 23:59:59' })
    const later = file('later', { [displayKey]: '2024-01-01 00:00:01' })
    const ascending = method.endsWith('asc')
    const sorted = sortFiles(ascending ? [later, rawItem, earlier] : [earlier, rawItem, later], method)
    assert.deepEqual(names(sorted), ascending ? ['raw', 'earlier', 'later'] : ['later', 'earlier', 'raw'])
  })

  test(`${method} preserves raw ordering with a legacy entry`, () => {
    const displayKey = rawKey === 'mtime' ? 'date' : 'created_time'
    const lower = file('lower', { [rawKey]: 1, [displayKey]: '2024-01-02 00:00:00' })
    const higher = file('higher', { [rawKey]: 2, [displayKey]: '2024-01-01 00:00:00' })
    const legacy = file('legacy', { [displayKey]: '2023-12-31 23:59:59' })
    const ascending = method.endsWith('asc')
    const sorted = sortFiles(ascending ? [higher, legacy, lower] : [lower, legacy, higher], method)
    assert.deepEqual(names(sorted), ascending ? ['lower', 'higher', 'legacy'] : ['legacy', 'higher', 'lower'])
  })

  test(`${method} breaks raw ties by name with a legacy entry`, () => {
    const displayKey = rawKey === 'mtime' ? 'date' : 'created_time'
    const first = file('a.txt', { [rawKey]: 1, [displayKey]: '2024-01-02 00:00:00' })
    const second = file('b.txt', { [rawKey]: 1, [displayKey]: '2024-01-01 00:00:00' })
    const legacy = file('legacy', { [displayKey]: '2023-12-31 23:59:59' })
    const ascending = method.endsWith('asc')
    const sorted = sortFiles(ascending ? [second, legacy, first] : [first, legacy, second], method)
    assert.deepEqual(names(sorted), ascending ? ['a.txt', 'b.txt', 'legacy'] : ['legacy', 'b.txt', 'a.txt'])
  })

  test(`${method} keeps mixed raw and display values transitive`, () => {
    const display = '2024-01-01 00:00:00'
    const displayKey = rawKey === 'mtime' ? 'date' : 'created_time'
    const a = file('z.txt', { [rawKey]: 1, [displayKey]: display })
    const b = file('a.txt', { [rawKey]: 2, [displayKey]: display })
    const c = file('m.txt', { [displayKey]: display })
    const permutations = [
      [a, b, c], [a, c, b], [b, a, c],
      [b, c, a], [c, a, b], [c, b, a]
    ]
    const ascending = method.endsWith('asc')
    const expected = ascending ? ['z.txt', 'a.txt', 'm.txt'] : ['m.txt', 'a.txt', 'z.txt']
    for (const permutation of permutations) {
      assert.deepEqual(names(sortFiles(permutation, method)), expected)
    }
  })
}

for (const [method, rawKey] of [
  [SortMethod.DATE_ASC, 'mtime'],
  [SortMethod.DATE_DESC, 'mtime'],
  [SortMethod.CREATED_TIME_ASC, 'ctime'],
  [SortMethod.CREATED_TIME_DESC, 'ctime']
]) {
  test(`${method} keeps folders first in both directions`, () => {
    const fileItem = file('a-file', { [rawKey]: 1 })
    const olderDirectory = file('a-directory', { type: 'dir', [rawKey]: 2 })
    const newerDirectory = file('z-directory', { type: 'dir', [rawKey]: 3 })
    const ascending = method.endsWith('asc')
    const sorted = sortFiles([fileItem, newerDirectory, olderDirectory], method)
    assert.deepEqual(names(sorted), ascending
      ? ['a-directory', 'z-directory', 'a-file']
      : ['z-directory', 'a-directory', 'a-file'])
  })
}

test('timestamp ties remain deterministic for case-only name differences', () => {
  const lower = file('a.txt', { mtime: 1 })
  const upper = file('A.txt', { mtime: 1 })
  assert.deepEqual(names(sortFiles([lower, upper], SortMethod.DATE_ASC)), ['A.txt', 'a.txt'])
  assert.deepEqual(names(sortFiles([lower, upper], SortMethod.DATE_DESC)), ['a.txt', 'A.txt'])
})

test('the sorting selector keeps its nine existing methods', () => {
  assert.deepEqual(Array.from(sortMethods), [
    'date-asc', 'date-desc', 'name-asc', 'name-desc', 'size-asc',
    'size-desc', 'created-time-asc', 'created-time-desc', 'shuffle'
  ])
})
