"""
Tests for the graph-walk path of ``ComfyUIParser`` (``comfyui.py`` and ``comfyui_graphwalk.py``):
what IIB gets for synthetic ComfyUI graphs, the rules file, and the fallback to the older code.
"""

import json
import os
import tempfile
import threading
import time
import types
import unittest
from pathlib import Path
from unittest import mock

import piexif
from PIL import Image
from PIL.PngImagePlugin import PngInfo

from scripts.iib.parsers import comfyui, comfyui_graphwalk, graphwalk
from scripts.iib.parsers.comfyui import ComfyUIParser
from scripts.iib.parsers.model import ImageGenerationInfo
from scripts.iib.tool import omit, parse_generation_parameters
from .graphs import (
    CIVITAI_NEW, CIVITAI_OLD, HASHES_NEW, LORA_HASHES_NEW, NEGATIVE, PARAMS_NEW, PARAMS_OLD, POSITIVE,
    basic_graph, node, ref,
)


def lora_graph(name="styles/pastel_v1.5.safetensors", weight=0.8):
    g = basic_graph(model_ref=ref(6))
    g["6"] = node("LoraLoader", model=ref(1), clip=ref(1, 1), lora_name=name,
                  strength_model=weight, strength_clip=weight)
    return g


class CleanEnvironment(unittest.TestCase):
    """
    No test depends on the environment it runs in: the variables the parser reads are removed for
    the test (and put back after it), and the rules, which are read once, are read afresh.
    """

    def setUp(self):
        super().setUp()
        patcher = mock.patch.dict(os.environ)
        patcher.start()
        self.addCleanup(patcher.stop)
        for name in (comfyui_graphwalk.RULES_ENV, "IIB_COMFYUI_EXTRACT_ALL_PROMPTS"):
            os.environ.pop(name, None)
        comfyui_graphwalk.reset_rules()
        self.addCleanup(comfyui_graphwalk.reset_rules)


class AdapterCase(CleanEnvironment):
    def setUp(self):
        super().setUp()
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.dir = Path(self._tmp.name)
        self.plugin = ComfyUIParser

    def png(self, graph, name="a.png", parameters=None):
        info = PngInfo()
        info.add_text("prompt", json.dumps(graph))
        info.add_text("workflow", "{}")
        if parameters is not None:
            info.add_text("parameters", parameters)
        path = self.dir / name
        Image.new("RGB", (8, 12), "white").save(path, pnginfo=info)
        return path

    def parse(self, path):
        with Image.open(path) as img:
            self.assertTrue(self.plugin.test(img, str(path)))
            return self.plugin.parse(img, str(path))

    def lora_names(self, result):
        return [x["name"] for x in result.params.extra["lora"]]


class NormalImages(AdapterCase):
    def test_meta_pos_prompt_and_lora_match_the_text_round_trip(self):
        """For a plain graph the direct meta / LoRA list equal what IIB parses from the text."""
        graph = lora_graph()
        result = self.parse(self.png(graph))
        info = graphwalk.extract_from_prompt(graph)
        reference = parse_generation_parameters(graphwalk.format_a1111(info) + ", Source Identifier: ComfyUI")
        self.assertEqual(result.params.meta, reference["meta"] | {"final_width": 8, "final_height": 12})
        # The text round-trip loses the last phrase before the LoRA tags (see Loras).
        self.assertEqual(result.params.pos_prompt, reference["pos_prompt"] + [POSITIVE])
        self.assertEqual(result.params.extra["lora"], reference["lora"])
        self.assertEqual(result.params.extra["lyco"], reference["lyco"])
        self.assertEqual(self.lora_names(result), ["pastel v1.5"])
        self.assertEqual(result.params.meta["Size-1"], "512")
        self.assertEqual(result.params.meta["Source Identifier"], "ComfyUI")

    def test_scheduler_is_its_own_meta_key(self):
        result = self.parse(self.png(basic_graph()))
        self.assertEqual(result.params.meta["Sampler"], "euler")
        self.assertEqual(result.params.meta["Schedule type"], "normal")

    def test_raw_info_is_unchanged(self):
        result = self.parse(self.png(basic_graph()))
        self.assertEqual(
            result.raw_info,
            f"{POSITIVE}\nNegative prompt: {NEGATIVE}\n"
            "Steps: 20, Sampler: euler, Schedule type: normal, CFG scale: 7.5, Seed: 123, Size: 512x768, Model: apple_model"
            ", Source Identifier: ComfyUI",
        )

    def test_few_resolved_params_keep_meta_and_clean_prompts(self):
        g = basic_graph(steps=None, cfg=None, seed=None, sampler_name=None, scheduler=None)
        g["4"] = node("SomeUnknownLatent")
        result = self.parse(self.png(g))
        self.assertEqual(result.params.meta["Source Identifier"], "ComfyUI")
        self.assertEqual(result.params.meta["Model"], "apple_model")
        self.assertNotIn("source identifier", result.params.pos_prompt)
        self.assertEqual(result.params.pos_prompt, ["a red apple on a wooden table"])

    def test_no_params_at_all(self):
        g = basic_graph(steps=None, cfg=None, seed=None, sampler_name=None, scheduler=None)
        g["4"] = node("SomeUnknownLatent")
        g["1"]["inputs"]["ckpt_name"] = ""
        result = self.parse(self.png(g))
        self.assertEqual(result.params.meta["Source Identifier"], "ComfyUI")
        self.assertEqual(result.params.pos_prompt, ["a red apple on a wooden table"])

    def test_prompt_with_colons_stays_prompt(self):
        g = basic_graph()
        g["2"]["inputs"]["text"] = "hair: red, eyes: blue, skin: pale"
        result = self.parse(self.png(g))
        self.assertEqual(result.params.pos_prompt, ["hair", "eyes", "skin"])


