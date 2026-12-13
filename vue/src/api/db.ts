import { Dict } from '@/util'
import { postCrossTab } from '@/util/crossTab'
import type { FileNodeInfo } from './files'
import { axiosInst } from './index'
import { PageCursor } from 'vue3-ts-util'

/**
 * 标签写入成功后通知其他浏览器标签页「哪些缓存失效了」。
 * 只广播失效范围，不搬运状态；失败静默，不能影响写操作本身。
 *
 * 150ms 内合并：颜色选择器这类 onChange 连发的场景，别的 tab 不能每一下都
 * 清缓存重拉一遍。
 */
let pendingPaths = new Set<string>()
let pendingAll = false
let flushTimer: ReturnType<typeof setTimeout> | null = null

const flushTagsChanged = () => {
  flushTimer = null
  const all = pendingAll
  const paths = [...pendingPaths]
  pendingPaths = new Set()
  pendingAll = false
  try {
    if (all || paths.length > 1000) {
      postCrossTab({ type: 'tagsChanged', all: true })
    } else if (paths.length) {
      postCrossTab({ type: 'tagsChanged', paths })
    }
  } catch (error) {
    console.warn('[db] notifyTagsChanged failed', error)
  }
}

const notifyTagsChanged = (payload: { paths?: string[]; all?: boolean }) => {
  if (payload.all) {
    pendingAll = true
  }
  payload.paths?.forEach((path) => pendingPaths.add(path))
  if (!flushTimer) {
    flushTimer = setTimeout(flushTagsChanged, 150)
  }
}

export interface Tag {
  name: string
  id: number | string
  display_name: string | null
  type: string
  color: string
  count: number
}

export type DataBaseBasicInfo = {
  img_count: number
  tags: Tag[]
  expired: boolean
  expired_dirs: string[]
}

export const getDbBasicInfo = async () => {
  const resp = await axiosInst.value.get('/db/basic_info')
  return resp.data as DataBaseBasicInfo
}

export const getExpiredDirs = async () => {
  const resp = await axiosInst.value.get('/db/expired_dirs')
  return resp.data as Pick<DataBaseBasicInfo, 'expired' | 'expired_dirs'>
}

export const updateImageData = async () => {
  await axiosInst.value.post('/db/update_image_data', {}, { timeout: Infinity })
}

// ===== Background maintenance (silent index update / thumbnail warmup) =====
// 字段名以后端契约（.dev-contract.md §4）为准，不要自行扩展。

export interface BackgroundIndexSettingsSnapshot {
  index: boolean
  thumbnail: boolean
  thumbnailSize: number
  cpuLimit: number
}

export type BackgroundIndexPhase = 'idle' | 'waiting' | 'scanning' | 'paused' | 'error' | string

export interface BackgroundIndexStatus {
  enabled: boolean
  running: boolean
  phase: BackgroundIndexPhase
  currentDir: string
  dirsTotal: number
  dirsDone: number
  filesIndexed: number
  filesFailed: number
  cpuPercent: number
  lastRunAt: string | null
  lastFinishedAt: string | null
  nextRunInSec: number
  error: string | null
}

export interface BackgroundThumbStatus {
  enabled: boolean
  running: boolean
  pending: number
  done: number
  failed: number
  capped: boolean
  lastFinishedAt: string | null
}

export interface IndexStatusResp {
  settings: BackgroundIndexSettingsSnapshot
  index: BackgroundIndexStatus
  thumb: BackgroundThumbStatus
  /** 每次后台扫描完成会 +1，前端据此刷新标签列表 */
  version: number
}

/**
 * 读取后台维护状态。轮询接口：失败静默（请求带 silent，不弹 message.error），返回 null。
 */
export const getIndexStatus = async (): Promise<IndexStatusResp | null> => {
  try {
    const resp = await axiosInst.value.get('/db/index/status', { silent: true, timeout: 10_000 })
    return resp.data as IndexStatusResp
  } catch (error) {
    return null
  }
}

/**
 * 请求后台立即运行一次索引扫描。失败静默，返回 null。
 */
