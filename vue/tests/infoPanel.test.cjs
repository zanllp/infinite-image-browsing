const assert = require('node:assert/strict')
const { readFileSync } = require('node:fs')
const { join } = require('node:path')
const { test } = require('node:test')
const { runInNewContext } = require('node:vm')
const { parse, compileScript } = require('@vue/compiler-sfc')
const ts = require('typescript')
const vue = require('vue')
const pinia = require('pinia')

function load(file, modules, globals = {}) {
  const filename = join(__dirname, '../src', file)
  const raw = readFileSync(filename, 'utf8')
  const code = file.endsWith('.vue')
    ? compileScript(parse(raw, { filename }).descriptor, { id: 'panel-test' }).content
    : raw
  const source = ts.transpileModule(code, {
    compilerOptions: { module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2020 }
  }).outputText
  const exports = {}
  runInNewContext(source, { exports, require: name => modules[name] ?? {}, window: { clearTimeout() {} }, ...globals })
  return exports
}

const media = name => ({ type: 'file', name, fullpath: '/test/' + name })

function setup() {
  pinia.setActivePinia(pinia.createPinia())
  const tiktok = vue.reactive({ visible: false })
  let source
  const store = load('store/useInfoPanelStore.ts', {
    pinia,
    vue: { ...vue, provide: (_, value) => { source = value } },
    '@vueuse/core': { useLocalStorage: (_, initial) => vue.ref(initial) },
    './useTiktokStore': { useTiktokStore: () => tiktok }
  })
  function pane() {
    const files = vue.ref([media('a.jpg'), media('b.jpg'), media('c.mp4')])
    const previewIdx = vue.ref(0)
    const previewing = vue.ref(false)
    const calls = []
    const scope = vue.effectScope()
    scope.run(() => store.useInfoPanelSource(files, previewIdx, previewing, (...args) => calls.push(args)))
    return { source, files, previewing, previewIdx, calls, close: () => scope.stop() }
  }
  return { panel: store.useInfoPanelStore(), pane, tiktok, store }
}

test('preview-only by default; docking follows arrows, survives closing and pauses for TikTok', async () => {
  const { panel, pane, tiktok } = setup()
  const a = pane()
  assert.equal(panel.pinned, false)
  assert.equal(panel.visible, false)
  a.previewing.value = true
  await vue.nextTick()
  assert.equal(panel.visible, true)
  assert.equal(panel.file.name, 'a.jpg')
  a.previewing.value = false
  await vue.nextTick()
  assert.equal(panel.file, undefined)
  assert.equal(panel.visible, false)

  a.previewing.value = true
  await vue.nextTick()
  panel.pinned = true
  a.previewIdx.value++
  await vue.nextTick()
  a.previewing.value = false
  await vue.nextTick()
  assert.equal(panel.file.name, 'b.jpg')
  assert.equal(panel.visible, true)
  tiktok.visible = true
  assert.equal(panel.visible, false)
  tiktok.visible = false
  assert.equal(panel.docked, true)
  assert.equal(panel.file.name, 'b.jpg')
  panel.pinned = false
  await vue.nextTick()
  assert.equal(panel.visible, false)
  assert.equal(panel.file, undefined)
})

test('actions follow the last pane and path, not an old list index or an unmounted pane', () => {
  const { panel, pane } = setup()
  const a = pane()
  const b = pane()
  panel.pinned = true
  panel.select(a.files.value[0], 0, a.source)
  const video = b.files.value[2]
  panel.select(video, 2, b.source)
  assert.equal(panel.isSelected(video, b.source), true)
  assert.equal(panel.isSelected(video, a.source), false)
  a.close()
  b.files.value.reverse()
  const event = { key: 'download' }
  panel.onContextMenuClick(event, media('a.jpg'))
  panel.onContextMenuClick(event, video)
  assert.deepEqual(a.calls, [])
  assert.deepEqual(b.calls, [[event, video, 0]])
  b.files.value.shift()
  panel.onContextMenuClick(event, video)
  assert.equal(b.calls.length, 1)
  b.close()
  assert.equal(panel.file, video)
  assert.equal(panel.index, -1)
  panel.clear()
  assert.equal(panel.visible, true)
  assert.equal(panel.file, undefined)
})