def old_round_trip(info):
    """IIB's text round-trip with a stand-in parameters line: the reference for ``PromptTags``."""
    text = graphwalk.a1111_prompt_text(info, lora_separator=", ")
    params = parse_generation_parameters(f"{text}\nSteps: 0, Sampler: none, Seed: 0" if text else "Steps: 0, Sampler: none, Seed: 0")
    return {
        "pos_prompt": params["pos_prompt"],
        "lora": comfyui_graphwalk._merge_loras(info, params["lora"]),
        "lyco": params["lyco"],
    }


PROMPTS = [
    POSITIVE,
    "a red apple, on a wooden table",
    "hair: red, eyes: blue, skin: pale",
    "(a red apple:1.2), [on a wooden table], {soft} light, (a red apple:1.2)",
    "a red apple\nsecond line, third phrase\n  indented line , last",
    "a red apple BREAK on a wooden table BREAK soft light",
    "a red apple，on a wooden table_with-dashes，， ,",
    "A Red Apple, a red apple, A RED APPLE",
    "a red apple <lyco:glaze_v2:0.6>, on a table <lora:typed_one:0.5>, <lora:Typed_One:0.9>",
    "<lora:only_a_tag:1> a red apple",
    "embedding:easy_neg, a red apple, ext: more text",
    "   ",
    "",
]


def tag_info(positive, negative="blurry", loras=()):
    return {"positive": positive, "negative": negative, "loras": list(loras)}


class PromptTags(CleanEnvironment):
    LORA_SETS = [
        [],
        [("styles/pastel_v1.5.safetensors", 0.8)],
        [("slider+plus_v2.safetensors", -0.5), ("it's-fine.safetensors", 0.75), ("Pastel_V1.5", 1)],
    ]

    def cases(self):
        for positive in PROMPTS:
            for loras in self.LORA_SETS:
                for negative in ("", "blurry, low quality\nsecond negative line"):
                    yield tag_info(positive, negative, loras)

    def test_parse_prompt_gives_the_old_round_trip_result(self):
        for info in self.cases():
            new = comfyui_graphwalk._prompt_tags(info)
            new["lora"] = comfyui_graphwalk._merge_loras(info, new["lora"])
            self.assertEqual(new, old_round_trip(info), info)

    def test_fixed_expectations(self):
        info = tag_info("(a red apple:1.2), on a wooden table_top, A Red Apple", "blurry",
                        [("styles/pastel_v1.5.safetensors", 0.8)])
        self.assertEqual(comfyui_graphwalk._prompt_tags(info), {
            "pos_prompt": ["a red apple", "on a wooden table top"],
            "lora": [{"name": "pastel v1.5", "value": 0.8}],
            "lyco": [],
        })

    def test_negative_prompt_never_becomes_a_tag(self):
        tags = comfyui_graphwalk._prompt_tags(tag_info(POSITIVE, "blurry, ugly"))
        self.assertEqual(tags["pos_prompt"], [POSITIVE])

    def test_whole_image_matches_the_old_round_trip(self):
        for loras in self.LORA_SETS:
            g = basic_graph()
            g["2"]["inputs"]["text"] = "a red apple, (on a wooden table:1.1), soft light"
            if loras:
                g["6"] = node("LoraLoader", model=ref(1), clip=ref(1, 1), lora_name=loras[0][0],
                              strength_model=loras[0][1], strength_clip=loras[0][1])
                g["9"]["inputs"]["model"] = ref(6)
            info = graphwalk.extract_from_prompt(g)
            tmp = tempfile.TemporaryDirectory()
            self.addCleanup(tmp.cleanup)
            png = PngInfo()
            png.add_text("prompt", json.dumps(g))
            path = Path(tmp.name) / "a.png"
            Image.new("RGB", (8, 12)).save(path, pnginfo=png)
            with Image.open(path) as img:
                result = ComfyUIParser.parse(img, str(path))
            old = old_round_trip(info)
            self.assertEqual(result.params.pos_prompt, old["pos_prompt"])
            self.assertEqual(result.params.extra, {"lora": old["lora"], "lyco": old["lyco"]})


