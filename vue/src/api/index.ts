import { Modal, message } from 'ant-design-vue'
import axios, { AxiosInstance, isAxiosError } from 'axios'
import type { GlobalSettingPart } from './type'
import { t } from '@/i18n'
import type { ExtraPathModel, Tag } from './db'
import cookie from 'js-cookie'
import { delay } from 'vue3-ts-util'
import { computed, h, ref } from 'vue'
import 'ant-design-vue/es/input/style/index.css'
import sjcl from 'sjcl'
import { refreshTauriConf, tauriConf } from '@/util/tauriAppConf'
import { Dict, isSync } from '@/util'
import { FileNodeInfo } from './files'

declare module 'axios' {
  export interface AxiosRequestConfig {
    /**
     * 静默请求：失败时不弹全局 message.error、也不触发密钥弹窗，由调用方自行处理。
     * 用于后台轮询类接口（如索引状态），避免服务端暂时不可用时刷屏报错。
     */
    silent?: boolean
  }
}

export const apiBase = computed(() =>
  tauriConf.value
    ? `http://127.0.0.1:${tauriConf.value.port}/infinite_image_browsing`
    : '/infinite_image_browsing'
)

// 桌面版(tauri)的后端是 sidecar 进程，webview 可能比它先就绪：这时发出去的启动请求
// 会拿到连接错误(没有 response)，被拦截器统一弹成"发生了个错误"。
// 所以启动阶段的请求先等端口能响应再发（任何 http 响应都算就绪）。
let serverReadyPromise: Promise<void> | null = null
export const waitForServerReady = (timeoutMs = 60_000): Promise<void> => {
  if (serverReadyPromise) {
    return serverReadyPromise
  }
  serverReadyPromise = (async () => {
    await refreshTauriConf()
    const startedAt = Date.now()
    for (;;) {
      try {
        // 故意不用 axiosInst：探测阶段不弹错误提示，也不触发密钥弹窗
        await axios.get(`${apiBase.value}/hello`, { timeout: 3000 })
        return
      } catch (error) {
        if (isAxiosError(error) && error.response) {
          // 端口已经能响应了，401/403/500 交给正常请求链路处理
          return
        }
        if (Date.now() - startedAt > timeoutMs) {
          serverReadyPromise = null
          throw error
        }
        await delay(500)
      }
    }
  })()
  return serverReadyPromise
}

// 启动时间线：前端各阶段（页面开始加载 / 后端就绪 / 数据加载完成）的耗时，
// 后端没起来时先攒在队列里，就绪后一次性发过去写进后端日志，方便分析冷启动。
const pageStartMs = typeof performance !== 'undefined' ? performance.now() : Date.now()
const timelineQueue: { event: string, ms: number }[] = []
const nowMs = () => (typeof performance !== 'undefined' ? performance.now() : Date.now())

export const timeline = (event: string) => {
  timelineQueue.push({ event, ms: Math.round(nowMs() - pageStartMs) })
}

export const flushTimeline = async () => {
  if (!timelineQueue.length) {
    return
  }
  const events = timelineQueue.splice(0, timelineQueue.length)
  try {
    // 裸 axios：失败不影响正常流程，也不弹错误提示
    await axios.post(`${apiBase.value}/timeline`, { events }, { timeout: 3000 })
  } catch (error) {
    console.debug('flushTimeline failed', error)
  }
}

const sha256 = (data: string) => {
  const hash = sjcl.hash.sha256.hash(data)
  return sjcl.codec.hex.fromBits(hash)
}
// Prevent multiple stacked auth prompts when several requests return 401 at the same time
let pendingServerKeyPrompt: Promise<string> | null = null
let isReloadingAfterAuth = false

