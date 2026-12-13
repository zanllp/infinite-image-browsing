const assert = require('node:assert/strict')
const { readFileSync } = require('node:fs')
const { join } = require('node:path')
const { test } = require('node:test')
const { runInNewContext } = require('node:vm')
const ts = require('typescript')
const { parse } = require('@vue/compiler-sfc')

// The remembered view (Clusters / Tag Graph) only applies while the result has topics.
// The tag graph needs clusters (the backend answers 400 "No clusters found in result"
// without them), and a cached result without clusters is a valid result: all its images
// are noise. So both the displayed view and the view switcher hang on `hasClusters`, not
// on `result` alone; without topics the clusters branch shows the guide.
const FILE = join(__dirname, '../src/page/TopicSearch/TopicSearch.vue')
const { descriptor } = parse(readFileSync(FILE, 'utf8'), { filename: FILE })
const script = descriptor.scriptSetup.content

const ELEMENT = 1
const DIRECTIVE = 7

// the argument of `computed(() => ...)` of a script-setup constant, as source text
function computedBody(name) {
  const match = script.match(new RegExp(`const ${name} = computed\\(\\(\\) => (.+)\\)\\s*$`, 'm'))
  assert.ok(match, `${name} is a computed in TopicSearch.vue`)
  return match[1]
}

// runs the two gate computeds of the page against a given result and remembered view
function gate(result, activeTab) {
  const sandbox = {
    result: { value: result },
    activeTab: { value: activeTab },
    computed: (fn) => ({ get value() { return fn() } }),
  }
  const source = ts.transpileModule(
    `const hasClusters = computed(() => ${computedBody('hasClusters')})
     const displayedTab = computed(() => ${computedBody('displayedTab')})
     out = { hasClusters, displayedTab }`,
    { compilerOptions: { target: ts.ScriptTarget.ES2020 } }
  ).outputText
  runInNewContext(source, sandbox)
  return { hasClusters: sandbox.out.hasClusters.value, displayedTab: sandbox.out.displayedTab.value }
}

const result = (clusters) => ({ count: 1, clusters, noise: [] })

test('without a result the clusters view shows, whatever view is remembered', () => {
  for (const tab of ['clusters', 'graph']) {
    assert.deepEqual(gate(null, tab), { hasClusters: false, displayedTab: 'clusters' }, tab)
  }
})

test('a cached result without clusters shows the guide, not the remembered tag graph', () => {
  // one image, minimum group size 2: the result is valid, but it has no topics
  assert.deepEqual(gate(result([]), 'graph'), { hasClusters: false, displayedTab: 'clusters' })
  assert.deepEqual(gate(result([]), 'clusters'), { hasClusters: false, displayedTab: 'clusters' })
})

test('with topics the remembered view comes back', () => {
  const withTopics = result([{ id: 1 }])
  assert.deepEqual(gate(withTopics, 'graph'), { hasClusters: true, displayedTab: 'graph' })
  assert.deepEqual(gate(withTopics, 'clusters'), { hasClusters: true, displayedTab: 'clusters' })
})

// the elements of the page template, with their props as { name, arg, exp }
function elements(tag) {
  const found = []
  const walk = (node) => {
    if (!node || typeof node !== 'object') return
    if (Array.isArray(node)) return node.forEach(walk)
    if (node.type === ELEMENT && node.tag === tag) {
      found.push(
        node.props.map((p) => ({
          name: p.name,
          arg: p.type === DIRECTIVE ? p.arg && p.arg.content : undefined,
          exp: p.type === DIRECTIVE ? p.exp && p.exp.content : undefined,
        }))
      )
    }
    if (node.children) node.children.forEach(walk)
    if (node.branches) node.branches.forEach(walk)
  }
  walk(descriptor.template.ast)
  return found
}

test('the view switcher shows the displayed view and is locked without topics', () => {
  const groups = elements('a-radio-group')
  assert.equal(groups.length, 1, 'one view switcher')
  const props = groups[0]
  const bound = (arg) => props.find((p) => p.name === 'bind' && p.arg === arg)
  assert.ok(!props.some((p) => p.name === 'model'), 'no v-model: the remembered view is not what it shows')
  assert.equal(bound('value')?.exp, 'displayedTab', 'shows the displayed view')
  assert.equal(bound('disabled')?.exp, '!hasClusters', 'locked without topics')
})

test('the page body follows the displayed view, not the remembered one', () => {
  const conditions = []
  const walk = (node) => {
    if (!node || typeof node !== 'object') return
    if (Array.isArray(node)) return node.forEach(walk)
    if (node.type === ELEMENT) {
      for (const p of node.props) {
        if (p.type === DIRECTIVE && (p.name === 'if' || p.name === 'else-if') && p.exp) conditions.push(p.exp.content)
      }
    }
    if (node.children) node.children.forEach(walk)
    if (node.branches) node.branches.forEach(walk)
  }
  walk(descriptor.template.ast)
  assert.ok(conditions.includes("displayedTab === 'clusters'"), 'clusters branch on displayedTab')
  assert.ok(conditions.includes("displayedTab === 'graph'"), 'graph branch on displayedTab')
})
