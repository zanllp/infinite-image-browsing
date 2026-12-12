<script setup lang="ts">
import {
  FileOutlined, FolderOpenOutlined, EllipsisOutlined, HeartOutlined, HeartFilled, DragOutlined,
  EyeOutlined, FileTextOutlined, FilePdfOutlined, FileMarkdownOutlined, FileZipOutlined, FileImageOutlined
} from '@/icon'
import { useGlobalStore } from '@/store/useGlobalStore'
import { fallbackImage, ok } from 'vue3-ts-util'
import type { FileNodeInfo } from '@/api/files'
import { isImageFile, isVideoFile, isAudioFile, formatDuration } from '@/util'
import { toImageThumbnailUrl, toVideoCoverUrl, toRawFileUrl } from '@/util/file'
import { getCachedVideoDuration, loadVideoDuration } from '@/util/videoDuration'
import type { MenuInfo } from 'ant-design-vue/lib/menu/src/interface'
import { computed, inject, ref, nextTick, watch, onBeforeUnmount } from 'vue'
import { infoPanelSourceKey, useInfoPanelStore } from '@/store/useInfoPanelStore'
import ContextMenu from './ContextMenu.vue'
import ChangeIndicator from './ChangeIndicator.vue'
import DraggableImage from './DraggableImage.vue'
import { useTagStore } from '@/store/useTagStore'
import { CloseCircleOutlined, StarFilled, StarOutlined } from '@/icon'
import { Tag } from '@/api/db'
import { openVideoModal, openAudioModal, openFilePreviewModal, getFilePreviewKind } from './functionalCallableComp'
import type { GenDiffInfo } from '@/api/files'
import { play } from '@/icon'
import { Top4MediaInfo } from '@/api'
import { debounce } from 'lodash-es'
import { closeImageFullscreenPreview } from '@/util/imagePreviewOperation'
import { eventEmitter as videoEventEmitter, useEventListen } from './videoEventEmitter'
import { useI18n } from 'vue-i18n'

const { t } = useI18n()

const global = useGlobalStore()
const tagStore = useTagStore()
const panel = useInfoPanelStore()
const panelSource = inject(infoPanelSourceKey, undefined)

const props = withDefaults(
  defineProps<{
    file: FileNodeInfo,
    idx: number
    selected?: boolean
    showMenuIdx?: number
    /** RecycleScroller slot prop `active`: false while this view sits unused in the pool (stale file/idx) */
    active?: boolean
    cellWidth: number
    fullScreenPreviewImageUrl?: string
    /** 是否使用 a-image 自带的全屏预览；使用应用级 FullscreenPreview 的页面需要关掉 */
    enableBuiltinPreview?: boolean
    enableRightClickMenu?: boolean,
    enableCloseIcon?: boolean,
    isSelectedMutilFiles?: boolean
    genInfo?: string
    enableChangeIndicator?: boolean
    extraTags?: Tag[]
    coverFiles?: Top4MediaInfo[]
    getGenDiff?: (ownGenInfo: any, idx: any, increment: any, ownFile: FileNodeInfo) => GenDiffInfo,
    getGenDiffWatchDep?: (idx: number) => any
  }>(),
  {
    selected: false, enableRightClickMenu: true, enableCloseIcon: false, enableBuiltinPreview: true, active: true
  }
)


const genDiffToPrevious = ref<GenDiffInfo>()
const genDiffToNext = ref<GenDiffInfo>()
const calcGenInfoDiff = debounce(() => {
  const { getGenDiff, file, idx } = props
  if (!getGenDiff) return 
  genDiffToNext.value = getGenDiff(file.gen_info_obj, idx, 1, file)
  genDiffToPrevious.value = getGenDiff(file.gen_info_obj, idx, -1, file)
}, 200 + 100 * Math.random())

watch(() => props.getGenDiffWatchDep?.(props.idx), () => {
  calcGenInfoDiff()
}, { immediate: true, deep: true })

const emit = defineEmits<{
  'update:showMenuIdx': [v: number],
  'fileItemClick': [event: MouseEvent, file: FileNodeInfo, idx: number],
  'dragstart': [event: DragEvent, idx: number],
  'dragend': [event: DragEvent, idx: number],
  'dropToFolder': [event: DragEvent, file: FileNodeInfo, idx: number],
  'previewVisibleChange': [value: boolean, last: boolean],
  'contextMenuClick': [e: MenuInfo, file: FileNodeInfo, idx: number],
  'close-icon-click': [],
  'tiktokView': [file: FileNodeInfo, idx: number]
}>()

