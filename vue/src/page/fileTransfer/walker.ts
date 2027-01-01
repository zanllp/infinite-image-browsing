import { FileNodeInfo, getTargetFolderFiles, batchGetFilesInfo } from '@/api/files'
import { first, isEqual } from 'lodash-es'
import { SortMethod, sortFiles } from './fileSort'
import { isMediaFile } from '@/util'
import { ref, Ref } from 'vue'

interface TreeNode {
  children: TreeNode[]
  info: FileNodeInfo
  loaded: boolean
}

// /files and the batch endpoint can differ in is_under_scanned_path. That flag
// describes scan-root membership, not a file change, so ignore it here.
const fileInfoForComparison = (info: FileNodeInfo) => ({
  type: info.type,
  name: info.name,
  fullpath: info.fullpath,
  date: info.date,
  created_time: info.created_time,
  mtime: info.mtime,
  ctime: info.ctime,
  size: info.size,
  bytes: info.bytes
})

const collectLoadedDirectories = (node: TreeNode, directories: TreeNode[] = []): TreeNode[] => {
  if (node.info.type === 'dir' && node.loaded) directories.push(node)
  for (const child of node.children) {
    if (child.info.type === 'dir') collectLoadedDirectories(child, directories)
  }
  return directories
}

const hasSameFiles = (node: TreeNode, files: FileNodeInfo[]) => {
  if (node.children.length !== files.length) return false
  const currentByPath = new Map(files.map(file => [file.fullpath, file]))
  return node.children.every(child => {
    const current = currentByPath.get(child.info.fullpath)
    if (!current) return false
    return isEqual(fileInfoForComparison(child.info), fileInfoForComparison(current))
  })
}

export class Walker {
  root: TreeNode
  execQueue: { fn: () => Promise<TreeNode>; info: FileNodeInfo }[] = []
  walkerInitPromsie: Promise<void>
  constructor(private entryPath: string, private sortMethod = SortMethod.CREATED_TIME_DESC) {
    this.root = {
      children: [],
      loaded: false,
      info: {
        name: this.entryPath,
        size: '-',
        bytes: 0,
        created_time: '',
        is_under_scanned_path: true,
        date: '',
        type: 'dir',
        fullpath: this.entryPath
      }
    }
    this.walkerInitPromsie = new Promise((resolve) => {
      batchGetFilesInfo([this.entryPath]).then(async (res) => {
        this.root.info = res[this.entryPath]
        await this.fetchChildren(this.root)
        resolve()
      })
    })

  }


  reset () {
    this.root.loaded = false
    this.root.children = []
    return this.fetchChildren(this.root)
  }

  get images () {
    const getImg = (node: TreeNode): FileNodeInfo[] => {
      return node.children
        .map((child) => {
          if (child.info.type === 'dir') {
            return getImg(child)
          }
          if (isMediaFile(child.info.name)) {
            return child.info
          }
        })
        .filter((v) => v)
        .flat(1) as FileNodeInfo[]
    }
    return getImg(this.root)
  }

  get isCompleted () {
    return this.execQueue.length === 0
  }

  private async fetchChildren (par: TreeNode): Promise<TreeNode> {
    // console.log('fetch', par.info.fullpath)
    const { files } = await getTargetFolderFiles(par.info.fullpath)
    par.children = sortFiles(files, this.sortMethod).map((v) => ({
      info: v,
      children: [],
      loaded: false
    }))
    par.loaded = true
    this.execQueue.shift()
    this.execQueue.unshift(
      ...par.children
        .filter((v) => v.info.type === 'dir')
        .map((v) => ({
          fn: () => this.fetchChildren(v),
          ...v
        }))
    ) // 用队列来实现dfs
    return par
  }
  async next () {
    await this.walkerInitPromsie
    const pkg = first(this.execQueue)
    if (!pkg) {
      return null
    }
    const res = await pkg.fn() // 这边调用时vue响应式没工作
    this.execQueue = this.execQueue.slice()
    this.root = { ...this.root }
    return res
  }

  /**
   * Reload only directories whose contents have already been loaded and compare
   * their entries, including raw timestamps. Unloaded subdirectories stay lazy.
   *
   * @returns whether the loaded tree is out of date
   */
  async isExpired () {
    const directories = collectLoadedDirectories(this.root)
    // Check parents before children and stop at the first confirmed difference so
    // a type change does not cause a request for the old child path. A failed
    // listing still rejects instead of triggering a rebuild.
    for (const directory of directories) {
      const { files } = await getTargetFolderFiles(directory.info.fullpath)
      if (!hasSameFiles(directory, files)) return true
    }
    return false
  }


  /**
   * 丝滑更新, 需要在在面接受新的walker
   * currPos: 当前浏览到的位置， 如果太多可能导致加载太慢，需要避免
   */
  async seamlessRefresh (currPos: number, cannelled: Ref<boolean> = ref(false)) {
    const startTime = performance.now();
    const newWalker = new Walker(this.entryPath, this.sortMethod)
    await newWalker.walkerInitPromsie
    while (!newWalker.isCompleted && newWalker.images.length < currPos) {
      if (cannelled.value) {
        throw new Error('canceled')
        
      }
      await newWalker.next()
    }
    const endTime = performance.now();
    console.log('seamlessRefresh currPos:', currPos, 'Time taken:', (endTime - startTime).toFixed(0), 'ms');
    return newWalker
  }

}
