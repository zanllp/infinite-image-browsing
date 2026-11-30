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
  let key = normalizeFolderKey(folder)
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