test('the resize handle previews a bounded width and only saves on pointer release', async () => {
  const { panel, store } = setup()
  panel.pinned = true
  const saved = vue.ref({ enable: false, panelWidth: 384, alwaysOn: false })
  const viewport = vue.ref(1000)
  const styles = new Map()
  const document = {
    body: { classList: { add() {}, remove() {}, toggle() {} } },
    documentElement: { style: { setProperty: (key, value) => styles.set(key, value), removeProperty: key => styles.delete(key) } }
  }
  const modules = {
    vue,
    '@/store/useInfoPanelStore': store,
    '@/store/useGlobalStore': { useGlobalStore: () => ({}) },
    '@vueuse/core': { useLocalStorage: () => saved, useWindowSize: () => ({ width: viewport }) },
    'lodash-es': { debounce: () => () => {}, cloneDeep: value => ({ ...value }) },
    '../fileTransfer/hook': { useEventListen() {} }
  }
  modules['@/util/useFullscreenLayout'] = load('util/useFullscreenLayout.ts', modules, { document })
  const component = load('page/SplitViewTab/WorkspaceInfoPanel.vue', modules).default
  const scope = vue.effectScope()
  const handle = scope.run(() => component.setup({}, { expose() {} }))
  const down = { button: 0, isPrimary: true, pointerId: 7, clientX: 600,
    currentTarget: { setPointerCapture: id => assert.equal(id, 7) } }
  handle.startResize(down)
  handle.resize({ pointerId: 8, clientX: 340 })
  assert.equal(handle.layout.panelWidth, 384)
  handle.resize({ pointerId: 7, clientX: 320 })
  await vue.nextTick()
  assert.equal(styles.get('--iib-lr-layout-info-panel-width'), '500px')
  assert.equal(saved.value.panelWidth, 384)
  handle.endResize({ pointerId: 7, type: 'lostpointercapture' })
  assert.equal(handle.layout.panelWidth, 384)
  handle.startResize(down)
  handle.resize({ pointerId: 7, clientX: 940 })
  assert.equal(handle.layout.panelWidth, 128)
  handle.resize({ pointerId: 7, clientX: 664 })
  handle.endResize({ pointerId: 7, type: 'pointerup' })
  await vue.nextTick()
  assert.equal(saved.value.panelWidth, 320)
  viewport.value = 520
  assert.equal(handle.layout.panelWidth, 260)
  panel.pinned = false
  assert.equal(handle.layout.panelWidth, 320)
  scope.stop()
  assert.equal(styles.size, 0)
})

test('FileItem handles single vs double click without swallowing modifiers, controls or folders', () => {
  const { panel, pane, store } = setup()
  const a = pane()
  const calls = []
  const component = load('components/FileItem.vue', {
    vue: { ...vue, inject: () => a.source, onBeforeUnmount() {} },
    'vue-i18n': { useI18n: () => ({}) },
    '@/store/useGlobalStore': { useGlobalStore: () => ({}) },
    '@/store/useTagStore': { useTagStore: () => ({}) },
    '@/store/useInfoPanelStore': store,
    '@/util': { isImageFile: name => name.endsWith('.jpg'), isVideoFile: name => name.endsWith('.mp4') },
    'lodash-es': { debounce: fn => fn },
    './videoEventEmitter': { useEventListen() {} },
    './functionalCallableComp': { openVideoModal: file => calls.push(file.name) }
  }).default
  const props = vue.reactive({ file: a.files.value[0], idx: 0, enableBuiltinPreview: false })
  const item = component.setup(props, { expose() {}, emit: name => calls.push(name) })
  function click(detail, options = {}) {
    const event = {
      detail, target: { closest: () => null }, ...options,
      preventDefault() { this.defaultPrevented = true },
      stopPropagation() { this.stopped = true }
    }
    item.handleFileClick(event)
    if (props.file.name.endsWith('.mp4') && !event.stopped) item.handleVideoClick(event)
    return event
  }
  click(1)
  assert.deepEqual(calls.splice(0), ['fileItemClick'])
  panel.pinned = true
  click(1)
  assert.equal(panel.file.name, 'a.jpg')
  assert.deepEqual(calls, [])
  click(2)
  assert.deepEqual(calls.splice(0), ['fileItemClick'])
  props.file = a.files.value[1]
  click(1, { target: { closest: () => ({}) } })
  assert.deepEqual(calls, [])
  for (const key of ['shiftKey', 'ctrlKey', 'metaKey']) click(1, { [key]: true })
  assert.deepEqual(calls.splice(0), ['fileItemClick', 'fileItemClick', 'fileItemClick'])
  assert.equal(panel.file.name, 'a.jpg')
  props.file = a.files.value[2]
  click(1)
  assert.equal(panel.file.name, 'c.mp4')
  assert.deepEqual(calls, [])
  click(2)
  assert.deepEqual(calls.splice(0), ['fileItemClick', 'c.mp4'])
  props.file = { ...media('folder'), type: 'dir' }
  click(1)
  assert.deepEqual(calls.splice(0), ['fileItemClick'])
  assert.equal(panel.file.name, 'c.mp4')
  props.enableBuiltinPreview = true
  props.file = a.files.value[1]
  assert.equal(click(1).stopped, true)
  assert.equal(click(2).stopped, undefined)
})

