"""Tests for folder covers: composed from subfolders, and invalidated when a subfolder changes.

Everything runs against a temporary database and a temporary directory tree.

Run from the repository root::

    python -m unittest tests/unit/test_dir_cover.py
"""
import json
import os
import shutil
import sqlite3
import struct
import tempfile
import time
import unittest
from unittest import mock
import zlib
from contextlib import closing

# DataBase.path comes from IIB_DB_PATH when datamodel is imported; set it first.
_TMP_ROOT = tempfile.mkdtemp(prefix="iib_dir_cover_")
_DB_PATH = os.path.join(_TMP_ROOT, "iib.db")
os.environ["IIB_DB_PATH"] = _DB_PATH
os.environ["IIB_DB_FILE_BACKUP_DELAY"] = "9999"

from scripts.iib.db.datamodel import DataBase, DirCoverCache
from scripts.iib.dir_cover_cache import MAX_DEP_DIRS, get_top_4_media_info

_saved_db_path = DataBase.path


def _close_conn():
    conn = getattr(DataBase.local, "conn", None)
    if conn is not None:
        try:
            conn.close()
        except Exception:
            pass
        try:
            del DataBase.local.conn
        except AttributeError:
            pass


def setUpModule():
    global _saved_db_path
    _close_conn()
    _saved_db_path = DataBase.path
    DataBase.path = _DB_PATH


def tearDownModule():
    _close_conn()
    DataBase.path = _saved_db_path if _saved_db_path != _DB_PATH else os.environ["IIB_DB_PATH"]
    shutil.rmtree(_TMP_ROOT, ignore_errors=True)


def _png(shade: int = 0) -> bytes:
    """A 1x1 grey PNG."""

    def chunk(kind: bytes, data: bytes) -> bytes:
        body = kind + data
        return struct.pack(">I", len(data)) + body + struct.pack(">I", zlib.crc32(body))

    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", struct.pack(">IIBBBBB", 1, 1, 8, 0, 0, 0, 0))
        + chunk(b"IDAT", zlib.compress(bytes([0, shade % 256])))
        + chunk(b"IEND", b"")
    )


class _CoverTestCase(unittest.TestCase):
    def setUp(self):
        self.conn = DataBase.get_conn()
        with closing(self.conn.cursor()) as cur:
            cur.execute("DELETE FROM dir_cover_cache")
        self.conn.commit()
        self.workdir = tempfile.mkdtemp(dir=_TMP_ROOT)
        self.root = os.path.join(self.workdir, "scan")
        os.makedirs(self.root)
        self._clock = 0

    def tearDown(self):
        shutil.rmtree(self.workdir, ignore_errors=True)

    def png(self, *parts):
        path = os.path.join(self.root, *parts)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "wb") as f:
            f.write(_png(len(parts)))
        return path

    def folder(self, *parts):
        path = os.path.join(self.root, *parts)
        os.makedirs(path, exist_ok=True)
        return path

    def cover(self, *parts):
        """Cover of a folder below the root, as paths relative to the root."""
        items = get_top_4_media_info(os.path.join(self.root, *parts))
        return [os.path.relpath(i["fullpath"], self.root).replace(os.sep, "/") for i in items]

    def future(self, *parts):
        """Give a folder a newer mtime than the cache has, as a real change would (no sleeping)."""
        self._clock += 100
        path = os.path.join(self.root, *parts)
        t = time.time() + self._clock
        os.utime(path, (t, t))


