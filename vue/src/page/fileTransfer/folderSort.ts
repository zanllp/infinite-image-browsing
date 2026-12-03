import type { SortMethod } from './fileSort'

// Pure helpers, no Vue/store imports (also loaded by tests/folderSort.test.cjs).

const driveRoot = /^[a-zA-Z]:\/?$/

/** Normalizes a folder path to the key used in folderSortMethods. */
export function normalizeFolderKey (path: string): string {
  if (!path) {
    return ''
  }
  let key = path.replace(/\\/g, '/').replace(/\/+/g, '/')
  if (key === '/') {
    return key
  }
  if (driveRoot.test(key)) {
    return key.slice(0, 2) + '/'
  }
  return key.replace(/\/+$/, '')
}

/** Parent key of a normalized folder key; the root maps to itself, '' means no parent. */
function parentFolderKey (key: string): string {
  if (key === '/' || driveRoot.test(key)) {
    return key
  }
  const idx = key.lastIndexOf('/')
  if (idx < 0) {
    return ''
  }
  if (idx === 0) {
    return '/'
  }
  const parent = key.slice(0, idx)
  return /^[a-zA-Z]:$/.test(parent) ? parent + '/' : parent
}

/** Where a folder's sorting method comes from: the key of the entry, or null for the fallback. */
export interface FolderSortSource {
  method: SortMethod
  from: string | null
}

/** What the toolbar shows for a folder whose sorting differs from the default. */
export interface FolderSortHint {
  method: SortMethod
  /** key of the entry the method comes from */
  from: string
  /** the entry is the folder's own, not inherited */
  own: boolean
}

/**
 * Sorting method for a folder: its own entry, else the nearest ancestor's entry,
 * else the fallback.
 */
export function resolveFolderSort (map: Record<string, SortMethod>, folder: string, fallback: SortMethod): SortMethod {
  return resolveFolderSortSource(map, folder, fallback).method
}

/** Like resolveFolderSort, but also tells which entry the method comes from. */
export function resolveFolderSortSource (map: Record<string, SortMethod>, folder: string, fallback: SortMethod): FolderSortSource {
  return resolveFrom(map, normalizeFolderKey(folder), fallback, true)
}

/**
 * Sorting method a folder gets without an entry of its own: the nearest ancestor's entry,
 * else the fallback. Its own entry is skipped.
 */
export function resolveInheritedSort (map: Record<string, SortMethod>, folder: string, fallback: SortMethod): SortMethod {
  return resolveFrom(map, normalizeFolderKey(folder), fallback, false).method
}

/**
 * Applies the sorting method picked for a folder. Picking what the folder would inherit anyway
 * removes its own entry, so it inherits again (also from later changes of its parent); any
 * other pick is saved. Mutates the map.
 */
export function applyFolderSortChoice (map: Record<string, SortMethod>, folder: string, method: SortMethod, fallback: SortMethod): void {
  const key = normalizeFolderKey(folder)
  if (!key) {
    return
  }
  if (method === resolveInheritedSort(map, key, fallback)) {
    delete map[key]
  } else {
    map[key] = method
  }
}

/**
 * The toolbar hint for a folder: null when the pane's method equals the fallback (or is not what the
 * map gives this folder, e.g. right after a change that is not saved), else the method with its source.
 */
export function resolveFolderSortHint (map: Record<string, SortMethod>, folder: string, current: SortMethod, fallback: SortMethod): FolderSortHint | null {
  if (current === fallback) {
    return null
  }
  const source = resolveFolderSortSource(map, folder, fallback)
  if (source.from === null || source.method !== current) {
    return null
  }
  return { method: current, from: source.from, own: source.from === normalizeFolderKey(folder) }
}

function resolveFrom (map: Record<string, SortMethod>, normalizedKey: string, fallback: SortMethod, includeOwn: boolean): FolderSortSource {
  let key = normalizedKey
  if (!includeOwn) {
    key = parentFolderKey(key)
    if (key === normalizedKey) {
      return { method: fallback, from: null }
    }
  }
  while (key) {
    if (Object.prototype.hasOwnProperty.call(map, key)) {
      return { method: map[key], from: key }
    }
    const parent = parentFolderKey(key)
    if (parent === key) {
      break
    }
    key = parent
  }
  return { method: fallback, from: null }
}
