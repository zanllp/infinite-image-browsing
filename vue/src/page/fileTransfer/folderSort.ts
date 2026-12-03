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

/**
 * Sorting method for a folder: its own entry, else the nearest ancestor's entry,
 * else the fallback.
 */
export function resolveFolderSort (map: Record<string, SortMethod>, folder: string, fallback: SortMethod): SortMethod {
  return resolveFrom(map, normalizeFolderKey(folder), fallback, true)
}

/**
 * Sorting method a folder gets without an entry of its own: the nearest ancestor's entry,
 * else the fallback. Its own entry is skipped.
 */
export function resolveInheritedSort (map: Record<string, SortMethod>, folder: string, fallback: SortMethod): SortMethod {
  return resolveFrom(map, normalizeFolderKey(folder), fallback, false)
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

function resolveFrom (map: Record<string, SortMethod>, normalizedKey: string, fallback: SortMethod, includeOwn: boolean): SortMethod {
  let key = normalizedKey
  if (!includeOwn) {
    key = parentFolderKey(key)
    if (key === normalizedKey) {
      return fallback
    }
  }
  while (key) {
    if (Object.prototype.hasOwnProperty.call(map, key)) {
      return map[key]
    }
    const parent = parentFolderKey(key)
    if (parent === key) {
      break
    }
    key = parent
  }
  return fallback
}