class Loras(AdapterCase):
    def test_negative_weight_and_odd_names_reach_the_lora_list(self):
        g = basic_graph(model_ref=ref(6))
        g["6"] = node("LoraLoader", model=ref(1), clip=ref(1, 1), lora_name="slider+plus_v2.safetensors",
                      strength_model=-0.5, strength_clip=-0.5)
        g["7"] = node("LoraLoaderModelOnly", model=ref(6), lora_name="it's-fine.safetensors", strength_model=0.75)
        g["9"]["inputs"]["model"] = ref(7)
        result = self.parse(self.png(g))
        self.assertEqual(
            result.params.extra["lora"],
            [{"name": "it's fine", "value": 0.75}, {"name": "slider+plus v2", "value": -0.5}],
        )

    def test_lora_tags_stay_in_the_prompt_text(self):
        result = self.parse(self.png(lora_graph()))
        self.assertIn("<lora:pastel_v1.5:0.8>", result.raw_info)

    def test_last_phrase_before_the_lora_tags_is_a_prompt_tag(self):
        g = lora_graph()
        g["2"]["inputs"]["text"] = "a red apple, on a wooden table"
        result = self.parse(self.png(g))
        self.assertEqual(result.params.pos_prompt, ["a red apple", "on a wooden table"])
        self.assertEqual(self.lora_names(result), ["pastel v1.5"])
        self.assertIn("on a wooden table <lora:pastel_v1.5:0.8>", result.raw_info)

    def test_lora_typed_in_the_prompt_text_is_kept(self):
        g = basic_graph()
        g["2"]["inputs"]["text"] = f"{POSITIVE}, <lora:typed_one:0.5>"
        result = self.parse(self.png(g))
        self.assertEqual(self.lora_names(result), ["typed one"])

    def test_the_graph_wins_over_the_prompt_text_for_the_same_lora(self):
        g = lora_graph(weight=0.8)
        g["2"]["inputs"]["text"] = f"{POSITIVE}, <lora:pastel_v1.5:0.3>"
        result = self.parse(self.png(g))
        self.assertEqual(result.params.extra["lora"], [{"name": "pastel v1.5", "value": 0.8}])

    def test_merge_puts_the_graph_before_the_text_and_the_graph_weight_wins(self):
        info = {"loras": [("styles/pastel_v1.5.safetensors", 0.8)]}
        text = [{"name": "pastel v1.5", "value": 0.3}, {"name": "typed one", "value": 0.5}]
        self.assertEqual(
            comfyui_graphwalk._merge_loras(info, text),
            [{"name": "pastel v1.5", "value": 0.8}, {"name": "typed one", "value": 0.5}],
        )

    def test_the_same_lora_in_another_case_is_listed_once(self):
        info = {"loras": [("Pastel_V1.5", 0.8)]}
        text = [{"name": "pastel v1.5", "value": 0.3}]
        self.assertEqual(comfyui_graphwalk._merge_loras(info, text), [{"name": "Pastel V1.5", "value": 0.8}])
        g = lora_graph(name="Pastel_V1.5.safetensors", weight=0.8)
        g["2"]["inputs"]["text"] = f"{POSITIVE}, <lora:pastel_v1.5:0.3>"
        self.assertEqual(self.lora_names(self.parse(self.png(g))), ["Pastel V1.5"])

    def test_names_match_what_iib_makes_of_the_tag(self):
        for stem in ("simple", "with_underscore-and-dash", "Mixed Case v1.5", "paren (v2)", "dir_style"):
            iib = parse_generation_parameters(f"a <lora:{stem}:0.7>\nSteps: 1, Sampler: x, Seed: 1")["lora"]
            self.assertEqual(iib, [{"name": comfyui_graphwalk._iib_lora_name(stem), "value": 0.7}], stem)


RESOURCE_META_KEYS = ("Model hash", "Hashes", "Lora hashes", "Civitai resources")


def compact(value):
    return json.dumps(value, separators=(",", ":"), ensure_ascii=False)


