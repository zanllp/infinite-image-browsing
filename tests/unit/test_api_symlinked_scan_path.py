"""Tests for a scan path that is a symbolic link (a junction on Windows).

The index stores the files of such a folder under the path of the link, the
way the scan path is configured. The endpoints have to use the same form:
resolving the link gives a path that is neither below the configured scan path
nor in the index.

Run from the repository root::

    python -m pytest tests/unit/test_api_symlinked_scan_path.py
"""
import os
import shutil
import tempfile
import unittest
from unittest.mock import patch

_TMP_ROOT = os.path.join(tempfile.gettempdir(), "iib_api_symlinked_scan_path")
shutil.rmtree(_TMP_ROOT, ignore_errors=True)
os.makedirs(_TMP_ROOT, exist_ok=True)
os.environ["IIB_DB_PATH"] = os.path.join(_TMP_ROOT, "iib.db")
os.environ["IIB_DB_FILE_BACKUP_DELAY"] = "9999"
os.environ.pop("IIB_SECRET_KEY", None)

from fastapi import FastAPI
from fastapi.testclient import TestClient
from PIL import Image

from scripts.iib import api as iib_api
from scripts.iib.db.datamodel import DataBase, ExtraPath, Image as DbImg, ImageTag, Tag
from scripts.iib.db.update_image_data import rebuild_image_index, update_image_data

API = "/infinite_image_browsing"
DB_API = API + "/db"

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
    # another test module may have configured DataBase with its own (by now
    # removed) directory, so point it at this module's database explicitly
    os.makedirs(_TMP_ROOT, exist_ok=True)
    _drop_conn()
    DataBase.path = os.path.join(_TMP_ROOT, "iib.db")


def tearDownModule():
    _drop_conn()
    shutil.rmtree(_TMP_ROOT, ignore_errors=True)


def _link_dir(target, link):
    if os.name == "nt":
        # a junction needs no special rights, unlike os.symlink on Windows
        import _winapi

        _winapi.CreateJunction(target, link)
    else:
        os.symlink(target, link)


class _LinkedFolderCase(unittest.TestCase):
    """A folder "real" with one image, and "link" pointing to it. Nothing is configured yet."""

    def setUp(self):
        # resolved, so that the link below is the only one in the path
        self.workdir = os.path.realpath(tempfile.mkdtemp(dir=_TMP_ROOT))
        self.real = os.path.join(self.workdir, "real")
        self.link = os.path.join(self.workdir, "link")
        os.makedirs(os.path.join(self.real, "sub"))
        Image.new("RGB", (8, 8), "red").save(os.path.join(self.real, "a.png"))
        _link_dir(self.real, self.link)
        self.img = os.path.join(self.link, "a.png")
        self.real_img = os.path.join(self.real, "a.png")

        self.addCleanup(iib_api.mem.update, dict(iib_api.mem))
        ac = patch.object(iib_api, "enable_access_control", True)
        ac.start()
        self.addCleanup(ac.stop)

        self.conn = DataBase.get_conn()
        self.tag = Tag.get_or_create(self.conn, "picked", "custom")
        self.conn.commit()

    def scan(self, *extra_paths, types=("scanned",), webui_dir=None):
        """Configure the scan roots, let the app read them and index them."""
        conf = {"outdir_txt2img_samples": webui_dir} if webui_dir else {}
        webui = patch.object(iib_api, "get_sd_webui_conf", lambda **_: conf)
        webui.start()
        self.addCleanup(webui.stop)
        for path in extra_paths:
            ExtraPath(path, list(types)).save(self.conn)
        self.conn.commit()
        r = _client.get(API + "/global_setting")
        self.assertEqual(r.status_code, 200, r.text)
        update_image_data(list(iib_api.mem["all_scanned_paths"]))

    def tearDown(self):
        self.conn.execute("DELETE FROM extra_path")
        self.conn.execute("DELETE FROM image_tag")
        self.conn.execute("DELETE FROM image")
        self.conn.execute("DELETE FROM folders")
        self.conn.commit()

    def files(self, folder):
        r = _client.get(API + "/files", params={"folder_path": folder})
        self.assertEqual(r.status_code, 200, r.text)
        return {f["name"]: f for f in r.json()["files"]}

    def indexed(self):
        return [row[0] for row in self.conn.execute("SELECT path FROM image")]

    def custom_tags(self, path):
        img = DbImg.get(self.conn, path)
        return [t.name for t in ImageTag.get_tags_for_image(self.conn, img.id, type="custom")]

    def toggle_tag(self, path):
        r = _client.post(
            DB_API + "/toggle_custom_tag_to_img", json={"img_path": path, "tag_id": self.tag.id}
        )
        self.assertEqual(r.status_code, 200, r.text)

    def tags_shown_for(self, path):
        r = _client.get(DB_API + "/img_selected_custom_tag", params={"path": path})
        self.assertEqual(r.status_code, 200, r.text)
        return [t["name"] for t in r.json()]