const promptServerKeyOnce = async (): Promise<string> => {
  if (pendingServerKeyPrompt) return pendingServerKeyPrompt

  pendingServerKeyPrompt = new Promise<string>((resolve) => {
    const key = ref('')

    const finish = (v: string) => {
      pendingServerKeyPrompt = null
      resolve(v)
    }

    Modal.confirm({
      title: t('serverKeyRequired'),
      content: () =>
        h('input', {
          class: 'ant-input',
          type: 'password',
          value: key.value,
          onInput: (e: any) => (key.value = e.target.value),
          autocomplete: 'current-password',
          name: 'password',
          autocapitalize: 'off',
          spellcheck: false,
          style: 'width: 100%;'
        }),
      onOk () {
        finish(key.value)
      },
      onCancel () {
        finish('')
      }
    })
  })

  return pendingServerKeyPrompt
}

const addInterceptor = (axiosInst: AxiosInstance) => {
  axiosInst.interceptors.response.use(
    (resp) => resp,
    async (err) => {
      if (isAxiosError(err)) {
        if (err.config?.silent) {
          // 静默请求：不弹错误提示、不触发密钥流程，直接把错误抛给调用方
          throw err
        }
        if (err.response?.status === 401 && err.response?.data?.detail?.type === 'secret_verification_failed') {
          const key = await promptServerKeyOnce()
          if (!key) {
            // user cancelled; leave the request rejected as-is
            throw err
          }

          cookie.set('IIB_S', sha256(key + '_ciallo'))

          if (!isReloadingAfterAuth) {
            isReloadingAfterAuth = true
            await delay(100)
            location.reload()
          }

          // prevent any further error handling UI from showing while we reload
          return new Promise(() => {})
        }

        switch (err.response?.data?.detail?.type) {
          case 'secret_key_required':
            Modal.error({
              width: '60vw',
              title: t('secretKeyMustBeConfigured'),
              content: () => h('p', { style: 'white-space: pre-line;' }, t('secretKeyRequiredWarnMsg'))
            })
            throw new Error(t('secretKeyRequiredWarnMsg'))
        }
        let errmsg = err.response?.data?.detail
        // 只有确实拿到响应体时才去解析：连接被拒/超时(req.response 为 undefined)时
        // 原来的写法会把 undefined 丢给 JSON.parse，抛一个和真实错误无关的
        // 「"undefined" is not valid JSON」。
        if (!errmsg && err.response?.data && typeof (err.response.data as any)?.text === 'function') {
          try {
            errmsg = JSON.parse(await (err.response.data as any).text()).detail
          } catch (e) {
            console.error(err.response, e)
          }
        }
        errmsg ??= t('errorOccurred')
        message.error(errmsg)
        throw new Error(errmsg)
      }
      return err
    }
  )
}

export const axiosInst = computed(() => {
  const axiosInst = axios.create({
    baseURL: apiBase.value
  })
  addInterceptor(axiosInst)
  return axiosInst
})
export const greeting = async () => {
  const resp = await axiosInst.value.get('hello')
  return resp.data as string
}

export interface GlobalConf {
  all_custom_tags: Tag[]
  global_setting: GlobalSettingPart
  is_win: boolean
  cwd: string
  home: string
  sd_cwd: string
  extra_paths: ExtraPathModel[]
  enable_access_control: boolean
  launch_mode: 'server' | 'sd'
  export_fe_fn: boolean
  app_fe_setting: Record<'global' | 'fullscreen_layout' | 'auto_tag_rules' | 'startup_page_layout' | 'background_maintenance' | 'image_views' | 'topic_search_params' | `workspace_snapshot_${string}`, any>
  // Topic Search parameter defaults from the backend environment (IIB_TOPIC_THRESHOLD / IIB_TOPIC_MIN_CLUSTER_SIZE).
  topic_search_defaults?: { threshold: number; min_cluster_size: number }
  is_readonly: boolean
}

export const getGlobalSetting = async () => {
  const resp = await axiosInst.value.get('/global_setting')
  const data = resp.data as GlobalConf
  try {
    if (!isSync()) {
      data.app_fe_setting = {} as any
    }
  } catch (error) {
    console.error(error)
  }
  return data
}

/**
 * 获取后端原始 global_setting（包含 app_fe_setting），不受 isSync() 影响。
 * 仅在确实需要使用后端 KV（GlobalSetting 表）做持久化时使用。
 */
export const getGlobalSettingRaw = async () => {
  const resp = await axiosInst.value.get('/global_setting')
  return resp.data as GlobalConf
}

