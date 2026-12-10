"""Tests for the access control of the metadata read endpoints.

image_geninfo, image_geninfo_batch and image_exif read files from disk, so
with access control on they must stay inside the scanned paths, like /file.
A request for "<dir>/name.mp4" makes get_exif_data return the sidecar
"<dir>/name.txt", so a path outside the scanned folders must be rejected
before any file is read.

Run from the repository root::

    python -m pytest tests/unit/test_api_geninfo_access.py
"""
import os
import shutil
import tempfile
import unittest
from unittest.mock import patch

_TMP_ROOT = os.path.join(tempfile.gettempdir(), "iib_api_geninfo_access")
shutil.rmtree(_TMP_ROOT, ignore_errors=True)
os.makedirs(_TMP_ROOT, exist_ok=True)
os.environ["IIB_DB_PATH"] = os.path.join(_TMP_ROOT, "iib.db")
os.environ["IIB_DB_FILE_BACKUP_DELAY"] = "9999"
os.environ.pop("IIB_SECRET_KEY", None)

from fastapi import FastAPI
from fastapi.testclient import TestClient

from scripts.iib import api as iib_api
from scripts.iib.db.datamodel import DataBase

API = "/infinite_image_browsing"

_app = FastAPI()
iib_api.infinite_image_browsing_api(_app)
_client = TestClient(_app)

SECRET = "TOP-SECRET-OUTSIDE"
INSIDE = "inside prompt"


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


class GeninfoAccessTest(unittest.TestCase):
    def setUp(self):
        self.workdir = tempfile.mkdtemp(dir=_TMP_ROOT)
        self.scan = os.path.join(self.workdir, "scan")
        self.outside = os.path.join(self.workdir, "outside")
        os.makedirs(self.scan)
        os.makedirs(self.outside)
        with open(os.path.join(self.outside, "secret.txt"), "w") as f:
            f.write(SECRET)
        with open(os.path.join(self.scan, "clip.txt"), "w") as f:
            f.write(INSIDE)
        self.secret_video = os.path.join(self.outside, "secret.mp4")
        self.inside_video = os.path.join(self.scan, "clip.mp4")
        self._saved_paths = iib_api.mem["all_scanned_paths"]
        iib_api.mem["all_scanned_paths"] = [self.scan]
        self._ac = patch.object(iib_api, "enable_access_control", True)
        self._ac.start()

    def tearDown(self):
        self._ac.stop()
        iib_api.mem["all_scanned_paths"] = self._saved_paths

    def test_file_endpoint_rejects_outside(self):
        r = _client.get(API + "/file", params={"path": os.path.join(self.outside, "secret.txt"), "t": "1"})
        self.assertEqual(r.status_code, 403)

    def test_geninfo_rejects_outside(self):
        r = _client.get(API + "/image_geninfo", params={"path": self.secret_video})
        self.assertEqual(r.status_code, 403)
        self.assertNotIn(SECRET, r.text)

    def test_geninfo_batch_skips_outside(self):
        r = _client.post(API + "/image_geninfo_batch", json={"paths": [self.secret_video, self.inside_video]})
        self.assertEqual(r.status_code, 200)
        body = r.json()
        self.assertEqual(body[self.secret_video], "")
        self.assertNotIn(SECRET, r.text)
        self.assertIn(INSIDE, body[self.inside_video])

    def test_exif_rejects_outside(self):
        r = _client.get(API + "/image_exif", params={"path": os.path.join(self.outside, "img.png")})
        self.assertEqual(r.status_code, 403)

    def test_geninfo_inside_allowed(self):
        r = _client.get(API + "/image_geninfo", params={"path": self.inside_video})
        self.assertEqual(r.status_code, 200)
        self.assertIn(INSIDE, r.text)

    def test_access_control_off_unchanged(self):
        with patch.object(iib_api, "enable_access_control", False):
            r = _client.get(API + "/image_geninfo", params={"path": self.secret_video})
        self.assertEqual(r.status_code, 200)


if __name__ == "__main__":
    unittest.main()
