<script setup lang="ts">
import { getGlobalSettingRaw, setAppFeSettingForce } from '@/api'
import {
  getClusterIibOutputJobStatus,
  getClusterIibOutputCached,
  searchIibOutputByPrompt,
  startClusterIibOutputJob,
  type ClusterIibOutputJobStatusResp,
  type ClusterIibOutputCachedResp,
  type ClusterIibOutputResp,
  type PromptSearchResp
} from '@/api/db'
import { updateImageData } from '@/api/db'
import { t } from '@/i18n'
import { useGlobalStore } from '@/store/useGlobalStore'
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { uniqueId } from 'lodash-es'
import { message } from 'ant-design-vue'
import type { RadioChangeEvent } from 'ant-design-vue'
import { isTauri } from '@/util/env'
import { InfoCircleOutlined } from '@/icon'
import { useLocalStorage } from '@vueuse/core'
import TagRelationGraph from './TagRelationGraph.vue'
import {
  TOPIC_SEARCH_FALLBACK_MIN_CLUSTER_SIZE,
  TOPIC_SEARCH_FALLBACK_THRESHOLD,
  createCacheQueryGuard,
  createDebouncedSave,
  createScheduledCachedReload,
  parseTopicSearchMinClusterSize,
  parseTopicSearchThreshold,
  resolveTopicSearchParams,
  topicSearchResultParamsDiffer,
  type TopicSearchParams
} from './topicSearchParams'

const props = defineProps<{ tabIdx: number; paneIdx: number }>()
const g = useGlobalStore()

const loading = ref(false)
// Spinner while the initial scope/params load and the cache query run, so the
// quick-start guide does not flash before a cached result could appear.
const initialLoading = ref(true)
const cacheLoading = ref(false)
// Hardcoded fallbacks; replaced by the environment defaults from /global_setting
// and by the last chosen values once loaded (see loadParamsFromBackend).
const threshold = ref(TOPIC_SEARCH_FALLBACK_THRESHOLD)
const minClusterSize = ref(TOPIC_SEARCH_FALLBACK_MIN_CLUSTER_SIZE)
const result = ref<ClusterIibOutputResp | null>(null)
const cacheInfo = ref<ClusterIibOutputCachedResp | null>(null)
// Cache key of the displayed result; the tag graph follows it so cards and
// graph never disagree about which clustering run they show.
const displayedCacheKey = ref('')
const embeddingBuilt = ref(false)  // Track if embeddings are already built

const _REQS_LS_KEY = 'iib_topic_search_hide_requirements_v1'
// true = show requirements; false = hidden
const showRequirements = useLocalStorage<boolean>(_REQS_LS_KEY, true)
// The box shows on its own only on the first visit: loading finished, no
// result loaded yet and it was not closed. While loading it stays closed,
// like the quick-start guide, so it does not flash on every open and the
// layout does not jump. The info button in the toolbar brings it back.
const requirementsOpen = ref(false)
const showRequirementsBox = computed(
  () => requirementsOpen.value || (showRequirements.value && !initialLoading.value && !cacheLoading.value && !result.value)
)
const hideRequirements = () => {
  showRequirements.value = false
  requirementsOpen.value = false
}
// The info button: with the box open it closes it like the close cross,
// closed it opens it.
const toggleRequirements = () => {
  if (showRequirementsBox.value) hideRequirements()
  else requirementsOpen.value = true
}

// Cache result collapsed state
const _CACHE_COLLAPSED_KEY = 'iib_topic_search_cache_collapsed_v1'
const cacheResultCollapsed = useLocalStorage<boolean>(_CACHE_COLLAPSED_KEY, false)
const expandCacheResult = () => {
  cacheResultCollapsed.value = false
}
const collapseCacheResult = () => {
  cacheResultCollapsed.value = true
}

const job = ref<ClusterIibOutputJobStatusResp | null>(null)
const jobId = ref<string>('')
const completedJobId = ref('')
let _jobTimer: any = null