/**
 * `active` 变 false 只把菜单藏起来，`showMenuIdx` 仍留着旧 idx；这个 view 被
 * 复用成新 idx 后，另一个文件会带着同一个 idx 变成 active，菜单就在它身上自己弹出来。
 * 停用时顺手把状态清掉，别指望 a-dropdown 回吐 update:visible（受控 visible 变化不 emit）。
 */
watch(() => props.active, (active) => {
  if (!active && props.showMenuIdx === props.idx) {
    emit('update:showMenuIdx', -1)
  }
})

const customTags = computed(() => {
  return tagStore.tagMap.get(props.file.fullpath) ?? []
})

const imageSrc = computed(() => {
  const r = global.gridThumbnailResolution
  return global.enableThumbnail ? toImageThumbnailUrl(props.file, [r, r].join('x')) : toRawFileUrl(props.file)
})

const imageContainerRef = ref<HTMLElement | null>(null)
const isImageNearViewport = ref(false)
const lazyImageSrc = computed(() => isImageNearViewport.value ? imageSrc.value : undefined)
let imageObserver: IntersectionObserver | undefined

watch(imageContainerRef, (el) => {
  imageObserver?.disconnect()
  imageObserver = undefined
  if (!el || isImageNearViewport.value) return

  if (!('IntersectionObserver' in window)) {
    isImageNearViewport.value = true
    return
  }

  imageObserver = new IntersectionObserver((entries) => {
    if (!entries.some(entry => entry.isIntersecting)) return
    isImageNearViewport.value = true
    imageObserver?.disconnect()
    imageObserver = undefined
  }, { rootMargin: '400px 0px' })
  imageObserver.observe(el)
}, { flush: 'post' })

onBeforeUnmount(() => imageObserver?.disconnect())

const tags = computed(() => {
  return (global.conf?.all_custom_tags ?? []).reduce((p, c) => {
    return [...p, { ...c, selected: !!customTags.value.find((v) => v.id === c.id) }]
  }, [] as (Tag & { selected: boolean })[])
})

const likeTag = computed(() => tags.value.find(v => v.type === 'custom' && v.name === 'like'))

const taggleLikeTag = () => {
  ok(likeTag.value)
  emit('contextMenuClick', { key: `toggle-tag-${likeTag.value.id}` } as MenuInfo, props.file, props.idx)
}

const minShowDetailWidth = 160

// 视频原地播放相关
const isPlayingInline = ref(false)
const videoElementRef = ref<HTMLVideoElement | null>(null)

// 切换原地播放
const toggleInlinePlay = (event: MouseEvent) => {
  console.log('toggleInlinePlay', { event, isPlayingInline: isPlayingInline.value, videoRef: videoElementRef.value })
  event.stopPropagation()

  // 如果要开始播放，先通知其他视频停止
  if (!isPlayingInline.value) {
    videoEventEmitter.emit('stopInlinePlay')
  }

  // 先切换状态，让video元素渲染出来
  isPlayingInline.value = !isPlayingInline.value

  // 使用 nextTick 确保 video 元素已经渲染
  if (!isPlayingInline.value) {
    // 如果是暂停，直接暂停
    if (videoElementRef.value) {
      videoElementRef.value.pause()
    }
  } else {
    // 如果是播放，等待DOM更新后再播放
    nextTick(() => {
      if (videoElementRef.value) {
        console.log('Playing video', videoElementRef.value)
        videoElementRef.value.play().catch(err => {
          console.error('Play failed:', err)
          isPlayingInline.value = false
        })
      } else {
        console.error('Video ref is null after nextTick')
        isPlayingInline.value = false
      }
    })
  }
}

// 处理其他视频播放的通知
const handleStopInlinePlay = () => {
  if (isPlayingInline.value && videoElementRef.value) {
    videoElementRef.value.pause()
    isPlayingInline.value = false
  }
}

// 监听停止事件
useEventListen('stopInlinePlay', handleStopInlinePlay)

// 视频播放结束处理
const handleVideoEnded = () => {
  isPlayingInline.value = false
}

