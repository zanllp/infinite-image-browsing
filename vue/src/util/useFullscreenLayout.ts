import { computed, onScopeDispose, reactive, toRefs, watch, watchEffect, type Ref } from 'vue'
import { debounce, cloneDeep } from 'lodash-es'
import { useGlobalStore } from '@/store/useGlobalStore'
import { useInfoPanelStore } from '@/store/useInfoPanelStore'
import { setAppFeSetting } from '@/api'
import { useLocalStorage, useWindowSize } from '@vueuse/core'
import { prefix } from './const'

type LayoutConf = { enable: boolean, panelWidth: number, alwaysOn: boolean }
let lastState: LayoutConf | null = null

const sync = debounce((val) => setAppFeSetting('fullscreen_layout', val), 300)

export const useFullscreenLayout = (dragWidth: Ref<number | undefined>) => {
  const g = useGlobalStore()
  const panel = useInfoPanelStore()
  const storageState = useLocalStorage(prefix + 'fullscreen_layout', { enable: true, panelWidth: 384, alwaysOn: true })
  const state = reactive<LayoutConf>(lastState ?? g.conf?.app_fe_setting?.fullscreen_layout ?? cloneDeep(storageState.value))
  const { width: viewportWidth } = useWindowSize()
  const maxPanelWidth = computed(() => panel.docked ? Math.min(1024, Math.floor(viewportWidth.value / 2)) : 1024)
  // Live dragging and viewport changes should not overwrite the saved width.
  const layout = reactive({
    ...toRefs(state),
    maxPanelWidth,
    panelWidth: computed({
      get: () => Math.min(dragWidth.value ?? (state.panelWidth || 384), maxPanelWidth.value),
      set: (width: number) => { state.panelWidth = width }
    })
  })

  watch(state, (val) => {
    storageState.value = cloneDeep(val)
    sync(state)
    lastState = state
  })

  // Docking overrides the preview layout without changing the user's floating/hover preferences.
  const style = document.documentElement.style
  const reset = () => {
    document.body.classList.remove('fullscreen-lr-layout', 'workspace-info-pinned')
    style.removeProperty('--iib-lr-layout-info-panel-width')
    style.removeProperty('--iib-lr-layout-container-offset')
  }
  watchEffect(() => {
    if (!panel.docked && !state.enable) return reset()
    const panelWidth = layout.panelWidth + 'px'
    // The grid and both media previews stop at the same edge of the workspace gutter.
    const offset = panel.docked
      ? 'calc(var(--iib-lr-layout-info-panel-width) + 6px)'
      : state.alwaysOn ? panelWidth : '0px'
    document.body.classList.add('fullscreen-lr-layout')
    document.body.classList.toggle('workspace-info-pinned', panel.docked)
    style.setProperty('--iib-lr-layout-info-panel-width', panelWidth)
    style.setProperty('--iib-lr-layout-container-offset', offset)
  })
  onScopeDispose(reset)
  return layout
}
