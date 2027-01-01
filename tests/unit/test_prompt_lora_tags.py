"""Tests for the tags that parse_prompt reads from a prompt, <lora:...> and <lyco:...> included.

Run from the repository root::

    python -m unittest discover -s tests/unit -p "test_prompt_lora_tags.py"
"""
import tempfile
import unittest
from pathlib import Path

from PIL import Image
from PIL.PngImagePlugin import PngInfo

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


class NetworkNameTest(unittest.TestCase):
    def test_name_with_any_character(self):
        names = {
            "Blame!": "Blame!",
            "Y'shtola": "Y'shtola",
            "Choco&Vanilla_v1": "Choco&Vanilla v1",
            "royal_icing+": "royal icing+",
            "style@artist#2": "style@artist#2",
            "manga, greyscale, monochrome": "manga, greyscale, monochrome",
            "水彩，风格": "水彩，风格",
            "flat_color (v2)": "flat color v2",
        }
        for network in ("lora", "lyco"):
            for name, tag in names.items():
                with self.subTest(network=network, name=name):
                    res = parse_prompt(f"1girl, <{network}:{name}:0.6>, smile")
                    self.assertEqual(res[network], [{"name": tag, "value": 0.6}])
                    self.assertEqual(res["pos_prompt"], ["1girl", "smile"])

    def test_more_fields_after_the_name(self):
        for fields, value in (
            (":0.8:OUTALL", 0.8),
            (":0.8:lbw=OUTALL:stop=10", 0.8),
            (":0.8:1,0,0,0,1,1,1,1,1,1,1,1", 0.8),
            (":0.8 ", 0.8),
            (":te=0.5:unet=0.6", 1.0),
            (":..8", 1.0),
            ("", 1.0),
        ):
            with self.subTest(fields=fields):
                res = parse_prompt(f"1girl, <lora:add_detail{fields}>, smile")
                self.assertEqual(res["lora"], [{"name": "add detail", "value": value}])
                self.assertEqual(res["pos_prompt"], ["1girl", "smile"])

    def test_tags_in_angle_brackets_stay_tags(self):
        res = parse_prompt("<masterpiece:1.2, realistic, painting>, smile")
        self.assertEqual(res["pos_prompt"], ["<masterpiece", "realistic", "painting>", "smile"])
        self.assertEqual(res["lora"] + res["lyco"], [])

    def test_image_with_a_mistyped_weight(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "image.png"
            pnginfo = PngInfo()
            pnginfo.add_text(
                "parameters",
                "1girl, <lora:add_detail:..8>\nNegative prompt: lowres\n"
                "Steps: 20, Sampler: Euler a, CFG scale: 7, Seed: 1, Size: 512x768, Model: anything_v5",
            )
            Image.new("RGB", (8, 8)).save(path, pnginfo=pnginfo)
            params = get_exif_data(str(path)).params
        self.assertEqual(params.pos_prompt, ["1girl"])
        self.assertEqual(params.extra["lora"], [{"name": "add detail", "value": 1.0}])
        self.assertEqual(params.meta["Model"], "anything_v5")


class VideoTagsTest(unittest.TestCase):
    def read(self, text):
        with tempfile.TemporaryDirectory() as folder:
            video = Path(folder) / "clip.mp4"
            video.touch()
            video.with_suffix(".txt").write_text(text, encoding="utf-8")
            return get_exif_data(str(video)).params

    def test_last_tag_of_the_txt_file(self):
        params = self.read("1girl, smile, long hair\n")
        self.assertEqual(params.pos_prompt, ["1girl", "smile", "long hair"])
        self.assertEqual(params.meta, {"Source Identifier": "Video Tags"})

    def test_tags_that_look_like_parameters(self):
        params = self.read("1girl, <lora:a:1>, <lora:b:1>, <lora:c:1>")
        self.assertEqual(params.pos_prompt, ["1girl"])
        self.assertEqual(params.extra["lora"], [{"name": name, "value": 1.0} for name in "abc"])
        self.assertEqual(params.meta, {"Source Identifier": "Video Tags"})

        for text in (
            "1girl, (smile:1.1), (sky:1.2), (hair:1.3)",
            "1girl, smile:1.1, sky:1.2, hair:1.3",
            "1girl, smile\n(sky:1.1), (hair:1.2), (steps:1.3)",
        ):
            with self.subTest(text=text):
                params = self.read(text)
                self.assertEqual(params.pos_prompt[:4], ["1girl", "smile", "sky", "hair"])
                self.assertEqual(params.meta, {"Source Identifier": "Video Tags"})

    def test_generation_parameters(self):
        params = self.read(
            "1girl, smile <lora:a:1>\nNegative prompt: lowres\n"
            "Steps: 20, Sampler: Euler a, CFG scale: 7, Seed: 1, Size: 512x768"
        )
        self.assertEqual(params.pos_prompt, ["1girl", "smile"])
        self.assertEqual(params.meta["Steps"], "20")
        self.assertEqual(params.meta["Sampler"], "Euler a")
        self.assertEqual(params.meta["Source Identifier"], "Video Tags")


if __name__ == "__main__":
    unittest.main()