const jobRunning = computed(() => {
  const st = job.value?.status
  return st === 'queued' || st === 'running'
})
const jobStageText = computed(() => {
  const st = String(job.value?.stage || '')
  if (!st || st === 'queued' || st === 'init') return t('topicSearchJobQueued')
  if (st === 'embedding') return t('topicSearchJobStageEmbedding')
  if (st === 'clustering') return t('topicSearchJobStageClustering')
  if (st === 'titling') return t('topicSearchJobStageTitling')
  if (st === 'done') return t('topicSearchJobStageDone')
  if (st === 'error') return t('topicSearchJobStageError')
  return `${t('topicSearchJobStage')}: ${st}`
})
const jobPercent = computed(() => {
  const p = job.value?.progress
  if (!p) return 0
  const total = Number(p.to_embed ?? 0)
  const done = Number(p.embedded_done ?? 0)
  if (total <= 0) return 0
  const v = Math.floor((done / total) * 100)
  return Math.max(0, Math.min(100, v))
})
const jobDesc = computed(() => {
  const p = job.value?.progress
  if (!p) return ''
  if (job.value?.stage === 'embedding') {
    const done = Number(p.embedded_done ?? 0)
    const total = Number(p.to_embed ?? 0)
    const scanned = Number(p.scanned ?? 0)
    const folder = String(p.folder ?? '')
    return t('topicSearchJobEmbeddingDesc', [done, total, scanned, folder])
  }
  if (job.value?.stage === 'clustering') {
    const done = Number(p.items_done ?? 0)
    const total = Number(p.items_total ?? 0)
    return t('topicSearchJobClusteringDesc', [done, total])
  }
  if (job.value?.stage === 'titling') {
    const done = Number(p.clusters_done ?? 0)
    const total = Number(p.clusters_total ?? 0)
    return t('topicSearchJobTitlingDesc', [done, total])
  }
  return ''
})

const query = ref('')
const qLoading = ref(false)
const qResult = ref<PromptSearchResp | null>(null)

// Tab control; the chosen view is remembered like the other switches of the
// page. It only applies while the result has topics: the tag graph needs
// clusters (the backend answers 400 without them), and a result without
// clusters is still a valid result (all its images are noise). Without
// topics the clusters view shows the guide, never the graph's error box.
const _ACTIVE_TAB_LS_KEY = 'iib_topic_search_active_tab_v1'
const activeTab = useLocalStorage<'clusters' | 'graph'>(_ACTIVE_TAB_LS_KEY, 'clusters')
const hasClusters = computed(() => (result.value?.clusters.length ?? 0) > 0)
const displayedTab = computed(() => (hasClusters.value ? activeTab.value : 'clusters'))
// The switcher shows the displayed view, not the remembered one: without
// topics it stays locked on clusters. A switch only happens with topics and
// writes the chosen view; the remembered choice stays stored.
const onViewChange = (e: RadioChangeEvent) => {
  activeTab.value = e.target.value as 'clusters' | 'graph'
}

const scopeOpen = ref(false)
const selectedFolders = ref<string[]>([])
const _scopeInitDone = ref(false)
const _SCOPE_SETTING_NAME = 'topic_search_scope'
const _saving = ref(false)
let _saveTimer: any = null
let _lastSavedSig = ''
const excludedDirs = computed(() => {
  const list = (g.quickMovePaths ?? []) as any[]
  return list
    .filter((v) => {
      const key = String(v?.key ?? '')
      const types = (v?.types ?? []) as string[]
      // 去掉默认注入的 3 项：工作文件夹 / home / 桌面
      return types.includes('preset') && ['cwd', 'home', 'desktop'].includes(key)
    })
    .map((v) => String(v?.dir ?? ''))
    .filter(Boolean)
})
watch(
  excludedDirs,
  (dirs) => {
    if (!dirs?.length) return
    selectedFolders.value = (selectedFolders.value ?? []).filter((p) => !dirs.includes(p))
  },
  { immediate: true }
)
const folderOptions = computed(() => {
  const list = (g.quickMovePaths ?? []) as any[]
  return list
    .filter((v) => {
      const key = String(v?.key ?? '')
      const types = (v?.types ?? []) as string[]
      return !(types.includes('preset') && ['cwd', 'home', 'desktop'].includes(key))
    })
    .map((v) => ({ value: v.dir, label: v.zh || v.dir }))
})
const scopeCount = computed(() => (selectedFolders.value ?? []).filter(Boolean).length)
const scopeFolders = computed(() => (selectedFolders.value ?? []).filter(Boolean))

const clusters = computed(() => result.value?.clusters ?? [])

// Subtitle under the toolbar title row: the counts as one sentence instead
// of three colored tags, like the summary of Image Groups and Variants.
const summaryText = computed(() =>
  result.value
    ? t('topicSearchSummary', {
        images: t('topicSearchImageCount', result.value.count),
        topics: t('topicSearchTopicCount', result.value.clusters.length)
      })
    : ''
)

