// Topic Search clustering parameters: threshold and minimum cluster size.
//
// Priority when the page opens: the last values chosen by the user (saved in
// app_fe_setting 'topic_search_params'), then the backend defaults from the
// environment (global_setting 'topic_search_defaults'), then the hardcoded
// fallbacks below. Kept as pure functions so vue/tests can cover the priority
// and the fallback without mounting the component.

export const TOPIC_SEARCH_FALLBACK_THRESHOLD = 0.9
export const TOPIC_SEARCH_FALLBACK_MIN_CLUSTER_SIZE = 2
// Input field ranges in TopicSearch.vue; used to clamp stored/env values.
export const TOPIC_SEARCH_THRESHOLD_MIN = 0.5
export const TOPIC_SEARCH_THRESHOLD_MAX = 0.99
export const TOPIC_SEARCH_MIN_CLUSTER_MIN = 1
export const TOPIC_SEARCH_MIN_CLUSTER_MAX = 50

export interface TopicSearchParams {
  threshold: number
  minClusterSize: number
}

// Stored values arrive as JSON from the backend; return null when unusable so
// the caller can fall through to the next priority level.
export const parseTopicSearchThreshold = (v: unknown): number | null => {
  if (v === null || v === undefined || v === '') return null
  const n = Number(v)
  if (!Number.isFinite(n)) return null
  return Math.min(TOPIC_SEARCH_THRESHOLD_MAX, Math.max(TOPIC_SEARCH_THRESHOLD_MIN, n))
}

export const parseTopicSearchMinClusterSize = (v: unknown): number | null => {
  if (v === null || v === undefined || v === '') return null
  const n = Number(v)
  if (!Number.isFinite(n)) return null
  return Math.min(TOPIC_SEARCH_MIN_CLUSTER_MAX, Math.max(TOPIC_SEARCH_MIN_CLUSTER_MIN, Math.round(n)))
}

export const resolveTopicSearchParams = (
  saved: { threshold?: unknown; min_cluster_size?: unknown } | null | undefined,
  defaults: { threshold?: unknown; min_cluster_size?: unknown } | null | undefined
): TopicSearchParams => ({
  threshold:
    parseTopicSearchThreshold(saved?.threshold) ??
    parseTopicSearchThreshold(defaults?.threshold) ??
    TOPIC_SEARCH_FALLBACK_THRESHOLD,
  minClusterSize:
    parseTopicSearchMinClusterSize(saved?.min_cluster_size) ??
    parseTopicSearchMinClusterSize(defaults?.min_cluster_size) ??
    TOPIC_SEARCH_FALLBACK_MIN_CLUSTER_SIZE
})

// Debounced save with a fixed order (review finding 1): every schedule call
// cancels the pending timer first and only then compares with the last saved
// state. The timer saves exactly the values it was created with and records
// exactly those, so the stored value and the "last saved" marker never
// disagree. The timers are injectable so the race is testable without waiting.
export interface DebouncedSaveOptions<T> {
  getValue: () => T
  signature: (value: T) => string
  save: (value: T) => Promise<unknown> | unknown
  getLastSavedSig: () => string
  setLastSavedSig: (sig: string) => void
  delayMs?: number
  setTimer?: (fn: () => void, delayMs: number) => unknown
  clearTimer?: (handle: unknown) => void
  onError?: (err: unknown) => void
}

export const createDebouncedSave = <T>(opts: DebouncedSaveOptions<T>) => {
  const setT = opts.setTimer ?? ((fn: () => void, ms: number) => setTimeout(fn, ms))
  const clearT =
    opts.clearTimer ?? ((handle: unknown) => clearTimeout(handle as ReturnType<typeof setTimeout>))
  let timer: unknown = null

  const schedule = () => {
    // 1. Cancel a pending save first, so a return to the saved value cannot
    //    leave a timer behind that saves later values under an old marker.
    if (timer !== null) {
      clearT(timer)
      timer = null
    }
    // 2. Only then skip when the current values are the saved ones.
    const value = opts.getValue()
    const sig = opts.signature(value)
    if (sig === opts.getLastSavedSig()) return
    // The timer saves exactly the values it was created with and records those.
    timer = setT(() => {
      timer = null
      void Promise.resolve()
        .then(() => opts.save(value))
        .then(() => opts.setLastSavedSig(sig))
        .catch((err) => {
          if (opts.onError) opts.onError(err)
        })
    }, opts.delayMs ?? 500)
  }

  return { schedule }
}

// True when the displayed result was computed with different parameters than
// currently selected (the result carries threshold / min_cluster_size).
// Unparseable values count as differing so the update hint shows instead of
// silently hiding a mismatch; a missing result never differs.
export const topicSearchResultParamsDiffer = (
  result: { threshold?: unknown; min_cluster_size?: unknown } | null | undefined,
  current: TopicSearchParams
): boolean => {
  if (!result) return false
  const t = parseTopicSearchThreshold(result.threshold)
  const m = parseTopicSearchMinClusterSize(result.min_cluster_size)
  if (t === null || m === null) return true
  return Math.abs(t - current.threshold) > 1e-9 || m !== current.minClusterSize
}