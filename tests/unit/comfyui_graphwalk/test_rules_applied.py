"""The walker reads its classes from a ``Rules`` object: a class known only through ``extend`` works in every table."""

import contextlib
import dataclasses
import io
import json
import tempfile
import unittest
from pathlib import Path

from scripts.iib.parsers import graphwalk
from scripts.iib.parsers.graphwalk import DEFAULT_RULES, Rules
from .graphs import NEGATIVE, POSITIVE, basic_graph, ksampler, node, ref, with_output
from .test_custom_sampler import advanced_graph, custom_graph


def get(graph, key, ext=None):
    """One field of the result with the defaults, or with the defaults extended by ``ext`` (None: no result)."""
    rules = DEFAULT_RULES.extend(ext) if ext else None
    info = graphwalk.extract_from_prompt(graph, rules)
    return info[key] if info else None


def trace(graph, ext=None):
    rules = DEFAULT_RULES.extend(ext) if ext else None
    return "\n".join(graphwalk.trace_from_prompt(graph, rules)[1])


def text_graph(**entries):
    """``basic_graph`` with extra nodes by id (the positive encoder is node 2)."""
    g = basic_graph()
    g.update(entries)
    return g


class EveryTable(unittest.TestCase):
    """One test per table of ``Rules`` (``test_<table>``): the class is not known by default, then it is."""

    def check(self, graph, key, ext, before, after):
        self.assertEqual(get(graph, key), before, "with the default rules")
        self.assertEqual(get(graph, key, ext), after, "with the class added")
        self.assertEqual(get(graph, key), before, "the defaults are not changed by the call")

    def test_every_table_has_its_test(self):
        tables = {field.name for field in dataclasses.fields(Rules)}
        tests = {name[len("test_") :] for name in dir(self) if name.startswith("test_")}
        self.assertEqual(tables - tests, set())

    # --- output nodes and samplers -------------------------------------------

    def test_sampler_classes(self):
        g = basic_graph()
        g["9"]["class_type"] = "MyKSampler"
        del g["9"]["inputs"]["steps"]  # no signature of a sampler left
        self.check(g, "positive", {"sampler_classes": ["MyKSampler"]}, None, POSITIVE)

    def test_custom_samplers(self):
        g = custom_graph()
        g["9"]["class_type"] = "MyCustom"
        del g["9"]["inputs"]["noise_seed"]
        self.check(g, "steps", {"custom_samplers": {"MyCustom": "custom"}}, None, 30)
        g = advanced_graph()
        g["9"]["class_type"] = "MyAdvanced"
        del g["9"]["inputs"]["latent_image"]
        self.check(g, "positive", {"custom_samplers": {"MyAdvanced": "advanced"}}, None, POSITIVE)

    def test_save_classes(self):
        g = {"5": ksampler(ref(4), seed=99), **basic_graph(seed=1)}
        g["31"] = node("VAEDecode", samples=ref(9), vae=ref(1, 2))
        g["32"] = node("MySave", pictures=ref(31))
        self.check(g, "seed", {"save_classes": {"MySave": "pictures"}}, 99, 1)

    def test_preview_classes(self):
        g = {"5": ksampler(ref(4), seed=99), **basic_graph(seed=1)}
        g["20"] = node("VAEDecode", samples=ref(9), vae=ref(1, 2))
        g["21"] = node("VAEDecode", samples=ref(5), vae=ref(1, 2))
        g["22"] = node("MyPreview", images=ref(20))  # by default an output of any kind, and the first by id
        g["23"] = node("SomeViewer", images=ref(21))
        self.check(g, "seed", {"preview_classes": ["MyPreview"]}, 1, 99)

    # --- conditioning --------------------------------------------------------

    def test_cond_passthrough(self):
        g = basic_graph()
        g["5"] = node("CLIPTextEncode", text="other text", clip=ref(1, 1))
        g["6"] = node("MyCondPass", positive=ref(3), negative=ref(3), conditioning=ref(5))
        g["9"]["inputs"]["positive"] = ref(6)
        self.check(g, "positive", {"cond_passthrough": ["MyCondPass"]}, NEGATIVE, "other text")

    def test_text_encoders(self):
        g = text_graph()
        g["2"] = node("MyEncode", text_a="hello", text_b="world", clip=ref(1, 1))
        self.check(g, "positive", {"text_encoders": {"MyEncode": ["text_a", "text_b"]}}, "", "hello\nworld")

    def test_cond_combine(self):
        g = text_graph()
        g["5"] = node("MyCombine", conditioning_1=ref(2), conditioning_2=ref(6))
        g["6"] = node("CLIPTextEncode", text="second", clip=ref(1, 1))
        g["9"]["inputs"]["positive"] = ref(5)
        self.check(g, "positive", {"cond_combine": ["MyCombine"]}, "", f"{POSITIVE}, second")

    def test_cond_blank(self):
        g = text_graph()
        g["5"] = node("MyZeroOut", conditioning=ref(2))
        g["9"]["inputs"]["positive"] = ref(5)
        self.check(g, "positive", {"cond_blank": ["MyZeroOut"]}, POSITIVE, "")

    def test_prompt_savers(self):
        g = text_graph()
        g["2"] = node("MyEncode", text=ref(6), clip=ref(1, 1))  # no known encoder: the sampler's path has no text
        g["6"] = node("PrimitiveString", value="a red apple")
        g = with_output(g, save_class="MySave")
        g["21"]["inputs"]["positive"] = ref(6)
        self.check(g, "positive", {"save_classes": {"MySave": "images"}}, "", "")  # a save node alone is no source
        ext = {"save_classes": {"MySave": "images"}, "prompt_savers": {"MySave": None}}
        self.check(g, "positive", ext, "", "a red apple")
        # a save node that gets its prompts from a node of its own: the way through the link is named
        g["21"]["inputs"] = {"images": ref(20), "meta": ref(22)}
        g["22"] = node("MyMeta", positive=ref(6))
        ext = {"save_classes": {"MySave": "images"}, "prompt_savers": {"MySave": "meta", "MyMeta": None}}
        self.check(g, "positive", ext, "", "a red apple")

    def test_inversions(self):
        # LoadImage -> encode -> MyUnsampler (seed 1) -> KSampler (seed 2) -> KSampler (seed 3) -> save
        g = basic_graph()
        g["5"] = node("LoadImage", image="apple.png")
        g["6"] = node("VAEEncode", pixels=ref(5), vae=ref(1, 2))
        g["7"] = ksampler(ref(6), seed=1)
        g["7"]["class_type"] = "MyUnsampler"
        g["8"] = node("LatentUpscaleBy", samples=ref(7), upscale_method="bilinear", scale_by=1.5)
        g["9"] = ksampler(ref(8), seed=2)
        g["10"] = ksampler(ref(9), seed=3)
        g = with_output(g, sampler="10")
        self.check(g, "seed", {"inversions": ["MyUnsampler"]}, 1, 2)  # a sampler by its inputs, now an inversion

    # --- model, clip, latent ---------------------------------------------------

    def test_model_loaders(self):
        g = basic_graph()
        g["1"] = node("MyLoader", file="mine.safetensors")
        self.check(g, "model_name", {"model_loaders": {"MyLoader": ["file"]}}, "", "mine.safetensors")

    def test_clip_sources(self):
        g = text_graph(**{"5": node("MyClipSkip", clip=ref(1, 1), layer=-2)})
        g["2"]["inputs"]["clip"] = ref(5)
        self.check(g, "clip_skip", {"clip_sources": {"MyClipSkip": "layer"}}, None, 2)

    def test_clip_passthrough(self):
        g = text_graph(**{"5": node("MyClipPass", clip=ref(1, 1))})
        g["2"]["inputs"]["clip"] = ref(5)
        note = "(generic: unknown node, its 'clip' input is followed)"
        self.assertIn(note, trace(g))
        self.assertNotIn(note, trace(g, {"clip_passthrough": ["MyClipPass"]}))

    def test_latent_size_classes(self):
        g = basic_graph()
        g["4"] = node("MyLatent", width=640, height=480)
        ext = {"latent_size_classes": ["MyLatent"]}
        self.check(g, "width", ext, None, 640)
        self.check(g, "height", ext, None, 480)

    # --- custom samplers -------------------------------------------------------

    def test_guiders(self):
        g = advanced_graph(guider=node("MyGuider", model=ref(1), pos=ref(2), neg=ref(3), scale=4.0))
        ext = {"guiders": {"MyGuider": {"positive": "pos", "negative": "neg", "cfg": "scale"}}}
        self.check(g, "positive", ext, "", POSITIVE)
        self.check(g, "negative", ext, "", NEGATIVE)
        self.check(g, "cfg", ext, None, 4.0)

    def test_noise_seeds(self):
        g = advanced_graph(noise=node("MyNoise", my_seed=7))
        self.check(g, "seed", {"noise_seeds": {"MyNoise": "my_seed"}}, None, 7)

    def test_sampler_nodes(self):
        g = advanced_graph(sampler=node("MySamplerNode"))
        self.check(g, "sampler_name", {"sampler_nodes": {"MySamplerNode": "my_sampler"}}, None, "my_sampler")
        g = advanced_graph(sampler=node("MySelect", sampler_name="heun"))
        self.check(g, "sampler_name", {"sampler_nodes": {"MySelect": None}}, None, "heun")

    def test_sampler_noise_device(self):
        g = advanced_graph(sampler=node("MySde", noise_device="gpu"))
        names = {"sampler_nodes": {"MySde": "my_sde"}}
        self.assertEqual(get(g, "sampler_name", names), "my_sde")
        self.assertEqual(get(g, "sampler_name", {**names, "sampler_noise_device": ["MySde"]}), "my_sde_gpu")
        g["7"]["inputs"]["noise_device"] = "cpu"
        self.assertEqual(get(g, "sampler_name", {**names, "sampler_noise_device": ["MySde"]}), "my_sde")

    def test_schedulers(self):
        g = advanced_graph(sigmas=node("MySched", steps=12))
        ext = {"schedulers": {"MySched": "mine"}}
        self.check(g, "steps", ext, None, 12)
        self.check(g, "scheduler", ext, None, "mine")

    def test_sigmas_passthrough(self):
        g = advanced_graph(sigmas=node("MyFlip", sigmas=ref(10)))
        g["10"] = node("BasicScheduler", model=ref(1), scheduler="simple", steps=28, denoise=1.0)
        self.check(g, "scheduler", {"sigmas_passthrough": ["MyFlip"]}, None, "simple")

    def test_sigmas_resizers(self):
        g = advanced_graph(sigmas=node("MyCut", sigmas=ref(10)))
        g["10"] = node("BasicScheduler", model=ref(1), scheduler="simple", steps=28, denoise=1.0)
        passing = {"sigmas_passthrough": ["MyCut"]}
        self.assertEqual(get(g, "steps", passing), 28)
        self.assertIsNone(get(g, "steps", {**passing, "sigmas_resizers": ["MyCut"]}))

    # --- text and values ---------------------------------------------------------

    def test_show_passthrough(self):
        g = text_graph(**{"5": node("MyShow", anything=ref(6), text="stale"), "6": node("PrimitiveString", value="fresh")})
        g["2"]["inputs"]["text"] = ref(5)
        self.check(g, "positive", {"show_passthrough": ["MyShow"]}, "stale", "fresh")

    def test_text_passthrough(self):
        g = text_graph(**{"5": node("MyEnhancer", prompt="a red apple")})
        g["2"]["inputs"]["text"] = ref(5)
        self.check(g, "positive", {"text_passthrough": {"MyEnhancer": "prompt"}}, "", "a red apple")

    def test_output_widgets(self):
        g = basic_graph(seed=ref(5, 1))
        g["5"] = node("MyMulti", other=1, seed_value=555)
        self.check(g, "seed", {"output_widgets": {"MyMulti": [None, "seed_value"]}}, None, 555)

    def test_value_passthrough(self):
        g = basic_graph(sampler_name=ref(5))
        g["5"] = node("MyConvert", thing=ref(6))
        g["6"] = node("PrimitiveString", value="heun")
        self.check(g, "sampler_name", {"value_passthrough": {"MyConvert": "thing"}}, None, "heun")

    def test_switches(self):
        g = text_graph(**{"5": node("MyFirstSwitch", any_01=ref(6)), "6": node("PrimitiveString", value="picked")})
        g["2"]["inputs"]["text"] = ref(5)
        ext = {"switches": {"MyFirstSwitch": {"kind": "first"}}}
        self.check(g, "positive", ext, "", "picked")
        g = basic_graph(steps=ref(5))
        g["5"] = node("MyIndexSwitch", which=2, in1=ref(6), in2=ref(7))
        g["6"], g["7"] = node("PrimitiveInt", value=10), node("PrimitiveInt", value=30)
        ext = {"switches": {"MyIndexSwitch": {"kind": "index", "select": "which", "prefixes": ["in"]}}}
        self.check(g, "steps", ext, None, 30)


