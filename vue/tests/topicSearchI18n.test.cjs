const assert = require('node:assert/strict')
const { readFileSync } = require('node:fs')
const { join } = require('node:path')
const { test } = require('node:test')
const { runInNewContext } = require('node:vm')
const ts = require('typescript')
const { parse } = require('@vue/compiler-sfc')

// The TopicSearch page shows every visible text through the locale files. These are the
// keys of the texts that used to sit in the page code (toolbar counts, empty hint, view
// switcher); the Chinese ones keep the wording the page had before.
const I18N_DIR = join(__dirname, '../src/i18n')
const PAGE_DIR = join(__dirname, '../src/page/TopicSearch')

const LOCALE_FILES = {
  'zh-hans': ['zh-hans.ts', 'zhHans'],
  en: ['en.ts', 'en'],
  de: ['de.ts', 'de'],
  'zh-hant': ['zh-hant.ts', 'zhHant'],
}

const EXPECTED = {
  // image and topic count use the plural form (like the image groups cards), so {n} + plural argument
  topicSearchImageCount: {
    'zh-hans': '共 {n} 张',
    en: '{n} image | {n} images',
    de: '{n} Bild | {n} Bilder',
    'zh-hant': '共 {n} 張',
  },
  topicSearchTopicCount: {
    'zh-hans': '{n} 个主题',
    en: '{n} topic | {n} topics',
    de: '{n} Thema | {n} Themen',
    'zh-hant': '{n} 個主題',
  },
  topicSearchNoiseCount: {
    'zh-hans': '噪声 {0}',
    en: 'Noise {0}',
    de: 'Ohne Thema {0}',
    'zh-hant': '噪聲 {0}',
  },
  // the subtitle combines the two counts into one sentence (like imageVariantsSummary)
  topicSearchSummary: {
    'zh-hans': '{images}，{topics}',
    en: '{images} in {topics}',
    de: '{images} in {topics}',
    'zh-hant': '{images}，{topics}',
  },
  topicSearchNoResults: {
    'zh-hans': '暂无结果',
    en: 'No results',
    de: 'Keine Ergebnisse',
    'zh-hant': '暫無結果',
  },
  // View switcher: the page had these in English; the Chinese locales keep that wording.
  topicSearchViewTagGraph: {
    'zh-hans': 'Tag Graph',
    en: 'Tag Graph',
    de: 'Tag-Graph',
    'zh-hant': 'Tag Graph',
  },
  topicSearchViewClusters: {
    'zh-hans': 'Clusters',
    en: 'Clusters',
    de: 'Cluster',
    'zh-hant': 'Clusters',
  },
}

// The locale modules only import types at runtime, so the transpiled source runs as-is.
function loadLocale(locale) {
  const [file, exportName] = LOCALE_FILES[locale]
  const source = ts.transpileModule(readFileSync(join(I18N_DIR, file), 'utf8'), {
    compilerOptions: { module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2020 },
  }).outputText
  const exportsObject = {}
  runInNewContext(source, { exports: exportsObject, require: () => ({}) })
  return exportsObject[exportName]
}

function templateOf(file) {
  const filename = join(PAGE_DIR, file)
  const { descriptor } = parse(readFileSync(filename, 'utf8'), { filename })
  return descriptor.template.content
}

function scriptOf(file) {
  const filename = join(PAGE_DIR, file)
  const { descriptor } = parse(readFileSync(filename, 'utf8'), { filename })
  return descriptor.scriptSetup.content
}

// Vue compiler AST node types (@vue/compiler-core NodeTypes).
const TEXT = 2
const INTERPOLATION = 5
const ATTRIBUTE = 6
const DIRECTIVE = 7

// Collects what the template shows as text: static text nodes, static attributes,
// interpolations ({{ ... }}) and bound props (v-bind / :name="...").
function collectTemplate(file) {
  const filename = join(PAGE_DIR, file)
  const { descriptor } = parse(readFileSync(filename, 'utf8'), { filename })
  const texts = []
  const attrs = []
  const interps = []
  const binds = []
  const walk = (node) => {
    if (!node || typeof node !== 'object') return
    if (Array.isArray(node)) {
      node.forEach(walk)
      return
    }
    if (node.type === TEXT && node.content && node.content.trim()) texts.push(node.content.trim())
    if (node.type === ATTRIBUTE) {
      const value = node.value
      attrs.push({ name: node.name, value: value && (typeof value === 'string' ? value : value.content) })
    }
    if (node.type === INTERPOLATION) interps.push(node.content && node.content.content)
    if (node.type === DIRECTIVE && node.name === 'bind') {
      binds.push({ arg: node.arg && node.arg.content, exp: node.exp && node.exp.content })
    }
    if (node.children) node.children.forEach(walk)
    if (node.props) node.props.forEach(walk)
    if (node.branches) node.branches.forEach(walk)
  }
  walk(descriptor.template.ast)
  return { texts, attrs, interps, binds }
}

const countInterps = (interps, re) => interps.filter(i => i && re.test(i)).length

test('locale files carry the topic search texts', async (t) => {
  for (const locale of Object.keys(LOCALE_FILES)) {
    await t.test(locale, () => {
      const messages = loadLocale(locale)
      for (const [key, values] of Object.entries(EXPECTED)) {
        assert.equal(messages[key], values[locale], `${locale}: ${key}`)
      }
    })
  }
})

test('topic search toolbar labels come from the locale files', () => {
  const { texts, attrs, interps } = collectTemplate('TopicSearch.vue')
  // the view switcher no longer hardcodes its label or the switch children
  assert.ok(!texts.some(t => t.includes('View:')), 'static View: label')
  assert.ok(!attrs.some(a => a.name === 'checked-children'), 'static checked-children attribute')
  assert.ok(!attrs.some(a => a.name === 'un-checked-children'), 'static un-checked-children attribute')
  // the counts form the summary sentence in the script; the parts pass the
  // number as plural argument; the noise addendum still reads through $t
  const script = scriptOf('TopicSearch.vue')
  assert.match(script, /t\('topicSearchSummary', \{/, 'summary through topicSearchSummary')
  assert.match(script, /t\('topicSearchImageCount', result\.value\.count\)/, 'image count plural argument')
  assert.match(script, /t\('topicSearchTopicCount', result\.value\.clusters\.length\)/, 'topic count plural argument')
  assert.equal(countInterps(interps, /\$t\('topicSearchNoiseCount',\s*\[\s*result\.noise\.length\s*\]\s*\)/), 1, 'noise count interpolation')
  // the radio labels read through $t
  assert.equal(countInterps(interps, /\$t\('topicSearchViewClusters'\)/), 1, 'clusters label interpolation')
  assert.equal(countInterps(interps, /\$t\('topicSearchViewTagGraph'\)/), 1, 'tag graph label interpolation')
})

test('topic search grid empty hint comes from the locale files', () => {
  const { texts, interps } = collectTemplate('MatchedImageGrid.vue')
  assert.ok(!texts.some(t => t.includes('暂无结果')), 'static empty hint')
  assert.equal(countInterps(interps, /\$t\('topicSearchNoResults'\)/), 1, 'empty hint interpolation')
})

test('topic search templates have no hardcoded Chinese left', () => {
  for (const file of ['TopicSearch.vue', 'MatchedImageGrid.vue', 'TagRelationGraph.vue']) {
    assert.ok(
      !/[\u4e00-\u9fff]/.test(templateOf(file)),
      `${file}: template still contains Chinese text`
    )
  }
})