// 判断是否显示原地播放按钮（宽度大于400且未在播放）
const shouldShowInlinePlayBtn = computed(() => {
  return props.cellWidth > 400 && !isPlayingInline.value
})

// 监听 idx 变化，如果正在播放则停止
watch(() => props.idx, () => {
  if (isPlayingInline.value && videoElementRef.value) {
    videoElementRef.value.pause()
    isPlayingInline.value = false
  }
})

const handleDragOver = (event: DragEvent) => {
  if (props.file.type !== 'dir') {
    return
  }
  event.preventDefault()
  if (event.dataTransfer) {
    event.dataTransfer.dropEffect = 'move'
  }
}

const handleDrop = (event: DragEvent) => {
  if (props.file.type !== 'dir') {
    return
  }
  event.preventDefault()
  event.stopPropagation()
  emit('dropToFolder', event, props.file, props.idx)
}

// 非图片/视频/音频的文件，点击后会打开统一的预览 modal
const previewable = computed(() =>
  props.file.type === 'file' &&
  !isImageFile(props.file.name) &&
  !isVideoFile(props.file.name) &&
  !isAudioFile(props.file.name)
)

const previewHintKey = computed<'filePreviewHint' | 'fileOpenHint'>(() =>
  getFilePreviewKind(props.file.name) === 'other' ? 'fileOpenHint' : 'filePreviewHint'
)

const archiveExts = ['zip', 'rar', '7z', 'tar', 'gz', 'tgz', 'bz2', 'xz']

// 按文件类型给个直观的图标，让用户知道这是个能打开的文件
const fileTypeIcon = computed(() => {
  const ext = props.file.name.split('.').pop()?.toLowerCase() ?? ''
  const kind = getFilePreviewKind(props.file.name)
  if (archiveExts.includes(ext)) {
    return FileZipOutlined
  }
  if (kind === 'pdf') {
    return FilePdfOutlined
  }
  if (['md', 'markdown'].includes(ext)) {
    return FileMarkdownOutlined
  }
  if (kind === 'image') {
    return FileImageOutlined
  }
  if (kind === 'text') {
    return FileTextOutlined
  }
  return FileOutlined
})

// 视频时长懒加载：只在信息行可见时探测，缓存/限流都在 util 里
const videoDuration = ref<number | null>(null)
let videoDurationTimer: number | undefined

const syncVideoDuration = () => {
  window.clearTimeout(videoDurationTimer)
  if (!isVideoFile(props.file.name)) {
    videoDuration.value = null
    return
  }
  const cached = getCachedVideoDuration(props.file)
  if (cached !== undefined) {
    videoDuration.value = cached
    return
  }
  videoDuration.value = null
  // 延迟一点再探测，快速滚动时不至于每个 cell 都打请求
  const target = props.file
  videoDurationTimer = window.setTimeout(() => {
    loadVideoDuration(target).then((duration) => {
      // cell 被复用成别的文件时丢弃这次结果
      if (props.file.fullpath === target.fullpath && props.file.date === target.date) {
        videoDuration.value = duration
      }
    })
  }, 200)
}

watch(
  [() => props.file.fullpath, () => props.file.date, () => props.cellWidth],
  syncVideoDuration,
  { immediate: true }
)

onBeforeUnmount(() => window.clearTimeout(videoDurationTimer))

