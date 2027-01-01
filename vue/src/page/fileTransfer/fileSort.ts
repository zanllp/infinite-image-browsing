import type { FileNodeInfo } from '@/api/files'
import { t } from '@/i18n'
import { shuffle } from 'lodash-es'
import { SearchSelectConv } from 'vue3-ts-util'

export const sortMethodMap = (): Record<SortMethod, string> => ({
  'date-asc': t('sortByDateAscending'),
  'date-desc': t('sortByDateDescending'),
  'name-asc': t('sortByNameAscending'),
  'name-desc': t('sortByNameDescending'),
  'size-asc': t('sortBySizeAscending'),
  'size-desc': t('sortBySizeDescending'),
  'created-time-asc': t('sortByCreatedDateAscending'),
  'created-time-desc': t('sortByCreatedDateDescending'),
  shuffle: t('sortByShuffle')
})
export enum SortMethod {
  DATE_ASC = 'date-asc',
  DATE_DESC = 'date-desc',
  NAME_ASC = 'name-asc',
  NAME_DESC = 'name-desc',
  SIZE_ASC = 'size-asc',
  SIZE_DESC = 'size-desc',
  CREATED_TIME_ASC = 'created-time-asc',
  CREATED_TIME_DESC = 'created-time-desc',
  SHUFFLE = 'shuffle'
}

export const sortMethods = Object.values(SortMethod) as SortMethod[]


export const sortMethodConv: SearchSelectConv<SortMethod> = {
  value: (v) => v,
  text: (v) => sortMethodMap()[v].toLocaleLowerCase()
}
type FileList = FileNodeInfo[]

const compareByType = (a: FileNodeInfo, b: FileNodeInfo) => {
  const sa = a.type === 'dir' ? 1 : 0
  const sb = b.type === 'dir' ? 1 : 0
  return sb - sa
}

const compareByName = (a: FileNodeInfo, b: FileNodeInfo) => {
  const an = a.name.toLowerCase()
  const bn = b.name.toLowerCase()
  return an.localeCompare(bn)
}

const compareByNameTiebreaker = (a: FileNodeInfo, b: FileNodeInfo) => {
  const result = compareByName(a, b)
  if (result !== 0) return result
  return a.name < b.name ? -1 : a.name > b.name ? 1 : 0
}

const compareStrings = (a: string, b: string) => a < b ? -1 : a > b ? 1 : 0

type TimestampSortValue =
  | { kind: 'raw'; value: number }
  | { kind: 'display'; value: string }

// Keep raw and display-only entries in deterministic groups. Parsing display
// strings would make mixed comparisons timezone-dependent and can be cyclic.
const timestampSortValue = (raw: number | undefined, display: string | undefined): TimestampSortValue => {
  if (typeof raw === 'number' && Number.isFinite(raw)) return { kind: 'raw', value: raw }
  // Windows drive entries can omit the display fields altogether.
  return { kind: 'display', value: typeof display === 'string' ? display : '' }
}

const compareTimestamps = (
  aRaw: number | undefined,
  bRaw: number | undefined,
  aDisplay: string | undefined,
  bDisplay: string | undefined
) => {
  const aValue = timestampSortValue(aRaw, aDisplay)
  const bValue = timestampSortValue(bRaw, bDisplay)
  if (aValue.kind !== bValue.kind) return aValue.kind === 'raw' ? -1 : 1
  if (aValue.kind === 'raw' && bValue.kind === 'raw') {
    return aValue.value < bValue.value ? -1 : aValue.value > bValue.value ? 1 : 0
  }
  if (aValue.kind === 'display' && bValue.kind === 'display') {
    return compareStrings(aValue.value, bValue.value)
  }
  return 0
}

const compareByDate = (a: FileNodeInfo, b: FileNodeInfo) => {
  return compareTimestamps(a.mtime, b.mtime, a.date, b.date) || compareByNameTiebreaker(a, b)
}

const compareByCreatedDate = (a: FileNodeInfo, b: FileNodeInfo) => {
  return compareTimestamps(a.ctime, b.ctime, a.created_time, b.created_time) || compareByNameTiebreaker(a, b)
}

const compareBySize = (a: FileNodeInfo, b: FileNodeInfo) => {
  return a.bytes - b.bytes
}

export const sortFiles = (files: FileList, method: SortMethod) => {
  const compare = (a: FileNodeInfo, b: FileNodeInfo) => {
    switch (method) {
      case SortMethod.DATE_ASC:
        return compareByDate(a, b)
      case SortMethod.DATE_DESC:
        return compareByDate(b, a)
      case SortMethod.CREATED_TIME_ASC:
        return compareByCreatedDate(a, b)
      case SortMethod.CREATED_TIME_DESC:
        return compareByCreatedDate(b, a)
      case SortMethod.NAME_ASC:
        return compareByName(a, b)
      case SortMethod.NAME_DESC:
        return compareByName(b, a)
      case SortMethod.SIZE_ASC:
        return compareBySize(a, b)
      case SortMethod.SIZE_DESC:
        return compareBySize(b, a)
      case SortMethod.SHUFFLE:
        return 0
      default:
        throw new Error(`Invalid sort method: ${method}`)
    }
  }
  if (method === SortMethod.SHUFFLE) {
    const dirs = shuffle(files.filter(v => v.type === 'dir'))
    const items = shuffle(files.filter(v => v.type !== 'dir'))
    return dirs.concat(items)
  }
  return files.slice().sort((a, b) => compareByType(a, b) || compare(a, b))
}
