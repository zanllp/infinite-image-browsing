<script setup lang="ts">
import { computed } from 'vue'
import { message } from 'ant-design-vue'
import { t } from '@/i18n'
import { useInfoPanelStore } from '@/store/useInfoPanelStore'

const panel = useInfoPanelStore()
const label = computed(() => t(panel.pinned ? 'unpinFromWorkspace' : 'pinToWorkspace'))

function togglePin() {
  panel.pinned = !panel.pinned
  if (panel.pinned) message.info(t('workspacePanelHint'))
}
</script>

<template>
  <button type="button" class="panel-pin" :aria-pressed="panel.pinned" :aria-label="label" :title="label" @click="togglePin">
    <svg width="21" height="21" viewBox="0 0 24 24" aria-hidden="true" stroke="currentColor"
      stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round" fill="currentColor">
      <path d="M12 15v7" />
      <path d="M8 2.5h8a1 1 0 0 1 .8 1.6l-1.4 1.8.6 4.8 2.6 2.6a1 1 0 0 1-.7 1.7H6.1a1 1 0 0 1-.7-1.7L8 10.7l.6-4.8-1.4-1.8A1 1 0 0 1 8 2.5Z" />
    </svg>
  </button>
</template>

<style scoped>
.panel-pin {
  display: inline-grid;
  place-items: center;
  flex: none;
  width: 32px;
  height: 32px;
  padding: 0;
  border: 0;
  border-radius: 9px;
  color: inherit;
  background: transparent;
  cursor: pointer;
}

.panel-pin svg {
  transform: rotate(40deg);
  fill-opacity: 0;
}

.panel-pin[aria-pressed=true] {
  color: var(--zp-brand-primary);
  background: color-mix(in srgb, currentColor 10%, transparent);
}

.panel-pin[aria-pressed=true] svg {
  transform: none;
  fill-opacity: 0.16;
}

.panel-pin:hover {
  background: color-mix(in srgb, currentColor 15%, transparent);
}

.panel-pin:focus-visible {
  outline: 2px solid var(--zp-brand-primary);
}
</style>