class ReachedThroughOtherPaths(unittest.TestCase):
    """Rules read where a walk goes on from another rule (a fallback to a module table shows here)."""

    def test_a_latent_class_known_by_rules_starts_the_first_pass(self):
        # empty latent (4) -> pass 1 (9, seed 1) -> upscale -> pass 2 (11, seed 2, a prompt of its own); the start has
        # no Empty...Latent name
        g = basic_graph(seed=1)
        g["4"] = node("MyLatent", width=512, height=768)
        g["5"] = node("CLIPTextEncode", text="second pass", clip=ref(1, 1))
        g["10"] = node("LatentUpscaleBy", samples=ref(9), upscale_method="bilinear", scale_by=1.5)
        g["11"] = ksampler(ref(10), seed=2, denoise=0.5, positive=ref(5))
        g = with_output(g, sampler="11")
        ext = {"latent_size_classes": ["MyLatent"]}
        self.assertEqual(get(g, "positive"), "second pass")  # no start found: the sampler nearest the output
        self.assertEqual(get(g, "positive", ext), POSITIVE)
        self.assertEqual((get(g, "seed"), get(g, "seed", ext)), (1, 1))  # the first pass, either way

    def test_a_latent_class_known_by_rules_ends_the_way_back_of_the_picture(self):
        # the way back goes on through a node that has a latent input, unless rules say it is where it starts
        g = basic_graph(seed=1)
        g["5"] = ksampler(ref(4), seed=99)
        g["6"] = node("MyLatent", width=512, height=768, latent=ref(5))
        g["9"]["inputs"]["latent_image"] = ref(6)
        g = with_output(g)
        ext = {"latent_size_classes": ["MyLatent"]}
        self.assertEqual(get(g, "seed"), 99)
        self.assertEqual(get(g, "seed", ext), 1)

    def test_a_latent_class_known_by_rules_is_the_size_source_without_a_size(self):
        # a size source stops the walk even where it has no width and height (the size stays empty)
        g = basic_graph()
        g["6"] = node("MyLatent", latent=ref(4))
        g["9"]["inputs"]["latent_image"] = ref(6)
        self.assertEqual((get(g, "width"), get(g, "height")), (512, 768))
        ext = {"latent_size_classes": ["MyLatent"]}
        self.assertEqual((get(g, "width", ext), get(g, "height", ext)), (None, None))

    def test_clip_skip_through_an_encoder_known_by_rules(self):
        g = basic_graph()
        g["5"] = node("CLIPSetLastLayer", clip=ref(1, 1), stop_at_clip_layer=-2)
        g["2"] = node("MyEncode", text_a="hello", clip=ref(5))
        ext = {"text_encoders": {"MyEncode": ["text_a"]}}
        self.assertIsNone(get(g, "clip_skip"))
        self.assertEqual(get(g, "clip_skip", ext), 2)

    def test_a_display_node_known_by_rules_gives_a_scalar_from_its_source(self):
        g = basic_graph(steps=ref(5))
        g["5"] = node("MyShow", anything=ref(6), int=5)  # the cached widget is stale
        g["6"] = node("PrimitiveInt", value=30)
        self.assertEqual(get(g, "steps"), 5)
        self.assertEqual(get(g, "steps", {"show_passthrough": ["MyShow"]}), 30)


