import { unescapeHtml } from '.'

// Fork from https://github.com/jiw0220/stable-diffusion-image-metadata/blob/main/src/index.ts
type ImageMeta = {
  prompt?: string;
  negativePrompt?: string;
  steps?: string;
  sampler?: string;
  cfgScale?: string;
  seed?: string;
  clipSkip?: string;
  hashes?: { [k: string]: any };
  width?: number;
  height?: number;
  resources?: Resource[];
} & Record<string, any>;

type Resource = {
  type: string;
  name: string;
  weight?: number;
  hash?: string;
};

type PreProcessValueFn = (v: string) => string;
type PreProcessValue = string;

const imageMetadataKeys: Array<[string, string]> = [
  ['Seed', 'seed'],
  ['CFG scale', 'cfgScale'],
  ['Sampler', 'sampler'],
  ['Steps', 'steps'],
  ['Clip skip', 'clipSkip'],
  ['Size', 'size'],
];
const imageMetaKeyMap = new Map<string, string>(imageMetadataKeys);
const automaticExtraNetsRegex = /<(lora|hypernet):([^:<>]+)(?::([0-9.]+))>/g;
const automaticNameHash = /([a-zA-Z0-9_.]+)\(([a-zA-Z0-9]+)\)/;
const getImageMetaKey = (key: string, keyMap: Map<string, string>) => keyMap.get(key.trim()) ?? key.trim();
const stripKeys = ['Template: ', 'Negative Template: '] as const;

function preproccessFormatJSONValueFn(v: string) {
  try {
    return JSON.parse(encodeURIComponent(v));
  } catch (e) {
    return v;
  }
}

function preproccessFormatHandler(configValue: PreProcessValue | PreProcessValueFn, inputValue: string) {
  if (typeof configValue === 'function') {
    return configValue.call(null, inputValue);
  }
  return configValue;
}


const tryParseJson = (v: string) => {
  try {
    return JSON.parse(v);
  } catch (e) {
    return v;
  }

}

const preproccessConfigs = [
  { reg: /(ControlNet \d+): "([^"]+)"/g },
  { reg: /(Lora hashes): "([^"]+)"/g },
  { reg: /(Hashes): ({[^}]+})/g, key: 'hashes', value: preproccessFormatJSONValueFn },
  //...There should be many configs that need to be preprocessed in the future
];

export const formatGenInfoValue = (v: any) => (v !== null && typeof v === 'object' ? JSON.stringify(v) : String(v))
// objects as a quoted JSON string; text with a comma, colon or line break quoted as A1111 writes it
export const quoteGenInfoValue = (v: any) => {
  if (v !== null && typeof v === 'object') return JSON.stringify(JSON.stringify(v))
  const text = String(v)
  return /[,:\n]/.test(text) ? JSON.stringify(text) : text
}

const isPlainObjectArray = (v: any): v is Record<string, any>[] =>
  Array.isArray(v) && v.every((x) => x && typeof x === 'object' && !Array.isArray(x))

// a Civitai resource as two rows: `Civitai resource N` names it (name and version), `Civitai resource N AIR`
// gives the air identifier for tools without its `urn:air:` prefix; the model version id stays out, the air
// covers it, and the weight stays out because the <lora:> tags of the prompt already show it. The kind
// (checkpoint, lora, …) is part of the air.
const civitaiResourceRow = (res: Record<string, any>) => {
  let row = String(res.modelName ?? '')
  const version = res.modelVersionName ?? res.versionName
  if (version) row += (row ? ' ' : '') + String(version)
  return row
}

// the "name: hash, name: hash" pairs of a "Lora hashes" or "TI hashes" row; undefined when the row is no such list
const hashPairs = (row: unknown): [string, string][] | undefined => {
  if (typeof row !== 'string') return undefined
  const pairs: [string, string][] = []
  for (const part of row.split(',')) {
    const colon = part.lastIndexOf(':')
    const name = part.slice(0, colon).trim()
    const hash = part.slice(colon + 1).trim()
    if (colon < 0 || !name || !hash) return undefined
    pairs.push([name, hash])
  }
  return pairs
}