const loadScopeFromBackend = async () => {
  if (_scopeInitDone.value) return
  try {
    const conf = await getGlobalSettingRaw()
    // 同步到全局 store，避免页面间不一致
    g.conf = conf as any
  } catch (e) {
    // ignore（axios interceptor 会提示错误）
  }

  const app = (g.conf?.app_fe_setting as any) || {}
  const savedPaths = app?.[_SCOPE_SETTING_NAME]?.folder_paths
  if (Array.isArray(savedPaths) && savedPaths.length && (!selectedFolders.value?.length)) {
    selectedFolders.value = savedPaths.map((x: any) => String(x)).filter(Boolean)
  }
  _scopeInitDone.value = true
}

const saveScopeToBackend = async () => {
  if (g.conf?.is_readonly) return
  if (!_scopeInitDone.value) return
  const payload = {
    folder_paths: scopeFolders.value,
    updated_at: Date.now()
  }
  await setAppFeSettingForce(_SCOPE_SETTING_NAME, payload)
  if (g.conf?.app_fe_setting) {
    (g.conf.app_fe_setting as any)[_SCOPE_SETTING_NAME] = payload
  }
}

const scheduleSaveScope = () => {
  if (g.conf?.is_readonly) return
  if (!_scopeInitDone.value) return
  const sig = JSON.stringify(scopeFolders.value)
  if (sig === _lastSavedSig) return
  if (_saveTimer) clearTimeout(_saveTimer)
  _saveTimer = setTimeout(async () => {
    _saving.value = true
    try {
      await saveScopeToBackend()
      _lastSavedSig = sig
    } finally {
      _saving.value = false
    }
  }, 500)
}

// Clustering parameters (threshold / min cluster size) are remembered in the
// backend like the scope, so every browser finds the last result again.
const _PARAMS_SETTING_NAME = 'topic_search_params'
const paramDefaults = ref({
  threshold: TOPIC_SEARCH_FALLBACK_THRESHOLD,
  minClusterSize: TOPIC_SEARCH_FALLBACK_MIN_CLUSTER_SIZE
})
const _paramsInitDone = ref(false)
let _lastSavedParamsSig = ''
let _lastCachedParamsSig = ''
// Values of the running cache query; scheduleCachedReload drops a running
// query only when the values changed since it started (the initial query for
// remembered values must survive the watcher that fires for those values).
let _runningCachedSig = ''
// Only the newest cache query's answer is adopted (review finding 2).
const _cacheGuard = createCacheQueryGuard()

// Drops a running cache query and ends its loading state (second review
// findings 1 and 2). refresh() and every value change use it: the late answer
// for abandoned values must not be adopted, and a query invalidated while
// open must not leave the spinner running.
const invalidateCachedQuery = () => {
  _cacheGuard.invalidate()
  cacheLoading.value = false
}

// An emptied input falls back to the current defaults (environment or hardcoded).
const effectiveThreshold = computed(
  () => parseTopicSearchThreshold(threshold.value) ?? paramDefaults.value.threshold
)
const effectiveMinClusterSize = computed(
  () => parseTopicSearchMinClusterSize(minClusterSize.value) ?? paramDefaults.value.minClusterSize
)
const resultParamsDiffer = computed(() =>
  topicSearchResultParamsDiffer(result.value, {
    threshold: effectiveThreshold.value,
    minClusterSize: effectiveMinClusterSize.value
  })
)

const loadParamsFromBackend = () => {
  paramDefaults.value = resolveTopicSearchParams(null, g.conf?.topic_search_defaults)
  const app = (g.conf?.app_fe_setting as any) || {}
  const resolved = resolveTopicSearchParams(app?.[_PARAMS_SETTING_NAME], g.conf?.topic_search_defaults)
  threshold.value = resolved.threshold
  minClusterSize.value = resolved.minClusterSize
  _lastSavedParamsSig = JSON.stringify([resolved.threshold, resolved.minClusterSize])
  _lastCachedParamsSig = _lastSavedParamsSig
  _paramsInitDone.value = true
}

const saveTopicSearchParamsToBackend = async (p: TopicSearchParams) => {
  if (g.conf?.is_readonly) return
  if (!_paramsInitDone.value) return
  const payload = {
    threshold: p.threshold,
    min_cluster_size: p.minClusterSize,
    updated_at: Date.now()
  }
  await setAppFeSettingForce(_PARAMS_SETTING_NAME, payload)
  if (g.conf?.app_fe_setting) {
    (g.conf.app_fe_setting as any)[_PARAMS_SETTING_NAME] = payload
  }
}

