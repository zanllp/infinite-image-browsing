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

// the hash values a "Lora hashes" row lists, e.g. "a: 111, b: 222" → Set {"111", "222"}; matched by value so the
// name format (and any colon in it) does not matter
const loraHashValues = (row: unknown): Set<string> => {
  const values = new Set<string>()
  if (typeof row !== 'string') return values
  for (const part of row.split(',')) {
    const hash = part.slice(part.lastIndexOf(':') + 1).trim()
    if (hash) values.add(hash)
  }
  return values
}

// for display: leave out what the other rows already say and show FreeU stages and Civitai resources as rows.
// The model hash and the lora hashes have rows of their own ("Model hash", "Lora hashes"), so they leave the
// Hashes objects (written "Hashes" and computed "hashes"); an object left empty disappears, and a hash that no
// row covers stays. The computed "resources" only restate the model row, the Lora hashes row and <lora:> tags.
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
  const modelHash = out['Model hash']
  const listedLoraHashes = loraHashValues(out['Lora hashes'])
  for (const key of ['Hashes', 'hashes']) {
    const hashes = out[key]
    if (hashes === null || typeof hashes !== 'object' || Array.isArray(hashes)) continue
    const rest: Record<string, any> = {}
    let removed = false
    for (const [k, v] of Object.entries(hashes)) {
      if (k === 'model' && modelHash !== undefined && String(v) === String(modelHash)) { removed = true; continue }
      if (k.startsWith('LORA:') && listedLoraHashes.has(String(v))) { removed = true; continue }
      rest[k] = v
    }
    if (removed) {
      if (Object.keys(rest).length) out[key] = rest
      else delete out[key]
    }
  }
  return out as T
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
    // a quoted value is a JSON string literal; only text starting with { or [ becomes structure
    let v = match[2].replace(/\\(.)/g, '$1');
    let structured = true;
    if (match[2].startsWith('"')) {
      try {
        v = JSON.parse(match[2]);
        structured = /^\s*[{[]/.test(v);
      } catch (e) {
        // not a valid literal: keep the current path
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