// 处理文件点击事件
const panelSelected = computed(() => panel.docked && panel.isSelected(props.file, panelSource))
const handleFileClick = (event: MouseEvent) => {
  const { file, idx } = props
  if (panel.docked && file.type === 'file' && (isImageFile(file.name) || isVideoFile(file.name))) {
    if ((event.target as Element).closest('.more, .close-icon, .inline-play-overlay, video')) return
    if (event.shiftKey || event.ctrlKey || event.metaKey) {
      emit('fileItemClick', event, file, idx)
      return
    }
    // Select immediately; only the second click continues to the original preview handler.
    if (event.detail !== 2 || !panelSelected.value) {
      panel.select(file, idx, panelSource)
      event.preventDefault()
      if (props.enableBuiltinPreview) event.stopPropagation()
      return
    }
  }
  // 检查magic switch是否开启且是图片文件（视频有自己的处理逻辑）
  if (global.magicSwitchTiktokView && props.file.type === 'file' && isImageFile(props.file.name)) {
    // 阻止事件传播，防止 a-image 组件也触发预览
    event.stopPropagation()
    event.preventDefault()
    // 直接触发TikTok视图
    emit('tiktokView', props.file, props.idx)
    if (props.enableBuiltinPreview) {
      // 只有还在用 a-image 自带预览的页面（批量下载/网格视图）需要把预览关掉
      setTimeout(() => {
        closeImageFullscreenPreview()
      }, 500)
    }
  } else if (
    previewable.value &&
    !event.shiftKey && !event.ctrlKey && !event.metaKey &&
    !(event.target as HTMLElement)?.closest?.('.float-btn-wrap, .close-icon')
  ) {
    // json/txt/pdf 等其它文件统一用预览 modal 打开
    openFilePreviewModal(props.file)
  } else {
    // 正常触发文件点击事件
    emit('fileItemClick', event, props.file, props.idx)
  }
}

// 处理视频点击事件
const handleVideoClick = (event: MouseEvent) => {
  if (event.defaultPrevented) return
  // 如果正在原地播放，先停止播放
  if (isPlayingInline.value) {
    isPlayingInline.value = false
    if (videoElementRef.value) {
      videoElementRef.value.pause()
    }
    return
  }

  if (global.magicSwitchTiktokView) {
    // 直接触发TikTok视图
    emit('tiktokView', props.file, props.idx)
  } else {
    // 正常打开视频模态框
    openVideoModal(
      props.file,
      (id) => emit('contextMenuClick', { key: `toggle-tag-${id}` } as any, props.file, props.idx),
      () => emit('tiktokView', props.file, props.idx)
    )
  }
}

