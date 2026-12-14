"""Tests for the path trust check of the read endpoints.

is_path_trusted accepted any path that is a string prefix of a scanned path,
so a file "<dir>/sca" next to the scanned folder "<dir>/scan" was readable
through /file and the folder listing. The check now compares whole path
components with os.path.commonpath, like is_path_under_parents, which keeps
the parent folders trusted so the UI can navigate down to the scanned paths,
and also fixes a scanned root, under which nothing was trusted before.

Run from the repository root::

    python -m pytest tests/unit/test_api_path_trust.py
"""
import os
import shutil
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

_TMP_ROOT = os.path.join(tempfile.gettempdir(), "iib_api_path_trust")
shutil.rmtree(_TMP_ROOT, ignore_errors=True)
os.makedirs(_TMP_ROOT, exist_ok=True)
os.environ["IIB_DB_PATH"] = os.path.join(_TMP_ROOT, "iib.db")
os.environ["IIB_DB_FILE_BACKUP_DELAY"] = "9999"
os.environ.pop("IIB_SECRET_KEY", None)

from fastapi import FastAPI
from fastapi.testclient import TestClient

from scripts.iib import api as iib_api
from scripts.iib.db.datamodel import DataBase
from scripts.iib.tool import get_sd_webui_conf

API = "/infinite_image_browsing"

_app = FastAPI()
iib_api.infinite_image_browsing_api(_app)
_client = TestClient(_app)

SECRET = "TOP-SECRET-OUTSIDE"
INSIDE = "inside content"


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
    # another test module may have configured DataBase with its own (by now
    # removed) directory, so point it at this module's database explicitly
    os.makedirs(_TMP_ROOT, exist_ok=True)
    _drop_conn()
    DataBase.path = os.path.join(_TMP_ROOT, "iib.db")


def tearDownModule():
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
    shutil.rmtree(_TMP_ROOT, ignore_errors=True)


class PathTrustTest(unittest.TestCase):
    def setUp(self):
        self.workdir = tempfile.mkdtemp(dir=_TMP_ROOT)
        self.scan = os.path.join(self.workdir, "scan")
        os.makedirs(self.scan)
        with open(os.path.join(self.workdir, "sca"), "w") as f:
            f.write(SECRET)
        with open(os.path.join(self.scan, "clip.txt"), "w") as f:
            f.write(INSIDE)
        self._saved_paths = iib_api.mem["all_scanned_paths"]
        iib_api.mem["all_scanned_paths"] = [self.scan]
        self._ac = patch.object(iib_api, "enable_access_control", True)
        self._ac.start()

    def tearDown(self):
        self._ac.stop()
        iib_api.mem["all_scanned_paths"] = self._saved_paths

    @patch.dict(os.environ, IIB_ACCESS_CONTROL_ALLOWED_PATHS="")
    def test_unsaved_webui_output_directory(self):
        # Forge can store only overrides in opts.data after a settings reset.
        opts = SimpleNamespace(
            data={"outdir_samples": ""},
            outdir_img2img_samples=self.scan,
            outdir_samples=self.workdir,
        )
        sibling = os.path.join(self.workdir, "sca")
        with patch.dict(iib_api.mem, all_scanned_paths=[], extra_paths=[]), patch.dict(
            "sys.modules", {"modules.shared": SimpleNamespace(opts=opts)}
        ):
            r = _client.post(API + "/check_path_exists", json={"paths": [self.scan, sibling]})
            self.assertEqual(r.json(), {self.scan: True, sibling: False})
            listing = _client.get(API + "/files", params={"folder_path": self.scan})
            self.assertEqual(listing.status_code, 200)
            self.assertEqual([f["name"] for f in listing.json()["files"]], ["clip.txt"])
        self.assertEqual(opts.data, {"outdir_samples": ""})

    def test_webui_default_lookup_failure_preserves_saved_and_later_options(self):
        class ForkOptions(SimpleNamespace):
            @property
            def outdir_txt2img_samples(self):
                raise RuntimeError("default unavailable")

        saved = {"outdir_samples": "", "outdir_grids": self.workdir}
        opts = ForkOptions(
            data=saved.copy(),
            outdir_img2img_samples=Path(self.scan),
            outdir_extras_samples=self.scan,
            outdir_samples=self.workdir,
            outdir_grids=self.scan,
        )
        with patch.dict("sys.modules", {"modules.shared": SimpleNamespace(opts=opts)}):
            conf = get_sd_webui_conf()

        self.assertEqual(conf, {**saved, "outdir_extras_samples": self.scan})
        self.assertEqual(opts.data, saved)

    def test_file_endpoint_rejects_prefix_sibling(self):
        r = _client.get(API + "/file", params={"path": os.path.join(self.workdir, "sca"), "t": "1"})
        self.assertEqual(r.status_code, 403)
        self.assertNotIn(SECRET, r.text)

    def test_folder_listing_keeps_parent_trusted(self):
        r = _client.get(API + "/files", params={"folder_path": self.workdir})
        self.assertEqual(r.status_code, 200)
        names = {f["name"] for f in r.json()["files"]}
        self.assertIn("scan", names)
        self.assertNotIn("sca", names)

    def test_file_inside_allowed(self):
        r = _client.get(
            API + "/file", params={"path": os.path.join(self.scan, "clip.txt"), "t": "1"}
        )
        self.assertEqual(r.status_code, 200)
        self.assertIn(INSIDE, r.text)

    def test_file_on_longer_sibling_name_rejected(self):
        # "scanX" only shares a string prefix with "scan" and must stay out
        scan_x = os.path.join(self.workdir, "scanX")
        os.makedirs(scan_x)
        with open(os.path.join(scan_x, "clip.txt"), "w") as f:
            f.write(INSIDE)
        r = _client.get(API + "/file", params={"path": os.path.join(scan_x, "clip.txt"), "t": "1"})
        self.assertEqual(r.status_code, 403)

    def test_scanned_root_accepts_files_below(self):
        saved = iib_api.mem["all_scanned_paths"]
        # On Windows the temp directory may be on a different drive than cwd.
        iib_api.mem["all_scanned_paths"] = [os.path.splitdrive(self.workdir)[0] + os.sep]
        try:
            r = _client.get(API + "/file", params={"path": os.path.join(self.workdir, "sca"), "t": "1"})
        finally:
            iib_api.mem["all_scanned_paths"] = saved
        self.assertEqual(r.status_code, 200)
        self.assertIn(SECRET, r.text)

    def test_access_control_off_unchanged(self):
        with patch.object(iib_api, "enable_access_control", False):
            r = _client.get(API + "/file", params={"path": os.path.join(self.workdir, "sca"), "t": "1"})
        self.assertEqual(r.status_code, 200)


if __name__ == "__main__":
    unittest.main()