// Cancels a pending save before comparing with the saved state and stores
// exactly the values its timer was created with (review finding 1), so the
// stored value and the "last saved" marker never disagree.
const _paramsSaver = createDebouncedSave<TopicSearchParams>({
  getValue: () => ({
    threshold: effectiveThreshold.value,
    minClusterSize: effectiveMinClusterSize.value
  }),
  signature: (v) => JSON.stringify([v.threshold, v.minClusterSize]),
  save: (v) => saveTopicSearchParamsToBackend(v),
  getLastSavedSig: () => _lastSavedParamsSig,
  setLastSavedSig: (sig) => {
    _lastSavedParamsSig = sig
  }
})

const scheduleSaveParams = () => {
  if (g.conf?.is_readonly) return
  if (!_paramsInitDone.value) return
  _paramsSaver.schedule()
}

// After a value change, re-check the cache for the new values; clustering
// itself only runs on the Refresh button. The scheduling logic (cancel timer,
// drop the running query, compare signatures) lives in
// createScheduledCachedReload so the races of the review findings are testable.
const _paramsCacheReload = createScheduledCachedReload({
  getSignature: () => JSON.stringify([effectiveThreshold.value, effectiveMinClusterSize.value]),
  getLastCachedSig: () => _lastCachedParamsSig,
  getRunningSig: () => _runningCachedSig,
  load: () => loadCached(),
  onInvalidate: invalidateCachedQuery
})

const scheduleCachedReload = () => {
  if (!_paramsInitDone.value) return
  _paramsCacheReload.schedule()
}

const resetParamsToDefaults = () => {
  threshold.value = paramDefaults.value.threshold
  minClusterSize.value = paramDefaults.value.minClusterSize
}

const stopJobPoll = () => {
  if (_jobTimer) {
    clearInterval(_jobTimer)
    _jobTimer = null
  }
}

const pollJob = async () => {
  const id = jobId.value
  if (!id) return
  const st = await getClusterIibOutputJobStatus(id)
  if (id !== jobId.value) return
  job.value = st
  if (st.status === 'done') {
    stopJobPoll()
    loading.value = false
    if (st.result) {
      result.value = st.result
      displayedCacheKey.value = String(st.cache_key || '')
      // The same folders can now have a different graph. Reload only after the result is saved.
      completedJobId.value = id
    }
    cacheInfo.value = null
  } else if (st.status === 'error') {
    stopJobPoll()
    loading.value = false
    message.error(st.error || t('topicSearchJobFailed'))
  }
}

const loadCached = async () => {
  if (!scopeCount.value) return
  // best-effort: do not block entering the page
  const seq = _cacheGuard.start()
  const sig = JSON.stringify([effectiveThreshold.value, effectiveMinClusterSize.value])
  _runningCachedSig = sig
  cacheLoading.value = true
  try {
    const cached = await getClusterIibOutputCached({
      threshold: effectiveThreshold.value,
      min_cluster_size: effectiveMinClusterSize.value,
      lang: g.lang,
      folder_paths: scopeFolders.value
    })
    // Only the newest query counts; a late answer for other values is dropped
    // (review finding 2).
    if (!_cacheGuard.isLatest(seq)) return
    _lastCachedParamsSig = sig
    cacheInfo.value = cached
    if (cached.cache_hit && cached.result) {
      result.value = cached.result
      displayedCacheKey.value = String(cached.cache_key || '')
    }
  } catch (e) {
    // ignore
  } finally {
    if (_cacheGuard.isLatest(seq)) cacheLoading.value = false
  }
}

const refresh = async () => {
  if (g.conf?.is_readonly) return
  if (!scopeCount.value) {
    message.warning(t('topicSearchNeedScope'))
    scopeOpen.value = true
    return
  }
  // A pending cache answer must not overwrite the fresh job result, and its
  // loading state must not hang.
  invalidateCachedQuery()
  stopJobPoll()
  loading.value = true
  job.value = null
  jobId.value = ''
  try {
    // Ensure DB file index is up to date before clustering (so newly added/moved images are included).
    await updateImageData()
    const started = await startClusterIibOutputJob({
      threshold: effectiveThreshold.value,
      min_cluster_size: effectiveMinClusterSize.value,
      lang: g.lang,
      folder_paths: scopeFolders.value
    })
    jobId.value = started.job_id
    // poll immediately + interval
    await pollJob()
    if (!jobRunning.value) return
    _jobTimer = setInterval(() => {
      void pollJob()
    }, 800)
  } catch (e) {
    loading.value = false
    throw e
  }
}