class ImageSaver(AdapterCase):
    def baseline(self, graph=None):
        return self.parse(self.png(graph or basic_graph(), "base.png"))

    def with_chunk(self, text, graph=None):
        return self.parse(self.png(graph or basic_graph(), "saver.png", parameters=text))

    def test_current_form_adds_resources_to_meta_line_and_extra(self):
        result = self.with_chunk(PARAMS_NEW)
        meta = result.params.meta
        self.assertEqual(meta["Model hash"], "0a1b2c3d4e")
        self.assertEqual(meta["Hashes"], compact(HASHES_NEW))
        self.assertEqual(meta["Lora hashes"], LORA_HASHES_NEW)
        self.assertEqual(meta["Civitai resources"], compact(CIVITAI_NEW))
        extra = result.params.extra
        self.assertEqual(extra["model_hash"], "0a1b2c3d4e")
        self.assertEqual(extra["hashes"], HASHES_NEW)
        self.assertEqual(extra["lora_hashes"], {"pastel_v1": "1122334455", "other_one": "66778899aa"})
        self.assertEqual(extra["civitai_resources"], CIVITAI_NEW)
        line = result.raw_info.splitlines()[-1]
        self.assertTrue(line.startswith("Steps: 20, Sampler: euler, Schedule type: normal, CFG scale: 7.5, Seed: 123, "
                                        "Size: 512x768, Model hash: 0a1b2c3d4e, Model: apple_model, Hashes: \""), line)
        self.assertTrue(line.endswith(", Source Identifier: ComfyUI"), line)

    def test_older_form_adds_civitai_resources_only(self):
        result = self.with_chunk(PARAMS_OLD)
        self.assertEqual(result.params.meta["Civitai resources"], compact(CIVITAI_OLD))
        for key in ("Model hash", "Hashes", "Lora hashes"):
            self.assertNotIn(key, result.params.meta)
        self.assertEqual(set(result.params.extra) - {"lora", "lyco"}, {"civitai_resources"})

    def test_only_resources_come_from_the_chunk(self):
        base, saver = self.baseline(), self.with_chunk(PARAMS_NEW)
        keep = {k: v for k, v in saver.params.meta.items() if k not in RESOURCE_META_KEYS}
        self.assertEqual(keep, base.params.meta)
        self.assertEqual(saver.params.pos_prompt, base.params.pos_prompt)
        self.assertEqual(saver.params.extra["lora"], base.params.extra["lora"])
        self.assertEqual(saver.params.meta["Sampler"], "euler")  # the chunk says "Euler a"

    def test_fields_that_only_the_chunk_has_are_not_taken(self):
        chunk = PARAMS_NEW.replace("Seed: 123", "Seed: 123, Denoising strength: 0.5")
        path = self.png(basic_graph(), "saver.png", parameters=chunk)
        meta = self.parse(path).params.meta
        for key in ("Version", "Denoising strength"):
            self.assertNotIn(key, meta)
        old = old_result(path)[1]["meta"]  # the code below the graph walk takes every field of the text
        self.assertEqual((old["Version"], old["Denoising strength"], old["Sampler"]), ("ComfyUI", "0.5", "Euler a"))
        self.assertEqual(meta["Sampler"], "euler")

    def test_missing_chunk_changes_nothing(self):
        base = self.baseline()
        again = self.parse(self.png(basic_graph(), "again.png"))
        self.assertEqual(again.raw_info, base.raw_info)
        self.assertEqual(again.params.meta, base.params.meta)
        self.assertEqual(set(again.params.extra), {"lora", "lyco"})

    def test_broken_chunks_change_nothing(self):
        base = self.baseline()
        for text in ("", "garbage", "Steps: 1, Hashes: {", 'a\nSteps: 20, Civitai resources: [{"x":, Model hash: ',
                     "Steps: " + "[" * 5000, "\x00\ufffd Steps: 1, Hashes: \"", "Negative prompt:"):
            result = self.with_chunk(text)
            self.assertEqual(result.raw_info, base.raw_info, text[:30])
            self.assertEqual(result.params.meta, base.params.meta, text[:30])

    def test_reading_the_chunk_never_fails_the_parse(self):
        with mock.patch.object(graphwalk, "image_saver_resources", side_effect=RuntimeError("boom")):
            result = self.with_chunk(PARAMS_NEW)
        self.assertEqual(result.raw_info, self.baseline().raw_info)

    def test_chunk_is_read_from_png_only(self):
        path = self.dir / "a.png"
        Image.new("RGB", (8, 12)).save(path)
        with Image.open(path) as img:
            img.info["parameters"] = PARAMS_NEW
            self.assertEqual(comfyui_graphwalk.read_resources(img), graphwalk.image_saver_resources(PARAMS_NEW))
            img.format = "WEBP"
            self.assertEqual(comfyui_graphwalk.read_resources(img), {})

    def test_graph_without_known_sampler_is_still_parsed_from_the_chunk(self):
        g = basic_graph()
        g["9"] = node("ImageInvert", image=ref(4))  # nothing that samples
        result = self.with_chunk(PARAMS_NEW, g)
        self.assertEqual(result.raw_info, PARAMS_NEW + ", Source Identifier: ComfyUI")
        self.assertEqual(result.params.meta["Sampler"], "Euler a")  # as before: the chunk, not the graph

    def test_line_survives_iibs_parser(self):
        """IIB's ``parse_generation_parameters`` reads the generated line back: same keys
        and values as the parser's meta, no stray keys, resources whole."""
        for chunk in (PARAMS_NEW, PARAMS_OLD):
            result = self.with_chunk(chunk)
            iib = parse_generation_parameters(result.raw_info)["meta"]
            own = {k: v for k, v in result.params.meta.items() if not k.startswith("final_")}
            self.assertEqual(iib, own)
            for key in RESOURCE_META_KEYS:
                if key in own:
                    self.assertEqual(iib[key], own[key])
            self.assertEqual(json.loads(iib["Civitai resources"]), json.loads(compact(
                CIVITAI_NEW if chunk is PARAMS_NEW else CIVITAI_OLD)))

    def test_prompt_with_odd_characters_does_not_disturb_the_line(self):
        g = basic_graph()
        g["2"]["inputs"]["text"] = 'a "red" apple, Hashes: {x}, Steps: 5'
        result = self.with_chunk(PARAMS_NEW, g)
        self.assertEqual(result.params.meta["Hashes"], compact(HASHES_NEW))