class Passing(unittest.TestCase):
    def test_no_rules_and_the_default_rules_are_the_same(self):
        g = with_output(basic_graph())
        self.assertEqual(graphwalk.extract_from_prompt(g, DEFAULT_RULES), graphwalk.extract_from_prompt(g))
        self.assertEqual(graphwalk.extract_from_prompt(g, None), graphwalk.extract_from_prompt(g))
        self.assertEqual(graphwalk.trace_from_prompt(g, DEFAULT_RULES), graphwalk.trace_from_prompt(g))

    def test_the_trace_uses_the_rules_too(self):
        g = text_graph(**{"5": node("MyEnhancer", prompt="a red apple")})
        g["2"]["inputs"]["text"] = ref(5)
        ext = DEFAULT_RULES.extend({"text_passthrough": {"MyEnhancer": "prompt"}})
        info, lines = graphwalk.trace_from_prompt(g, ext)
        self.assertEqual(info["positive"], "a red apple")
        self.assertEqual(info, graphwalk.extract_from_prompt(g, ext))

    def test_the_walker_takes_the_rules(self):
        g = basic_graph()
        self.assertIs(graphwalk.Walker(g).rules, DEFAULT_RULES)
        self.assertIs(graphwalk.Walker(g, rules=None).rules, DEFAULT_RULES)
        ext = DEFAULT_RULES.extend({"cond_blank": ["MyZeroOut"]})
        self.assertIs(graphwalk.Walker(g, None, ext).rules, ext)

    def test_something_that_is_no_rules_object_is_a_type_error(self):
        g = basic_graph()
        for rules in ({"cond_blank": ["X"]}, "rules.json", DEFAULT_RULES.cond_blank):
            with self.subTest(rules=rules):
                with self.assertRaises(TypeError):
                    graphwalk.extract_from_prompt(g, rules)
                with self.assertRaises(TypeError):
                    graphwalk.trace_from_prompt(g, rules)

    def test_a_graph_that_is_no_dict_gives_none_whatever_the_rules(self):
        self.assertIsNone(graphwalk.extract_from_prompt([], DEFAULT_RULES))

    def test_rules_made_with_the_24_tables_of_2_1_still_work(self):
        names = [f.name for f in dataclasses.fields(Rules) if f.name not in ("prompt_savers", "inversions")]
        self.assertEqual(len(names), 24)
        rules = Rules(**{name: getattr(DEFAULT_RULES, name) for name in names})
        self.assertEqual((rules.prompt_savers, rules.inversions), ({}, frozenset()))
        self.assertIsNotNone(graphwalk.extract_from_prompt(basic_graph(), rules))
        self.assertEqual(hash(rules), hash(Rules(**{name: getattr(DEFAULT_RULES, name) for name in names})))

    def test_rules_made_by_hand_are_used_as_given(self):
        # no class known at all: nothing is a sampler, a text encoder or a loader by class
        sets = {"sampler_classes", "preview_classes", "cond_passthrough", "cond_combine", "cond_blank",
                "clip_passthrough", "latent_size_classes", "sampler_noise_device", "sigmas_passthrough",
                "sigmas_resizers", "show_passthrough", "inversions"}
        empty = Rules(**{field.name: (frozenset() if field.name in sets else {}) for field in dataclasses.fields(Rules)})
        info = graphwalk.extract_from_prompt(basic_graph(), empty)
        self.assertIsNotNone(info)  # the signature still finds the KSampler
        self.assertEqual(info["positive"], "")  # CLIPTextEncode is no text encoder without a rule


