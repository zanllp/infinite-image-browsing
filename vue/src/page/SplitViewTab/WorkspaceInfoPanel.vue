<script setup lang="ts">
import { ref } from 'vue'
import { useInfoPanelStore } from '@/store/useInfoPanelStore'
import { useFullscreenLayout } from '@/util/useFullscreenLayout'
import WorkspacePanelPin from './WorkspacePanelPin.vue'
import FullScreenContextMenu from '../fileTransfer/fullScreenContextMenu.vue'
import { useEventListen } from '../fileTransfer/hook'

const panel = useInfoPanelStore()
const dragWidth = ref<number>()
const layout = useFullscreenLayout(dragWidth)
let dragStart: { id: number, x: number, width: number } | undefined

function clampWidth(width: number) {
  return Math.min(layout.maxPanelWidth, Math.max(128, Math.round(width)))
}

function startResize(event: PointerEvent) {
  if (event.button !== 0 || !event.isPrimary) return
  const handle = event.currentTarget as HTMLElement
  handle.setPointerCapture(event.pointerId)
  dragStart = { id: event.pointerId, x: event.clientX, width: layout.panelWidth }
}

function resize(event: PointerEvent) {
  if (dragStart?.id !== event.pointerId) return
  dragWidth.value = clampWidth(dragStart.width + dragStart.x - event.clientX)
}

function endResize(event: PointerEvent) {
  if (dragStart?.id !== event.pointerId) return
  if (event.type === 'pointerup' && dragWidth.value !== undefined) {
    layout.panelWidth = dragWidth.value
  }
  dragWidth.value = undefined
  dragStart = undefined
}

useEventListen('removeFiles', ({ paths }) => {
  if (panel.file && paths.includes(panel.file.fullpath)) panel.clear()
})
</script>

<template>
  <FullScreenContextMenu v-if="panel.file" :file="panel.file" :idx="panel.index" :layout="layout"
    :pinned="panel.pinned" :class="{ 'workspace-panel': panel.docked }" @context-menu-click="panel.onContextMenuClick">
    <WorkspacePanelPin />
  </FullScreenContextMenu>
  <aside v-else-if="panel.docked" class="workspace-panel empty-panel">
    <WorkspacePanelPin />
    <a-empty :description="$t('workspacePanelHint')" />
  </aside>
  <div v-if="panel.docked" class="resize-handle" role="separator" tabindex="0" aria-orientation="vertical"
    :aria-label="$t('dragToResizePanel')" :title="$t('dragToResizePanel')"
    :aria-valuenow="layout.panelWidth" :aria-valuemin="128" :aria-valuemax="layout.maxPanelWidth"
    @pointerdown.prevent.stop="startResize" @pointermove="resize"
    @pointerup="endResize" @lostpointercapture="endResize"
    @keydown.left.stop.prevent="layout.panelWidth = clampWidth(layout.panelWidth + 16)"
    @keydown.right.stop.prevent="layout.panelWidth = clampWidth(layout.panelWidth - 16)" />
</template>

<style scoped>
.has-info-panel .workspace-panel {
  padding: 12px 16px;
  border-radius: var(--iib-workspace-radius) 0 0 var(--iib-workspace-radius);
  background: var(--zp-primary-background);
  box-shadow: 0 0 0 1px var(--iib-workspace-outline);
}

.resize-handle {
  position: fixed;
  z-index: 1001;
  top: 50%;
  right: calc((var(--iib-lr-layout-info-panel-width) + var(--iib-lr-layout-container-offset)) / 2);
  transform: translate(50%, -50%);
  width: 14px;
  height: 64px;
  display: grid;
  place-items: center;
  cursor: col-resize;
  touch-action: none;
  user-select: none;
}

.resize-handle::after {
  content: '';
  width: 3px;
  height: 40px;
  border-radius: 4px;
  background: var(--zp-secondary);
}

.resize-handle:hover::after,
.resize-handle:active::after,
.resize-handle:focus-visible::after {
  background: var(--zp-brand-primary);
}

.empty-panel {
  position: fixed;
  inset: 0 0 0 auto;
  width: var(--iib-lr-layout-info-panel-width);
}

.ant-empty {
  margin-top: 30vh;
}
</style>
