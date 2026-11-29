"""
Image groups: pixel duplicates and near duplicates by image hash.

A background job hashes the images that have no current hash yet (see ``image_hash.py``) and stores
the result in the table ``image_hash``. It then compares the images that are not paired yet (new or with a
changed hash) with all hashed images and stores the pairs of pHashes at most MAX_THRESHOLD bits apart in
``image_hash_pair``, so only new images are compared; ``image_hash.paired`` marks the images that are done.
A request compares nothing: it reads the hashes and the pairs and builds the groups from them.

- pixel groups: images with the same ``pixel_sha`` (identical decoded pixels),
- near groups: connected components of the pairs with distance <= threshold that contain at least two
  different ``pixel_sha`` (purely pixel-identical groups are pixel groups only). Flat images have no
  pHash and take no part in near groups. Images that are not paired yet are not grouped with others.

The job decodes in a few threads of the server process (``IIB_IMAGE_HASH_THREADS``, default 3, 1 to 8).
Images it cannot read for a transient reason (missing file, permissions, I/O) are not stored; the process
remembers them, so they do not count as pending again until the server restarts or a new job tries them.

numpy is an optional dependency of IIB: it is imported when a route needs it, and the routes answer with
an error (500) where it is missing.

Routes (all below ``{db_api_base}``): ``image_groups_state``, ``image_groups_job_start``,
``image_groups_job_status``, ``image_groups_job_cancel`` and ``image_groups``.
"""
import asyncio
import os
import sqlite3
import threading
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from typing import Callable, Dict, List, Optional, Tuple

from fastapi import Depends, FastAPI, HTTPException
from pydantic import BaseModel

from scripts.iib import image_hash
from scripts.iib.db.datamodel import DataBase, Image, ImageHash, commit_with_retry
from scripts.iib.image_hash import HASH_VERSION
from scripts.iib.logger import logger
from scripts.iib.tool import get_audio_type, get_video_type

DEFAULT_THREADS = 3
MAX_THREADS = 8
BATCH_SIZE = 8  # images per task: small, so little work runs on after a cancel
CANCEL_POLL = 0.25  # seconds between looks at the cancel flag while batches run
CANCEL_GRACE = 10.0  # seconds a cancelled job waits for the running batches before it lets them go
WRITE_RETRY_DELAYS = (0.5, 1.0, 2.0, 4.0, 4.0)  # seconds between writes while SQLite reports a locked database
SQL_BATCH = 900  # SQLite default max variable number is 999
MAX_THRESHOLD = 12
PREVIEW_IMAGES = 4  # file infos per group in the response; the paths of all members come with it
JOBS_MAX = 20
PAIR_ROWS = 2000  # unpaired images compared per commit
PAIR_BUFFER = 500_000  # found pairs held before they are written
PAIR_FETCH = 200_000  # stored pairs read at a time
FAIL_LOG_MAX = 20  # images named in the log per job and kind (skipped, failed)

_JOBS: Dict[str, Dict] = {}  # in insertion order, the oldest are dropped
_JOBS_LOCK = threading.Lock()
_ACTIVE: Dict[str, Optional[str]] = {"job_id": None}
_TASKS = set()  # keeps the background tasks referenced until they are done

# images a job could not read for a transient reason: id -> (size, date) of the image row at that time
_SKIPPED: Dict[int, Tuple[Optional[int], Optional[str]]] = {}
_SKIPPED_LOCK = threading.Lock()


def _ensure_deps() -> None:
    try:
        import numpy  # noqa: F401
    except Exception as e:
        raise HTTPException(
            status_code=500,
            detail=f"Image groups require numpy. Please install it. import_error={type(e).__name__}: {e}",
        )


def _thread_count() -> int:
    try:
        n = int(os.getenv("IIB_IMAGE_HASH_THREADS", "") or DEFAULT_THREADS)
    except ValueError:
        n = DEFAULT_THREADS
    return max(1, min(MAX_THREADS, n))


# ---------------------------------------------------------------- jobs (in memory)


