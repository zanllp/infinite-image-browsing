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
const nestedPath = '/root/nested'
const pendingPath = '/root/pending'
const filePath = '/root/a.txt'
const nestedFilePath = '/root/nested/b.txt'
const directoryPaths = new Set([rootPath, nestedPath, pendingPath])
const makeInfo = (fullpath, overrides = {}) => ({
  name: fullpath.split('/').pop() || 'root',
  size: '-',
  bytes: 0,
  created_time: '2024-01-01 00:00:00',
  date: '2024-01-01 00:00:00',
  type: directoryPaths.has(fullpath) ? 'dir' : 'file',
  fullpath,
  is_under_scanned_path: true,
  mtime: 1.1,
  ctime: 2.1,
  ...overrides
})

let currentRoot
let currentFile
let currentDirectory
let currentPendingDirectory
let currentNestedFile
let rootFiles
let nestedFiles
let listingCalls
let batchCalls
let listingFailure
let nestedListingFailure
const exportsObj = {}
runInNewContext(source, {
  exports: exportsObj,
  require: (name) => {
    if (name === '@/api/files') return {
      getTargetFolderFiles: async (path) => {
        listingCalls.push(path)
        if (listingFailure) throw listingFailure
        if (path === nestedPath && nestedListingFailure) throw nestedListingFailure
        if (path === rootPath) return { files: rootFiles }
        if (path === nestedPath) return { files: nestedFiles }
        throw new Error(`unexpected folder: ${path}`)
      },
      batchGetFilesInfo: async (paths) => {
        batchCalls.push(paths)
        return Object.fromEntries(paths.map(path => [path, currentRoot]))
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

const setup = ({ nested = false, pending = false, fileCount = 1 } = {}) => {
  currentRoot = makeInfo(rootPath, { name: 'root' })
  currentFile = makeInfo(filePath)
  currentDirectory = makeInfo(nestedPath, { name: 'nested' })
  currentPendingDirectory = makeInfo(pendingPath, { name: 'pending' })
  currentNestedFile = makeInfo(nestedFilePath)
  rootFiles = Array.from({ length: fileCount }, (_, index) =>
    index === 0 ? currentFile : makeInfo(`/root/file-${index}.txt`)
  )
  if (nested) rootFiles.push(currentDirectory)
  if (pending) rootFiles.push(currentPendingDirectory)
  nestedFiles = [currentNestedFile]
  listingCalls = []
  batchCalls = []
  listingFailure = null
  nestedListingFailure = null
  return new Walker(rootPath)
}

test('walk auto-refresh detects a subsecond file timestamp change without a batch request', async () => {
  const walker = setup()
  await walker.walkerInitPromsie
  const batchCount = batchCalls.length
  listingCalls = []

  assert.equal(await walker.isExpired(), false)
  currentFile = { ...currentFile, mtime: 1.2 }
  rootFiles = [currentFile]
  assert.equal(await walker.isExpired(), true)
  assert.equal(batchCalls.length, batchCount)
  assert.deepEqual(listingCalls, [rootPath, rootPath])
})

test('walk auto-refresh detects a deleted file from the listing difference', async () => {
  const walker = setup()
  await walker.walkerInitPromsie
  const batchCount = batchCalls.length
  rootFiles = []

  assert.equal(await walker.isExpired(), true)
  assert.equal(batchCalls.length, batchCount)
})

test('walk auto-refresh lets a transport error reject instead of reporting expiration', async () => {
  const walker = setup()
  await walker.walkerInitPromsie
  listingFailure = new Error('network down')

  await assert.rejects(walker.isExpired(), /network down/)
})

test('walk auto-refresh stops at a parent type change without requesting the old child', async () => {
  const walker = setup({ nested: true })
  await walker.walkerInitPromsie
  await walker.next()
  listingCalls = []
  nestedListingFailure = new Error('Not a directory')
  rootFiles = rootFiles.map(info => info.fullpath === nestedPath
    ? makeInfo(nestedPath, { type: 'file', name: 'nested' })
    : info
  )

  assert.equal(await walker.isExpired(), true)
  assert.deepEqual(listingCalls, [rootPath])
})

test('walk auto-refresh ignores listing order and scan-root flag differences', async () => {
  const walker = setup({ fileCount: 2 })
  await walker.walkerInitPromsie
  rootFiles = rootFiles.slice().reverse().map(info => ({
    ...info,
    is_under_scanned_path: false
  }))

  assert.equal(await walker.isExpired(), false)
})

test('walk auto-refresh reloads loaded folders only, independent of file count', async () => {
  const walker = setup({ nested: true, pending: true, fileCount: 50 })
  await walker.walkerInitPromsie
  listingCalls = []

  assert.equal(await walker.isExpired(), false)
  assert.deepEqual(listingCalls, [rootPath])

  await walker.next()
  listingCalls = []
  assert.equal(await walker.isExpired(), false)
  assert.deepEqual(new Set(listingCalls), new Set([rootPath, nestedPath]))
  assert.equal(listingCalls.includes(pendingPath), false)
  assert.equal(batchCalls.length, 1)
})

test('walk auto-refresh detects a subsecond change in a loaded nested folder', async () => {
  const walker = setup({ nested: true })
  await walker.walkerInitPromsie
  await walker.next()
  currentNestedFile = { ...currentNestedFile, ctime: 2.2 }
  nestedFiles = [currentNestedFile]

  assert.equal(await walker.isExpired(), true)
})