class CommandLine(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        graph = text_graph(**{"5": node("MyEnhancer", prompt="a red apple")})
        graph["2"]["inputs"]["text"] = ref(5)
        self.graph = self.write("graph.json", json.dumps(graph))

    def write(self, name, text):
        path = self.folder / name
        path.write_text(text, encoding="utf-8")
        return str(path)

    def run_cli(self, *args):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = graphwalk.main(list(args))
        return code, out.getvalue(), err.getvalue()

    def test_rules_add_the_classes_of_a_file(self):
        rules = self.write("rules.json", '{"text_passthrough": {"MyEnhancer": "prompt"}}')
        code, out, _ = self.run_cli(self.graph)
        self.assertEqual(code, 0)
        self.assertNotIn("a red apple", out)
        for args in ((self.graph, "--rules", rules), ("--rules", rules, self.graph), (self.graph, f"--rules={rules}")):
            code, out, _ = self.run_cli(*args)
            self.assertEqual(code, 0, args)
            self.assertTrue(out.startswith("a red apple"), args)

    def test_rules_with_the_trace(self):
        rules = self.write("rules.json", '{"text_passthrough": {"MyEnhancer": "prompt"}}')
        code, out, _ = self.run_cli(self.graph, "--trace", "--rules", rules)
        self.assertEqual(code, 0)
        self.assertIn("MyEnhancer", out)
        self.assertIn("= 'a red apple'", out.replace('"', "'"))

    def test_rules_that_cannot_be_used_stop_the_run(self):
        code, out, err = self.run_cli(self.graph, "--rules", str(self.folder / "missing.json"))
        self.assertEqual((code, out), (2, ""))
        self.assertIn("cannot read", err)
        bad = self.write("bad.json", '{"text_passtrough": {}, "cond_blank": 1}')
        code, out, err = self.run_cli(self.graph, "--rules", bad)
        self.assertEqual((code, out), (2, ""))
        self.assertIn("2 errors", err)
        self.assertIn("did you mean 'text_passthrough'", err)
        self.assertIn("cond_blank", err)

    def test_rules_twice_is_a_usage_error(self):
        rules = self.write("rules.json", "{}")
        for args in ((self.graph, "--rules", rules, "--rules", rules), (self.graph, "--rules", rules, f"--rules={rules}")):
            code, out, err = self.run_cli(*args)
            self.assertEqual((code, out), (2, ""), args)
            self.assertIn("--rules FILE", err)

    def test_rules_without_a_file_is_a_usage_error(self):
        for args in ((self.graph, "--rules"), (self.graph, "--rules="), ("--rules",)):
            code, _, err = self.run_cli(*args)
            self.assertEqual(code, 2, args)
            self.assertIn("--rules FILE", err)