class ComposeTest(_CoverTestCase):
    def test_direct_media_unchanged(self):
        self.png("a.png")
        self.png("b.png")
        self.png("sub", "hidden_by_direct.png")
        self.assertEqual(sorted(self.cover()), ["a.png", "b.png"])

    def test_one_item_per_subfolder(self):
        self.png("a", "1.png")
        self.png("b", "1.png")
        self.png("c", "1.png")
        self.assertEqual(sorted(self.cover()), ["a/1.png", "b/1.png", "c/1.png"])

    def test_at_most_four_subfolders_contribute_first_round(self):
        for name in "abcde":
            self.png(name, "1.png")
        got = self.cover()
        self.assertEqual(len(got), 4)
        self.assertEqual(len({p.split("/")[0] for p in got}), 4)

    def test_fewer_than_four_subfolders_fill_up(self):
        for name in "ab":
            for i in range(3):
                self.png(name, f"{i}.png")
        got = self.cover()
        self.assertEqual(len(got), 4)
        self.assertEqual(len(set(got)), 4)
        self.assertEqual({p.split("/")[0] for p in got}, {"a", "b"})
        self.assertEqual(sorted(p.split("/")[0] for p in got), ["a", "a", "b", "b"])

    def test_nested_levels(self):
        self.png("a", "b", "c", "deep.png")
        self.png("x", "top.png")
        self.assertEqual(sorted(self.cover()), ["a/b/c/deep.png", "x/top.png"])

    def test_empty_tree(self):
        self.folder("empty", "also_empty")
        self.assertEqual(self.cover(), [])
        self.assertEqual(self.cover("empty"), [])

    def test_hidden_subfolders_ignored(self):
        self.png(".hidden", "secret.png")
        self.png("visible", "y.png")
        self.assertEqual(self.cover(), ["visible/y.png"])

    def test_nesting_is_bounded_by_the_budget(self):
        # a chain of folders longer than the budget: the bottom is out of reach
        self.png(*[f"d{i}" for i in range(MAX_DEP_DIRS + 6)], "out_of_reach.png")
        self.assertEqual(self.cover(), [])
        self.png(*[f"e{i}" for i in range(10)], "reach.png")
        self.assertEqual(self.cover(), ["e0/e1/e2/e3/e4/e5/e6/e7/e8/e9/reach.png"])


class InvalidationTest(_CoverTestCase):
    def test_added_file_in_nested_subfolder_recomputes_parent(self):
        self.folder("a", "deep")
        self.assertEqual(self.cover(), [])
        self.png("a", "deep", "new.png")
        self.future("a", "deep")
        self.assertEqual(self.cover(), ["a/deep/new.png"])

    def test_deleted_file_in_nested_subfolder_recomputes_parent(self):
        self.png("a", "deep", "old.png")
        self.assertEqual(self.cover(), ["a/deep/old.png"])
        os.remove(os.path.join(self.root, "a", "deep", "old.png"))
        self.future("a", "deep")
        self.assertEqual(self.cover(), [])

    def test_removed_subfolder_recomputes_parent(self):
        self.png("a", "1.png")
        self.png("b", "2.png")
        self.assertEqual(sorted(self.cover()), ["a/1.png", "b/2.png"])
        shutil.rmtree(os.path.join(self.root, "b"))
        self.assertEqual(self.cover(), ["a/1.png"])

    def test_parent_recomputes_when_only_subfolder_changed(self):
        # day has only the subfolder z, so its cover is built from z; day's own mtime does not change
        old = self.png("day", "z", "old.png")
        self.assertEqual(self.cover("day"), ["day/z/old.png"])
        os.remove(old)
        self.png("day", "z", "new.png")
        self.future("day", "z")
        self.assertEqual(self.cover("day"), ["day/z/new.png"])

    def test_change_during_the_build_is_seen_by_the_next_request(self):
        self.png("a", "1.png")
        real = os.scandir
        created = []

        def scandir_then_change(path):
            with real(path) as it:
                entries = list(it)  # the scan of the folder is over ...
            if path == self.root and not created:
                created.append(self.png("new_day", "x.png"))  # ... when this appears
                t = time.time() - 50  # a real change, older than the cache row the build is about to write
                os.utime(self.root, (t, t))
            scan = mock.MagicMock()
            scan.__enter__.return_value = iter(entries)
            return scan

        with mock.patch("scripts.iib.dir_cover_cache.os.scandir", scandir_then_change):
            self.cover()
        self.assertEqual(sorted(self.cover()), ["a/1.png", "new_day/x.png"])

    def test_unchanged_tree_is_served_from_cache(self):
        self.png("a", "1.png")
        self.assertEqual(self.cover(), ["a/1.png"])
        # a row with a fake cover and no change must be returned as stored
        with closing(self.conn.cursor()) as cur:
            cur.execute("UPDATE dir_cover_cache SET media_files = ? WHERE folder_path = ?",
                        (json.dumps([{"fullpath": os.path.join(self.root, "cached.png"), "name": "cached.png"}]), self.root))
        self.conn.commit()
        self.assertEqual(self.cover(), ["cached.png"])