def _job_update(job_id: str, **fields) -> None:
    with _JOBS_LOCK:
        _JOBS.setdefault(job_id, {"job_id": job_id}).update(fields)
        while len(_JOBS) > JOBS_MAX:
            del _JOBS[next(iter(_JOBS))]


def _job_get(job_id: Optional[str]) -> Optional[Dict]:
    with _JOBS_LOCK:
        j = _JOBS.get(job_id)
        return dict(j) if j else None


def _active_job() -> Optional[Dict]:
    j = _job_get(_ACTIVE["job_id"])
    return j if j and j["status"] in ("queued", "running") else None


def _cancel_requested(job_id: str) -> bool:
    return bool((_job_get(job_id) or {}).get("cancel_requested"))


# ---------------------------------------------------------------- database access


Item = Tuple[int, str, Optional[int], Optional[str]]  # id, path, size, date


def _is_video_or_audio(path) -> bool:
    return isinstance(path, str) and (get_video_type(path) is not None or get_audio_type(path) is not None)


def _scan_hash_state(conn, path_ok: Optional[Callable[[str], bool]] = None):
    """(hashed, failed, pending items, skipped items, unpaired) of the image table.

    Skipped items are the ones this process could not read for a transient reason; they are neither
    pending nor hashed. unpaired: hashed images that are not compared with the others yet. Videos, audio
    and (with access control) paths outside the allowed ones are left out.
    """
    rows = conn.execute(
        """SELECT i.id, i.path, i.size, i.date, h.status, h.version, h.size, h.date, h.paired
           FROM image i LEFT JOIN image_hash h ON h.image_id = i.id"""
    ).fetchall()  # the read lock is released before the (slow) filtering below
    with _SKIPPED_LOCK:
        # forget skips of images that are gone or changed, so the memory does not grow with the library
        current = {r[0]: (r[2], r[3]) for r in rows}
        for image_id in [k for k, v in _SKIPPED.items() if current.get(k) != v]:
            del _SKIPPED[image_id]
        skipped_ids = set(_SKIPPED)
    hashed = failed = unpaired = 0
    pending: List[Item] = []
    skipped: List[Item] = []
    for image_id, path, size, date, status, version, h_size, h_date, paired in rows:
        if _is_video_or_audio(path) or (path_ok is not None and not path_ok(path)):
            continue
        if version == HASH_VERSION and h_size == size and h_date == date and status in ("ok", "fail"):
            if status == "ok":
                hashed += 1
                unpaired += not paired
            else:
                failed += 1
        else:
            (skipped if image_id in skipped_ids else pending).append((image_id, path, size, date))
    return hashed, failed, pending, skipped, unpaired


def _state_counts(conn, path_ok=None) -> Dict:
    hashed, failed, pending, skipped, unpaired = _scan_hash_state(conn, path_ok)
    total = hashed + failed + len(pending) + len(skipped)
    return {
        "total": total,
        "hashed": hashed,
        "failed": failed,
        "pending": len(pending),
        "skipped": len(skipped),
        "unpaired": unpaired,
    }


def _retry_locked(fn):
    """Run fn, repeating it while SQLite reports a locked database (busy_timeout comes first)."""
    for delay in (*WRITE_RETRY_DELAYS, None):
        try:
            return fn()
        except sqlite3.OperationalError as e:
            message = str(e).lower()
            if delay is None or ("locked" not in message and "busy" not in message):
                raise
            logger.warning("[image_groups] database is locked, retrying in %.1fs (%s)", delay, e)
            time.sleep(delay)


def _write_results(items: Dict[int, Item], results: List[tuple]) -> None:
    rows = [
        (image_id, sha, phash, gray, HASH_VERSION, *items[image_id][2:], status, error)
        for image_id, status, sha, phash, gray, error in results
    ]

    def write():
        conn = DataBase.get_conn()
        try:
            ImageHash.upsert_many(conn, rows)
            commit_with_retry(conn)
        except BaseException:
            conn.rollback()
            raise

    _retry_locked(write)


# ---------------------------------------------------------------- pairing


