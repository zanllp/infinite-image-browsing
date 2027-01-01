"""Tests for the raw timestamps used by the file browser's date sorting.

Run from the repository root::

    python -m pytest tests/unit/test_api_files_sort.py
"""
import os
import shutil
import tempfile
import unittest
from types import SimpleNamespace
from unittest.mock import patch

_TMP_ROOT = os.path.join(tempfile.gettempdir(), "iib_api_files_sort")
shutil.rmtree(_TMP_ROOT, ignore_errors=True)
os.makedirs(_TMP_ROOT, exist_ok=True)
os.environ["IIB_DB_PATH"] = os.path.join(_TMP_ROOT, "iib.db")
os.environ["IIB_DB_FILE_BACKUP_DELAY"] = "9999"
os.environ.pop("IIB_SECRET_KEY", None)

from fastapi import FastAPI
from fastapi.testclient import TestClient

from scripts.iib import api as iib_api
from scripts.iib import tool
from scripts.iib.db.datamodel import DataBase

API = "/infinite_image_browsing"

_app = FastAPI()
iib_api.infinite_image_browsing_api(_app)
_client = TestClient(_app)


def _drop_conn():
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
    _drop_conn()
    DataBase.path = os.path.join(_TMP_ROOT, "iib.db")


def tearDownModule():
    _drop_conn()
    shutil.rmtree(_TMP_ROOT, ignore_errors=True)


class FilesTimestampTest(unittest.TestCase):
    def setUp(self):
        self.workdir = tempfile.mkdtemp(dir=_TMP_ROOT)
        self.addCleanup(shutil.rmtree, self.workdir, True)
        access_control = patch.object(iib_api, "enable_access_control", False)
        access_control.start()
        self.addCleanup(access_control.stop)
        birth_time_available = tool.is_st_birthtime_available
        self.addCleanup(setattr, tool, "is_st_birthtime_available", birth_time_available)

    def make_file(self, name, mtime_ns):
        path = os.path.join(self.workdir, name)
        with open(path, "w", encoding="utf-8") as file:
            file.write("neutral test content")
        os.utime(path, ns=(mtime_ns, mtime_ns))
        return path

    def listing(self):
        response = _client.get(API + "/files", params={"folder_path": self.workdir})
        self.assertEqual(response.status_code, 200, response.text)
        return {item["name"]: item for item in response.json()["files"]}

    def test_files_endpoint_exposes_float_seconds_for_files_and_directories(self):
        first = self.make_file("a.txt", 1_700_000_000_100_000_000)
        second = self.make_file("b.txt", 1_700_000_000_200_000_000)
        directory = os.path.join(self.workdir, "folder")
        os.mkdir(directory)

        items = self.listing()
        for item in items.values():
            self.assertIsInstance(item["mtime"], float)
            self.assertIsInstance(item["ctime"], float)

        self.assertEqual(items["a.txt"]["date"], items["b.txt"]["date"])
        self.assertLess(items["a.txt"]["mtime"], items["b.txt"]["mtime"])
        self.assertEqual(items["a.txt"]["mtime"], os.stat(first).st_mtime)
        self.assertEqual(items["b.txt"]["mtime"], os.stat(second).st_mtime)
        self.assertEqual(items["folder"]["mtime"], os.stat(directory).st_mtime)

    def test_batch_file_info_uses_the_same_raw_timestamps(self):
        first = self.make_file("a.txt", 1_700_000_000_100_000_000)
        second = self.make_file("b.txt", 1_700_000_000_200_000_000)
        directory = os.path.join(self.workdir, "folder")
        os.mkdir(directory)
        items = self.listing()

        paths = [first, second, directory]
        response = _client.post(API + "/batch_get_files_info", json={"paths": paths})
        self.assertEqual(response.status_code, 200, response.text)
        batch = response.json()
        for path in paths:
            name = os.path.basename(path)
            self.assertEqual(batch[path]["mtime"], items[name]["mtime"])
            self.assertEqual(batch[path]["ctime"], items[name]["ctime"])
            self.assertEqual(batch[path]["date"], items[name]["date"])
            self.assertEqual(batch[path]["created_time"], items[name]["created_time"])


class CreatedTimestampTest(unittest.TestCase):
    def test_birth_time_is_shared_by_raw_and_display_values(self):
        stat = SimpleNamespace(st_birthtime=1_700_000_000.25, st_ctime=1_700_000_001.5)
        with patch.object(tool, "is_st_birthtime_available", True):
            raw = tool.get_created_timestamp_by_stat(stat)
            self.assertEqual(raw, stat.st_birthtime)
            self.assertEqual(tool.get_created_date_by_stat(stat), tool.get_formatted_date(raw))

    def test_missing_birth_time_falls_back_to_ctime(self):
        stat = SimpleNamespace(st_ctime=1_700_000_001.5)
        with patch.object(tool, "is_st_birthtime_available", True):
            self.assertEqual(tool.get_created_timestamp_by_stat(stat), stat.st_ctime)
            self.assertFalse(tool.is_st_birthtime_available)
            self.assertEqual(tool.get_created_date_by_stat(stat), tool.get_formatted_date(stat.st_ctime))

    def test_invalid_birth_time_format_falls_back_to_ctime(self):
        stat = SimpleNamespace(st_birthtime=1e100, st_ctime=1_700_000_001.5)
        with patch.object(tool, "is_st_birthtime_available", True):
            self.assertEqual(tool.get_created_timestamp_by_stat(stat), stat.st_ctime)
            self.assertFalse(tool.is_st_birthtime_available)
            self.assertEqual(tool.get_created_date_by_stat(stat), tool.get_formatted_date(stat.st_ctime))

    def test_linux_ctime_remains_the_created_source(self):
        stat = SimpleNamespace(st_birthtime=1_700_000_000.25, st_ctime=1_700_000_001.5)
        with patch.object(tool, "is_st_birthtime_available", False):
            self.assertEqual(tool.get_created_timestamp_by_stat(stat), stat.st_ctime)
            self.assertEqual(tool.get_created_date_by_stat(stat), tool.get_formatted_date(stat.st_ctime))


if __name__ == "__main__":
    unittest.main()