export const getVersion = async () => {
  const resp = await axiosInst.value.get('/version')
  return resp.data as { hash?: string, tag?: string }
}

export const checkPathExists = async (paths: string[]) => {
  const resp = await axiosInst.value.post('/check_path_exists', { paths })
  return resp.data as Record<string, boolean>
}

export const setImgPath = async (path: string) => {
  return axiosInst.value.post(`/send_img_path?path=${encodeURIComponent(path)}`)
}

export const genInfoCompleted = async () => {
  return (await axiosInst.value.get('/gen_info_completed', { timeout: 60_000 })).data as boolean
}

export const getImageGenerationInfo = async (path: string) => {
  return (await axiosInst.value.get(`/image_geninfo?path=${encodeURIComponent(path)}`))
    .data as string
}

export const updateExif = async (path: string, exif: string) => {
  const resp = await axiosInst.value.post('/update_exif', { path, exif })
  return resp.data as { success: boolean, message: string }
}

export const getImageExif = async (path: string) => {
  return (await axiosInst.value.get(`/image_exif?path=${encodeURIComponent(path)}`))
    .data as Record<string, string>
}

export const getImageGenerationInfoBatch = async (paths: string[]) => {
  if (!paths.length) {
    return {}
  }
  const resp = await axiosInst.value.post('/image_geninfo_batch', { paths })
  return resp.data
}

export const openFolder = async (path: string) => {
  await axiosInst.value.post('/open_folder', { path })
}

export const openWithDefaultApp = async (path: string) => {
  await axiosInst.value.post('/open_with_default_app', { path })
}

export interface Top4MediaInfo extends FileNodeInfo {
  media_type: 'video' | 'image'
}

export const batchGetDirTop4MediaInfo = async (paths: string[]) => {
  const resp = await axiosInst.value.post('/batch_top_4_media_info', { paths })
  return resp.data as Dict<Top4MediaInfo[]>
}

export const setAppFeSetting = async (name: keyof GlobalConf['app_fe_setting'], setting: Record<string, any>) => {
  if (!isSync()) return
  await axiosInst.value.post('/app_fe_setting', { name, value: JSON.stringify(setting) })
}

/**
 * 强制写入后端 app_fe_setting KV，不依赖 isSync()。
 * 用于需要“后端持久化”的少量功能开关/配置（例如 TopicSearch 的向量化范围）。
 */
export const setAppFeSettingForce = async (name: string, setting: Record<string, any>) => {
  await axiosInst.value.post('/app_fe_setting', { name, value: JSON.stringify(setting) })
}

export const removeAppFeSetting = async (name: keyof GlobalConf['app_fe_setting']) => {
  if (!isSync()) return
  await axiosInst.value.delete('/app_fe_setting', { data: { name } })
}

export const setTargetFrameAsCover = async (body: { path: string, base64_img: string, updated_time: string }) => {
  await axiosInst.value.post('/set_target_frame_as_video_cover', body)
}

// AI 相关 API
export interface AIChatMessage {
  role: 'user' | 'assistant' | 'system'
  content: string
}

export interface AIChatRequest {
  messages: AIChatMessage[]
  temperature?: number
  max_tokens?: number
  stream?: boolean
}

export interface AIChatResponse {
  id: string
  object: string
  created: number
  model: string
  choices: Array<{
    index: number
    message: AIChatMessage
    finish_reason: string
  }>
  usage: {
    prompt_tokens: number
    completion_tokens: number
    total_tokens: number
  }
}

export const aiChat = async (req: AIChatRequest) => {
  const resp = await axiosInst.value.post('/ai-chat', req)
  return resp.data as AIChatResponse
}

// ========== Flatten Folder API ==========

export interface FlattenFolderReq {
  folder_path: string
  dry_run?: boolean
}

export interface FlattenFolderResp {
  success: boolean
  total_files: number
  conflicts: string[]
  moved_files?: number
  errors?: string[]
}

export const flattenFolder = async (req: FlattenFolderReq) => {
  const resp = await axiosInst.value.post('/flatten_folder', req)
  return resp.data as FlattenFolderResp
}