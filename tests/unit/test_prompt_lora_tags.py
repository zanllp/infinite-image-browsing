"""Tests for the tags that parse_prompt reads from a prompt, <lora:...> and <lyco:...> included.

Run from the repository root::

    python -m unittest discover -s tests/unit -p "test_prompt_lora_tags.py"
"""
import tempfile
import unittest
from pathlib import Path

from scripts.iib.db.update_image_data import get_exif_data
from scripts.iib.tool import parse_generation_parameters, parse_prompt


class NegativeWeightTest(unittest.TestCase):
    def test_lora_with_a_negative_weight(self):
        for weight, value in (("-1", -1.0), ("-0.6", -0.6), ("-.5", -0.5), ("0.8:-0.4", -0.4)):
            with self.subTest(weight=weight):
                res = parse_prompt(f"1girl, <lora:add_detail:{weight}>, smile")
                self.assertEqual(res["lora"], [{"name": "add detail", "value": value}])
                self.assertEqual(res["pos_prompt"], ["1girl", "smile"])

    def test_lyco_with_a_negative_weight(self):
        res = parse_prompt("1girl, <lyco:glaze_v2:-0.3>")
        self.assertEqual(res["lyco"], [{"name": "glaze v2", "value": -0.3}])
        self.assertEqual(res["pos_prompt"], ["1girl"])

    def test_other_hyphens_still_become_spaces(self):
        res = parse_prompt("x-ray, cat-ears:1.2, <lora:my-style:0.8>")
        self.assertEqual(res["pos_prompt"], ["x ray", "cat ears"])
        self.assertEqual(res["lora"], [{"name": "my style", "value": 0.8}])

    def test_generation_parameters_list_the_lora(self):
        res = parse_generation_parameters(
            "masterpiece, 1girl, <lora:add_detail:-0.6>, <lora:flat_color:0.8>\n"
            "Negative prompt: lowres\n"
            "Steps: 20, Sampler: Euler a, CFG scale: 7, Seed: 1, Size: 512x768, Model: anything_v5"
        )
        self.assertEqual(
            res["lora"],
            [{"name": "add detail", "value": -0.6}, {"name": "flat color", "value": 0.8}],
        )
        self.assertEqual(res["pos_prompt"], ["masterpiece", "1girl"])


class TagsWithoutCommaTest(unittest.TestCase):
    def test_tag_in_front_of_a_network(self):
        for network in ("<lora:add_detail:0.6>", "<LORA:add_detail:0.6>", "<lyco:add_detail:0.6>"):
            for prompt in (f"1girl, smile {network}", f"1girl, smile{network}", f"1girl, (smile:1.2) {network}"):
                with self.subTest(prompt=prompt):
                    res = parse_prompt(prompt)
                    self.assertEqual(res["lora"] + res["lyco"], [{"name": "add detail", "value": 0.6}])
                    self.assertEqual(res["pos_prompt"], ["1girl", "smile"])

    def test_loras_without_a_space(self):
        res = parse_prompt("1girl <lora:a:1><lora:b:0.5>smile")
        self.assertEqual(res["lora"], [{"name": "a", "value": 1.0}, {"name": "b", "value": 0.5}])
        self.assertEqual(res["pos_prompt"], ["1girl", "smile"])

    def test_other_networks_are_not_tags(self):
        res = parse_prompt("1girl <hypernet:my_style:0.5>, <hypernet:other:1>, (<3:1.2), smile")
        self.assertEqual(res["pos_prompt"], ["1girl", "<3", "smile"])

    def test_line_break(self):
        res = parse_generation_parameters(
            "masterpiece, best quality\n1girl, (smile,\nlong hair:1.2)\n\noutdoors <lora:add_detail:0.6>\n"
            "Negative prompt: lowres\n"
            "Steps: 20, Sampler: Euler a, CFG scale: 7, Seed: 1, Size: 512x768, Model: anything_v5"
        )
        self.assertEqual(
            res["pos_prompt"], ["masterpiece", "best quality", "1girl", "smile", "long hair", "outdoors"]
        )
        self.assertEqual(res["lora"], [{"name": "add detail", "value": 0.6}])


class VideoTagsTest(unittest.TestCase):
    def test_last_tag_of_the_txt_file(self):
        with tempfile.TemporaryDirectory() as folder:
            video = Path(folder) / "clip.mp4"
            video.touch()
            video.with_suffix(".txt").write_text("1girl, smile, long hair\n", encoding="utf-8")
            info = get_exif_data(str(video))
        self.assertEqual(info.params.pos_prompt, ["1girl", "smile", "long hair"])
        self.assertEqual(info.params.meta, {"Source Identifier": "Video Tags"})


if __name__ == "__main__":
    unittest.main()