export const runIndexNow = async (): Promise<{ ok: boolean, reason?: string, status?: IndexStatusResp } | null> => {
  try {
    const resp = await axiosInst.value.post('/db/index/run', {}, { silent: true, timeout: 10_000 })
    return resp.data
  } catch (error) {
    return null
  }
}

export const updateTag = async (tag: Tag) => {
  await axiosInst.value.post('/db/update_tag', tag)
  notifyTagsChanged({ all: true })
}

export type TagId = number | string
export interface MatchImageByTagsReq {
  folder_paths_str?: string
  and_tags: TagId[]
  or_tags: TagId[]
  not_tags: TagId[]
  random_sort?: boolean
}

export const getImagesByTags = async (req: MatchImageByTagsReq, cursor: string) => {
  const resp = await axiosInst.value.post('/db/match_images_by_tags', {
    ...req,
    folder_paths: (req.folder_paths_str ?? '').split(/,|\n/).map(v => v.trim()).filter(v => v),
    cursor
  })
  return resp.data as {
    files: FileNodeInfo[],
    cursor: PageCursor
  }
}

export const addCustomTag = async (req: { tag_name: string }) => {
  const resp = await axiosInst.value.post('/db/add_custom_tag', req)
  notifyTagsChanged({ all: true })
  return resp.data as Tag
}

export const toggleCustomTagToImg = async (req: { tag_id: TagId; img_path: string }) => {
  const resp = await axiosInst.value.post('/db/toggle_custom_tag_to_img', req)
  notifyTagsChanged({ paths: [req.img_path] })
  return resp.data as { is_remove: boolean }
}

export const removeCustomTag = async (req: { tag_id: TagId }) => {
  await axiosInst.value.post('/db/remove_custom_tag', req)
  notifyTagsChanged({ all: true })
}

export const removeCustomTagToImg = async (req: { tag_id: TagId; img_id: TagId }) => {
  await axiosInst.value.post('/db/add_custom_tag_from_img', req)
  // 这里只有 img_id 拿不到路径，只能整体失效
  notifyTagsChanged({ all: true })
}

export const getImageSelectedCustomTag = async (path: string) => {
  const resp = await axiosInst.value.get('/db/img_selected_custom_tag', { params: { path } })
  return resp.data as Tag[]
}


export const getRandomImages = async () => {
  const resp = await axiosInst.value.get('/db/random_images')
  return resp.data as FileNodeInfo[]
}

export interface SearchBySubstrReq {
  surstr: string;
  cursor: string;
  regexp: string;
  path_only?: boolean;
  folder_paths?: string[];
  size?: number;
  media_type?: string;  // "all", "image", "video"
  and_tags?: TagId[];  // 同时含有全部所选标签
}


export const getImagesBySubstr = async (req: SearchBySubstrReq) => {
  const resp = await axiosInst.value.post('/db/search_by_substr', req)
  return resp.data as {
    files: FileNodeInfo[],
    cursor: PageCursor
  }
}

const extraPaths = '/db/extra_paths'
export type ExtraPathType =  'scanned' | 'walk' | 'cli_access_only' | '' | 'scanned-fixed'

export interface ExtraPathModel {
  path: string
  alias?: string
  types: ExtraPathType[]
}

export const getExtraPath = async () => {
  const resp = await axiosInst.value.get(extraPaths)
  return resp.data as ExtraPathModel[]
}

export const addExtraPath = async (model: ExtraPathModel) => {
  await axiosInst.value.post(extraPaths, model)
}
export const removeExtraPath = async (req: ExtraPathModel) => {
  await axiosInst.value.delete(extraPaths, { data: req })
}

export interface ExtraPathAliasModel {
  path: string
  alias: string
}

export const aliasExtraPath = async (model: ExtraPathAliasModel) => {
  await axiosInst.value.post('/db/alias_extra_path', model)
}

export const batchGetTagsByPath = async (paths: string[]) => {
  const resp = await axiosInst.value.post('/db/get_image_tags', { paths })
  return resp.data as Dict<Tag[]>
}

export const rebuildImageIndex = () => axiosInst.value.post('/db/rebuild_index')

