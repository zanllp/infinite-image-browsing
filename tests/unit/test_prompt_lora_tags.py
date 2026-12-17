"""Tests for the <lora:...> and <lyco:...> tags that parse_prompt reads from a prompt.

Run from the repository root::

    python -m unittest discover -s tests/unit -p "test_prompt_lora_tags.py"
"""
import unittest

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


if __name__ == "__main__":
    unittest.main()