const runQuery = async () => {
  const q = (query.value || '').trim()
  if (!q) return
  if (qLoading.value) return
  if (!scopeCount.value) {
    message.warning(t('topicSearchNeedScope'))
    scopeOpen.value = true
    return
  }
  qLoading.value = true
  try {
    qResult.value = await searchIibOutputByPrompt({
      query: q,
      top_k: 80,
      ensure_embed: !embeddingBuilt.value,  // Only build on first search
      folder_paths: scopeFolders.value
    })
    // Mark embeddings as built after first successful search
    if (!embeddingBuilt.value) {
      embeddingBuilt.value = true
    }
    // 搜索完成后自动打开结果页
    openQueryResult()
  } finally {
    qLoading.value = false
  }
}

const openQueryResult = () => {
  const paths = (qResult.value?.results ?? []).map((r) => r.path).filter(Boolean)
  if (!paths.length) return
  const title = `Query: ${query.value.trim()}（${paths.length}）`
  const pane = {
    type: 'topic-search-matched-image-grid' as const,
    name: title,
    key: Date.now() + uniqueId(),
    id: uniqueId(),
    title,
    paths
  }
  const tab = g.tabList[props.tabIdx]
  tab.panes.push(pane as any)
  tab.key = (pane as any).key
}

const openCluster = (item: ClusterIibOutputResp['clusters'][0]) => {
  const pane = {
    type: 'topic-search-matched-image-grid' as const,
    name: `${item.title}（${item.size}）`,
    key: Date.now() + uniqueId(),
    id: uniqueId(),
    title: item.title,
    paths: item.paths
  }
  const tab = g.tabList[props.tabIdx]
  tab.panes.push(pane as any)
  tab.key = (pane as any).key
}

const openClusterFromGraph = (cluster: { title: string; paths: string[]; size: number }) => {
  const pane = {
    type: 'topic-search-matched-image-grid' as const,
    name: `${cluster.title}（${cluster.size}）`,
    key: Date.now() + uniqueId(),
    id: uniqueId(),
    title: cluster.title,
    paths: cluster.paths
  }
  const tab = g.tabList[props.tabIdx]
  tab.panes.push(pane as any)
  tab.key = (pane as any).key
}

const handleSearchTag = (tag: string) => {
  // Search by tag name
  query.value = tag
  runQuery()
}

onMounted(() => {
  // 默认不启用任何范围：不自动刷新；但如果后端已持久化范围，则自动拉取一次结果
  void (async () => {
    await loadScopeFromBackend()
    loadParamsFromBackend()
    if (scopeCount.value) {
      await loadCached()
    }
    initialLoading.value = false
  })()
})

onBeforeUnmount(() => {
  stopJobPoll()
})

// Reset embedding built flag when scope changes
watch(scopeFolders, () => {
  embeddingBuilt.value = false
}, { deep: true })

watch(
  () => scopeFolders.value,
  () => {
    // 选择即自动持久化（不依赖 OK，也不依赖同步开关）
    scheduleSaveScope()
  },
  { deep: true }
)

// Value changes are remembered and the cache is re-checked for the new values;
// re-clustering itself only runs from the Refresh button.
watch(
  () => [effectiveThreshold.value, effectiveMinClusterSize.value],
  () => {
    scheduleSaveParams()
    scheduleCachedReload()
  }
)
</script>