export interface BatchUpdateTagParams {
  img_paths: string[]
  action: 'add' | 'remove'
  tag_id: number
}

export const batchUpdateImageTag = async (data: BatchUpdateTagParams) => {
  const resp = await axiosInst.value.post('/db/batch_update_image_tag', data)
  notifyTagsChanged({ paths: data.img_paths })
  return resp
}

export interface RenameFileParams {
  path: string
  name: string
}

export const renameFile = async  (data: RenameFileParams) => {
  const resp = await axiosInst.value.post('/db/rename', data)
  return resp.data  as Promise<{ new_path:string }>
}

// ===== Natural language topic clustering =====
export interface BuildIibOutputEmbeddingsReq {
  folder?: string
  model?: string
  force?: boolean
  batch_size?: number
  max_chars?: number
  /** If true, include files in subfolders. Default true for backward compatibility. */
  recursive?: boolean
}

export interface BuildIibOutputEmbeddingsResp {
  folder: string
  count: number
  updated: number
  skipped: number
  model: string
}

export const buildIibOutputEmbeddings = async (req: BuildIibOutputEmbeddingsReq) => {
  const resp = await axiosInst.value.post('/db/build_iib_output_embeddings', req)
  return resp.data as BuildIibOutputEmbeddingsResp
}

export interface ClusterIibOutputReq {
  folder?: string
  folder_paths?: string[]
  model?: string
  force_embed?: boolean
  threshold?: number
  batch_size?: number
  max_chars?: number
  min_cluster_size?: number
  lang?: string
  // advanced (backend-supported; optional)
  force_title?: boolean
  use_title_cache?: boolean
  assign_noise_threshold?: number
}

export interface ClusterIibOutputResp {
  folder: string
  model: string
  threshold: number
  min_cluster_size: number
  count: number
  clusters: Array<{
    id: string
    title: string
    size: number
    paths: string[]
    sample_prompt: string
  }>
  noise: string[]
}

// ===== Async clustering job (progress polling) =====
export interface ClusterIibOutputJobStartResp {
  job_id: string
}

export interface ClusterIibOutputJobStatusResp {
  job_id: string
  status: 'queued' | 'running' | 'done' | 'error'
  stage?: string
  folders?: string[]
  progress?: {
    // embedding totals
    scanned?: number
    to_embed?: number
    embedded_done?: number
    updated?: number
    skipped?: number
    folder?: string
    // clustering
    items_total?: number
    items_done?: number
    // titling
    clusters_total?: number
    clusters_done?: number
  }
  error?: string
  result?: ClusterIibOutputResp
  // Cache entry the result was written to / hit; the tag graph follows it.
  cache_key?: string
}

export const startClusterIibOutputJob = async (req: ClusterIibOutputReq) => {
  const resp = await axiosInst.value.post('/db/cluster_iib_output_job_start', req)
  return resp.data as ClusterIibOutputJobStartResp
}

export const getClusterIibOutputJobStatus = async (job_id: string) => {
  const resp = await axiosInst.value.get('/db/cluster_iib_output_job_status', { params: { job_id } })
  return resp.data as ClusterIibOutputJobStatusResp
}

export interface ClusterIibOutputCachedResp {
  cache_key: string
  cache_hit: boolean
  cached_at?: string
  stale: boolean
  stale_reason?: {
    folders_changed?: boolean
    reason?: string
    path?: string
    stored?: string
    current?: string
    embeddings_changed?: boolean
    embeddings_count?: number
    embeddings_max_updated_at?: string
  }
  result?: ClusterIibOutputResp | null
}

export const getClusterIibOutputCached = async (req: ClusterIibOutputReq) => {
  const resp = await axiosInst.value.post('/db/cluster_iib_output_cached', req)
  return resp.data as ClusterIibOutputCachedResp
}

// ===== Natural language prompt query (RAG-like retrieval) =====
export interface PromptSearchReq {
  query: string
  folder?: string
  folder_paths?: string[]
  model?: string
  top_k?: number
  min_score?: number
  ensure_embed?: boolean
  max_chars?: number
}