class BoundTest(_CoverTestCase):
    def stat_calls(self, fn):
        """Run fn and count the os.stat calls the cache check makes."""
        calls = []
        real = os.stat

        def counting(path, *a, **kw):
            calls.append(path)
            return real(path, *a, **kw)

        with mock.patch("scripts.iib.db.datamodel.os.stat", counting):
            fn()
        return len(calls)

    def test_dependencies_and_cache_hit_are_bounded(self):
        # 31 x 100 folders without any media: the worst case of the earlier, unbounded walk
        for i in range(31):
            for j in range(100):
                self.folder(f"m{i:02d}", f"r{j:03d}")
        self.assertEqual(self.cover(), [])
        with closing(self.conn.cursor()) as cur:
            cur.execute("SELECT dep_dirs FROM dir_cover_cache WHERE folder_path = ?", (self.root,))
            deps = json.loads(cur.fetchone()[0])
        self.assertLessEqual(len(deps), MAX_DEP_DIRS)
        with mock.patch("scripts.iib.dir_cover_cache.os.scandir", side_effect=AssertionError("rebuilt")):
            self.assertLessEqual(self.stat_calls(lambda: self.cover()), MAX_DEP_DIRS)

    def test_budget_stops_the_build(self):
        for name in "abcdef":
            self.png(name, "1.png")
        with mock.patch("scripts.iib.dir_cover_cache.MAX_DEP_DIRS", 3):
            got = self.cover()
        # the folder and two subfolders were visited; the rest of the tree does not take part
        self.assertEqual(len(got), 2)

    def test_hit_cost_does_not_depend_on_unvisited_tree(self):
        # 'a' has direct media, so the 200 folders below 'x' take no part in the cover
        self.png("a", "1.png")
        for i in range(200):
            self.folder("a", "x", f"f{i}")
        self.assertEqual(self.cover(), ["a/1.png"])
        # the folder itself and its one subfolder 'a'
        self.assertEqual(self.stat_calls(lambda: self.cover()), 2)

    def test_vanished_folder_during_build_is_skipped(self):
        self.png("a", "1.png")
        self.png("b", "2.png")
        real = os.stat
        def flaky(path, *a, **kw):
            if os.path.basename(path) == "b":
                raise FileNotFoundError(path)
            return real(path, *a, **kw)
        with mock.patch("scripts.iib.dir_cover_cache.os.stat", flaky):
            self.assertEqual(self.cover(), ["a/1.png"])


class LegacyRowTest(_CoverTestCase):
    def test_row_with_null_dep_dirs_is_rebuilt_once(self):
        self.png("a", "1.png")
        os.utime(self.root, (946684800, 946684800))  # 2000-01-01, older than the row below
        fake = [{"fullpath": os.path.join(self.root, "legacy.png"), "name": "legacy.png"}]
        with closing(self.conn.cursor()) as cur:
            cur.execute(
                "INSERT INTO dir_cover_cache (folder_path, modified_time, media_files, dep_dirs) VALUES (?, ?, ?, NULL)",
                (self.root, time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime(time.time() + 5)), json.dumps(fake)),
            )
        self.conn.commit()
        # the NULL row counts as expired, so it is recomputed and gets its dependencies written
        self.assertEqual(self.cover(), ["a/1.png"])
        with closing(self.conn.cursor()) as cur:
            cur.execute("SELECT dep_dirs FROM dir_cover_cache WHERE folder_path = ?", (self.root,))
            deps = json.loads(cur.fetchone()[0])
        self.assertEqual(sorted(deps), [self.root, os.path.join(self.root, "a")])
        self.assertEqual(deps[self.root], os.stat(self.root).st_mtime_ns)

    def test_row_with_list_dep_dirs_is_rebuilt_once(self):
        self.png("a", "1.png")
        os.utime(self.root, (946684800, 946684800))
        with closing(self.conn.cursor()) as cur:
            cur.execute(
                "INSERT INTO dir_cover_cache (folder_path, modified_time, media_files, dep_dirs) VALUES (?, ?, '[]', ?)",
                (self.root, time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime(time.time() + 5)),
                 json.dumps([os.path.join(self.root, "a")])),
            )
        self.conn.commit()
        self.assertEqual(self.cover(), ["a/1.png"])

    def test_create_table_adds_column_to_old_table(self):
        conn = sqlite3.connect(":memory:")
        conn.execute("CREATE TABLE dir_cover_cache (folder_path TEXT PRIMARY KEY, modified_time TEXT, media_files TEXT)")
        conn.execute("INSERT INTO dir_cover_cache VALUES ('/x', '2000-01-01T00:00:00', '[]')")
        DirCoverCache.create_table(conn)
        DirCoverCache.create_table(conn)  # second run on a fresh schema must not fail either
        cols = [r[1] for r in conn.execute("PRAGMA table_info(dir_cover_cache)")]
        self.assertIn("dep_dirs", cols)
        self.assertIsNone(conn.execute("SELECT dep_dirs FROM dir_cover_cache").fetchone()[0])
        conn.close()


if __name__ == "__main__":
    unittest.main()
