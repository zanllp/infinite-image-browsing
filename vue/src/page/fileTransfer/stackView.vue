<script setup lang="ts">
import {
  DownOutlined,
  LeftCircleOutlined,
  RightCircleOutlined,
  ArrowLeftOutlined,
  ArrowUpOutlined,
  ArrowDownOutlined,
  SortAscendingOutlined,
  SortDescendingOutlined,
  ClockCircleOutlined,
  CalendarOutlined,
  DatabaseOutlined,
  SwapOutlined
} from '@/icon'
import { useGlobalStore } from '@/store/useGlobalStore'
import { useTiktokStore } from '@/store/useTiktokStore'
import {
  useFileTransfer,
  useFilesDisplay,
  useHookShareState,
  useLocation,
  usePreview,
  useFileItemActions,
  useMobileOptimization,
  stackCache,
  useKeepMultiSelect,
  Props,
  useGenInfoDiff,
  tagStore
} from './hook'
import { SearchSelect } from 'vue3-ts-util'
import { openTiktokViewWithFiles } from '@/util/tiktokHelper'
import 'multi-nprogress/nprogress.css'
import { RecycleScroller } from '@/components/recycleScroller'
import FileItem from '@/components/FileItem.vue'
import GridCellLevelSlider from '@/components/gridCellLevelSlider.vue'
import { useInfoPanelSource } from '@/store/useInfoPanelStore'
import BaseFileListInfo from '@/components/BaseFileListInfo.vue'
import { copy2clipboardI18n, globalEvents } from '@/util'
import { openFolder, flattenFolder } from '@/api'
import { SortMethod, sortMethods, sortMethodMap } from './fileSort'
import { isTauri } from '@/util/env'
import MultiSelectKeep from '@/components/MultiSelectKeep.vue'
import { openSmartOrganizeConfig } from '@/util/smartOrganize'
import { Modal, message } from 'ant-design-vue'
import { t } from '@/i18n'
import { h, ref, computed, watch, onMounted, nextTick } from 'vue'
import { normalize } from '@/util/path'
import FullscreenPreview from './FullscreenPreview.vue'

const global = useGlobalStore()
const props = defineProps<{
  tabIdx: number
  paneIdx: number
  /**
   * 初始打开路径
   */
  path?: string
  mode?: Props['mode']
  targetFile?: string
  openPreview?: boolean
  /**
   * 页面栈,跳过不必要的api请求
   */
  stackKey?: string
}>()
const {
  scroller,
  stackViewEl,
  props: _props,
  multiSelectedIdxs,
  spinning
} = useHookShareState().toRefs()
void scroller.value
void stackViewEl.value
const { currLocation, currPage, refresh, copyLocation, back, openNext, stack, quickMoveTo,
  addToSearchScanPathAndQuickMove, locInputValue, isLocationEditing,
  onLocEditEnter, onEditBtnClick, share, selectAll, onCreateFloderBtnClick, onWalkBtnClick,
  showWalkButton, searchInCurrentDir, backToLastUseTo, polling, onPollRefreshClick
} = useLocation()
const {
  gridItems,
  sortMethodConv,
  moreActionsDropdownShow,
  sortedFiles,
  sortMethod,
  folderSortHint,
  itemSize,
  loadNextDir,
  loadNextDirLoading,
  canLoadNext,
  onScroll,
  cellWidth,
  cellTarget,
  dirCoverCache
} = useFilesDisplay()
const { onDrop, onFileDragStart, onFileDragEnd, onFileDropToFolder } = useFileTransfer()
const { onFileItemClick, onContextMenuClick, showGenInfo, imageGenInfo, q } = useFileItemActions({ openNext })
const { previewIdx, onPreviewVisibleChange, previewing, previewImgMove, canPreview, scrollToFileId,scrollToIndex } = usePreview()
useInfoPanelSource(sortedFiles, previewIdx, previewing, onContextMenuClick)
const tiktokStore = useTiktokStore()
const { showMenuIdx } = useMobileOptimization()
const { onClearAllSelected, onReverseSelect, onSelectAll } = useKeepMultiSelect()
const folderSortTip = computed(() => {
  const hint = folderSortHint.value
  if (!hint) return ''
  const method = sortMethodMap()[hint.method]
  if (hint.own) return t('folderSortOwnTip', { method })
  return t('folderSortInheritedTip', { method, folder: hint.from === '/' ? t('root') : hint.from })
})
const folderSortIcon = computed(() => {
  const method = folderSortHint.value?.method
  if (!method) return null
  switch (method) {
    case SortMethod.NAME_ASC:
      return { icon: SortAscendingOutlined, dir: null }
    case SortMethod.NAME_DESC:
      return { icon: SortDescendingOutlined, dir: null }
    case SortMethod.DATE_ASC:
      return { icon: ClockCircleOutlined, dir: ArrowUpOutlined }
    case SortMethod.DATE_DESC:
      return { icon: ClockCircleOutlined, dir: ArrowDownOutlined }
    case SortMethod.CREATED_TIME_ASC:
      return { icon: CalendarOutlined, dir: ArrowUpOutlined }
    case SortMethod.CREATED_TIME_DESC:
      return { icon: CalendarOutlined, dir: ArrowDownOutlined }
    case SortMethod.SIZE_ASC:
      return { icon: DatabaseOutlined, dir: ArrowUpOutlined }
    case SortMethod.SIZE_DESC:
      return { icon: DatabaseOutlined, dir: ArrowDownOutlined }
    case SortMethod.SHUFFLE:
      return { icon: SwapOutlined, dir: null }
  }
})
const { getGenDiff, changeIndchecked, seedChangeChecked, getRawGenParams, getGenDiffWatchDep } = useGenInfoDiff()