class ClipSkip(AdapterCase):
    def graph(self, layer=-2):
        g = basic_graph()
        g["5"] = node("CLIPSetLastLayer", clip=ref(1, 1), stop_at_clip_layer=layer)
        g["2"]["inputs"]["clip"] = ref(5)
        return g

    def test_clip_skip_is_in_the_line_and_the_meta(self):
        result = self.parse(self.png(self.graph()))
        self.assertEqual(result.params.meta["Clip skip"], "2")
        self.assertTrue(result.raw_info.endswith("Model: apple_model, Clip skip: 2, Source Identifier: ComfyUI"),
                        result.raw_info)

    def test_clip_skip_one_and_no_layer_leave_it_out(self):
        for graph in (self.graph(-1), basic_graph()):
            result = self.parse(self.png(graph))
            self.assertNotIn("Clip skip", result.params.meta)
            self.assertNotIn("Clip skip", result.raw_info)

    def test_meta_equals_what_iib_reads_from_the_line(self):
        result = self.parse(self.png(self.graph()))
        iib = parse_generation_parameters(result.raw_info)["meta"]
        self.assertEqual(iib, {k: v for k, v in result.params.meta.items() if not k.startswith("final_")})
        self.assertEqual(iib["Clip skip"], "2")

    def test_it_is_no_tag_and_no_prompt_tag(self):
        result = self.parse(self.png(self.graph()))
        self.assertEqual(result.params.pos_prompt, [POSITIVE])
        self.assertEqual(set(result.params.extra), {"lora", "lyco"})

    def test_position_with_image_saver_resources_and_the_chunk_value_is_not_used(self):
        chunk = PARAMS_NEW.replace("Seed: 123", "Seed: 123, Clip skip: 5")
        result = self.parse(self.png(self.graph(), "saver.png", parameters=chunk))
        line = result.raw_info.splitlines()[-1]
        self.assertIn(", Model hash: 0a1b2c3d4e, Model: apple_model, Clip skip: 2, Hashes: \"", line)
        self.assertNotIn("Clip skip: 5", line)
        self.assertEqual(result.params.meta["Clip skip"], "2")
        plain = self.parse(self.png(basic_graph(), "saver2.png", parameters=chunk))
        self.assertNotIn("Clip skip", plain.params.meta)


def old_result(path):
    """What ComfyUIParser gave before the graph walk: the code the parser falls back to."""
    with Image.open(path) as img:
        if comfyui.is_img_created_by_comfyui_with_webui_gen_info(img):
            info = comfyui.read_sd_webui_gen_info_from_image(img, str(path)) + ", Source Identifier: ComfyUI"
            params = parse_generation_parameters(info)
        else:
            params = comfyui.get_comfyui_exif_data(img)
            info = comfyui.comfyui_exif_data_to_str(params)
        return info, params


