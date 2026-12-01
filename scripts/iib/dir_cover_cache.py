import os
from scripts.iib.db.datamodel  import DirCoverCache, DataBase
from scripts.iib.tool import get_created_date_by_stat, get_formatted_date, is_valid_media_path, get_video_type, birthtime_sort_key_fn

COVER_COUNT = 4
# a folder without direct media tries at most this many subfolders per level (nesting: DirCoverCache.MAX_DEPTH)
MAX_SUBFOLDERS = 32
# upper bound of the subfolders one cover is built from; a cache hit costs one stat call each, plus one for the folder
MAX_DEP_DIRS = 64

def get_top_4_media_info(folder_path):
    """
    获取给定文件夹路径下的前4个媒体文件的完整路径。

    参数:
    folder_path (str): 文件夹的路径。

    返回值:
    list: 包含前4个媒体文件完整路径的列表。
    """
    conn = DataBase.get_conn()
    if DirCoverCache.is_cache_expired(conn, folder_path):
        media_files, dep_dirs = build_cover(folder_path)
        DirCoverCache.cache_media_files(conn, folder_path, media_files, dep_dirs)
    else:
        media_files = DirCoverCache.get_cached_media_files(conn, folder_path)

    return media_files[:COVER_COUNT]

def build_cover(folder_path):
    """
    Cover of a folder and the subfolders it was built from (for cache invalidation).

    A folder with direct media takes its own files. Otherwise the cover is composed from its
    subfolders: the first item of each of the first 4 subfolders with a cover, then the second
    items, and so on, until 4 items. Subtrees are disjoint, so the items cannot repeat.
    At most MAX_DEP_DIRS subfolders are visited; the rest of the tree does not take part.

    返回值:
    tuple: (媒体文件列表, {参与计算的子文件夹路径: 扫描前的 mtime_ns})
    """
    dep_dirs = {}
    return _compose_cover(folder_path, 0, dep_dirs), dep_dirs

def _compose_cover(folder_path, depth, dep_dirs):
    if depth > 0:
        # taken before the scan, so a change during the scan shows up as a changed mtime later
        dep_dirs[folder_path] = os.stat(folder_path).st_mtime_ns
    with os.scandir(folder_path) as it:
        entries = sorted(it, key=birthtime_sort_key_fn, reverse=True)
    media_files = get_media_files_from_entries(entries)
    if media_files or depth >= DirCoverCache.MAX_DEPTH:
        return media_files

    subfolders = [e for e in entries if e.is_dir(follow_symlinks=False) and not e.name.startswith(".")]
    covers = []
    for entry in subfolders[:MAX_SUBFOLDERS]:
        if len(dep_dirs) >= MAX_DEP_DIRS:
            break
        try:
            cover = _compose_cover(entry.path, depth + 1, dep_dirs)
        except OSError:  # vanished or unreadable while building
            continue
        if cover:
            covers.append(cover)
        if len(covers) >= COVER_COUNT:
            break

    items = []
    for k in range(COVER_COUNT):
        for cover in covers:
            if k < len(cover) and len(items) < COVER_COUNT:
                items.append(cover[k])
    return items

def get_media_files_from_entries(entries):
    media_files = []
    for entry in entries:
        if entry.is_file() and is_valid_media_path(entry.path):
            name = os.path.basename(entry.path)
            stat = entry.stat()
            date = get_formatted_date(stat.st_mtime)
            created_time = get_created_date_by_stat(stat)
            media_files.append({
                "fullpath": entry.path,
                "media_type": "video" if get_video_type(entry.path) else "image",
                "type": "file",
                "date": date,
                "created_time": created_time,
                "name": name,
            })
        if len(media_files) >= COVER_COUNT:
            break

    return media_files