// 双击空白处返回容易误触，暂时禁用

const onDropToFolder = async (e: DragEvent, file: any) => {
  const handled = await onFileDropToFolder(e, file)
  if (!handled) {
    await onDrop(e)
  }
}

// TikTok View 按钮点击处理
const onTiktokViewClick = () => {
  if (sortedFiles.value.length === 0) {
    return
  }
  // 只传入图片和视频文件，从当前预览索引开始
  openTiktokViewWithFiles(sortedFiles.value, previewIdx.value || 0)
}

// Flatten folder handler
const flattenFolderLoading = ref(false)
const onFlattenFolderClick = async () => {
  moreActionsDropdownShow.value = false

  // Step 1: Dry run to check for conflicts
  flattenFolderLoading.value = true
  let dryRunResult
  try {
    message.loading({ content: t('flattenFolderScanning'), key: 'flatten', duration: 0 })
    dryRunResult = await flattenFolder({ folder_path: currLocation.value, dry_run: true })
  } catch (e: any) {
    message.destroy('flatten')
    message.error(e.message || String(e))
    flattenFolderLoading.value = false
    return
  }
  message.destroy('flatten')
  flattenFolderLoading.value = false

  // Check if no files to move
  if (dryRunResult.total_files === 0) {
    message.info(t('flattenFolderNoFiles'))
    return
  }

  // Check for conflicts
  if (dryRunResult.conflicts.length > 0) {
    Modal.error({
      title: t('flattenFolderConflict'),
      content: h('div', {}, [
        h('p', {}, `${t('flattenFolderConflictFiles')}:`),
        h('ul', { style: 'max-height: 300px; overflow-y: auto;' },
          dryRunResult.conflicts.map(f => h('li', { style: 'color: red;' }, f))
        )
      ])
    })
    return
  }

  // Step 2: Confirm with user
  Modal.confirm({
    title: t('flattenFolder'),
    content: h('div', {}, [
      h('p', { style: 'color: red; font-weight: bold;' }, t('flattenFolderWarning')),
      h('p', {}, t('flattenFolderConfirm', { count: dryRunResult.total_files }))
    ]),
    okText: t('confirm'),
    okType: 'danger',
    cancelText: t('cancel'),
    onOk: async () => {
      // Step 3: Execute flatten
      const folder = currLocation.value
      // the server moves files even if the request fails half way (timeout) or some files fail: whatever the
      // outcome, the files of the subfolders may have other paths now
      const syncViews = () => {
        // the grids load the tags of the files they show (the lists are replaced a moment later)
        tagStore.invalidateTagCache()
        // every pane that shows the folder, a folder in it or a folder above it, not only this one
        globalEvents.emit('refreshFileView', { paths: [folder] })
      }
      try {
        message.loading({ content: t('flattenFolderExecuting'), key: 'flatten', duration: 0 })
        const result = await flattenFolder({ folder_path: folder, dry_run: false })
        message.destroy('flatten')
        syncViews()

        if (result.success) {
          message.success(t('flattenFolderSuccess', { count: result.moved_files }))
        } else {
          message.error(`${t('error')}: ${result.errors?.join(', ')}`)
        }
      } catch (e: any) {
        message.destroy('flatten')
        message.error(e.message || String(e))
        syncViews()
      }
    }
  })
}