export interface PromptSearchResp {
  query: string
  folder: string
  model: string
  count: number
  top_k: number
  results: Array<{
    id: number
    path: string
    score: number
    sample_prompt: string
  }>
}

export const searchIibOutputByPrompt = async (req: PromptSearchReq) => {
  const resp = await axiosInst.value.post('/db/search_iib_output_by_prompt', req, { timeout: Infinity })
  return resp.data as PromptSearchResp
}

// ===== Hierarchical Tag Graph =====
export interface TagGraphReq {
  folder_paths: string[]
  lang?: string
  // Exact clustering cache entry to build from (the displayed result); without
  // it the backend uses the latest entry matching the folders.
  topic_cluster_cache_key?: string
}

export interface LayerNode {
  id: string
  label: string
  size: number
  metadata?: {
    type: string
    image_count?: number
    cluster_count?: number
    level?: number
  }
}

export interface GraphLayer {
  level: number
  name: string
  nodes: LayerNode[]
}

export interface GraphLink {
  source: string
  target: string
  weight: number
}

export interface TagGraphResp {
  layers: GraphLayer[]
  links: GraphLink[]
  stats: {
    total_clusters: number
    selected_clusters: number
    total_tags: number
    selected_tags: number
    abstraction_layers: number
    total_links: number
    topic_cluster_cache_key?: string
  }
}

export const getClusterTagGraph = async (req: TagGraphReq) => {
  // Large datasets can take longer to build / transfer; keep a generous timeout.
  const resp = await axiosInst.value.post('/db/cluster_tag_graph', req, { timeout: 300000 })
  return resp.data as TagGraphResp
}

export interface TagGraphClusterPathsReq {
  topic_cluster_cache_key: string
  cluster_id: string
}

export interface TagGraphClusterPathsResp {
  paths: string[]
}

export const getClusterTagGraphClusterPaths = async (req: TagGraphClusterPathsReq) => {
  const resp = await axiosInst.value.post('/db/cluster_tag_graph_cluster_paths', req, { timeout: 300000 })
  return resp.data as TagGraphClusterPathsResp
}

// ===== Trend / Contribution Stats =====
export interface TrendStats {
  total_images: number
  total_disk_usage: number
  daily_contributions: { date: string; count: number }[]
  monthly_trends: { month: string; count: number }[]
  top_models: { name: string; count: number }[]
  top_samplers: { name: string; count: number }[]
  top_source: { name: string; count: number }[]
  top_lora: { name: string; count: number }[]
}

export const getTrendStats = async () => {
  const resp = await axiosInst.value.get('/db/stats/trend')
  return resp.data as TrendStats
}

// ===== Portable user-data export / import (issue #982) =====
export interface UserDataExportSummary {
  tags: number
  tagged_images: number
  tag_assignments: number
  settings: number
  extra_paths: number
  prompt_edits: number
  pending_tags: number
}

export interface UserDataExportDoc {
  format: string
  format_version: number
  created_at: string
  source?: { db_file?: string; image_count?: number }
  summary?: UserDataExportSummary
  [key: string]: unknown
}

export interface UserDataImportStats {
  mode: 'merge' | 'overwrite'
  dry_run: boolean
  export_created_at?: string | null
  source_image_count?: number | null
  tags: { created: number; existing: number; color_updated: number; invalid: number }
  tag_assignments: { added: number; existing: number }
  images: { matched: number; unmatched: number }
  pending_tags: number
  pending_queued: number
  pending_applied: number
  pending_total: number
  settings: { added: number; updated: number; skipped: number }
  extra_paths: { added: number; updated: number; skipped: number; invalid: number }
  prompt_edits: { applied: number; skipped: number; unmatched: number }
  unmatched_paths_sample: string[]
}

export const exportUserData = async () => {
  const resp = await axiosInst.value.get('/db/export_user_data', { timeout: 120000 })
  return resp.data as UserDataExportDoc
}

export const importUserData = async (req: {
  data: UserDataExportDoc
  mode: 'merge' | 'overwrite'
  dry_run?: boolean
}) => {
  const resp = await axiosInst.value.post('/db/import_user_data', req, { timeout: 300000 })
  return resp.data as UserDataImportStats
}

