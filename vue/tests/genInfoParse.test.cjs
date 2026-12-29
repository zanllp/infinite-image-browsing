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
const assertKeys = (obj, keys) => strict.deepEqual(Object.keys(obj), keys)

const HASHES = 'Hashes: "{\\"model\\":\\"0123456789\\",\\"vae\\":\\"abcdef0123\\"}"'
const RESOURCES = 'Civitai resources: "[{\\"type\\":\\"checkpoint\\",\\"name\\":\\"example-model\\"},{\\"type\\":\\"lora\\",\\"name\\":\\"example-lora\\",\\"weight\\":0.8}]"'
const FREEU_STAGES = 'FreeU Stages: "[{\\"backbone_factor\\": 1.2, \\"skip_factor\\": 0.9}, {\\"backbone_factor\\": 1.4, \\"skip_factor\\": 0.2}]"'
// the two forms of the Civitai resources of an image saver: the older one has versionName and no type, the
// newer one modelVersionName, modelVersionId and type
const CIVITAI_OLD = 'Civitai resources: "[{\\"modelName\\":\\"Example Model\\",\\"versionName\\":\\"v2\\",\\"air\\":\\"urn:air:sdxl:checkpoint:civitai:100@111\\"}]"'
const CIVITAI_NEW = 'Civitai resources: "[{\\"modelName\\":\\"Example Lora\\",\\"modelVersionName\\":\\"v3\\",\\"modelVersionId\\":222,\\"type\\":\\"lora\\",\\"weight\\":0.8,\\"air\\":\\"urn:air:sdxl:lora:civitai:200@222\\"},{\\"modelName\\":\\"Example Checkpoint\\",\\"modelVersionName\\":\\"v1\\",\\"modelVersionId\\":111,\\"type\\":\\"checkpoint\\",\\"air\\":\\"urn:air:sdxl:checkpoint:civitai:100@111\\"}]"'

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