<template>
  <div class="topic-search">
    <div class="toolbar">
      <div class="toolbar-row">
        <div class="title">
          <span class="icon">🧠</span>
          <span class="title-text">{{ $t('topicSearchTitle') }}</span>
        </div>
        <a-tooltip :title="$t('topicSearchRequirementsTitle')">
          <a-button size="small" :aria-label="$t('topicSearchRequirementsTitle')" @click="toggleRequirements">
            <template #icon><InfoCircleOutlined /></template>
          </a-button>
        </a-tooltip>
        <a-radio-group :value="displayedTab" button-style="solid" :disabled="!hasClusters" @change="onViewChange">
          <a-radio-button value="clusters">{{ $t('topicSearchViewClusters') }}</a-radio-button>
          <a-radio-button value="graph">{{ $t('topicSearchViewTagGraph') }}</a-radio-button>
        </a-radio-group>
        <div class="spacer" />
        <a-button @click="scopeOpen = true">
          {{ $t('topicSearchScope') }}
          <span v-if="scopeCount" style="opacity: 0.75;">（{{ scopeCount }}）</span>
        </a-button>
        <div class="group">
          <span class="label">{{ $t('topicSearchThreshold') }}</span>
          <a-input-number v-model:value="threshold" :min="0.5" :max="0.99" :step="0.01" />
        </div>
        <div class="group">
          <span class="label">{{ $t('topicSearchMinClusterSize') }}</span>
          <a-input-number v-model:value="minClusterSize" :min="1" :max="50" :step="1" />
        </div>
        <a-button size="small" @click="resetParamsToDefaults">{{ $t('topicSearchResetDefaults') }}</a-button>
        <a-button type="primary" ghost :loading="loading" :disabled="g.conf?.is_readonly" @click="refresh">{{ $t('refresh') }}</a-button>
      </div>
      <div v-if="result" class="summary">
        {{ summaryText }}
        <span v-if="result.noise.length > 0" class="note">· {{ $t('topicSearchNoiseCount', [result.noise.length]) }}</span>
      </div>
      <div class="toolbar-row">
        <a-input
          v-model:value="query"
          class="search-input"
          :placeholder="$t('topicSearchQueryPlaceholder')"
          :disabled="qLoading"
          @keydown.enter="runQuery"
          allow-clear
        />
        <a-button :loading="qLoading" @click="runQuery">{{ $t('search') }}</a-button>
        <a-button v-if="qResult?.results?.length" @click="openQueryResult">{{ $t('topicSearchOpenResults') }}</a-button>
      </div>
    </div>

    <a-alert
      v-if="g.conf?.is_readonly"
      type="warning"
      :message="$t('readonlyModeSettingPageDesc')"
      style="margin: 12px 0;"
      show-icon
    />

    <a-alert
      v-if="showRequirementsBox"
      type="info"
      show-icon
      closable
      style="margin: 10px 0 0 0;"
      :message="$t('topicSearchRequirementsTitle')"
      @close="hideRequirements"
    >
      <template #description>
        <div style="display: grid; gap: 6px;">
          <div>
            <span style="margin-right: 6px;">🔑</span>
            <span>{{ $t('topicSearchRequirementsOpenai') }}</span>
          </div>
          <template v-if="isTauri">
            <div>
              <span style="margin-right: 6px;">🧩</span>
              <span>{{ $t('topicSearchRequirementsDepsDesktop') }}</span>
            </div>
          </template>
          <template v-else>
            <div>
              <span style="margin-right: 6px;">🐍</span>
              <span>{{ $t('topicSearchRequirementsDepsPython') }}</span>
            </div>
            <div style="opacity: 0.85;">
              <span style="margin-right: 6px;">💻</span>
              <span>{{ $t('topicSearchRequirementsInstallCmd') }}</span>
            </div>
          </template>
        </div>
      </template>
    </a-alert>

    <!-- Stale cache banner -->
    <div
      v-if="cacheInfo?.cache_hit && cacheInfo?.stale && !cacheResultCollapsed"
      style="margin: 10px 0 0 0; position: relative;"
    >
      <a-alert
        type="warning"
        show-icon
        :description="$t('topicSearchCacheStaleDesc')"
      >
        <!-- Ant Design Vue renders only the message/description/icon slots of
             a-alert, so the button goes into the message next to the text. -->
        <template #message>
          <div style="display: flex; align-items: center; gap: 8px; flex-wrap: wrap;">
            <span>{{ $t('topicSearchCacheStale') }}</span>
            <a-button size="small" :loading="loading || jobRunning" :disabled="g.conf?.is_readonly" @click="refresh">
              {{ $t('topicSearchCacheUpdate') }}
            </a-button>
          </div>
        </template>
      </a-alert>
      <a-button
        size="small"
        style="position: absolute; top: 8px; right: 8px; z-index: 1;"
        @click="collapseCacheResult"
      >
        ^
      </a-button>
    </div>

    <!-- Collapsed stale cache -->
    <div
      v-if="cacheInfo?.cache_hit && cacheInfo?.stale && cacheResultCollapsed"
      style="margin: 10px 0 0 0; padding: 8px 12px; background: #fffbe6; border: 1px solid #ffe58f; border-radius: 8px; display: flex; align-items: center; gap: 10px;"
    >
      <span>💾</span>
      <a-button size="small" :loading="loading || jobRunning" :disabled="g.conf?.is_readonly" @click="refresh">
        {{ $t('topicSearchCacheUpdate') }}
      </a-button>
      <div style="flex: 1;">

      </div>
      <a-button size="small" @click="expandCacheResult"  >
        v
      </a-button>
    </div>

    <!-- Fresh cache banner -->
    <!-- <div
      v-if="cacheInfo?.cache_hit && !cacheInfo?.stale && !cacheResultCollapsed"
      style="margin: 10px 0 0 0; position: relative;"
    >
      <a-alert
        type="success"
        show-icon
        :message="$t('topicSearchCacheHit')"
      />
      <a-button
        size="small"
        style="position: absolute; top: 8px; right: 8px; z-index: 1;"
        @click="collapseCacheResult"
      >
        ^
      </a-button>
    </div> -->

    <!-- Collapsed fresh cache -->
    <!-- <div
      v-if="cacheInfo?.cache_hit && !cacheInfo?.stale && cacheResultCollapsed"
      style="margin: 10px 0 0 0; padding: 8px 12px; background: #f6ffed; border: 1px solid #b7eb8f; border-radius: 8px; display: flex; align-items: center; gap: 10px;"
    >
      <span>✅</span>
      <a-button size="small" @click="expandCacheResult">
        v
      </a-button>
    </div> -->

    <div v-if="jobRunning" style="margin: 10px 0 0 0;">
      <a-alert type="info" show-icon :message="jobStageText" :description="jobDesc" />
      <a-progress :percent="jobPercent" size="small" style="margin-top: 8px;" />
    </div>

    <!-- Result belongs to other parameter values -->
    <a-alert
      v-if="result && result.clusters.length > 0 && resultParamsDiffer && !jobRunning && activeTab === 'clusters'"
      type="info"
      show-icon
      style="margin: 10px 0 0 0;"
    >
      <!-- Same slot limitation as the stale cache banner above. -->
      <template #message>
        <div style="display: flex; align-items: center; gap: 8px; flex-wrap: wrap;">
          <span>{{ $t('topicSearchResultParamsDiffer') }}</span>
          <a-button size="small" :loading="loading || jobRunning" :disabled="g.conf?.is_readonly" @click="refresh">
            {{ $t('topicSearchCacheUpdate') }}
          </a-button>
        </div>
      </template>
    </a-alert>

    <!-- Cluster Cards View -->
    <div v-if="displayedTab === 'clusters'">
      <a-spin :spinning="loading || cacheLoading || initialLoading">
        <div v-if="qResult" style="margin-top: 10px;">
          <a-alert
            type="info"
            :message="$t('topicSearchRecallMsg', [qResult.results.length, qResult.count, qResult.top_k])"
            show-icon
          />
        </div>
        <div class="grid" v-if="clusters.length">
          <div class="card" v-for="c in clusters" :key="c.id" @click="openCluster(c)">
            <div class="card-top">
              <div class="card-title line-clamp-1">{{ c.title }}</div>
              <div class="card-count">{{ c.size }}</div>
            </div>
            <div class="card-desc line-clamp-2">{{ c.sample_prompt }}</div>
          </div>
        </div>

        <div class="empty" v-else-if="!cacheLoading && !initialLoading">
        <a-alert
          type="info"
          show-icon
          :message="$t('topicSearchGuideTitle')"
          style="margin-bottom: 10px;"
        />

        <div class="guide">
          <div class="guide-row">
            <span class="guide-icon">🗂️</span>
            <span class="guide-text">{{ $t('topicSearchGuideStep1') }}</span>
            <a-button size="small" @click="scopeOpen = true">{{ $t('topicSearchScope') }}</a-button>
          </div>
          <div class="guide-row">
            <span class="guide-icon">🧠</span>
            <span class="guide-text">{{ $t('topicSearchGuideStep2') }}</span>
            <a-button size="small" :loading="loading" :disabled="g.conf?.is_readonly" @click="refresh">{{ $t('refresh') }}</a-button>
          </div>
          <div class="guide-row">
            <span class="guide-icon">🔎</span>
            <span class="guide-text">{{ $t('topicSearchGuideStep3') }}</span>
          </div>

          <div class="guide-row">
            <span class="guide-icon">✨</span>
            <span class="guide-text">{{ $t('topicSearchGuideAdvantage1') }}</span>
          </div>
          <div class="guide-row">
            <span class="guide-icon">🚀</span>
            <span class="guide-text">{{ $t('topicSearchGuideAdvantage2') }}</span>
          </div>

          <div class="guide-hint">
            <span class="guide-icon">💡</span>
            <span class="guide-text" v-if="!scopeCount">{{ $t('topicSearchGuideEmptyReasonNoScope') }}</span>
            <span class="guide-text" v-else>{{ $t('topicSearchGuideEmptyReasonNoTopics') }}</span>
          </div>
        </div>
      </div>
      </a-spin>
    </div>

    <!-- Tag Graph View -->
    <div v-else-if="displayedTab === 'graph'" style="height: calc(100vh - 300px); min-height: 600px;">
      <TagRelationGraph
        :key="`${displayedCacheKey}:${completedJobId}`"
        :folders="scopeFolders"
        :lang="g.lang"
        :topic-cluster-cache-key="displayedCacheKey"
        @search-tag="handleSearchTag"
        @open-cluster="openClusterFromGraph"
      />
    </div>

    <a-modal
      v-model:visible="scopeOpen"
      :title="$t('topicSearchScopeModalTitle')"
      :mask-closable="true"
      @ok="
        () => {
          scopeOpen = false
          void saveScopeToBackend()
        }
      "
    >
      <a-alert
        type="info"
        show-icon
        :message="$t('topicSearchScopeTip')"
        style="margin-bottom: 10px;"
      />
      <a-alert
        v-if="_saving"
        type="info"
        show-icon
        :message="$t('topicSearchSavingToBackend')"
        style="margin-bottom: 10px;"
      />
      <a-select
        v-model:value="selectedFolders"
        mode="multiple"
        style="width: 100%;"
        :options="folderOptions"
        :placeholder="$t('topicSearchScopePlaceholder')"
        :max-tag-count="3"
        :getPopupContainer="(trigger: HTMLElement) => trigger.parentElement || trigger"
        allow-clear
      />
    </a-modal>
  </div>
