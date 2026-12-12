import type { FileNodeInfo } from '@/api/files'
import { prefix } from '@/util/const'
import { useLocalStorage } from '@vueuse/core'
import type { MenuInfo } from 'ant-design-vue/lib/menu/src/interface'
import { defineStore } from 'pinia'
import { computed, onScopeDispose, provide, shallowRef, watch, type InjectionKey, type Ref } from 'vue'
import { useTiktokStore } from './useTiktokStore'

interface PanelSource {
  files: Ref<FileNodeInfo[]>
  previewing: Ref<boolean>
  onContextMenuClick: (event: MenuInfo, file: FileNodeInfo, idx: number) => void
}

export const infoPanelSourceKey: InjectionKey<PanelSource> = Symbol('infoPanelSource')

export const useInfoPanelStore = defineStore('infoPanel', () => {
  const tiktok = useTiktokStore()
  const pinned = useLocalStorage(prefix + 'workspaceInfoPinned', false)
  const docked = computed(() => pinned.value && !tiktok.visible)
  // Only the preference persists. Keep the last file, never a recycled FileItem instance.
  const target = shallowRef<{ file: FileNodeInfo, idx: number, source?: PanelSource }>()
  const previewing = computed(() => !!target.value?.source?.previewing.value)
  const visible = computed(() => pinned.value ? docked.value : previewing.value)
  const file = computed(() => target.value?.file)
  const index = computed(() => {
    const current = target.value
    if (!current?.source) return -1
    const files = current.source.files.value
    const path = current.file.fullpath
    return files[current.idx]?.fullpath === path ? current.idx : files.findIndex(f => f.fullpath === path)
  })

  function select(file: FileNodeInfo, idx: number, source?: PanelSource) {
    target.value = { file, idx, source }
  }

  function isSelected(file: FileNodeInfo, source?: PanelSource) {
    return target.value?.source === source && target.value?.file.fullpath === file.fullpath
  }

  function release(source: PanelSource) {
    if (target.value?.source !== source) return
    target.value = pinned.value ? { file: target.value.file, idx: -1 } : undefined
  }

  function onContextMenuClick(event: MenuInfo, item: FileNodeInfo) {
    const source = target.value?.source
    const idx = index.value
    if (source && idx >= 0 && item.fullpath === file.value?.fullpath) {
      source.onContextMenuClick(event, source.files.value[idx], idx)
    }
  }

  watch(pinned, value => {
    if (!value && !previewing.value) target.value = undefined
  })

  function clear() {
    target.value = undefined
  }

  return { pinned, docked, visible, file, index, select, isSelected, release, clear, onContextMenuClick }
})

// File actions belong to the originating pane, even after switching tabs or reordering the list.
export function useInfoPanelSource(files: PanelSource['files'], previewIdx: Ref<number>,
  previewing: Ref<boolean>, onContextMenuClick: PanelSource['onContextMenuClick']) {
  const panel = useInfoPanelStore()
  const source = { files, previewing, onContextMenuClick }
  provide(infoPanelSourceKey, source)
  watch(() => previewing.value ? files.value[previewIdx.value] : undefined, file => {
    if (file) panel.select(file, previewIdx.value, source)
    else if (!panel.pinned) panel.release(source)
  }, { immediate: true })
  onScopeDispose(() => panel.release(source))
}