def _write_pairs(pairs: List[tuple], paired_ids: List[int]) -> None:
    def write():
        conn = DataBase.get_conn()
        try:
            conn.executemany("INSERT OR IGNORE INTO image_hash_pair (a, b, distance) VALUES (?, ?, ?)", pairs)
            for i in range(0, len(paired_ids), SQL_BATCH):
                batch = paired_ids[i : i + SQL_BATCH]
                marks = ",".join("?" * len(batch))
                conn.execute(f"UPDATE image_hash SET paired = 1 WHERE image_id IN ({marks})", batch)
            commit_with_retry(conn)
        except BaseException:
            conn.rollback()
            raise

    _retry_locked(write)


def _pair_unpaired(job_id: str) -> bool:
    """Compare the unpaired images with all hashed ones and store the close pairs; False if cancelled.

    Every hashed image counts, whatever the access control says: the hashes exist only for images the job
    was allowed to read, and a request filters the pairs again. Done images stay paired after a cancel.
    """
    import numpy as np

    rows = _retry_locked(
        lambda: DataBase.get_conn()
        .execute(
            """SELECT h.image_id, h.phash, h.paired FROM image_hash h JOIN image i ON i.id = h.image_id
               WHERE h.status = 'ok' AND h.version = ? AND h.size IS i.size AND h.date IS i.date
               ORDER BY h.image_id""",
            (HASH_VERSION,),
        )
        .fetchall()
    )
    flat = [r[0] for r in rows if r[1] is None and not r[2]]  # no pHash, nothing to compare
    nodes = [r for r in rows if r[1] is not None]
    ids = np.array([r[0] for r in nodes], dtype=np.int64)
    phash = np.array([r[1] for r in nodes], dtype=np.int64)
    unpaired = np.array([not r[2] for r in nodes], dtype=bool)
    todo = np.flatnonzero(unpaired)
    _job_update(job_id, phase="pairing", pair_done=0, pair_total=len(todo))
    if not len(todo) and not flat:
        return True
    found: List[tuple] = []
    buffered = flushed = 0

    def flush(end: int) -> None:
        nonlocal found, buffered, flushed, flat
        _write_pairs(found, ids[todo[flushed:end]].tolist() + flat)
        found, buffered, flushed, flat = [], 0, end, []
        _job_update(job_id, pair_done=end)

    for end, i, j, dist in image_hash.close_pairs(phash[todo], phash, MAX_THRESHOLD):
        u = todo[i]
        # a pair of two unpaired images is stored by the one with the smaller id
        keep = (j != u) & (~unpaired[j] | (ids[j] > ids[u]))
        a, b = ids[u[keep]], ids[j[keep]]
        found += zip(np.minimum(a, b).tolist(), np.maximum(a, b).tolist(), dist[keep].tolist())
        buffered += int(keep.sum())
        cancelled = _cancel_requested(job_id)
        if cancelled or end - flushed >= PAIR_ROWS or buffered >= PAIR_BUFFER:
            flush(end)
        if cancelled:
            return False
    flush(len(todo))
    return True


# ---------------------------------------------------------------- the hash job


def _take_results(results: List[tuple], by_id: Dict[int, Item], problems: Dict[str, int]) -> List[tuple]:
    """Remember the skipped images, log the problems and return the results to store (all but the skipped)."""
    with _SKIPPED_LOCK:
        for image_id, status, *_ in results:
            if status == "skip":
                _SKIPPED[image_id] = by_id[image_id][2:]
            else:
                _SKIPPED.pop(image_id, None)
    for image_id, status, *_, error in results:
        if status in problems:
            problems[status] += 1
            if problems[status] <= FAIL_LOG_MAX:
                what = "skipped" if status == "skip" else "cannot decode"
                logger.warning("[image_groups] %s %s: %s", what, by_id[image_id][1], error)
    return [r for r in results if r[1] != "skip"]


