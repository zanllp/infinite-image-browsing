const assert = require('node:assert/strict')
const { readFileSync } = require('node:fs')
const { join } = require('node:path')
const { test } = require('node:test')
const { runInNewContext } = require('node:vm')
const ts = require('typescript')
const vue = require('vue')

// The currLocation watcher of hooks/index.tsx must not run sync: Vue 3.3 triggers effects in the middle of
// Array.prototype.pop() (after deleting the last item, before setting the length), so a sync watcher reads
// currLocation from a stack with a trailing hole and throws out of back(). The mechanism is reproduced with real
// vue reactivity and the real path helpers; the source assertions guard the actual code in index.tsx.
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

// Same flush option as in index.tsx, taken from the source so the test follows the code.
const watchBlock = () => {
  const start = indexSource.indexOf('watch(currLocation,')
  assert.notEqual(start, -1, 'currLocation watcher not found in index.tsx')
  const end = indexSource.indexOf('})', indexSource.indexOf('immediate', start))
  return { start, text: indexSource.slice(start, end + 2) }
}

test('index.tsx: currLocation watcher is not sync', () => {
  const { text } = watchBlock()
  assert.doesNotMatch(text, /flush:\s*['"]sync['"]/)
  assert.match(text, /immediate:\s*true/)
})

test('index.tsx: currLocation watcher is declared before the walker watcher', () => {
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