// 处理音频点击事件
const handleAudioClick = () => {
  if (global.magicSwitchTiktokView) {
    // 直接触发TikTok视图
    emit('tiktokView', props.file, props.idx)
  } else {
    // 正常打开音频模态框
    openAudioModal(
      props.file, 
      (id) => emit('contextMenuClick', { key: `toggle-tag-${id}` } as any, props.file, props.idx),
      () => emit('tiktokView', props.file, props.idx)
    )
  }
}
</script>
<template>
  <a-dropdown :trigger="['contextmenu']" :visible="!global.longPressOpenContextMenu ? undefined : active && typeof idx === 'number' && showMenuIdx === idx
    " @update:visible="(v: boolean) => typeof idx === 'number' && emit('update:showMenuIdx', v ? idx : -1)">
    <li class="file file-item-trigger grid" :class="{
    clickable: file.type === 'dir' || previewable,
    'panel-selected': panelSelected,
    selected
  }" :data-idx="idx" :key="file.name" draggable="true" @dragstart="emit('dragstart', $event, idx)"
      @dragend="emit('dragend', $event, idx)" @dragover="handleDragOver" @drop="handleDrop"
      @click.capture="handleFileClick($event)">

      <div>
        <div class="close-icon" v-if="enableCloseIcon" @click="emit('close-icon-click')">
          <close-circle-outlined />
        </div>
        <div class="more" v-if="enableRightClickMenu">
          <a-dropdown>
            <div class="float-btn-wrap">
              <ellipsis-outlined />
            </div>
            <template #overlay>
              <context-menu :file="file" :idx="idx" :selected-tag="customTags"
                @context-menu-click="(e, f, i) => emit('contextMenuClick', e, f, i)"
                :is-selected-mutil-files="isSelectedMutilFiles" />
            </template>
          </a-dropdown>
          <a-dropdown v-if="file.type === 'file'">
            <div class="float-btn-wrap" :class="{ 'like-selected': likeTag?.selected }" @click="taggleLikeTag">
              <HeartFilled v-if="likeTag?.selected" />
              <HeartOutlined v-else />
            </div>
            <template #overlay>
              <a-menu @click="emit('contextMenuClick', $event, file, idx)" v-if="tags.length > 1">
                <a-menu-item v-for="tag in tags" :key="`toggle-tag-${tag.id}`">{{ tag.name }}
                  <star-filled v-if="tag.selected" /><star-outlined v-else />
                </a-menu-item>
              </a-menu>
            </template>
          </a-dropdown>
          <DraggableImage size="192px" v-if="file.type === 'file' && isImageFile(file.fullpath)" :file="file">
            <div class="float-btn-wrap">
              <DragOutlined />
            </div>
          </DraggableImage>
        </div>
        <!-- 图片容器用 fullpath 做 key：普通列表页的全屏预览已由 FullscreenPreview 托管，
             不再依赖这里的 key 来维持预览存活 -->
        <div ref="imageContainerRef" :key="file.fullpath" :class="`idx-${idx} item-content`" v-if="isImageFile(file.name)">

          <!-- change indicators -->
          <ChangeIndicator v-if="enableChangeIndicator && genDiffToNext && genDiffToPrevious"
            :gen-diff-to-next="genDiffToNext" :gen-diff-to-previous="genDiffToPrevious" />
          <!-- change indicators END -->

          <a-image :src="lazyImageSrc" :fallback="fallbackImage" :alt="file.name" decoding="async" :preview="
            enableBuiltinPreview
              ? {
                src: fullScreenPreviewImageUrl,
                onVisibleChange: (v: boolean, lv: boolean) => emit('previewVisibleChange', v, lv)
              }
              : false
          " />
          <div class="tags-container" v-if="customTags && cellWidth > minShowDetailWidth">
            <a-tag v-for="tag in extraTags ?? customTags" :key="tag.id" :color="tagStore.getColor(tag)">
              {{ tag.name }}
            </a-tag>
          </div>
        </div>
        <div :class="[`idx-${idx} item-content video`, { 'playing-inline': isPlayingInline }]" :url="toVideoCoverUrl(file)"
          :style="{ 'background-image': isPlayingInline ? 'none' : `url('${file.cover_url ?? toVideoCoverUrl(file)}')` }" v-else-if="isVideoFile(file.name)"
          @click="handleVideoClick">

          <!-- 原地播放视频元素 -->
          <video
            v-if="cellWidth > 400 && isPlayingInline"
            :ref="(el) => videoElementRef = el as HTMLVideoElement"
            :src="toRawFileUrl(file)"
            class="inline-video-player"
            @ended="handleVideoEnded"
            @click.stop
            controls
          />

          <!-- 遮罩层和原地播放按钮 -->
          <div v-if="shouldShowInlinePlayBtn" class="inline-play-overlay" @click="toggleInlinePlay">
            <div class="inline-play-btn">
              <img :src="play" class="play-icon-img">
              <span class="play-text">{{ t('playInline') }}</span>
            </div>
          </div>

          <!-- 原有的中心播放图标（用于打开modal） -->
          <div class="play-icon" v-show="!isPlayingInline">
            <img :src="play" style="width: 40px;height: 40px;">
          </div>
          <div class="tags-container" v-if="customTags && cellWidth > minShowDetailWidth">
            <a-tag v-for="tag in customTags" :key="tag.id" :color="tagStore.getColor(tag)">
              {{ tag.name }}
            </a-tag>
          </div>
          <span class="duration-badge" v-if="videoDuration && !isPlayingInline">{{ formatDuration(videoDuration) }}</span>
        </div>
        <div :class="`idx-${idx} item-content audio`" v-else-if="isAudioFile(file.name)"
          @click="handleAudioClick">
          <div class="audio-icon">🎵</div>
          <div class="tags-container" v-if="customTags && cellWidth > minShowDetailWidth">
            <a-tag v-for="tag in customTags" :key="tag.id" :color="tagStore.getColor(tag)">
              {{ tag.name }}
            </a-tag>
          </div>
        </div>
        <div v-else class="preview-icon-wrap" :class="{ previewable }"
          :title="previewable ? $t(previewHintKey) : undefined">
          <component :is="fileTypeIcon" class="icon center" v-if="file.type === 'file'" />
          <div v-else-if="coverFiles?.length && cellWidth > 160" class="dir-cover-container">
            <img class="dir-cover-item" loading="lazy" decoding="async" fetchpriority="low"
              :src="item.media_type === 'image' ? toImageThumbnailUrl(item) : toVideoCoverUrl(item)"
              v-for="item in coverFiles" :key="item.fullpath">
          </div>

          <folder-open-outlined class="icon center" v-else />
          <span class="preview-hint" v-if="previewable">
            <eye-outlined />
            <template v-if="cellWidth > 120">{{ $t(previewHintKey) }}</template>
          </span>
        </div>
        <div class="profile" v-if="cellWidth > minShowDetailWidth">
          <div class="name line-clamp-1" :title="file.name">
            {{ file.name }}
          </div>
          <div class="basic-info">
            <div style="margin-right: 4px;">
              {{ file.type }} {{ file.size }}
            </div>
            <div>
              {{ file.date }}
            </div>
          </div>
        </div>
      </div>
    </li>
    <template #overlay>
      <context-menu :file="file" :idx="idx" :selected-tag="customTags" v-if="enableRightClickMenu"
        @context-menu-click="(e, f, i) => emit('contextMenuClick', e, f, i)"
        :is-selected-mutil-files="isSelectedMutilFiles" />
    </template>
  </a-dropdown>