class SymlinkedScanPathTest(_LinkedFolderCase):
    def setUp(self):
        super().setUp()
        self.scan(self.link)

    def test_listing_uses_the_paths_of_the_index(self):
        self.assertEqual(self.indexed(), [self.img])
        files = self.files(self.link)
        self.assertEqual(files["a.png"]["fullpath"], self.img)
        self.assertEqual(files["sub"]["fullpath"], os.path.join(self.link, "sub"))

    @unittest.skipUnless(os.name == "nt", "paths are case sensitive elsewhere")
    def test_listing_corrects_the_letter_case(self):
        files = self.files(self.real.upper())
        self.assertEqual(files["a.png"]["fullpath"], os.path.join(self.real, "a.png"))

    def test_listing_is_under_the_scanned_path(self):
        for name, file in self.files(self.link).items():
            with self.subTest(name=name):
                self.assertTrue(file["is_under_scanned_path"])

    def test_tag_a_listed_file(self):
        path = self.files(self.link)["a.png"]["fullpath"]
        r = _client.post(
            DB_API + "/toggle_custom_tag_to_img", json={"img_path": path, "tag_id": self.tag.id}
        )
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(self.custom_tags(self.img), ["picked"])
        self.assertEqual(self.indexed(), [self.img], "the file must not be indexed twice")

        r = _client.get(DB_API + "/img_selected_custom_tag", params={"path": path})
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual([t["name"] for t in r.json()], ["picked"])

    def test_batch_tag_a_listed_file(self):
        path = self.files(self.link)["a.png"]["fullpath"]
        r = _client.post(
            DB_API + "/batch_update_image_tag",
            json={"img_paths": [path], "action": "add", "tag_id": self.tag.id},
        )
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(self.custom_tags(self.img), ["picked"])
        self.assertEqual(self.indexed(), [self.img], "the file must not be indexed twice")

    def test_remove_the_scan_path(self):
        r = _client.request(
            "DELETE", DB_API + "/extra_paths", json={"path": self.link, "types": ["scanned"]}
        )
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(ExtraPath.get_extra_paths(self.conn), [])

    def test_link_inside_the_scan_path_still_leads_nowhere(self):
        # only the scan path itself may be a link, one below it must not open
        # a folder outside
        outside = os.path.join(self.workdir, "outside")
        os.makedirs(outside)
        with open(os.path.join(outside, "secret.txt"), "w") as f:
            f.write("x")
        _link_dir(outside, os.path.join(self.real, "escape"))
        r = _client.get(
            API + "/files", params={"folder_path": os.path.join(self.link, "escape")}
        )
        self.assertNotIn("secret.txt", r.text)
        self.assertNotIn("escape", self.files(self.link))

    def test_parent_of_a_link_is_the_folder_that_is_listed(self):
        # "<link>/escape/.." is the scan path by name, but the parent of the
        # link target when the link is followed first. Whatever is checked has
        # to be what is listed.
        outside = os.path.join(self.workdir, "outside")
        os.makedirs(os.path.join(outside, "target"))
        with open(os.path.join(outside, "secret.txt"), "w") as f:
            f.write("x")
        _link_dir(os.path.join(outside, "target"), os.path.join(self.real, "escape"))
        r = _client.get(
            API + "/files", params={"folder_path": os.path.join(self.link, "escape", "..")}
        )
        self.assertNotIn("secret.txt", r.text)


class RemoveOneUseOfAFolderTest(_LinkedFolderCase):
    """A folder that is still scanned for another reason keeps its index."""

    def remove_walk(self, folder):
        r = _client.request(
            "DELETE", DB_API + "/extra_paths", json={"path": folder, "types": ["walk"]}
        )
        self.assertEqual(r.status_code, 200, r.text)

    def check_kept(self, folder, **config):
        path = os.path.join(folder, "a.png")
        self.scan(folder, **config)
        self.toggle_tag(path)
        before = DbImg.get(self.conn, path).id

        self.remove_walk(folder)
        self.assertIsNotNone(DbImg.get(self.conn, path), "the image was dropped from the index")
        self.assertEqual(self.custom_tags(path), ["picked"])

        for rescan in (update_image_data, rebuild_image_index):
            with self.subTest(rescan=rescan.__name__):
                rescan([folder])
                self.assertEqual(self.indexed(), [path])
                self.assertEqual(DbImg.get(self.conn, path).id, before)
                self.assertEqual(self.custom_tags(path), ["picked"])

    def test_folder_with_another_type(self):
        self.check_kept(self.link, types=("walk", "scanned-fixed"))
        self.assertEqual(
            [(p.path, p.types) for p in ExtraPath.get_extra_paths(self.conn)],
            [(self.link, ["scanned-fixed"])],
        )

    def test_ordinary_folder_with_another_type(self):
        self.check_kept(self.real, types=("walk", "scanned-fixed"))

    def test_webui_output_folder(self):
        self.check_kept(self.link, types=("walk",), webui_dir=self.link)
        self.assertEqual(ExtraPath.get_extra_paths(self.conn), [])

    def test_folder_given_on_the_command_line(self):
        app = FastAPI()
        iib_api.infinite_image_browsing_api(app, extra_paths_cli=[self.link])
        with patch(__name__ + "._client", TestClient(app)):
            self.check_kept(self.link, types=("walk",))

    def test_last_use_still_cleans_up(self):
        self.scan(self.link, types=("walk",))
        self.assertEqual(self.indexed(), [self.img])
        self.remove_walk(self.link)
        self.assertEqual(self.indexed(), [])


if __name__ == "__main__":
    unittest.main()