watch(
  () => props,
  () => {
    _props.value = props
    const stackC = stackCache.get(props.stackKey ?? '')
    if (stackC) {
      stack.value = stackC.slice() // 浅拷贝
    }
  },
  { immediate: true }
)

watch(
  () => tiktokStore.visible,
  (v, lv) => {
    if (!v && lv) {
      const id = tiktokStore.lastActiveId
      if (id) {
        scrollToFileId(id)
      }
    }
  }
)

// Handle view action: open target file in fullscreen preview
onMounted(() => { 
  const { targetFile, openPreview } = props
  if (!targetFile || !openPreview) {
    return
  }
  console.log('StackView mounted with targetFile:', targetFile, 'openPreview:', openPreview)
 
  // Wait for files to load, then find and open the target file
  nextTick(() => {
    // Watch for sortedFiles to be populated
    const unwatch = watch(
      () => sortedFiles.value,
      (files) => {
        if (files && files.length > 0) {
          const targetIdx = files.map(v => normalize(v.fullpath)).indexOf(normalize(targetFile))
          if (targetIdx !== -1) {
            unwatch()
            nextTick(() => {
              console.log('Found target file in stack view:', targetFile, 'at index', targetIdx)
              scrollToIndex(targetIdx)
              // 应用级预览只依赖 previewIdx，不需要等 DOM 渲染完再模拟点击
              previewIdx.value = targetIdx
              previewing.value = true
            })
          }
        }
      },
      { immediate: true }
    )

    // Auto-cleanup after 5 seconds if file not found
    setTimeout(() => {
      unwatch()
    }, 5000)
  })
})