// for display: leave out what the other rows already say and show FreeU stages and Civitai resources as rows.
// The Hashes objects (written "Hashes" and computed "hashes") are shown as the rows A1111 uses: the model hash as
// "Model hash", the LORA:<name> entries as "Lora hashes" and the embed:<name> entries as "TI hashes". Those two rows
// list one "name [hash]" per line, also when A1111 wrote them as "name: hash, …". An entry whose row already has
// its hash drops out, one the row lacks is added to it; an object left empty disappears and a hash that fits no
// row stays as it is. The computed "resources" only restate the model row, the Lora hashes row and <lora:> tags.
export function withoutDerivedDuplicates<T extends Record<string, any>>(meta: T): T {
  const out: Record<string, any> = {}
  for (const [key, value] of Object.entries(meta)) {
    if (key === 'FreeU Stages' && isPlainObjectArray(value)) {
      value.forEach((stage, i) => {
        out[`FreeU Stage ${i + 1}`] = Object.entries(stage).map(([k, v]) => `${k.replace(/_factor$/, '')} ${v}`).join(', ')
      })
    } else if (key === 'Civitai resources' && isPlainObjectArray(value)) {
      const tag = (i: number) => (value.length > 1 ? ` ${i + 1}` : '')
      value.forEach((res, i) => {
        out[`Civitai resource${tag(i)}`] = civitaiResourceRow(res)
        // the air without its urn:air: namespace prefix; the kind (checkpoint, lora, …) is part of it
        const air = typeof res.air === 'string' ? res.air.replace(/^urn:air:/, '') : ''
        if (air) out[`Civitai resource${tag(i)} AIR`] = air
      })
    } else out[key] = value
  }
  delete out.resources

  // the row each kind of entry belongs to, its prefix in the Hashes object and the pairs the row shows; a row that
  // is not a list of pairs keeps its text and takes nothing more
  const kinds = [
    { row: 'Lora hashes', prefix: /^lora:/i },
    { row: 'TI hashes', prefix: /^embed:/i },
  ].map((kind) => ({ ...kind, pairs: out[kind.row] === undefined ? [] : hashPairs(out[kind.row]) as [string, string][] | undefined, changed: false }))
  const hasHash = (pairs: [string, string][], hash: string) => pairs.some(([, h]) => h === hash)
  let modelHash: string | undefined = out['Model hash'] === undefined ? undefined : String(out['Model hash'])
  let addedModelHash = false
  const rests: Record<string, Record<string, any>> = {}
  for (const key of ['Hashes', 'hashes']) {
    const hashes = out[key]
    if (hashes === null || typeof hashes !== 'object' || Array.isArray(hashes)) continue
    const rest: Record<string, any> = {}
    for (const [k, v] of Object.entries(hashes)) {
      const hash = String(v)
      const kind = kinds.find((kd) => kd.prefix.test(k))
      if (k === 'model' && (typeof v === 'string' || typeof v === 'number') && hash) {
        if (modelHash === undefined) { modelHash = hash; addedModelHash = true; continue }
        if (modelHash === hash) continue
      } else if (kind?.pairs && typeof v === 'string' && hash) {
        if (!hasHash(kind.pairs, hash)) {
          kind.pairs.push([k.slice(k.indexOf(':') + 1), hash])
          kind.changed = true
        }
        continue
      }
      rest[k] = v
    }
    rests[key] = rest
  }
  for (const kind of kinds) {
    if (kind.pairs?.length) out[kind.row] = kind.pairs.map(([name, hash]) => `${name} [${hash}]`).join('\n')
  }

  const shown: Record<string, any> = {}
  let placed = false
  // the rows the Hashes objects gave rise to take the place of the first object
  const place = () => {
    if (placed) return
    placed = true
    if (addedModelHash) shown['Model hash'] = modelHash
    for (const kind of kinds) if (kind.changed && !(kind.row in shown)) shown[kind.row] = out[kind.row]
  }
  for (const [key, value] of Object.entries(out)) {
    if (key in rests) {
      place()
      if (Object.keys(rests[key]).length) shown[key] = rests[key]
    } else if (!(key in shown)) shown[key] = value
  }
  place()
  return shown as T
}