class Fallback(AdapterCase):
    def no_sampler_graph(self):
        g = basic_graph()
        g["9"] = node("ImageInvert", image=ref(4))  # nothing that samples
        return g

    def assert_old_result(self, result, path):
        info, params = old_result(path)
        self.assertEqual(result.raw_info, info)
        self.assertEqual(result.params.meta, params["meta"] | {"final_width": 8, "final_height": 12})
        self.assertEqual(result.params.pos_prompt, params["pos_prompt"])
        self.assertEqual(result.params.extra, omit(params, ["meta", "pos_prompt"]))

    def test_graph_without_sampler_is_parsed_the_old_way(self):
        path = self.png(self.no_sampler_graph())
        with mock.patch.object(comfyui.logger, "info") as info:
            result = self.parse(path)
        self.assert_old_result(result, path)
        self.assertEqual(result.params.meta["Source Identifier"], "ComfyUI")
        info.assert_called_once()
        self.assertNotIn(POSITIVE, json.dumps([str(a) for a in info.call_args.args]))

    def test_a_png_without_a_prompt_chunk_does_not_log_a_missing_sampler(self):
        info = PngInfo()
        info.add_text("parameters", PARAMS_NEW)
        info.add_text("workflow", "{}")
        path = self.dir / "text_only.png"
        Image.new("RGB", (8, 12)).save(path, pnginfo=info)
        with mock.patch.object(comfyui.logger, "info") as logged, \
                mock.patch.object(graphwalk, "extract_from_prompt") as walk:
            result = self.parse(path)
        logged.assert_not_called()
        walk.assert_not_called()
        self.assert_old_result(result, path)
        self.assertEqual(result.params.meta["Model hash"], "0a1b2c3d4e")

    def test_core_exception_falls_back_and_is_logged(self):
        path = self.png(basic_graph())
        with mock.patch.object(graphwalk, "extract_from_prompt", side_effect=RuntimeError("boom")), \
                mock.patch.object(comfyui.logger, "warning") as warn:
            result = self.parse(path)
        self.assert_old_result(result, path)
        warn.assert_called_once()
        self.assertIn(str(path), warn.call_args.args)
        self.assertNotIn(POSITIVE, json.dumps([str(a) for a in warn.call_args.args]))

    def test_exception_in_the_adapter_falls_back(self):
        path = self.png(basic_graph())
        with mock.patch.object(comfyui_graphwalk, "_prompt_tags", side_effect=RuntimeError("boom")):
            result = self.parse(path)
        self.assert_old_result(result, path)

    def test_failing_old_code_gives_dimensions(self):
        path = self.png(self.no_sampler_graph())
        with mock.patch.object(comfyui, "get_comfyui_exif_data", side_effect=RuntimeError("boom")):
            result = self.parse(path)
        self.assertEqual(result.params.meta, {"final_width": 8, "final_height": 12})

    def test_a_prompt_chunk_that_is_not_a_graph_falls_back(self):
        for text in ("not json", "[]", "{}", '"text"'):
            info = PngInfo()
            info.add_text("prompt", text)
            info.add_text("workflow", "{}")
            path = self.dir / "odd.png"
            Image.new("RGB", (8, 12)).save(path, pnginfo=info)
            with Image.open(path) as img:
                self.assertTrue(ComfyUIParser.test(img, str(path)))
                self.assertIsInstance(ComfyUIParser.parse(img, str(path)), ImageGenerationInfo)

    def test_extract_all_prompts_keeps_the_old_path(self):
        path = self.png(lora_graph())
        os.environ["IIB_COMFYUI_EXTRACT_ALL_PROMPTS"] = "true"
        with mock.patch.object(graphwalk, "extract_from_prompt") as walk:
            result = self.parse(path)
        walk.assert_not_called()
        self.assert_old_result(result, path)
        self.assertEqual(result.params.pos_prompt, ["a red apple on a wooden table", "break", "blurry"])  # every CLIPTextEncode
        os.environ["IIB_COMFYUI_EXTRACT_ALL_PROMPTS"] = "false"
        self.assertEqual(self.parse(path).params.pos_prompt, [POSITIVE])