</template>

<style scoped lang="scss">
.topic-search {
  height: var(--pane-max-height);
  overflow: auto;
  padding: 12px;
}

.toolbar {
  display: flex;
  flex-direction: column;
  gap: 6px;
  padding: 10px 12px;
  background: var(--zp-primary-background);
  border-radius: 12px;
}

/* Each row wraps only between the groups; the groups themselves stay intact. */
.toolbar-row {
  display: flex;
  align-items: center;
  gap: 8px 12px;
  flex-wrap: wrap;
}

.title {
  display: flex;
  align-items: center;
  gap: 8px;
  font-weight: 700;
  /* Shrinks with an ellipsis in narrow panes instead of overflowing the card. */
  min-width: 0;
}

.title-text {
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

/* Label and field of one parameter stay together. */
.group {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: nowrap;
}

.spacer {
  flex: 1 1 0;
}

.label {
  color: #888;
}

.summary {
  font-size: 12px;
  opacity: 0.8;
  line-height: 1.5;
  overflow-wrap: anywhere;
}

.note {
  opacity: 0.85;
  margin-left: 6px;
}

.search-input {
  flex: 1;
  min-width: 0;
}

.guide {
  display: flex;
  flex-direction: column;
  gap: 8px;
  padding: 10px 12px;
  background: var(--zp-primary-background);
  border-radius: 12px;
  border: 1px solid rgba(0, 0, 0, 0.06);
}

.guide-row {
  display: flex;
  align-items: center;
  gap: 10px;
}

.guide-hint {
  margin-top: 4px;
  display: flex;
  align-items: center;
  gap: 10px;
  opacity: 0.85;
}

.guide-icon {
  width: 22px;
  text-align: center;
  flex: 0 0 22px;
}

.guide-text {
  flex: 1 1 auto;
  min-width: 0;
  color: rgba(0, 0, 0, 0.75);
}

.grid {
  margin-top: 12px;
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(220px, 1fr));
  gap: 10px;
}

.card {
  background: var(--zp-primary-background);
  border-radius: 12px;
  padding: 10px 12px;
  cursor: pointer;
  border: 1px solid rgba(0, 0, 0, 0.06);
}

.card:hover {
  border-color: rgba(24, 144, 255, 0.6);
}

.card-top {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
}

.card-title {
  font-weight: 700;
}

.card-count {
  min-width: 28px;
  text-align: right;
  opacity: 0.75;
}

.card-desc {
  margin-top: 6px;
  color: #666;
  font-size: 12px;
}

.empty {
  height: calc(var(--pane-max-height) - 72px);
  display: flex;
  align-items: center;
  justify-content: center;
  flex-direction: column;
  gap: 12px;
}

.hint {
  font-size: 16px;
  opacity: 0.75;
}
</style>