test('unquoted text that looks like a number stays as written', () => {
  const parsed = parse('Steps: 20, CFG scale: 7.0, Seed: 12345678901234567891, Model hash: 925997e9, Model: 2.10, VAE hash: 12345678\nprompt\nNegative prompt: none')
  strict.equal(parsed.cfgScale, '7.0')
  strict.equal(parsed.seed, '12345678901234567891')
  strict.equal(parsed['Model hash'], '925997e9')
  strict.equal(parsed['Model'], '2.10')
  strict.equal(parsed['VAE hash'], '12345678')
  // the prompt editor saves this text
  strict.equal(quoteGenInfoValue(parsed['Model hash']), '925997e9')
  // the computed fields copy the model hash
  strict.equal(parsed.hashes.model, '925997e9')
  same(parsed.resources, [{ type: 'model', name: '2.10', hash: '925997e9' }])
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

test('the display keeps a model hash that differs', () => {
  const other = { 'Model hash': '0123456789', Hashes: { model: 'ffffffffff' } }
  same(withoutDerivedDuplicates(other), other)
})

test('the display shows a model hash without its own row as the Model hash row', () => {
  same(withoutDerivedDuplicates({ Hashes: { model: '0123456789' } }), { 'Model hash': '0123456789' })
  // both objects restate it, one row comes out; the row takes the place of the first object
  same(withoutDerivedDuplicates({ Seed: 1, Hashes: { model: '0123456789' }, hashes: { model: '0123456789' }, Size: '8x8' }),
    { Seed: 1, 'Model hash': '0123456789', Size: '8x8' })
})

test('the display shows lora hashes without a Lora hashes row as that row', () => {
  const shown = withoutDerivedDuplicates({
    'Model hash': '0123456789', Hashes: { 'LORA:example lora V2-000030': 'abcdef0123', 'LORA:other': 'bbbbbbbbbb' }, Seed: 1,
  })
  same(shown, { 'Model hash': '0123456789', 'Lora hashes': 'example lora V2-000030 [abcdef0123]\nother [bbbbbbbbbb]', Seed: 1 })
  assertKeys(shown, ['Model hash', 'Lora hashes', 'Seed'])
})

test('the display shows embedding hashes as the TI hashes row', () => {
  same(withoutDerivedDuplicates({ Hashes: { 'embed:easynegative': 'cccccccccc' } }), { 'TI hashes': 'easynegative [cccccccccc]' })
})

test('the display keeps hashes of another kind as they are', () => {
  same(withoutDerivedDuplicates({ Hashes: { vae: 'abcdef0123', 'LORA:x': 'aaaa' } }), { Hashes: { vae: 'abcdef0123' }, 'Lora hashes': 'x [aaaa]' })
  // an entry that is not a text cannot be a row
  const odd = { Hashes: { 'LORA:x': { nested: 1 }, model: ['a'] } }
  same(withoutDerivedDuplicates(odd), odd)
})

test('the display drops the lora hashes the Lora hashes row already lists', () => {
  const info = 'Steps: 30, Model hash: 0123456789, Model: example-model, Hashes: "{\\"model\\":\\"0123456789\\",\\"LORA:example-lora\\":\\"abcdef0123\\"}", Lora hashes: "example-lora: abcdef0123", Seed: 1\nprompt\nNegative prompt: none'
  const parsed = parse(info)
  same(parsed['Hashes'], { model: '0123456789', 'LORA:example-lora': 'abcdef0123' })
  const shown = withoutDerivedDuplicates(parsed)
  strict.equal('Hashes' in shown, false)  // model and the listed lora both have rows → the object empties and goes
  strict.equal('hashes' in shown, false)
  strict.equal(shown['Model hash'], '0123456789')
  strict.equal(shown['Lora hashes'], 'example-lora [abcdef0123]')
  same(parsed['Hashes'], { model: '0123456789', 'LORA:example-lora': 'abcdef0123' })  // parse() itself unchanged
})

test('the display adds a lora hash the Lora hashes row lacks to that row', () => {
  const shown = withoutDerivedDuplicates({
    'Model hash': '0123456789', 'Lora hashes': 'example-lora: aaaa',
    Hashes: { model: '0123456789', 'LORA:example-lora': 'aaaa', 'LORA:other': 'bbbb' },
  })
  same(shown, { 'Model hash': '0123456789', 'Lora hashes': 'example-lora [aaaa]\nother [bbbb]' })
})

test('the display lists the pairs of a Lora hashes and TI hashes row one per line', () => {
  const shown = withoutDerivedDuplicates({ 'Lora hashes': 'lora-a: 0123456789ab, lora b: abcdef012345', 'TI hashes': 'emb: 1111111111', Seed: 1 })
  same(shown, { 'Lora hashes': 'lora-a [0123456789ab]\nlora b [abcdef012345]', 'TI hashes': 'emb [1111111111]', Seed: 1 })
  // a row that is no list of "name: hash" pairs stays as it is and takes no more entries
  const odd = { 'Lora hashes': 'abc123,def456', Hashes: { 'LORA:x': 'aaaa' } }
  same(withoutDerivedDuplicates(odd), odd)
})

test('the display drops the computed resources', () => {
  const parsed = parse('Steps: 30, Model hash: 0123456789, Model: example-model, Lora hashes: "example-lora: 0123456789ab"\na prompt <lora:example-lora:1>\nNegative prompt: none')
  strict.equal(parsed.resources.length, 2)
  const shown = withoutDerivedDuplicates(parsed)
  strict.equal('resources' in shown, false)
  strict.equal(shown['Lora hashes'], 'example-lora [0123456789ab]')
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

test('the display shows Civitai resources as resource and air rows', () => {
  const parsed = parse(`Steps: 30, Model: example-model, ${CIVITAI_OLD}, Seed: 1\nprompt\nNegative prompt: none`)
  same(parsed['Civitai resources'], [{ modelName: 'Example Model', versionName: 'v2', air: 'urn:air:sdxl:checkpoint:civitai:100@111' }])
  const shown = withoutDerivedDuplicates(parsed)
  // a single resource gets no number in the row titles
  strict.deepEqual(Object.keys(shown).filter((k) => k.startsWith('Civitai')), ['Civitai resource', 'Civitai resource AIR'])
  strict.equal(shown['Civitai resource'], 'Example Model v2')
  // the air without its urn:air: prefix; the kind (checkpoint) is part of it
  strict.equal(shown['Civitai resource AIR'], 'sdxl:checkpoint:civitai:100@111')
  // the parsed result itself stays as it is for editor and diff
  same(parsed['Civitai resources'], [{ modelName: 'Example Model', versionName: 'v2', air: 'urn:air:sdxl:checkpoint:civitai:100@111' }])
})

test('the Civitai rows show name and version but not the weight or the version id, numbered per resource', () => {
  const parsed = parse(`Steps: 30, ${CIVITAI_NEW}, Seed: 1\nprompt\nNegative prompt: none`)
  const shown = withoutDerivedDuplicates(parsed)
  // more than one resource: the rows are numbered
  strict.deepEqual(Object.keys(shown).filter((k) => k.startsWith('Civitai')),
    ['Civitai resource 1', 'Civitai resource 1 AIR', 'Civitai resource 2', 'Civitai resource 2 AIR'])
  strict.equal(shown['Civitai resource 1'], 'Example Lora v3')
  strict.equal(shown['Civitai resource 1 AIR'], 'sdxl:lora:civitai:200@222')
  strict.equal(shown['Civitai resource 2'], 'Example Checkpoint v1')
  strict.equal(shown['Civitai resource 2 AIR'], 'sdxl:checkpoint:civitai:100@111')
  const odd = withoutDerivedDuplicates({ 'Civitai resources': 'text' })
  strict.equal(odd['Civitai resources'], 'text')
  const plain = withoutDerivedDuplicates({ 'Civitai resources': ['a', 'b'] })
  same(plain['Civitai resources'], ['a', 'b'])
  const noAir = withoutDerivedDuplicates({ 'Civitai resources': [{ modelName: 'Example Model', versionName: 'v2' }] })
  strict.deepEqual(Object.keys(noAir).filter((k) => k.startsWith('Civitai')), ['Civitai resource'])
  strict.equal(noAir['Civitai resource'], 'Example Model v2')
})