async def _run_job(job_id: str, path_ok: Optional[Callable[[str], bool]]) -> None:
    executor: Optional[ThreadPoolExecutor] = None
    abandoned = False
    try:
        if _cancel_requested(job_id):
            _job_update(job_id, status="cancelled")
            return
        _job_update(job_id, status="running", phase="hashing")

        def scan():
            state = _retry_locked(lambda: _scan_hash_state(DataBase.get_conn(), path_ok))
            return state[2] + state[3]  # a new job tries the skipped images once more

        items = await asyncio.to_thread(scan)
        _job_update(job_id, total=len(items))
        by_id = {item[0]: item for item in items}
        todo = iter([[(i, p) for i, p, _s, _d in items[k : k + BATCH_SIZE]] for k in range(0, len(items), BATCH_SIZE)])
        workers = _thread_count()
        executor = ThreadPoolExecutor(workers, thread_name_prefix="iib-image-hash")  # threads start on demand
        loop = asyncio.get_running_loop()
        inflight = set()
        done = 0
        problems = {"skip": 0, "fail": 0}
        cancelled_at: Optional[float] = None
        while True:
            # After a cancel no new batch is started; the running ones finish and are written. A read that
            # hangs (a dead network drive) blocks its thread and cannot be interrupted: after CANCEL_GRACE the
            # job gives up on those batches (their results are dropped), so a new job can start.
            if cancelled_at is None and _cancel_requested(job_id):
                cancelled_at = time.monotonic()
            while cancelled_at is None and len(inflight) < workers:
                batch = next(todo, None)
                if batch is None:
                    break
                inflight.add(loop.run_in_executor(executor, image_hash.hash_batch, batch))
            if not inflight:
                break
            finished, inflight = await asyncio.wait(inflight, timeout=CANCEL_POLL, return_when=asyncio.FIRST_COMPLETED)
            if not finished and cancelled_at is not None and time.monotonic() - cancelled_at >= CANCEL_GRACE:
                abandoned = True
                break
            for fut in finished:
                results = fut.result()
                store = _take_results(results, by_id, problems)
                if store:
                    await asyncio.to_thread(_write_results, by_id, store)
                done += len(results)
                _job_update(job_id, done=done, skipped=problems["skip"])
        if max(problems.values()) > FAIL_LOG_MAX:
            logger.warning("[image_groups] %d images skipped, %d cannot be decoded", problems["skip"], problems["fail"])
        cancelled = cancelled_at is not None
        if not cancelled:
            cancelled = not await asyncio.to_thread(_pair_unpaired, job_id)
        _job_update(job_id, status="cancelled" if cancelled else "done")
    except asyncio.CancelledError:
        _job_update(job_id, status="error", error="cancelled")
        raise
    except Exception as e:
        logger.error("[image_groups] job %s failed: %s", job_id, e, exc_info=True)
        _job_update(job_id, status="error", error=f"{type(e).__name__}: {e}")
    finally:
        if executor is not None:
            await asyncio.to_thread(executor.shutdown, not abandoned, cancel_futures=True)
        if _ACTIVE["job_id"] == job_id:
            _ACTIVE["job_id"] = None


# ---------------------------------------------------------------- grouping


def _load_hashed(conn, path_ok: Optional[Callable[[str], bool]] = None):
    """The images with a current ok hash: (ids ascending, pixel_sha list, phash int64 array, has_phash bool array).

    Flat images have no phash (NULL); their array value is 0 and has_phash is False.
    """
    import numpy as np

    rows = conn.execute(
        """SELECT i.id, h.pixel_sha, h.phash, i.path FROM image i JOIN image_hash h ON h.image_id = i.id
           WHERE h.status = 'ok' AND h.version = ? AND h.size IS i.size AND h.date IS i.date
           ORDER BY i.id""",
        (HASH_VERSION,),
    ).fetchall()
    if path_ok is not None:
        rows = [r for r in rows if path_ok(r[3])]
    ids = [r[0] for r in rows]
    shas = [r[1] for r in rows]
    has_phash = np.array([r[2] is not None for r in rows], dtype=bool)
    phash = np.array([r[2] or 0 for r in rows], dtype=np.int64)
    return ids, shas, phash, has_phash