class RulesFile(AdapterCase):
    """``IIB_COMFYUI_PARSER_RULES``: read once, at the first image; whatever it holds, parsing goes on."""

    ENV = comfyui_graphwalk.RULES_ENV

    def prompter_graph(self):
        # The positive text comes through a node of our own: known only with a rule for it.
        g = basic_graph()
        g["5"] = node("MyPrompter", prompt=POSITIVE)
        g["2"]["inputs"]["text"] = ref(5)
        return g

    def load(self, **env):
        """The rules under this environment, as the first image reads them; returns them and the log calls."""
        comfyui_graphwalk.reset_rules()
        with mock.patch.dict("os.environ", env), \
                mock.patch.object(comfyui_graphwalk.logger, "info") as info, \
                mock.patch.object(comfyui_graphwalk.logger, "warning") as warn:
            rules = comfyui_graphwalk.get_rules()
        return rules, info, warn

    def rules_file(self, text, name="rules.json"):
        path = self.dir / name
        path.write_text(text, encoding="utf-8")
        return path

    def parse_graph(self, graph):
        path = self.png(graph)
        with Image.open(path) as img:
            return ComfyUIParser.parse(img, str(path))

    def test_without_the_variable_the_defaults_apply_silently(self):
        rules, info, warn = self.load()
        self.assertIs(rules, graphwalk.DEFAULT_RULES)
        info.assert_not_called()
        warn.assert_not_called()
        self.assertEqual(self.parse_graph(self.prompter_graph()).params.pos_prompt, [])

    def test_empty_variable_is_the_same_as_missing(self):
        rules, info, warn = self.load(**{self.ENV: "  "})
        self.assertIs(rules, graphwalk.DEFAULT_RULES)
        info.assert_not_called()
        warn.assert_not_called()

    def test_valid_file_adds_its_classes_and_says_so(self):
        path = self.rules_file(json.dumps({"text_passthrough": {"MyPrompter": "prompt"},
                                           "save_classes": {"MySaver": "images"}}))
        rules, info, warn = self.load(**{self.ENV: str(path)})
        warn.assert_not_called()
        info.assert_called_once()
        line = info.call_args.args[0] % info.call_args.args[1:]
        self.assertEqual(line, f"ComfyUI Graph-Walk: rules from {path} (2 entries added to the defaults)")
        os.environ[self.ENV] = str(path)
        result = self.parse_graph(self.prompter_graph())
        self.assertEqual(result.params.pos_prompt, [POSITIVE])
        self.assertIn(POSITIVE, result.raw_info)

    def test_the_file_is_read_once(self):
        path = self.rules_file(json.dumps({"text_passthrough": {"MyPrompter": "prompt"}}))
        os.environ[self.ENV] = str(path)
        with mock.patch.object(graphwalk, "load_rules", wraps=graphwalk.load_rules) as load:
            for _ in range(3):
                self.parse_graph(self.prompter_graph())
        load.assert_called_once()

    def test_broken_file_warns_with_every_error_and_the_defaults_apply(self):
        path = self.rules_file(json.dumps({"text_passtrough": {"MyPrompter": "prompt"},
                                           "save_classes": {"MySaver": 3}}))
        rules, info, warn = self.load(**{self.ENV: str(path)})
        info.assert_not_called()
        warn.assert_called_once()
        message = warn.call_args.args[0] % warn.call_args.args[1:]
        self.assertIn(self.ENV, message)
        self.assertIn(str(path), message)
        self.assertIn("2 errors", message)
        self.assertIn("text_passtrough", message)
        self.assertIn("save_classes", message)
        self.assertIs(rules, graphwalk.DEFAULT_RULES)
        os.environ[self.ENV] = str(path)
        self.assertEqual(self.parse_graph(basic_graph()).params.pos_prompt, [POSITIVE])
        self.assertEqual(self.parse_graph(self.prompter_graph()).params.pos_prompt, [])

    def test_a_file_with_many_errors_is_logged_in_part(self):
        path = self.rules_file(json.dumps({"cond_blank": [f"Bad{n}" for n in range(3)] + list(range(40)),
                                           "text_passthrough": {"X" * 3000: 1}}))
        rules, info, warn = self.load(**{self.ENV: str(path)})
        warn.assert_called_once()
        message = warn.call_args.args[0] % warn.call_args.args[1:]
        self.assertIn("(41 errors)", message)
        self.assertIn("… and 31 more", message)
        self.assertLess(len(message), 3000)
        self.assertIs(rules, graphwalk.DEFAULT_RULES)

    def test_file_that_is_not_json_warns_and_the_defaults_apply(self):
        path = self.rules_file("{not json")
        rules, info, warn = self.load(**{self.ENV: str(path)})
        info.assert_not_called()
        warn.assert_called_once()
        self.assertIn("not valid JSON", warn.call_args.args[0] % warn.call_args.args[1:])
        self.assertIs(rules, graphwalk.DEFAULT_RULES)

    def test_missing_file_warns_and_the_defaults_apply(self):
        path = self.dir / "nowhere.json"
        rules, info, warn = self.load(**{self.ENV: str(path)})
        info.assert_not_called()
        warn.assert_called_once()
        message = warn.call_args.args[0] % warn.call_args.args[1:]
        self.assertIn(self.ENV, message)
        self.assertIn(str(path), message)
        self.assertIs(rules, graphwalk.DEFAULT_RULES)

    def test_an_unexpected_error_while_loading_warns_and_the_defaults_apply(self):
        path = self.rules_file("{}")
        with mock.patch.object(graphwalk, "load_rules", side_effect=RuntimeError("boom")):
            rules, info, warn = self.load(**{self.ENV: str(path)})
        info.assert_not_called()
        warn.assert_called_once()
        message = warn.call_args.args[0] % warn.call_args.args[1:]
        self.assertIn(str(path), message)
        self.assertIn("RuntimeError", message)
        self.assertIs(rules, graphwalk.DEFAULT_RULES)

    def test_threads_that_meet_at_the_first_image_load_the_file_once(self):
        path = self.rules_file(json.dumps({"text_passthrough": {"MyPrompter": "prompt"}}))
        os.environ[self.ENV] = str(path)
        real, calls, seen = graphwalk.load_rules, [], []

        def slow(file):
            calls.append(file)
            time.sleep(0.05)
            return real(file)

        start = threading.Barrier(8)

        def work():
            start.wait()
            seen.append(comfyui_graphwalk.get_rules())

        with mock.patch.object(graphwalk, "load_rules", side_effect=slow):
            threads = [threading.Thread(target=work) for _ in range(8)]
            for t in threads:
                t.start()
            for t in threads:
                t.join()
        self.assertEqual(len(calls), 1)
        self.assertEqual(len(seen), 8)
        self.assertTrue(all(r is seen[0] for r in seen))
        self.assertIn("MyPrompter", seen[0].text_passthrough)

    def test_a_directory_instead_of_a_file_is_a_warning_too(self):
        rules, info, warn = self.load(**{self.ENV: str(self.dir)})
        warn.assert_called_once()
        self.assertIs(rules, graphwalk.DEFAULT_RULES)

    def test_the_log_never_carries_prompt_text(self):
        path = self.rules_file(json.dumps({"text_passthrough": {"MyPrompter": "prompt"}}))
        os.environ[self.ENV] = str(path)
        levels = ("debug", "info", "warning", "error", "exception", "critical")
        with mock.patch.multiple(comfyui_graphwalk.logger, **{level: mock.DEFAULT for level in levels}) as walk_log, \
                mock.patch.multiple(comfyui.logger, **{level: mock.DEFAULT for level in levels}) as parser_log:
            for graph in (self.prompter_graph(), basic_graph()):
                self.parse_graph(graph)
        calls = []
        for mocked in list(walk_log.values()) + list(parser_log.values()):
            calls += mocked.call_args_list
        self.assertNotIn(POSITIVE, json.dumps([str(c) for c in calls]))


