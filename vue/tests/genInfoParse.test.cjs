const strict = require('node:assert/strict')
const { readFileSync } = require('node:fs')
const { join } = require('node:path')
const { test } = require('node:test')
const { runInNewContext } = require('node:vm')
const ts = require('typescript')

// transpile the real parser and run it with the html-unescape import stubbed
function load() {
  const source = ts.transpileModule(readFileSync(join(__dirname, '../src/util/stable-diffusion-image-metadata.ts'), 'utf8'), {
    compilerOptions: { module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2020 }
  }).outputText
  const exports = {}
  runInNewContext(source, { exports, require: (name) => ({ '.': { unescapeHtml: (s) => s } })[name] })
  return exports
}

const { parse, formatGenInfoValue, quoteGenInfoValue, withoutDerivedDuplicates } = load()
// values from the vm context have another prototype, compare as plain JSON
const norm = (x) => x && JSON.parse(JSON.stringify(x))
const same = (actual, expected, msg) => strict.deepEqual(norm(actual), norm(expected), msg)

const HASHES = 'Hashes: "{\\"model\\":\\"0123456789\\",\\"vae\\":\\"abcdef0123\\"}"'
const RESOURCES = 'Civitai resources: "[{\\"type\\":\\"checkpoint\\",\\"name\\":\\"example-model\\"},{\\"type\\":\\"lora\\",\\"name\\":\\"example-lora\\",\\"weight\\":0.8}]"'
const FREEU_STAGES = 'FreeU Stages: "[{\\"backbone_factor\\": 1.2, \\"skip_factor\\": 0.9}, {\\"backbone_factor\\": 1.4, \\"skip_factor\\": 0.2}]"'

test('quoted JSON objects and lists become structure', () => {
  const parsed = parse(`Steps: 30, ${HASHES}, ${RESOURCES}, ${FREEU_STAGES}\na prompt\nNegative prompt: none`)
  same(parsed['Hashes'], { model: '0123456789', vae: 'abcdef0123' })
  same(parsed['Civitai resources'], [
    { type: 'checkpoint', name: 'example-model' },
    { type: 'lora', name: 'example-lora', weight: 0.8 }
  ])
  same(parsed['FreeU Stages'], [
    { backbone_factor: 1.2, skip_factor: 0.9 },
    { backbone_factor: 1.4, skip_factor: 0.2 }
  ])
})

test('quoted plain text stays text', () => {
  const parsed = parse('Steps: 30, Lora hashes: "abc123,def456", TI hashes: "000aaa,111bbb", FreeU Schedule: "0:weak,1:strong", Extra: "123", Other: "a \\"b\\", c"\nprompt\nNegative prompt: none')
  // Lora hashes is taken by the preprocess before the quoted path; kept as a check of the result
  strict.equal(parsed['Lora hashes'], 'abc123,def456')
  strict.equal(parsed['TI hashes'], '000aaa,111bbb')
  strict.equal(parsed['FreeU Schedule'], '0:weak,1:strong')
  strict.equal(parsed['Extra'], '123')
  strict.equal(parsed['Other'], 'a "b", c')
})

test('an invalid quoted literal keeps the current value', () => {
  const parsed = parse('Steps: 30, Path: "C:\\path", BadJson: "{a: 1}"\nprompt\nNegative prompt: none')
  strict.equal(parsed['Path'], 'C:path')
  strict.equal(parsed['BadJson'], '{a: 1}')
})

test('a quoted value round-trips through quoteGenInfoValue', () => {
  const parsed = parse(`Steps: 30, ${HASHES}, ${RESOURCES}, Seed: 1\nprompt\nNegative prompt: none`)
  for (const key of ['Hashes', 'Civitai resources']) {
    strict.equal(typeof parsed[key], 'object', key)
    const reparsed = parse(`Steps: 30, ${key}: ${quoteGenInfoValue(parsed[key])}, Seed: 1\nprompt\nNegative prompt: none`)
    same(reparsed[key], parsed[key], key)
  }
})

test('quoted text round-trips through quoteGenInfoValue', () => {
  const parsed = parse('Steps: 30, Lora hashes: "lora-a: 0123456789, lora-b: abcdef0123", TI hashes: "emb-a: 1111111111, emb-b: 2222222222", Hires prompt: "line one\\nline two, more", Seed: 1\nprompt\nNegative prompt: none')
  strict.equal(parsed['Hires prompt'], 'line one\nline two, more')
  for (const key of ['Lora hashes', 'TI hashes', 'Hires prompt']) {
    const reparsed = parse(`Steps: 30, ${key}: ${quoteGenInfoValue(parsed[key])}, Seed: 1\nprompt\nNegative prompt: none`)
    strict.equal(reparsed[key], parsed[key], key)
  }
  strict.equal(quoteGenInfoValue('DPM++ 2M Karras'), 'DPM++ 2M Karras')
  strict.equal(quoteGenInfoValue(30), '30')
})