// ===== Image groups (pixel / near duplicates from the image hash) =====
// The view shows errors itself, so these calls are silent (no interceptor toast on top).
export type ImageGroupKind = 'pixel' | 'near'
export type ImageVariantKind = 'seed' | 'params'

export interface ImageGroupsJobInfo {
  job_id: string
  status: 'queued' | 'running' | 'done' | 'error' | 'cancelled'
  done: number
  total: number
}

export interface ImageGroupsJobStatusResp extends ImageGroupsJobInfo {
  /** hashing: done / total count images hashed; pairing: pair_done / pair_total count images compared. */
  phase: 'hashing' | 'pairing'
  pair_done: number
  pair_total: number
  /** Images the job could not read for a transient reason (not stored). */
  skipped: number
  error: string | null
}

export interface ImageGroupsStateResp {
  total: number
  hashed: number
  /** Images still to compute; images skipped in this server process are not counted. */
  pending: number
  /** Images skipped in this server process (unreadable). */
  skipped: number
  /** Hashed images not compared with the others yet (new or changed). */
  unpaired: number
  /** Unreadable images with a saved error. */
  failed: number
  version: number
  job: ImageGroupsJobInfo | null
}

export interface ImageGroup {
  id: string
  kind: ImageGroupKind | ImageVariantKind
  /** Number of all members (images only holds the preview). */
  size: number
  /** Duplicate Images: largest Hamming distance in the group. */
  max_distance?: number
  /** Image Variants: different seeds (seed) or parameter sets (params) among the members. */
  variant_count?: number
  /** Image Variants: the positive prompt, shortened by the server. */
  prompt?: string
  /** Preview: the first few members as file infos. */
  images: FileNodeInfo[]
  /** All member paths, same order (most typical first). */
  paths: string[]
}

export interface ImageGroupsResp {
  kind: ImageGroupKind
  threshold: number
  group_count: number
  image_count: number
  offset: number
  /** Raw offset for the next page (missing files are left out of a page, the offset keeps running). */
  next_offset: number
  has_more: boolean
  hashed: number
  pending: number
  unpaired: number
  groups: ImageGroup[]
}

export const getImageGroupsState = async () => {
  const resp = await axiosInst.value.get('/db/image_groups_state', { silent: true })
  return resp.data as ImageGroupsStateResp
}

export const startImageGroupsJob = async () => {
  const resp = await axiosInst.value.post('/db/image_groups_job_start', {}, { silent: true })
  return resp.data as { job_id: string; already_running: boolean }
}

export const cancelImageGroupsJob = async (job_id: string) => {
  const resp = await axiosInst.value.post(
    '/db/image_groups_job_cancel',
    { job_id },
    { silent: true }
  )
  return resp.data as { cancelled: boolean }
}

export const getImageGroupsJobStatus = async (job_id: string) => {
  const resp = await axiosInst.value.get('/db/image_groups_job_status', {
    params: { job_id },
    silent: true
  })
  return resp.data as ImageGroupsJobStatusResp
}

export const getImageGroups = async (req: {
  kind: ImageGroupKind
  threshold: number
  min_size: number
  offset: number
  limit: number
}) => {
  const resp = await axiosInst.value.post('/db/image_groups', req, { silent: true })
  return resp.data as ImageGroupsResp
}

// ===== Image variants (seed / parameter variants from the metadata) =====
export interface ImageVariantsResp {
  kind: ImageVariantKind
  min_seeds: number
  group_count: number
  image_count: number
  offset: number
  /** Raw offset for the next page, as in ImageGroupsResp. */
  next_offset: number
  has_more: boolean
  /** Images looked at (no videos or audio). */
  total: number
  /** Images without a positive prompt; they take no part. */
  no_prompt: number
  groups: ImageGroup[]
}

export const getImageVariants = async (req: {
  kind: ImageVariantKind
  min_seeds: number
  folder_paths: string[]
  multi_folder: boolean
  offset: number
  limit: number
}) => {
  const resp = await axiosInst.value.post('/db/image_variants', req, { silent: true })
  return resp.data as ImageVariantsResp
}