export function parse(parameters: string): ImageMeta {
  const metadata: ImageMeta = {};
  if (!parameters) return metadata;

  // 提取 extraJsonMetaInfo 字段
  const extraJsonMetaInfoMatch = parameters.match(/\nextraJsonMetaInfo:\s*(\{[\s\S]*\})\s*$/);
  if (extraJsonMetaInfoMatch) {
    try {
      metadata.extraJsonMetaInfo = JSON.parse(unescapeHtml(extraJsonMetaInfoMatch[1]));
      // 从原始参数中移除 extraJsonMetaInfo 部分
      parameters = parameters.replace(/\nextraJsonMetaInfo:\s*\{[\s\S]*\}\s*$/, '');
    } catch (e) {
      // 解析失败，保留原始字符串
      metadata.extraJsonMetaInfo = extraJsonMetaInfoMatch[1];
    }
  }

  const metaLines = parameters.split('\n').filter((line) => {
    return line.trim() !== '' && !stripKeys.some((key) => line.startsWith(key));
  });

  const detailsLineIndex = metaLines.findIndex((line) => line.startsWith('Steps: '));
  let detailsLine = metaLines[detailsLineIndex] || '';
  // Strip it from the meta lines
  if (detailsLineIndex > -1) metaLines.splice(detailsLineIndex, 1);
  // Remove meta keys I wish I hadn't made... :(
  detailsLine = unescapeHtml(detailsLine)
  const preprecessedMatchValuesList = [] as any[];
  preproccessConfigs.forEach(({ reg, key: configKey, value: configValue }) => {
    const matchData: any = {};
    const matchValues = [];
    let match;
    while ((match = reg.exec(detailsLine)) !== null) {
      const key = configKey !== void 0 ? preproccessFormatHandler(configKey, match[1]) : match[1];
      const value = configValue !== void 0 ? preproccessFormatHandler(configValue, match[2]) : match[2];
      matchData[key] = value;
      matchValues.push(match[0]);
    }
    matchValues.forEach((value) => (detailsLine = detailsLine.replace(value, '')));
    preprecessedMatchValuesList.push(matchData);
  });

  const regex = /\s*([\w ]+):\s*("(?:\\"[^,]|\\"|\\|[^"])+"|[^,]*)(?:,|$)/g;
  let match;
  while ((match = regex.exec(detailsLine)) !== null) {
    let k = match[1];
    // a quoted value is a JSON string literal; only text starting with { or [ becomes structure. Anything else stays
    // as written: as a number, the hash 925997e9 would turn into 925997000000000 and a long seed would be rounded
    let v = match[2].replace(/\\(.)/g, '$1');
    let structured = /^\s*[{[]/.test(v);
    if (match[2].startsWith('"')) {
      try {
        v = JSON.parse(match[2]);
        structured = /^\s*[{[]/.test(v);
      } catch (e) {
        // not a valid literal: keep the current path
        structured = true;
      }
    }
    if (!k) continue;
    k = getImageMetaKey(k, imageMetaKeyMap);
    const trimmed = (v ?? '').trim();
    metadata[k.trim()] = structured ? tryParseJson(trimmed) : trimmed;
  }

  // 这些信息不是很重要，所以推后
  preprecessedMatchValuesList.forEach((matchData) => {
    
    Object.assign(metadata, matchData);
  });

  // Extract prompts
  let [prompt, ...negativePrompt] = metaLines
    .join('\n')
    .split('Negative prompt:')
    .map((x) => x.trim());
  
  // 确保 prompt 中不包含 extraJsonMetaInfo
  prompt = prompt.replace(/\nextraJsonMetaInfo:\s*\{[\s\S]*\}\s*$/, '').trim();
  
  metadata.prompt = prompt;
  metadata.negativePrompt = negativePrompt.join(' ').trim();

  // Extract resources
  // the prompt may arrive html-escaped (the image info view escapes before parsing), so match on the unescaped text
  const extranets = [...unescapeHtml(prompt).matchAll(automaticExtraNetsRegex)];
  const resources: Resource[] = extranets.map(([, type, name, weight]) => ({
    type,
    name,
    weight: parseFloat(weight),
  }));

  if (metadata.Size || metadata.size) {
    const sizes = (metadata.Size || metadata.size || '0x0').split('x');
    if (!metadata.width) {
      metadata.width = parseFloat(sizes[0]) || 0;
    }
    if (!metadata.height) {
      metadata.height = parseFloat(sizes[1]) || 0;
    }
  }

  if (metadata['Model'] && metadata['Model hash']) {
    const model = metadata['Model'] as string;
    const modelHash = metadata['Model hash'] as string;
    if (typeof metadata.hashes !== 'object') metadata.hashes = {};
    if (!metadata.hashes['model']) metadata.hashes['model'] = modelHash;

    resources.push({
      type: 'model',
      name: model,
      hash: modelHash,
    });
  }

  if (metadata['Hypernet'] && metadata['Hypernet strength'])
    resources.push({
      type: 'hypernet',
      name: metadata['Hypernet'] as string,
      weight: parseFloat(metadata['Hypernet strength'] as string),
    });

  if (metadata['AddNet Enabled'] === 'True') {
    let i = 1;
    // eslint-disable-next-line no-constant-condition
    while (true) {
      const fullname = metadata[`AddNet Model ${i}`] as string;
      if (!fullname) break;
      const [, name, hash] = fullname.match(automaticNameHash) ?? [];

      resources.push({
        type: (metadata[`AddNet Module ${i}`] as string).toLowerCase(),
        name,
        hash,
        weight: parseFloat(metadata[`AddNet Weight ${i}`] as string),
      });
      i++;
    }
  }

  metadata.resources = resources;
  return metadata;
}