test('formatGenInfoValue gives compact JSON for objects and text for the rest', () => {
  strict.equal(formatGenInfoValue({ a: 1 }), '{"a":1}')
  strict.equal(formatGenInfoValue([1, 2]), '[1,2]')
  strict.equal(formatGenInfoValue('text'), 'text')
  strict.equal(formatGenInfoValue(123), '123')
})

test('the display drops the model hash from both Hashes objects', () => {
  const info = 'Steps: 30, Model hash: 0123456789, Model: example-model, Hashes: "{\\"model\\":\\"0123456789\\"}", Seed: 1\nprompt\nNegative prompt: none'
  const parsed = parse(info)
  same(parsed['Hashes'], { model: '0123456789' })
  same(parsed.hashes, { model: '0123456789' })
  const shown = withoutDerivedDuplicates(parsed)
  strict.equal('Hashes' in shown, false)
  strict.equal('hashes' in shown, false)
  strict.equal(shown['Model hash'], '0123456789')
  // the parsed result itself stays as it is for editor and diff
  same(parsed['Hashes'], { model: '0123456789' })
})

test('the display keeps other hashes and a model hash that differs', () => {
  const kept = withoutDerivedDuplicates({ 'Model hash': '0123456789', Hashes: { model: '0123456789', 'LORA:example': 'abcdef0123' }, hashes: { model: '0123456789' } })
  same(kept, { 'Model hash': '0123456789', Hashes: { 'LORA:example': 'abcdef0123' } })
  const other = { 'Model hash': '0123456789', Hashes: { model: 'ffffffffff' } }
  same(withoutDerivedDuplicates(other), other)
  const noRow = { Hashes: { model: '0123456789' } }
  same(withoutDerivedDuplicates(noRow), noRow)
})

test('the display drops the lora hashes the Lora hashes row already lists', () => {
  const info = 'Steps: 30, Model hash: 0123456789, Model: example-model, Hashes: "{\\"model\\":\\"0123456789\\",\\"LORA:example-lora\\":\\"abcdef0123\\"}", Lora hashes: "example-lora: abcdef0123", Seed: 1\nprompt\nNegative prompt: none'
  const parsed = parse(info)
  same(parsed['Hashes'], { model: '0123456789', 'LORA:example-lora': 'abcdef0123' })
  const shown = withoutDerivedDuplicates(parsed)
  strict.equal('Hashes' in shown, false)  // model and the listed lora both have rows → the object empties and goes
  strict.equal('hashes' in shown, false)
  strict.equal(shown['Model hash'], '0123456789')
  strict.equal(shown['Lora hashes'], 'example-lora: abcdef0123')
  same(parsed['Hashes'], { model: '0123456789', 'LORA:example-lora': 'abcdef0123' })  // parse() itself unchanged
})

test('the display keeps a lora hash no row lists', () => {
  const kept = withoutDerivedDuplicates({
    'Model hash': '0123456789', 'Lora hashes': 'example-lora: aaaa',
    Hashes: { model: '0123456789', 'LORA:example-lora': 'aaaa', 'LORA:other': 'bbbb' },
  })
  same(kept, { 'Model hash': '0123456789', 'Lora hashes': 'example-lora: aaaa', Hashes: { 'LORA:other': 'bbbb' } })
})

test('the display drops the computed resources', () => {
  const parsed = parse('Steps: 30, Model hash: 0123456789, Model: example-model, Lora hashes: "example-lora: 0123456789ab"\na prompt <lora:example-lora:1>\nNegative prompt: none')
  strict.equal(parsed.resources.length, 2)
  const shown = withoutDerivedDuplicates(parsed)
  strict.equal('resources' in shown, false)
  strict.equal(shown['Lora hashes'], 'example-lora: 0123456789ab')
  strict.equal(parsed.resources.length, 2)
})

test('the display shows FreeU stages as one row each', () => {
  const parsed = parse(`Steps: 30, ${FREEU_STAGES}, FreeU Version: 2\nprompt\nNegative prompt: none`)
  const shown = withoutDerivedDuplicates(parsed)
  strict.deepEqual(Object.keys(shown).filter((k) => k.startsWith('FreeU')), ['FreeU Stage 1', 'FreeU Stage 2', 'FreeU Version'])
  strict.equal(shown['FreeU Stage 1'], 'backbone 1.2, skip 0.9')
  strict.equal(shown['FreeU Stage 2'], 'backbone 1.4, skip 0.2')
  same(parsed['FreeU Stages'].length, 2)
  const odd = withoutDerivedDuplicates({ 'FreeU Stages': 'text' })
  strict.equal(odd['FreeU Stages'], 'text')
})