def _load_members(conn, image_ids: List[int]) -> Dict[int, Tuple[Image, Optional[bytes]]]:
    """{id: (image row, gray thumbnail)}. The rows come without their exif text: the file info does not
    use it, and it is by far the largest column."""
    out = {}
    for i in range(0, len(image_ids), SQL_BATCH):
        batch = image_ids[i : i + SQL_BATCH]
        rows = conn.execute(
            f"""SELECT i.id, i.path, i.size, i.date, h.gray FROM image i LEFT JOIN image_hash h ON h.image_id = i.id
                WHERE i.id IN ({','.join('?' * len(batch))})""",
            batch,
        ).fetchall()
        for image_id, path, size, date, gray in rows:
            out[image_id] = (Image(path, size=size, date=date, id=image_id), gray)
    return out


def _load_edges(conn, node_ids, threshold: int):
    """The stored pairs with distance <= threshold between the nodes, as (i, j, distance) index arrays.

    node_ids: ascending image ids. Pairs of images that are no nodes (deleted, changed, outside the
    allowed paths) are left out.
    """
    import numpy as np

    empty = np.empty(0, np.int64)
    parts = [(empty, empty, empty)]
    n = len(node_ids)
    cur = conn.execute("SELECT a, b, distance FROM image_hash_pair WHERE distance <= ?", (threshold,))
    while n and (rows := cur.fetchmany(PAIR_FETCH)):
        arr = np.array(rows, dtype=np.int64)
        i, j = (np.minimum(np.searchsorted(node_ids, arr[:, c]), n - 1) for c in (0, 1))
        ok = (node_ids[i] == arr[:, 0]) & (node_ids[j] == arr[:, 1])
        parts.append((i[ok], j[ok], arr[ok, 2]))
    return tuple(np.concatenate(p) for p in zip(*parts))


def _compute_groups(conn, ids: List[int], shas: List[str], has_phash, kind: str, threshold: int) -> List[List[int]]:
    """All groups of two or more as lists of indices into the hashed images, largest first, then smallest id."""
    import numpy as np

    if kind == "pixel":
        by_sha: Dict[str, List[int]] = {}
        for idx, sha in enumerate(shas):
            by_sha.setdefault(sha, []).append(idx)
        groups = [m for m in by_sha.values() if len(m) >= 2]
    else:
        sub = np.flatnonzero(has_phash)  # flat images have no pHash and are not compared
        edges = _load_edges(conn, np.asarray(ids, dtype=np.int64)[sub], threshold)
        groups = []
        for members in image_hash.split_groups(image_hash.components_from_edges(len(sub), edges, threshold)).values():
            members = sub[members].tolist()
            if len({shas[i] for i in members}) >= 2:  # purely pixel-identical groups are pixel groups
                groups.append(members)
    # ids are ascending, so the smallest member index is the smallest image id
    groups.sort(key=lambda m: (-len(m), min(m)))
    return groups


def compute_groups(
    conn,
    kind: str,
    threshold: int,
    min_size: int,
    offset: int,
    limit: int,
    path_ok: Optional[Callable[[str], bool]] = None,
) -> Dict:
    import numpy as np

    ids, shas, phash, has_phash = _load_hashed(conn, path_ok)
    all_groups = _compute_groups(conn, ids, shas, has_phash, kind, threshold)
    # The counts and the paging position are those of this list. A page drops the members whose file is
    # gone (or whose row was deleted meanwhile) and the groups that fall below min_size, but the offset
    # moves on by the groups of the page as they are in the list, so paging visits every group exactly once.
    groups = [m for m in all_groups if len(m) >= min_size]
    page = groups[offset : offset + limit]
    loaded = _load_members(conn, [ids[i] for m in page for i in m])

    out = []
    for group in page:
        members = [i for i in group if ids[i] in loaded and os.path.exists(loaded[ids[i]][0].path)]
        if len(members) < min_size:
            continue
        rows = [loaded[ids[i]] for i in members]  # (image, gray)
        gray = np.stack([np.frombuffer(g or bytes(image_hash.GRAY_BYTES), np.uint8) for _img, g in rows])
        order = image_hash.order_group(gray, [img.path for img, _g in rows])
        ordered = [members[o] for o in order]
        images = [rows[o][0] for o in order]
        out.append(
            {
                # stable: from the whole group, not from the members that are left
                "id": f"pixel:{shas[group[0]][:16]}" if kind == "pixel" else f"near:{ids[min(group)]}",
                "kind": kind,
                "size": len(ordered),
                "max_distance": 0 if kind == "pixel" else image_hash.max_pairwise_distance(phash[ordered]),
                "images": [img.to_file_info() for img in images[:PREVIEW_IMAGES]],
                "paths": [img.path for img in images],
            }
        )
    counts = _state_counts(conn, path_ok)
    next_offset = offset + len(page)
    return {
        "kind": kind,
        "threshold": threshold,
        "group_count": len(groups),
        "image_count": sum(len(m) for m in groups),
        "offset": offset,
        "next_offset": next_offset,
        "has_more": next_offset < len(groups),
        "hashed": counts["hashed"],
        "pending": counts["pending"],
        "unpaired": counts["unpaired"],
        "groups": out,
    }


