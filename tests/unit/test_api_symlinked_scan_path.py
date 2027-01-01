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
from unittest.mock import Mock, patch

_TMP_ROOT = os.path.join(tempfile.gettempdir(), "iib_api_symlinked_scan_path")
shutil.rmtree(_TMP_ROOT, ignore_errors=True)
os.makedirs(_TMP_ROOT, exist_ok=True)
os.environ["IIB_DB_PATH"] = os.path.join(_TMP_ROOT, "iib.db")
os.environ["IIB_DB_FILE_BACKUP_DELAY"] = "9999"
os.environ.pop("IIB_SECRET_KEY", None)

from fastapi import FastAPI
from fastapi.testclient import TestClient
from PIL import Image

from scripts.iib import api as iib_api, organize_files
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
        update_image_data(list(dict.fromkeys(filter(None, [webui_dir, *extra_paths]))))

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

    def check_child_kept(self, folder, child):
        """Only the image outside of the child folder leaves the index with its parent."""
        path = os.path.join(child, "b.png")
        self.toggle_tag(path)
        before = DbImg.get(self.conn, path).id

        self.remove_walk(folder)
        self.assertEqual(self.indexed(), [path])
        for rescan in (update_image_data, rebuild_image_index):
            rescan([child])
            self.assertEqual(self.indexed(), [path])
            self.assertEqual(DbImg.get(self.conn, path).id, before)
            self.assertEqual(self.custom_tags(path), ["picked"])

    def test_child_is_a_scan_root_but_access_is_limited_to_the_parent(self):
        shutil.copy(self.real_img, os.path.join(self.real, "sub", "b.png"))
        for folder in (self.real, self.link):
            with self.subTest(folder=os.path.basename(folder)):
                child = os.path.join(folder, "sub")
                with patch.dict(os.environ, IIB_ACCESS_CONTROL_ALLOWED_PATHS=folder):
                    self.scan(folder, types=("walk",), webui_dir=child)
                    self.assertEqual(len(self.indexed()), 2)
                    self.check_child_kept(folder, child)
            self.tearDown()

    def test_child_was_added_since_the_scan_paths_were_read(self):
        shutil.copy(self.real_img, os.path.join(self.real, "sub", "b.png"))
        child = os.path.join(self.link, "sub")
        self.scan(self.link, types=("walk",))
        self.toggle_tag(os.path.join(child, "b.png"))
        r = _client.post(DB_API + "/extra_paths", json={"path": child, "types": ["scanned"]})
        self.assertEqual(r.status_code, 200, r.text)
        self.remove_walk(self.link)
        self.assertEqual(self.indexed(), [os.path.join(child, "b.png")])
        self.assertEqual(self.custom_tags(os.path.join(child, "b.png")), ["picked"])

    def test_last_use_still_cleans_up(self):
        self.scan(self.link, types=("walk",))
        self.assertEqual(self.indexed(), [self.img])
        self.remove_walk(self.link)
        self.assertEqual(self.indexed(), [])


