const assert = require('node:assert/strict')
const { readFileSync } = require('node:fs')
const { join } = require('node:path')
const { test } = require('node:test')
const { runInNewContext } = require('node:vm')

const tplSource = readFileSync(join(__dirname, '../index.tpl.js'), 'utf8')

async function mountIib({ scrollY = 0, docTop = 156, lobe = false } = {}) {
  const wrap = {
    style: '',
    childNodes: [],
    removeChild() {},
    appendChild(child) {
      this.childNodes.push(child)
    }
  }
  let onTabChange = null
  const win = {
    location: { pathname: '/' },
    scrollY
  }
  const elements = {
    '#infinite_image_browsing_container_wrapper': wrap,
    '#iib_top': {
      getBoundingClientRect: () => ({ top: docTop - win.scrollY })
    }
  }
  if (lobe) {
    elements['[alt*="lobehub"]'] = {}
  }

  runInNewContext(tplSource, {
    Promise,
    Math,
    Date,
    Error,
    Array,
    setTimeout,
    console: { log() {}, error() {} },
    window: win,
    localStorage: { getItem: () => null },
    document: {
      createElement: (tag) => ({ tag, srcdoc: '', style: '' })
    },
    BroadcastChannel: class {
      addEventListener() {}
    },
    gradioApp: () => ({
      querySelector: (sel) => elements[sel] ?? null
    }),
    onUiTabChange: (cb) => {
      onTabChange = cb
    },
    get_uiCurrentTabContent: () => ({ id: 'tab_infinite-image-browsing' })
  })

  await new Promise((resolve) => setImmediate(resolve))
  assert.equal(typeof onTabChange, 'function', 'onUiTabChange handler should be registered')

  const openTab = () => {
    onTabChange()
    // Once wrap switches to position: fixed, the 100vh iframe leaves normal flow and page scroll resets to 0.
    if (String(wrap.style).includes('position: fixed')) {
      win.scrollY = 0
    }
    const match = String(wrap.style).match(/top:\s*(-?\d+(?:\.\d+)?)px/)
    assert.ok(match, `expected top:<px> in wrap.style, got: ${wrap.style}`)
    return Number(match[1])
  }

  return { wrap, win, openTab }
}

test('first open while page is scrolled places fixed wrapper at the same document offset as unscrolled open', async () => {
  const unscrolled = await mountIib({ scrollY: 0, docTop: 156 })
  assert.equal(unscrolled.openTab(), 146)

  const scrolled = await mountIib({ scrollY: 60, docTop: 156 })
  // Viewport topRect.top is 96 while scrolled by 60px; after becoming fixed, scroll resets to 0 so top must stay 146px.
  assert.equal(scrolled.openTab(), 146)
  // Re-opening on subsequent tab switches after scroll reset to 0 keeps 146px.
  assert.equal(scrolled.openTab(), 146)
})

test('lobe theme respects scroll offset and minimum 32px clamp', async () => {
  const lobeScrolled = await mountIib({ scrollY: 40, docTop: 52, lobe: true })
  assert.equal(lobeScrolled.openTab(), 42)

  const lobeClamped = await mountIib({ scrollY: 10, docTop: 20, lobe: true })
  assert.equal(lobeClamped.openTab(), 22)
})