# ---------------------------------------------------------------- routes


class ImageGroupsReq(BaseModel):
    kind: str = "pixel"
    threshold: int = 8
    min_size: int = 2
    offset: int = 0
    limit: int = 200


class ImageGroupsCancelReq(BaseModel):
    job_id: Optional[str] = None


def mount_image_groups_routes(
    app: FastAPI,
    db_api_base: str,
    verify_secret,
    write_permission_required,
    is_path_trusted: Optional[Callable[[str], bool]] = None,
):
    """is_path_trusted: with access control, the check of api.py; images outside the allowed paths are
    neither hashed nor counted nor returned. None (no access control) lets everything pass."""

    @app.get(f"{db_api_base}/image_groups_state", dependencies=[Depends(verify_secret)])
    def image_groups_state():
        _ensure_deps()
        counts = _state_counts(DataBase.get_conn(), is_path_trusted)
        j = _active_job()
        job = {k: j[k] for k in ("job_id", "status", "done", "total")} if j else None
        return {**counts, "version": HASH_VERSION, "job": job}

    @app.post(
        f"{db_api_base}/image_groups_job_start",
        dependencies=[Depends(verify_secret), Depends(write_permission_required)],
    )
    async def image_groups_job_start():
        _ensure_deps()
        j = _active_job()
        if j:
            return {"job_id": j["job_id"], "already_running": True}
        job_id = uuid.uuid4().hex
        _job_update(
            job_id, status="queued", phase="hashing", done=0, total=0, pair_done=0, pair_total=0, skipped=0, error=None
        )
        _ACTIVE["job_id"] = job_id
        task = asyncio.create_task(_run_job(job_id, is_path_trusted))
        _TASKS.add(task)
        task.add_done_callback(_TASKS.discard)
        return {"job_id": job_id, "already_running": False}

    @app.post(
        f"{db_api_base}/image_groups_job_cancel",
        dependencies=[Depends(verify_secret), Depends(write_permission_required)],
    )
    async def image_groups_job_cancel(req: Optional[ImageGroupsCancelReq] = None):
        """Stop starting new batches; the running ones finish and what is written stays."""
        job_id = req.job_id if req and req.job_id else _ACTIVE["job_id"]
        j = _job_get(job_id)
        if not j or j["status"] not in ("queued", "running"):
            return {"cancelled": False}
        _job_update(job_id, cancel_requested=True)
        return {"cancelled": True}

    @app.get(f"{db_api_base}/image_groups_job_status", dependencies=[Depends(verify_secret)])
    def image_groups_job_status(job_id: str):
        j = _job_get(job_id)
        if not j:
            raise HTTPException(status_code=404, detail="job not found")
        keys = ("job_id", "status", "phase", "done", "total", "pair_done", "pair_total", "error", "skipped")
        return {k: j[k] for k in keys}

    @app.post(f"{db_api_base}/image_groups", dependencies=[Depends(verify_secret)])
    def image_groups(req: ImageGroupsReq):
        _ensure_deps()
        if req.kind not in ("pixel", "near"):
            raise HTTPException(status_code=422, detail="kind must be 'pixel' or 'near'")
        return compute_groups(
            DataBase.get_conn(),
            req.kind,
            max(0, min(MAX_THRESHOLD, req.threshold)),
            max(2, req.min_size),
            max(0, req.offset),
            max(1, min(1000, req.limit)),
            is_path_trusted,
        )
