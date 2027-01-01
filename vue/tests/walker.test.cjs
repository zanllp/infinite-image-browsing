const assert = require('node:assert/strict')
const { readFileSync } = require('node:fs')
const { join } = require('node:path')
const { test } = require('node:test')
const { runInNewContext } = require('node:vm')
const { isDeepStrictEqual } = require('node:util')
const ts = require('typescript')

const source = ts.transpileModule(
  readFileSync(join(__dirname, '../src/page/fileTransfer/walker.ts'), 'utf8'),
  { compilerOptions: { module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2020 } }
).outputText

const rootPath = '/root'
const filePath = '/root/a.txt'
const makeInfo = (fullpath, overrides = {}) => ({
  name: fullpath === rootPath ? 'root' : 'a.txt',
  size: '-',
  bytes: 0,
  created_time: '2024-01-01 00:00:00',
  date: '2024-01-01 00:00:00',
  type: 'file',
  fullpath,
  is_under_scanned_path: true,
  mtime: 1.1,
  ctime: 2.1,
  ...overrides
})

let currentRoot
let currentFile
let batchCalls
let batchFailure
let batchScanFlag
const exportsObj = {}
runInNewContext(source, {
  exports: exportsObj,
  require: (name) => {
    if (name === '@/api/files') return {
      getTargetFolderFiles: async () => ({ files: [currentFile] }),
      batchGetFilesInfo: async (paths) => {
        if (batchFailure) throw new Error('file deleted')
        batchCalls.push(paths)
        return Object.fromEntries(paths.map(path => {
          const info = path === rootPath ? currentRoot : currentFile
          return [path, batchScanFlag === undefined ? info : { ...info, is_under_scanned_path: batchScanFlag }]
        }))
      }
    }
    if (name === 'lodash-es') return { first: values => values[0], isEqual: isDeepStrictEqual }
    if (name === './fileSort') return {
      SortMethod: { CREATED_TIME_DESC: 'created-time-desc' },
      sortFiles: files => files.slice()
    }
    if (name === '@/util') return { isMediaFile: () => true }
    if (name === 'vue') return { ref: value => ({ value }) }
    throw new Error(`unexpected require: ${name}`)
  }
})
const { Walker } = exportsObj

const setup = ({ listingScanFlag = true, batchScanFlag: nextBatchScanFlag = listingScanFlag, type = 'file' } = {}) => {
  currentRoot = makeInfo(rootPath, { type: 'dir', name: 'root', is_under_scanned_path: listingScanFlag })
  currentFile = makeInfo(filePath, { type, is_under_scanned_path: listingScanFlag })
  batchCalls = []
  batchFailure = false
  batchScanFlag = nextBatchScanFlag
  return new Walker(rootPath)
}

test('walk auto-refresh detects a subsecond file timestamp change', async () => {
  const walker = setup()
  await walker.walkerInitPromsie

  assert.equal(await walker.isExpired(), false)
  currentFile = { ...currentFile, mtime: 1.2 }
  assert.equal(await walker.isExpired(), true)
  assert.deepEqual([...batchCalls.at(-1)], [rootPath, filePath])
})

test('walk auto-refresh treats a deleted file batch failure as expired', async () => {
  const walker = setup()
  await walker.walkerInitPromsie
  batchFailure = true

  assert.equal(await walker.isExpired(), true)
})

test('walk auto-refresh ignores scan-root flag differences between endpoints', async () => {
  const walker = setup({ listingScanFlag: false, batchScanFlag: true, type: 'dir' })
  await walker.walkerInitPromsie

  assert.equal(await walker.isExpired(), false)
})