function setupMenu(global = {}) {
  const prompts = []
  const exif = []
  const component = load('page/fileTransfer/fullScreenContextMenu.vue', {
    vue: { ...vue, onMounted() {} },
    '@/api': {
      getImageGenerationInfo: () => new Promise(resolve => prompts.push(resolve)),
      getImageExif: () => new Promise(resolve => exif.push(resolve))
    },
    '@vueuse/core': {
      useLocalStorage: (key, initial) => vue.ref(key.endsWith('prompt-tab') ? 'exif' : initial),
      useMouseInElement: () => ({ isOutside: vue.ref(true) })
    },
    'vue3-ts-util': { useWatchDocument() {} },
    '@/store/useGlobalStore': { useGlobalStore: () => global },
    '@/store/useTagStore': { useTagStore: () => ({}) },
    './useResize': { useResizeAndDrag() {} },
    'lodash-es': { debounce: fn => fn, throttle: fn => fn },
    '@/util': { useGlobalEventListen() {}, isVideoFile: () => false }
  }).default
  const props = vue.reactive({ file: media('a.jpg'), idx: 0, layout: { enable: true, alwaysOn: true }, pinned: true })
  const panel = component.setup(props, { expose() {}, emit() {} })
  return { props, panel, prompts, exif }
}

test('button preferences survive the action bar switch and changing metadata', () => {
  const global = vue.reactive({
    conf: { all_custom_tags: [] },
    fullscreenMenuBlockVisibility: { actionBar: true },
    fullscreenMenuActionVisibility: {
      openContextMenu: true, download: true, copyPrompt: true, copyPositivePrompt: true,
      aiAnalyzeTags: true, tiktokView: true, editPrompt: true
    }
  })
  const { props, panel } = setupMenu(global)
  assert.equal(panel.enabledActionCount.value, 7)
  assert.equal(panel.visibleActions.value.copyPrompt, false)
  panel.imageGenInfo.value = 'prompt'
  assert.equal(panel.visibleActions.value.copyPrompt, true)
  assert.equal(panel.visibleActions.value.aiAnalyzeTags, false)
  global.conf.all_custom_tags.push({ name: 'tag' })
  assert.equal(panel.visibleActions.value.aiAnalyzeTags, true)
  const settings = global.fullscreenMenuActionVisibility
  for (const action of Object.keys(settings)) settings[action] = action === 'copyPrompt'
  assert.equal(panel.enabledActionCount.value, 1)
  assert.equal(panel.showActionBar.value, true)
  global.fullscreenMenuBlockVisibility.actionBar = false
  assert.equal(panel.showActionBar.value, false)
  global.fullscreenMenuBlockVisibility.actionBar = true
  assert.equal(panel.showActionBar.value, true)
  assert.equal(panel.visibleActions.value.download, false)
  assert.equal(panel.visibleActions.value.copyPositivePrompt, false)
  panel.imageGenInfo.value = ''
  assert.equal(panel.showActionBar.value, false)
  settings.download = true
  assert.equal(panel.showActionBar.value, true)
  settings.copyPrompt = settings.download = false
  assert.equal(panel.showActionBar.value, false)
  settings.download = true
  props.idx = -1
  assert.equal(panel.showActionBar.value, false)
})

test('rapid selection clears old metadata and discards late prompt and EXIF responses', async () => {
  const { props, panel, prompts, exif } = setupMenu()
  props.file = media('b.jpg')
  await vue.nextTick()
  prompts[1]('B')
  exif[1]({ name: 'B' })
  await new Promise(setImmediate)
  prompts[0]('A')
  exif[0]({ name: 'A' })
  await new Promise(setImmediate)
  assert.equal(panel.imageGenInfo.value, 'B')
  assert.equal(panel.exifData.value.name, 'B')
  panel.currImgResolution.value = '200 x 100'
  props.file = media('c.jpg')
  await vue.nextTick()
  assert.equal(panel.imageGenInfo.value, '')
  assert.equal(panel.currImgResolution.value, '')
  assert.equal(panel.exifData.value.name, undefined)
})
