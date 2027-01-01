"""Regression tests for resource tags in the image index."""
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from PIL import Image
from PIL.PngImagePlugin import PngInfo

from scripts.iib.auto_tag import AutoTagMatcher
from scripts.iib.db.datamodel import DataBase, Image as DbImg, ImageTag, Tag
from scripts.iib.db.update_image_data import rebuild_image_index, update_image_data


class ResourceTagTest(unittest.TestCase):
    def setUp(self):
        with patch.object(DataBase, "get_db_file_path", return_value=":memory:"):
            self.conn = DataBase.init()
        self.addCleanup(self.conn.close)

    @patch.object(AutoTagMatcher, "_instance", None)
    def test_long_names_survive_index_and_rebuild(self):
        model = "墨幽的姐姐——墨幽岚_v2"
        lora = "测试模型名称超过十二个字符"
        info = PngInfo()
        info.add_text("parameters", (
            f"cat, {lora}, <lora:{lora}:0.8>, <lyco:{lora}:1>\n"
            "Negative prompt: blurry\n"
            f"Steps: 20, Sampler: Euler a, Seed: 1, Model hash: f70a0b9828, Model: {model}"
        ))
        with tempfile.TemporaryDirectory() as folder, patch.object(DataBase, "get_conn", return_value=self.conn):
            Image.new("RGB", (1, 1)).save(Path(folder) / "test.png", pnginfo=info)
            for index in (update_image_data, rebuild_image_index):
                with self.subTest(index=index.__name__):
                    index([folder])
                    rows = self.conn.execute(
                        "SELECT type, name, count FROM tag JOIN image_tag ON tag.id = image_tag.tag_id "
                        "WHERE type IN ('Model', 'lora', 'lyco', 'pos')"
                    )
                    self.assertCountEqual(rows, [
                        ("Model", model, 1), ("lora", lora, 1), ("lyco", lora, 1), ("pos", "cat", 1),
                    ])

    @patch.object(AutoTagMatcher, "_instance", None)
    def test_rebuild_indexes_the_saved_edit_and_keeps_custom_tags(self):
        info = PngInfo()
        info.add_text("parameters", "cat, <lora:old:1>\nSteps: 20, Sampler: Euler, Model: original")
        edited = (
            "dog, <lora:Blame!:0.8:OUTALL>\nNegative prompt: blurry\n"
            "Steps: 25, Sampler: DDIM, Model: edited, Size: 512x512, Source Identifier: ComfyUI"
        )
        with tempfile.TemporaryDirectory() as folder, patch.object(DataBase, "get_conn", return_value=self.conn):
            path = str(Path(folder) / "edited.png")
            Image.new("RGB", (3, 2)).save(path, pnginfo=info)
            update_image_data([folder])
            img = DbImg.get(self.conn, path)
            img.update_exif(self.conn, edited)
            picked = Tag.get_or_create(self.conn, "picked", "custom")
            ImageTag(img.id, picked.id).save(self.conn)
            self.conn.commit()

            for _ in range(2):
                rebuild_image_index([folder])
                saved = DbImg.get(self.conn, path)
                self.assertEqual((saved.id, saved.exif, saved.exif_edited), (img.id, edited, True))
                tags = ImageTag.get_tags_for_image(self.conn, img.id)
                self.assertCountEqual([(t.type, t.name, t.count) for t in tags if t.type != "custom"], [
                    ("pos", "dog", 1), ("lora", "Blame!", 1), ("Model", "edited", 1),
                    ("Sampler", "DDIM", 1), ("Source Identifier", "ComfyUI", 1),
                    ("size", "3 × 2", 1), ("Media Type", "Image", 1),
                ])
                self.assertEqual([t.id for t in tags if t.type == "custom"], [picked.id])

    @patch.object(AutoTagMatcher, "_instance", None)
    def test_rebuild_distinguishes_short_editor_metadata_from_plain_loras(self):
        with tempfile.TemporaryDirectory() as folder, patch.object(DataBase, "get_conn", return_value=self.conn):
            path = str(Path(folder) / "edited.png")
            Image.new("RGB", (1, 1)).save(path)
            img = DbImg(path, exif_edited=True)
            img.save(self.conn)
            for text, expected in (
                ("cat\nNegative prompt: dog\nSteps: 20, Model: sunny", [("pos", "cat"), ("Model", "sunny")]),
                ("<lora:a:1>, <lora:b:1>, <lora:c:1>", [("lora", name) for name in "abc"]),
            ):
                with self.subTest(text=text):
                    img.update_exif(self.conn, text)
                    self.conn.commit()
                    rebuild_image_index([folder])
                    tags = ImageTag.get_tags_for_image(self.conn, img.id)
                    self.assertCountEqual(
                        [(t.type, t.name) for t in tags if t.type in ("Model", "pos", "lora")], expected
                    )

    @patch.object(AutoTagMatcher, "_instance", None)
    def test_rebuild_uses_edited_video_tags_without_a_sidecar(self):
        with tempfile.TemporaryDirectory() as folder, patch.object(DataBase, "get_conn", return_value=self.conn):
            video = Path(folder) / "clip.mp4"
            video.write_bytes(b"\x00\x00\x00\x18ftypisom\x00\x00\x02\x00isomiso2")
            img = DbImg(str(video), exif="smile, <lora:a:1>, <lora:b:1>, <lora:c:1>", exif_edited=True)
            img.save(self.conn)
            self.conn.commit()
            rebuild_image_index([folder])
            tags = ImageTag.get_tags_for_image(self.conn, img.id)
            self.assertCountEqual([(t.type, t.name) for t in tags], [
                ("pos", "smile"), ("lora", "a"), ("lora", "b"), ("lora", "c"),
                ("Source Identifier", "Video Tags"), ("Media Type", "Video"), ("size", "Unknown Size"),
            ])

    def test_word_limit_still_applies_to_prompt_and_custom_tags(self):
        name = "a model name with more than eight words and forty characters"
        for kind in ("Model", "Sampler", "Refiner", "Hires upscaler", "Postprocess upscaler"):
            with self.subTest(kind=kind):
                tag = Tag.get_or_create(self.conn, name, kind)
                self.assertIsNotNone(tag)
                self.assertEqual(tag.name, name)
        for kind in ("pos", "custom"):
            with self.subTest(kind=kind):
                self.assertIsNone(Tag.get_or_create(self.conn, name, kind))
                self.assertIsNone(Tag.get_or_create(self.conn, "测" * 13, kind))
                self.assertIsNotNone(Tag.get_or_create(self.conn, "测" * 12, kind))

    def test_oversized_resource_name_is_rejected_not_truncated(self):
        name = "测" * 512
        self.assertIsNotNone(Tag.get_or_create(self.conn, name, "Model"))
        self.assertIsNone(Tag.get_or_create(self.conn, name + "A", "Model"))
