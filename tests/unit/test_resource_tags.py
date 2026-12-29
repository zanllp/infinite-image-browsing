"""Regression tests for long resource names in the image index (#1080)."""
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from PIL import Image
from PIL.PngImagePlugin import PngInfo

from scripts.iib.auto_tag import AutoTagMatcher
from scripts.iib.db.datamodel import DataBase, Tag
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