</script>
<template>
  <ASpin :spinning="spinning" size="large">
    <MultiSelectKeep :show="global.keepMultiSelect || !!multiSelectedIdxs.length"
       @clear-all-selected="onClearAllSelected" @select-all="onSelectAll"
      @reverse-select="onReverseSelect" />
    <ASelect style="display: none"></ASelect>

    <div ref="stackViewEl" @dragover.prevent @drop.prevent="onDrop($event)" class="container">
      <AModal v-model:visible="showGenInfo" width="70vw" mask-closable @ok="showGenInfo = false">
        <template #cancelText />
        <ASkeleton active :loading="!q.isIdle">
          <div style="
                width: 100%;
                word-break: break-all;
                white-space: pre-line;
                max-height: 70vh;
                overflow: auto;
                z-index: 9999;
              " @dblclick="copy2clipboardI18n(imageGenInfo)">
            <div class="hint">{{ $t('doubleClickToCopy') }}</div>
            {{ imageGenInfo }}
          </div>
        </ASkeleton>
      </AModal>
      <div class="location-bar">
        <div class="breadcrumb" :style="{ flex: isLocationEditing ? 1 : '' }" >
          <AInput v-if="isLocationEditing" style="flex: 1" v-model:value="locInputValue" @click.stop @keydown.stop
            @press-enter="onLocEditEnter" allow-clear></AInput>
          <a-breadcrumb style="flex: 1" v-else>
            <a-breadcrumb-item v-for="(item, idx) in stack" :key="idx">
              <a @click.prevent="back(idx)">{{ item.curr === '/' ? $t('root') : item.curr.replace(/:\/$/, $t('drive'))
                }}</a>
            </a-breadcrumb-item>
          </a-breadcrumb>

          <AButton size="small" v-if="isLocationEditing" @click="onLocEditEnter" type="primary">{{ $t('go') }}</AButton>
          <div v-else class="location-act">
            <a @click.prevent="backToLastUseTo" style="margin: 0 8px 16px 0;" v-if="mode === 'scanned-fixed'"><ArrowLeftOutlined /></a>
            <a @click.prevent="copyLocation" class="copy">{{ $t('copy') }}</a>
            <a @click.prevent.stop="onEditBtnClick">{{ $t('edit') }}</a>
          </div>
        </div>
        <div class="actions">
          <a class="opt" @click.prevent="refresh"> {{ $t('refresh') }} </a>
          <a class="opt" @click.prevent="onTiktokViewClick">{{ $t('TikTok View') }}</a>
          <a class="opt" @click.prevent="openSmartOrganizeConfig(currLocation)" :title="$t('smartOrganizeHint')">{{ $t('smartOrganize') }}</a>
          <a-dropdown>
            <a class="opt" @click.prevent>
              {{ $t('search') }}
              <down-outlined />
            </a>
            <template #overlay>
              <a-menu>
                <a-menu-item key="tag-search">
                  <a @click.prevent="searchInCurrentDir('tag-search')">{{ $t('imgSearch') }}</a>
                </a-menu-item>
                <a-menu-item key="tag-search">
                  <a @click.prevent="searchInCurrentDir('fuzzy-search')">{{ $t('fuzzy-search') }}</a>
                </a-menu-item>
              </a-menu>
            </template>
          </a-dropdown>
          <a class="opt" @click.prevent="onWalkBtnClick" v-if="showWalkButton"> Walk </a>
          <a class="opt" @click.prevent.stop="selectAll"> {{ $t('selectAll') }} </a>
          <a-dropdown>
            <a class="opt" @click.prevent>
              {{ $t('quickMove') }}
              <down-outlined />
            </a>
            <template #overlay>
              <a-menu>
                <a-menu-item v-for="item in global.quickMovePaths" :key="item.dir">
                  <a @click.prevent="quickMoveTo(item.dir)">{{ item.zh }}</a>
                </a-menu-item>
              </a-menu>
            </template>
          </a-dropdown>
          <a-dropdown :trigger="['click']" v-model:visible="moreActionsDropdownShow" placement="bottomLeft"
            :getPopupContainer="(trigger: any) => trigger.parentNode as HTMLDivElement">
            <a class="opt" @click.prevent>
              {{ $t('more') }}
              <a-tooltip v-if="folderSortHint && folderSortIcon" :title="folderSortTip">
                <span class="folder-sort-hint">
                  <component :is="folderSortIcon.icon" />
                  <component :is="folderSortIcon.dir" v-if="folderSortIcon.dir" class="folder-sort-dir" />
                </span>
              </a-tooltip>
            </a>
            <template #overlay>
              <div style="
                    width: 512px;
                    background: var(--zp-primary-background);
                    padding: 16px;
                    border-radius: 4px;
                    box-shadow: 0 0 4px var(--zp-secondary-background);
                    border: 1px solid var(--zp-secondary-background);
                  ">
                <a-form v-bind="{
                  labelCol: { span: 10 },
                  wrapperCol: { span: 14 }
                }">
                  <a-form-item :label="$t('gridCellWidth')">
                    <GridCellLevelSlider v-model:value="cellTarget" />
                  </a-form-item>
                  <a-form-item :label="$t('sortingMethod')">
                    <search-select v-model:value="sortMethod" @click.stop :conv="sortMethodConv"
                      :options="sortMethods" />
                  </a-form-item>
                  <a-form-item :label="$t('showChangeIndicators')">
                    <a-switch v-model:checked="changeIndchecked" @click="getRawGenParams" />
                  </a-form-item>
                  <a-form-item :label="$t('seedAsChange')">
                    <a-switch v-model:checked="seedChangeChecked" :disabled="!changeIndchecked" />
                  </a-form-item>
                  <div style="padding: 4px;">
                    <a @click.prevent="addToSearchScanPathAndQuickMove" >{{
    $t('addToSearchScanPathAndQuickMove') }}</a>
                  </div>
                  <div style="padding: 4px;">
                    <a @click.prevent="openFolder(currLocation + '/')">{{ $t('openWithLocalFileBrowser') }}</a>
                  </div>
                  <div style="padding: 4px;">
                    <a @click.prevent="onPollRefreshClick">{{ polling ? $t('stopPollRefresh') : $t('pollRefresh') }}</a>
                  </div>
                  <div style="padding: 4px;" v-if="!isTauri">
                    <a @click.prevent="share">{{ $t('share') }}</a>
                  </div>
                  <div style="padding: 4px;">
                    <a @click.prevent="onCreateFloderBtnClick">{{ $t('createFolder') }}</a>
                  </div>
                  <div style="padding: 4px;">
                    <a @click.prevent="onFlattenFolderClick" style="color: #ff4d4f;">{{ $t('flattenFolder') }}</a>
                  </div>
                </a-form>
              </div>
            </template>
          </a-dropdown>
        </div>
      </div>
      <div v-if="currPage" class="view">
        <RecycleScroller class="file-list" :items="sortedFiles" ref="scroller" @scroll="onScroll"
          :item-size="itemSize.first" key-field="fullpath" :item-secondary-size="itemSize.second"
          :gridItems="gridItems">
          <template v-slot="{ item: file, index: idx, active }">
            <!-- idx 和file有可能丢失 -->
            <file-item :idx="parseInt(idx)" :file="file" :active="active"
              v-model:show-menu-idx="showMenuIdx" :selected="multiSelectedIdxs.includes(idx)" :cell-width="cellWidth"
              @file-item-click="onFileItemClick" @dragstart="onFileDragStart" @dragend="onFileDragEnd"
              @context-menu-click="onContextMenuClick"
              @drop-to-folder="onDropToFolder"
              @tiktok-view="(_file, idx) => openTiktokViewWithFiles(sortedFiles, idx)"
              :is-selected-mutil-files="multiSelectedIdxs.length > 1"
              :enable-builtin-preview="false"
              :enable-change-indicator="changeIndchecked"
              :seed-change-checked="seedChangeChecked"
              :get-gen-diff="getGenDiff"
              :get-gen-diff-watch-dep="getGenDiffWatchDep"
              :cover-files="dirCoverCache.get(file.fullpath)"/>
          </template>
          <template #after>
            <div style="padding: 16px 0 512px;">
              <AButton v-if="props.mode === 'walk'" @click="loadNextDir" :loading="loadNextDirLoading" block type="primary"
                :disabled="!canLoadNext" ghost>
                {{ $t('loadNextPage') }}</AButton>
            </div>
          </template>

        </RecycleScroller>
        <div v-if="previewing" class="preview-switch">
          <LeftCircleOutlined @click="previewImgMove('prev')" :class="{ disable: !canPreview('prev') }" />
          <RightCircleOutlined @click="previewImgMove('next')" :class="{ disable: !canPreview('next') }" />
        </div>
        <FullscreenPreview :files="sortedFiles" :preview-idx="previewIdx" :previewing="previewing"
          @visible-change="onPreviewVisibleChange" />
      </div>
    </div>
    <BaseFileListInfo :file-num="sortedFiles.length" :selected-file-num="multiSelectedIdxs.length" />
  </ASpin>