class _OpenedViaAnotherPath:
    """Only self.root is a scan root, the files are opened via self.other."""

    def setUp(self):
        super().setUp()
        self.root, self.other = self.pick_root()
        self.scan(self.root)
        self.indexed_img = os.path.join(self.root, "a.png")
        self.opened_img = os.path.join(self.other, "a.png")
        self.assertEqual(self.indexed(), [self.indexed_img])

    def post(self, url, **body):
        r = _client.post(url, json=body)
        self.assertEqual(r.status_code, 200, r.text)
        return r.json()

    def test_toggle_tag(self):
        opened = self.files(self.other)["a.png"]["fullpath"]
        self.toggle_tag(opened)
        self.assertEqual(self.tags_shown_for(self.indexed_img), ["picked"])
        self.assertEqual(self.tags_shown_for(opened), ["picked"])

        found = self.post(DB_API + "/search_by_substr", surstr="a.png")["files"]
        self.assertEqual([f["fullpath"] for f in found], [self.indexed_img])
        rebuild_image_index([self.root])
        self.assertEqual(self.indexed(), [self.indexed_img])
        self.assertEqual(self.custom_tags(self.indexed_img), ["picked"])

        self.toggle_tag(opened)
        self.assertEqual(self.tags_shown_for(self.indexed_img), [])

    def test_batch_tag_with_a_file_that_is_not_indexed_yet(self):
        Image.new("RGB", (8, 8), "blue").save(os.path.join(self.real, "new.png"))
        names = ["a.png", "new.png"]
        opened = [os.path.join(self.other, n) for n in names]
        self.post(
            DB_API + "/batch_update_image_tag",
            img_paths=opened, action="add", tag_id=self.tag.id,
        )
        self.assertEqual(sorted(self.indexed()), [os.path.join(self.root, n) for n in names])
        tags = self.post(DB_API + "/get_image_tags", paths=opened)
        self.assertEqual(
            {p: [t["name"] for t in ts] for p, ts in tags.items()}, {p: ["picked"] for p in opened}
        )

    def test_toggle_tag_with_limited_access(self):
        # the folders access is limited to are not the scan roots
        with patch.dict(os.environ, IIB_ACCESS_CONTROL_ALLOWED_PATHS=self.workdir):
            self.toggle_tag(self.opened_img)
        self.assertEqual(self.indexed(), [self.indexed_img])
        self.assertEqual(self.custom_tags(self.indexed_img), ["picked"])

    def test_organize_an_opened_folder(self):
        # the job itself is not run, it needs an embedding service
        no_job = Mock(create_task=lambda coro: coro.close())
        with patch.object(organize_files, "asyncio", no_job):
            job = self.post(
                DB_API + "/organize_files_start",
                folder_paths=[self.other], dest_folder=os.path.join(self.other, "sub"),
            )
        r = _client.get(DB_API + "/organize_files_status", params={"job_id": job["job_id"]})
        req = r.json()["req"]
        self.assertEqual(req["folder_paths"], [self.root])
        self.assertEqual(req["dest_folder"], os.path.join(self.root, "sub"))

    def test_edited_geninfo(self):
        self.post(API + "/update_exif", path=self.opened_img, exif="edited")
        self.assertEqual(self.indexed(), [self.indexed_img])
        for path in (self.opened_img, self.indexed_img):
            r = _client.get(API + "/image_geninfo", params={"path": path})
            self.assertEqual(r.json(), "edited")
        self.assertEqual(
            self.post(API + "/image_geninfo_batch", paths=[self.opened_img]),
            {self.opened_img: "edited"},
        )

    def test_search_in_an_opened_folder(self):
        self.toggle_tag(self.indexed_img)
        for url, query in (
            ("/search_by_substr", {"surstr": ""}),
            ("/match_images_by_tags", {"and_tags": [self.tag.id]}),
        ):
            with self.subTest(url=url):
                found = self.post(DB_API + url, folder_paths=[self.other], **query)["files"]
                self.assertEqual([f["fullpath"] for f in found], [self.indexed_img])

    def assert_only_row(self, *parts):
        path = os.path.join(self.root, *parts)
        self.assertEqual(self.indexed(), [path])
        self.assertEqual(self.custom_tags(path), ["picked"])

    def test_rename_move_flatten_and_delete(self):
        self.toggle_tag(self.indexed_img)
        self.post(DB_API + "/rename", path=self.opened_img, name="b.png")
        self.assert_only_row("b.png")

        sub = os.path.join(self.other, "sub")
        self.post(
            API + "/move_files", file_paths=[os.path.join(self.other, "b.png")], dest=sub
        )
        self.assert_only_row("sub", "b.png")

        self.post(API + "/flatten_folder", folder_path=self.other, dry_run=False)
        self.assert_only_row("b.png")

        self.post(API + "/delete_files", file_paths=[os.path.join(self.other, "b.png")])
        self.assertEqual(self.indexed(), [])


class LinkToAScanRootTest(_OpenedViaAnotherPath, _LinkedFolderCase):
    def pick_root(self):
        return self.real, self.link


class TargetOfALinkedScanRootTest(_OpenedViaAnotherPath, _LinkedFolderCase):
    def pick_root(self):
        return self.link, self.real


class BothPathsAreScanRootsTest(_LinkedFolderCase):
    def test_each_keeps_its_own_rows(self):
        self.scan(self.real, self.link)
        self.assertEqual(sorted(self.indexed()), [self.img, self.real_img])
        self.toggle_tag(self.img)
        self.assertEqual(self.custom_tags(self.img), ["picked"])
        self.assertEqual(self.custom_tags(self.real_img), [])


class ResolveScanRootsOnceTest(_LinkedFolderCase):
    """The scan roots are resolved once per request, not once per file."""

    def setUp(self):
        super().setUp()
        self.names = [f"{i}.png" for i in range(20)]
        for name in self.names:
            shutil.copy(self.real_img, os.path.join(self.real, name))
        empty = [os.path.join(self.workdir, f"empty{i}") for i in range(10)]
        for folder in empty:
            os.mkdir(folder)
        self.roots = [self.real, *empty]
        self.scan(*self.roots)

    def count_resolved_roots(self, url, **body):
        calls = []

        def realpath(path, *args, _realpath=os.path.realpath, **kwargs):
            calls.append(path)
            return _realpath(path, *args, **kwargs)

        with patch("os.path.realpath", realpath):
            r = _client.post(url, json=body)
        self.assertEqual(r.status_code, 200, r.text)
        return {root: calls.count(root) for root in self.roots}

    def test_batch_tag(self):
        for folder in (self.real, self.link):
            with self.subTest(opened_via=os.path.basename(folder)):
                tag = Tag.get_or_create(self.conn, "via " + os.path.basename(folder), "custom")
                self.conn.commit()
                counts = self.count_resolved_roots(
                    DB_API + "/batch_update_image_tag",
                    img_paths=[os.path.join(folder, n) for n in self.names],
                    action="add",
                    tag_id=tag.id,
                )
                self.assertEqual(counts, dict.fromkeys(self.roots, 1))
                for name in self.names:
                    self.assertIn(tag.name, self.custom_tags(os.path.join(self.real, name)))

    def test_tags_of_a_listing(self):
        counts = self.count_resolved_roots(
            DB_API + "/get_image_tags", paths=[os.path.join(self.link, n) for n in self.names]
        )
        self.assertEqual(counts, dict.fromkeys(self.roots, 1))


if __name__ == "__main__":
    unittest.main()