</template>
<style lang="scss" scoped>
.center {
  display: flex;
  justify-content: center;
  align-items: center;
}

.item-content {
  position: relative;

  &.video {
    background-color: var(--zp-border);
    border-radius: 8px;
    overflow: hidden;
    width: v-bind('$props.cellWidth + "px"');
    height: v-bind('$props.cellWidth + "px"');
    background-size: cover;
    background-position: center;
    cursor: pointer;

    &.playing-inline {
      background-color: #000;
    }

    .inline-video-player {
      width: 100%;
      height: 100%;
      object-fit: contain;
    }

    .inline-play-overlay {
      position: absolute;
      bottom: 8px;
      left: 8px;
      display: flex;
      align-items: flex-end;
      justify-content: flex-start;
      cursor: pointer;
      opacity: 0;
      transition: opacity 0.3s ease;
      z-index: 5;
    }

    .inline-play-btn {
      display: flex;
      align-items: center;
      gap: 8px;
      padding: 10px 16px;
      border-radius: 8px;
      background: linear-gradient(135deg, rgba(0, 0, 0, 0.85) 0%, rgba(20, 20, 20, 0.9) 100%);
      backdrop-filter: blur(8px);
      cursor: pointer;
      transition: all 0.25s cubic-bezier(0.4, 0, 0.2, 1);
      border: 1px solid rgba(255, 255, 255, 0.12);
      box-shadow:
        0 2px 8px rgba(0, 0, 0, 0.3),
        0 0 0 1px rgba(0, 0, 0, 0.1) inset,
        0 1px 0 rgba(255, 255, 255, 0.1) inset;

      &:hover {
        background: linear-gradient(135deg, rgba(0, 0, 0, 0.95) 0%, rgba(30, 30, 30, 0.95) 100%);
        border-color: rgba(255, 255, 255, 0.25);
        transform: translateY(-1px);
        box-shadow:
          0 4px 12px rgba(0, 0, 0, 0.4),
          0 0 0 1px rgba(0, 0, 0, 0.1) inset,
          0 1px 0 rgba(255, 255, 255, 0.15) inset;
      }

      &:active {
        transform: translateY(0);
        background: rgba(0, 0, 0, 0.95);
      }

      .play-icon-img {
        width: 24px;
        height: 24px;
        filter: brightness(0) invert(1);
        flex-shrink: 0;
      }

      .play-text {
        color: #fff;
        font-size: 13px;
        font-weight: 600;
        letter-spacing: 0.2px;
        text-shadow: 0 1px 2px rgba(0, 0, 0, 0.3);
        white-space: nowrap;
      }
    }

    &:hover .inline-play-overlay {
      opacity: 1;
    }
  }

  &.audio {
    background: linear-gradient(135deg, #1a1a2e 0%, #16213e 50%, #0f3460 100%);
    border-radius: 8px;
    overflow: hidden;
    width: v-bind('$props.cellWidth + "px"');
    height: v-bind('$props.cellWidth + "px"');
    display: flex;
    align-items: center;
    justify-content: center;
    cursor: pointer;
    
    .audio-icon {
      font-size: 48px;
    }
  }

  .play-icon {
    position: absolute;
    top: 50%;
    left: 50%;
    transform: translate(-50%, -50%);
    border-radius: 100%;
    display: flex;
  }

  .tags-container {
    position: absolute;
    right: 8px;
    bottom: 8px;
    display: flex;
    width: calc(100% - 16px);
    flex-wrap: wrap-reverse;
    flex-direction: row-reverse;

    &>* {
      margin: 0 0 4px 4px;
      font-size: 14px;
      line-height: 1.6;
    }
  }
}



.close-icon {
  position: absolute;
  top: 0;
  right: 0;
  transform: translate(50%, -50%) scale(1.5);
  cursor: pointer;
  z-index: 100;
  border-radius: 100%;
  overflow: hidden;
  line-height: 1;
  background-color: var(--zp-primary-background);
}

.file {
  padding: 8px 16px;
  margin: 8px;
  display: flex;
  align-items: center;
  background: var(--zp-primary-background);
  border-radius: 8px;
  box-shadow: 0 0 4px var(--zp-secondary-variant-background);
  position: relative;

  &:hover .more {
    opacity: 1;
  }

  &:hover .preview-hint {
    opacity: 1;
  }

  .preview-icon-wrap {
    position: relative;

    .preview-hint {
      position: absolute;
      left: 50%;
      top: 50%;
      transform: translate(-50%, -50%);
      display: flex;
      align-items: center;
      gap: 3px;
      padding: 3px 8px;
      border-radius: 100vh;
      font-size: 0.7em;
      color: #fff;
      background: rgba(0, 0, 0, 0.6);
      white-space: nowrap;
      opacity: 0;
      pointer-events: none;
      transition: opacity 0.2s ease;
      z-index: 10;
    }
  }

  // 视频时长角标，放封面左下角（右下角会被 tag 占掉）
  .duration-badge {
    position: absolute;
    left: 6px;
    bottom: 6px;
    padding: 2px 8px;
    border-radius: 5px;
    background: rgba(0, 0, 0, 0.75);
    color: #fff;
    font-size: 13px;
    font-weight: bold;
    line-height: 1.5;
    letter-spacing: 0.02em;
    pointer-events: none;
    z-index: 6;
    box-shadow: 0 1px 3px rgba(0, 0, 0, 0.45);
  }

  .more {
    opacity: 0;
    transition: all 0.3s ease;
    position: absolute;
    top: 4px;
    right: 4px;
    z-index: 100;
    display: flex;
    align-items: center;
    justify-content: center;
    flex-direction: column;
    line-height: 1em;

    .float-btn-wrap {
      font-size: 1.5em;
      cursor: pointer;
      font-size: 500;
      padding: 4px;
      border-radius: 100vh;
      color: white;
      background: var(--zp-icon-bg);

      margin-bottom: 4px;

      &.like-selected {
        color: rgb(223, 5, 5);
      }
    }
  }

  &.grid {
    padding: 0;
    display: inline-block;
    box-sizing: content-box;
    box-shadow: unset;

    background-color: var(--zp-secondary-background);

    :deep() {
      .icon {
        font-size: 8em;
      }

      .profile {
        padding: 0 4px;

        .name {
          font-weight: 500;
          padding: 0;
        }

        .basic-info {
          display: flex;
          justify-content: space-between;
          flex-direction: row;
          margin: 0;
          font-size: 0.7em;
          * {
            white-space: nowrap;
            overflow: hidden;
          }
        }
      }

      .ant-image,
      .preview-icon-wrap {
        border: 1px solid var(--zp-secondary);
        background-color: var(--zp-secondary-variant-background);
        border-radius: 8px;
        overflow: hidden;
      }

      img:not(.dir-cover-item),
      .dir-cover-container,
      .preview-icon-wrap>[role='img'] {
        height: v-bind('$props.cellWidth + "px"');
        width: v-bind('$props.cellWidth + "px"');
        object-fit: contain;
      }
    }
  }


  &.clickable {
    cursor: pointer;
  }

  &.panel-selected {
    outline: var(--zp-brand-primary) solid 2px;
  }

  &.selected {
    outline: #0084ff solid 2px;
  }

  .name {
    flex: 1;
    padding: 8px;
    word-break: break-all;
  }

  .basic-info {
    overflow: hidden;
    display: flex;
    flex-direction: column;
    align-items: flex-end;
  }

  .dir-cover-container {
    top: 0;
    display: flex;
    flex-wrap: wrap;
    padding: 4px;

    &>img {
      width: calc(50% - 8px);
      height: calc(50% - 8px);
      margin: 4px;
      object-fit: cover;
      border-radius: 8px;
      overflow: hidden
    }
  }
}
</style>