class ExifImages(AdapterCase):
    """WEBP and JPEG carry the graph in EXIF; it is read as IIB's other ComfyUI code reads it."""

    def image(self, graph, suffix, exif=None, name="a"):
        if exif is None:
            exif = piexif.dump({"0th": {
                piexif.ImageIFD.Model: ("prompt:" + json.dumps(graph)).encode(),
                piexif.ImageIFD.Make: b'workflow:{"nodes": []}',
            }})
        path = self.dir / f"{name}.{suffix}"
        Image.new("RGB", (8, 12), "white").save(path, exif=exif)
        return path

    def test_prompt_is_read_through_piexif(self):
        for suffix in ("webp", "jpg"):
            result = self.parse(self.image(lora_graph(), suffix))
            self.assertEqual(result.params.meta["Model"], "apple_model", suffix)
            self.assertEqual(self.lora_names(result), ["pastel v1.5"], suffix)
            self.assertEqual(result.params.meta["Source Identifier"], "ComfyUI")

    def test_exif_without_a_known_sampler_is_parsed_the_old_way(self):
        g = basic_graph()
        g["9"] = node("ImageInvert", image=ref(4))
        path = self.image(g, "webp")
        result = self.parse(path)
        with Image.open(path) as img:
            old = comfyui.get_comfyui_exif_data(img)
        self.assertEqual(result.params.extra, omit(old, ["meta", "pos_prompt"]))

    def graph_dict(self, exif):
        img = types.SimpleNamespace(format="WEBP", info={"exif": exif})
        return comfyui._get_comfyui_prompt_dict(img)

    def test_prompt_text_is_found_where_iib_looks(self):
        graph = basic_graph()
        text = "prompt:" + json.dumps(graph)
        structured = piexif.dump({"0th": {piexif.ImageIFD.Model: text.encode()}})
        self.assertEqual(self.graph_dict(structured), graph)
        # not valid EXIF: the text between null bytes
        self.assertEqual(self.graph_dict(b"junk\x00" + text.encode() + b"\x00junk"), graph)

    def test_a1111_text_in_the_exif_user_comment_gives_no_resources(self):
        """Resources are read from PNG text chunks only; a WEBP or JPEG keeps its A1111 text in the EXIF
        UserComment, and what the older code read from there (Model hash, Hashes, ...) is not taken."""
        graph = basic_graph()
        for suffix in ("webp", "jpg"):
            exif = piexif.dump({
                "0th": {piexif.ImageIFD.Model: ("prompt:" + json.dumps(graph)).encode(),
                        piexif.ImageIFD.Make: b'workflow:{"nodes": []}'},
                "Exif": {piexif.ExifIFD.UserComment: piexif.helper.UserComment.dump(PARAMS_NEW)},
            })
            path = self.image(graph, suffix, exif=exif, name="comment")
            plain = self.parse(self.image(graph, suffix, name="plain"))
            result = self.parse(path)
            for key in RESOURCE_META_KEYS:
                self.assertNotIn(key, result.params.meta, suffix)
            self.assertEqual(result.params.meta, plain.params.meta, suffix)
            self.assertEqual(result.raw_info, plain.raw_info, suffix)
            self.assertEqual(set(result.params.extra), {"lora", "lyco"}, suffix)
            # what the code below the graph walk makes of the same file
            self.assertEqual(old_result(path)[1]["meta"]["Model hash"], "0a1b2c3d4e", suffix)

    def test_no_prompt_in_exif_gives_none(self):
        for exif in (piexif.dump({"0th": {piexif.ImageIFD.Model: b"workflow:{}"}}), b"junk", b"", None):
            self.assertIsNone(self.graph_dict(exif))
        self.assertIsNone(self.graph_dict(b"junk\x00prompt:{broken\x00"))