</template>
<style lang="scss" scoped>

.location-act {
  margin-left: 8px;

  .copy {
    margin-right: 4px;
  }

  @media (max-width: 768px) {
    display: flex;
    flex-direction: column;

    &>*,
    .copy {
      margin: 2px;
    }
  }
}

.breadcrumb {
  display: flex;
  align-items: center;

  &>* {
    margin-right: 4px;
  }

  @media (max-width: 768px) {
    width: 100%;

    .ant-breadcrumb>* {
      display: inline-block;
    }
  }
}

.container {
  background: var(--zp-secondary-background);
  height: var(--pane-max-height);
}

.has-info-panel .container {
  display: flex;
  flex-direction: column;

  .location-bar, .actions {
    flex-wrap: wrap;
  }

  .breadcrumb, .actions {
    max-width: 100%;
    overflow-wrap: anywhere;
  }

  .location-act {
    flex-shrink: 0;
  }

  .view {
    flex: 1;
    min-height: 0;
  }
}

.location-bar {
  padding: 4px 16px;
  background: var(--zp-primary-background);
  border-bottom: 1px solid var(--zp-border);
  display: flex;
  align-items: center;
  justify-content: space-between;

  @media (max-width: 768px) {
    flex-direction: column;

    ::-webkit-scrollbar {
      height: 2px; // 滚动条宽度
      background-color: var(--zp-secondary-variant-background); // 滚动条背景颜色
    }

    .actions {
      padding: 4px 0;
      width: 100%;
      overflow: auto;
      display: flex;
      align-items: center;

      &>* {
        flex-shrink: 0;
      }
    }
  }

  .actions {
    display: flex;
    align-items: center;
    flex-shrink: 0;
  }

  a.opt {
    margin-left: 8px;
  }

  .folder-sort-hint {
    display: inline-flex;
    align-items: center;
    margin-left: 3px;
    font-size: 12px;
    opacity: 0.7;
    vertical-align: -1px;

    .folder-sort-dir {
      font-size: 10px;
      margin-left: 1px;
    }
  }
}

.view {
  padding: 8px;
  height: calc(100vh - 48px);

  .file-list {
    list-style: none;
    padding: 8px;
    height: 100%;
    overflow: auto;
  }
}

.hint {
  padding: 4px;
  border: 4px;
  background: var(--zp-secondary-background);
  border: 1px solid var(--zp-border);
}
</style>
