"""Rule tables of the walker: one test per rule class, and for each heuristic that used to guess."""

import unittest

from scripts.iib.parsers import graphwalk
from .graphs import NEGATIVE, POSITIVE, basic_graph, node, ref

PEAR = "a green pear on a plate"


def extract(graph):
    return graphwalk.extract_from_prompt(graph)


def with_pear(graph):
    graph["5"] = node("CLIPTextEncode", text=PEAR, clip=ref(1, 1))
    return graph


class ConditioningRules(unittest.TestCase):
    def test_generic_positive_negative_slots(self):
        # One rule for every node with both inputs, no class list.
        for cls in ("InstructPix2PixConditioning", "WanImageToVideo", "SD_4XUpscale_Conditioning"):
            g = basic_graph()
            g["5"] = node(cls, positive=ref(2), negative=ref(3), vae=ref(1, 2))
            g["9"]["inputs"]["positive"] = ref(5, 0)
            g["9"]["inputs"]["negative"] = ref(5, 1)
            info = extract(g)
            self.assertEqual((info["positive"], info["negative"]), (POSITIVE, NEGATIVE), cls)

    def test_slot_after_negative_is_not_conditioning(self):
        g = basic_graph()
        g["5"] = node("WanImageToVideo", positive=ref(2), negative=ref(3))
        g["9"]["inputs"]["positive"] = ref(5, 2)  # the latent output
        self.assertEqual(extract(g)["positive"], "")

    def test_known_passthrough_nodes(self):
        for cls in sorted(graphwalk.COND_PASSTHROUGH):
            g = basic_graph()
            g["5"] = node(cls, conditioning=ref(2))
            g["9"]["inputs"]["positive"] = ref(5)
            self.assertEqual(extract(g)["positive"], POSITIVE, cls)

    def test_unknown_node_with_conditioning_input_is_followed(self):
        g = basic_graph()
        g["5"] = node("FluxGuidance", conditioning=ref(2), guidance=3.5)
        g["9"]["inputs"]["positive"] = ref(5)
        self.assertEqual(extract(g)["positive"], POSITIVE)

    def test_unknown_merge_is_not_half_followed(self):  # was: first of conditioning_1 only
        g = basic_graph()
        g["5"] = node("SomeCustomMerge", conditioning_1=ref(2), conditioning_2=ref(3))
        g["9"]["inputs"]["positive"] = ref(5)
        self.assertEqual(extract(g)["positive"], "")

    def test_combine_nested_and_through_reroute(self):
        g = with_pear(basic_graph())
        g["6"] = node("ConditioningCombine", conditioning_1=ref(2), conditioning_2=ref(5))
        g["7"] = node("Reroute", **{"*": ref(6)})
        g["8"] = node("ConditioningConcat", conditioning_to=ref(7), conditioning_from=ref(3))
        g["9"]["inputs"]["positive"] = ref(8)
        self.assertEqual(extract(g)["positive"], f"{POSITIVE}, {PEAR}, {NEGATIVE}")

    def test_sdxl_encoder_reads_both_texts(self):
        g = basic_graph()
        g["2"] = node("CLIPTextEncodeSDXL", text_g="a red apple", text_l="on a table", clip=ref(1, 1))
        self.assertEqual(extract(g)["positive"], "a red apple\non a table")


class ModelRules(unittest.TestCase):
    def test_loader_classes_end_the_chain(self):
        for cls, widget in (
            ("UNETLoader", "unet_name"),
            ("UnetLoaderGGUF", "unet_name"),
            ("UNet loader with Name (Image Saver)", "unet_name"),
            ("Checkpoint Loader with Name (Image Saver)", "ckpt_name"),
            ("ImageOnlyCheckpointLoader", "ckpt_name"),
        ):
            g = basic_graph()
            g["1"] = node(cls, **{widget: "pear_model.safetensors"})
            self.assertEqual(extract(g)["model_name"], "pear_model.safetensors", cls)

    def test_model_name_widget_of_another_node_does_not_end_the_chain(self):
        # was: any node with a 'model_name' widget answered, here an upscaler-like node
        g = basic_graph(model_ref=ref(6))
        g["6"] = node("SomeModelPatcher", model=ref(1), model_name="upscaler.pth")
        self.assertEqual(extract(g)["model_name"], "SD15/apple_model.safetensors")
        g["6"] = node("UpscaleModelLoader", model_name="upscaler.pth")
        self.assertEqual(extract(g)["model_name"], "")

    def test_unknown_loader_is_read_by_known_widget_names(self):
        g = basic_graph()
        g["1"] = node("SomeNewLoader", ckpt_name="new_model.safetensors")
        self.assertEqual(extract(g)["model_name"], "new_model.safetensors")

    def test_unknown_node_with_model_edge_is_followed_not_read(self):
        g = basic_graph(model_ref=ref(6))
        g["6"] = node("SomePatcher", model=ref(1), ckpt_name="decoy.safetensors")
        self.assertEqual(extract(g)["model_name"], "SD15/apple_model.safetensors")

    def test_loader_with_unresolved_name_is_empty(self):
        g = basic_graph()
        g["1"]["inputs"]["ckpt_name"] = ref(7)
        g["7"] = node("SomethingElse")
        self.assertEqual(extract(g)["model_name"], "")

    def test_image_saver_name_slot_on_a_scalar_edge(self):
        g = basic_graph()
        g["1"] = node("Checkpoint Loader with Name (Image Saver)", ckpt_name="named.safetensors")
        g["7"] = node("SomeRouter", model_name=ref(1, 3))
        self.assertEqual(graphwalk.Walker(g).scalar(ref(1, 3), "model_name"), "named.safetensors")
        self.assertIsNone(graphwalk.Walker(g).scalar(ref(1, 1), "model_name"))


class SwitchRules(unittest.TestCase):
    def switch_graph(self, class_type, **inputs):
        g = with_pear(basic_graph())
        g["6"] = node(class_type, **inputs)
        g["9"]["inputs"]["positive"] = ref(6)
        return g

    def positive(self, class_type, **inputs):
        return extract(self.switch_graph(class_type, **inputs))["positive"]

    def test_unknown_switch_is_not_guessed(self):  # was: 'Switch' anywhere in the class name
        self.assertEqual(self.positive("MyCustomSwitch", select=1, input1=ref(2)), "")
        self.assertEqual(self.positive("ImpactSwitchLike", select=1, input1=ref(2)), "")

    def test_impact_switch_select_on_empty_slot_gives_nothing(self):  # was: first connected input
        self.assertEqual(self.positive("ImpactSwitch", select=2, input1=ref(2), input3=ref(5)), "")
        self.assertEqual(self.positive("ImpactSwitch", select=3, input1=ref(2), input3=ref(5)), PEAR)

    def test_impact_switch_select_missing_or_unresolved_gives_nothing(self):  # was: 1
        self.assertEqual(self.positive("ImpactSwitch", input1=ref(2)), "")
        self.assertEqual(self.positive("ImpactSwitch", select=ref(7), input1=ref(2)), "")

    def test_impact_switch_select_zero_is_not_one(self):  # was: 'value or 1'
        g = self.switch_graph("ImpactSwitch", select=ref(7), input1=ref(2))
        g["7"] = node("PrimitiveInt", value=0)
        self.assertEqual(extract(g)["positive"], "")

    def test_impact_switch_with_wired_select(self):
        g = self.switch_graph("ImpactSwitch", select=ref(7), input1=ref(2), input2=ref(5))
        g["7"] = node("PrimitiveInt", value=2)
        self.assertEqual(extract(g)["positive"], PEAR)

    def test_inversed_switch_passes_only_the_selected_output(self):
        for slot, expected in ((0, POSITIVE), (1, "")):
            g = with_pear(basic_graph())
            g["6"] = node("ImpactInversedSwitch", select=1, input=ref(2))
            g["9"]["inputs"]["positive"] = ref(6, slot)
            self.assertEqual(extract(g)["positive"], expected)

    def test_easy_index_switches_count_from_zero(self):
        self.assertEqual(self.positive("easy conditioningIndexSwitch", index=1, cond0=ref(2), cond1=ref(5)), PEAR)
        self.assertEqual(self.positive("easy conditioningIndexSwitch", index=2, cond0=ref(2), cond1=ref(5)), "")

    def test_easy_text_switch(self):
        g = basic_graph()
        g["6"] = node("easy textSwitch", input=2, text1=ref(7), text2=ref(8))
        g["7"] = node("PrimitiveString", value="a red apple")
        g["8"] = node("PrimitiveString", value="a green pear")
        g["2"]["inputs"]["text"] = ref(6)
        self.assertEqual(extract(g)["positive"], "a green pear")

    def test_easy_inversed_switch(self):
        g = basic_graph()
        g["6"] = node("easy anythingInversedSwitch", index=1, **{"in": ref(2)})
        g["9"]["inputs"]["positive"] = ref(6, 1)
        self.assertEqual(extract(g)["positive"], POSITIVE)
        g["9"]["inputs"]["positive"] = ref(6, 0)
        self.assertEqual(extract(g)["positive"], "")

    def test_latent_switch_on_the_latent_edge(self):
        g = basic_graph()
        g["6"] = node("LatentSwitch", select=1, input1=ref(4))
        g["9"]["inputs"]["latent_image"] = ref(6)
        info = extract(g)
        self.assertEqual((info["width"], info["height"]), (512, 768))
        g["6"]["inputs"]["select"] = 2
        info = extract(g)
        self.assertEqual((info["width"], info["height"]), (None, None))

    def test_switch_on_the_model_edge_selects_the_loras(self):
        g = basic_graph(model_ref=ref(8))
        g["6"] = node("LoraLoaderModelOnly", model=ref(1), lora_name="one.safetensors", strength_model=0.5)
        g["7"] = node("LoraLoaderModelOnly", model=ref(1), lora_name="two.safetensors", strength_model=0.5)
        g["8"] = node("ImpactSwitch", select=2, input1=ref(6), input2=ref(7))
        self.assertEqual(extract(g)["loras"], [("two.safetensors", 0.5)])

    def test_bool_switch_with_unresolved_flag_gives_nothing(self):  # was: the on_false branch
        g = self.switch_graph("ComfySwitchNode", switch=ref(7), on_true=ref(5), on_false=ref(2))
        g["7"] = node("SomeComparison")
        self.assertEqual(extract(g)["positive"], "")

    def test_soft_switch_with_both_branches_and_unresolved_flag_gives_nothing(self):
        g = self.switch_graph("ComfySoftSwitchNode", switch=ref(7), on_true=ref(5), on_false=ref(2))
        g["7"] = node("SomeComparison")
        self.assertEqual(extract(g)["positive"], "")

    def test_soft_switch_with_one_branch_ignores_the_flag(self):
        g = self.switch_graph("ComfySoftSwitchNode", switch=ref(7), on_true=ref(5))
        g["7"] = node("SomeComparison")
        self.assertEqual(extract(g)["positive"], PEAR)

    def test_math_expression_comparison_selects_the_switch_input(self):
        cases = (
            ("a == 1", 1, 30),
            ("a == 1", 2, 40),
            ("a != 1", 1, 40),
            ("a != 1", 2, 30),
            ("a < 1", 0, 30),
            ("a < 1", 1, 40),
            ("a <= 1", 1, 30),
            ("a <= 1", 2, 40),
            ("a > 1", 2, 30),
            ("a > 1", 1, 40),
            ("a >= 1", 1, 30),
            ("a >= 1", 0, 40),
            ("1 == a", 1, 30),
            ("1 == a", 2, 40),
            ("1 < a", 2, 30),
            ("1 < a", 1, 40),
        )
        for expression, variable, expected in cases:
            with self.subTest(expression=expression, variable=variable):
                g = with_pear(basic_graph())
                g["7"] = node("ComfyMathExpression", expression=expression, **{"values.a": variable})
                g["6"] = node("ComfySwitchNode", switch=ref(7, 2), on_true=ref(8), on_false=ref(10))
                g["8"] = node("PrimitiveInt", value=30)
                g["10"] = node("PrimitiveInt", value=40)
                g["9"]["inputs"]["steps"] = ref(6)
                self.assertEqual(extract(g)["steps"], expected)

        # the same through the latent edge
        for flag, expected in ((1, (640, 960)), (2, (512, 768))):
            with self.subTest(flag=flag):
                g = basic_graph()
                g["8"] = node("EmptyLatentImage", width=640, height=960, batch_size=1)
                g["7"] = node("ComfyMathExpression", expression="a == 1", **{"values.a": flag})
                g["6"] = node("ComfySwitchNode", switch=ref(7, 2), on_true=ref(8), on_false=ref(4))
                g["9"]["inputs"]["latent_image"] = ref(6)
                info = extract(g)
                self.assertEqual((info["width"], info["height"]), expected)

    def test_math_expression_variables_resolve_through_the_graph(self):
        g = with_pear(basic_graph())
        g["8"] = node("Input Parameters (Image Saver)", **ImageSaverHelpers.PARAMS)
        g["7"] = node("ComfyMathExpression", expression="a == 1", **{"values.a": ref(8, 5)})
        g["6"] = node("ComfySwitchNode", switch=ref(7, 2), on_true=ref(10), on_false=ref(11))
        g["10"] = node("PrimitiveInt", value=30)
        g["11"] = node("PrimitiveInt", value=40)
        g["9"]["inputs"]["steps"] = ref(6)
        self.assertEqual(extract(g)["steps"], 30)  # denoise is 1.0, so the comparison is true
        # a bool variable counts as a number, as in the node: True == 1
        g["7"]["inputs"]["values.a"] = True
        self.assertEqual(extract(g)["steps"], 30)

    def test_math_expression_outputs_float_int_bool(self):
        # a comparison is always a bool, so the three outputs differ in type, not in value
        g = basic_graph()
        g["7"] = node("ComfyMathExpression", expression="a < 1", **{"values.a": 0.5})
        walker = graphwalk.Walker(g)
        result = walker.scalar(ref(7, 0), "value")
        self.assertIsInstance(result, float)
        self.assertEqual(result, 1.0)
        result = walker.scalar(ref(7, 1), "value")
        self.assertIsInstance(result, int)
        self.assertNotIsInstance(result, bool)
        self.assertEqual(result, 1)
        self.assertIs(walker.scalar(ref(7, 2), "value"), True)
        for slot in (3, 4):
            with self.subTest(slot=slot):
                self.assertIsNone(walker.scalar(ref(7, slot), "value"))

    def test_math_expression_with_something_unknown_gives_nothing(self):
        def graph(expression, **inputs):
            g = basic_graph()
            g["12"] = node("SomethingUnknown")
            g["7"] = node("ComfyMathExpression", expression=expression, **inputs)
            return g

        unresolvable = graph("a == 1", **{"values.a": ref(12)})
        self.assertIsNone(graphwalk.Walker(unresolvable).scalar(ref(7, 2), "value"))
        unknown_var = graph("b == 1", **{"values.a": 1})
        self.assertIsNone(graphwalk.Walker(unknown_var).scalar(ref(7, 2), "value"))
        text_value = graph("a == 1", **{"values.a": "not a number"})
        self.assertIsNone(graphwalk.Walker(text_value).scalar(ref(7, 2), "value"))
        empty = graph("", **{"values.a": 1})
        self.assertIsNone(graphwalk.Walker(empty).scalar(ref(7, 2), "value"))

        for expression in ("a + 1", "max(a, b)", "a == 1 == b", "(a) == 1"):
            with self.subTest(expression=expression):
                g = graph(expression, **{"values.a": 1})
                self.assertIsNone(graphwalk.Walker(g).scalar(ref(7, 2), "value"))

    def test_all_switches_are_in_the_table(self):
        self.assertIn("ComfySwitchNode", graphwalk.SWITCHES)
        self.assertIn("Any Switch (rgthree)", graphwalk.SWITCHES)
        self.assertIn("ImpactSwitch", graphwalk.SWITCHES)


class ScalarRules(unittest.TestCase):
    def test_steps_do_not_come_from_a_seed_widget(self):  # was: 'seed' among the generic keys for everything
        g = basic_graph(steps=ref(5), cfg=ref(5))
        g["5"] = node("SomeSeedNode", seed=424242)
        info = extract(g)
        self.assertIsNone(info["steps"])
        self.assertIsNone(info["cfg"])

    def test_seed_comes_from_a_seed_widget(self):
        g = basic_graph(seed=ref(5))
        g["5"] = node("Seed (rgthree)", seed=424242)
        self.assertEqual(extract(g)["seed"], 424242)

    def test_noise_seed_of_advanced_sampler(self):
        g = basic_graph()
        g["9"]["class_type"] = "KSamplerAdvanced"
        g["9"]["inputs"]["noise_seed"] = ref(5)
        g["5"] = node("Seed (rgthree)", seed=77)
        self.assertEqual(extract(g)["seed"], 77)

    def test_string_fields_take_only_value(self):  # was: an int/float/seed widget could be a sampler name
        g = basic_graph(sampler_name=ref(5), scheduler=ref(6))
        g["5"] = node("PrimitiveString", value="euler")
        g["6"] = node("SomeFloat", float=0.5, **{"int": 3})
        info = extract(g)
        self.assertEqual(info["sampler_name"], "euler")
        self.assertIsNone(info["scheduler"])

    def test_value_nodes_for_numbers(self):
        g = basic_graph(steps=ref(5), cfg=ref(6))
        g["5"] = node("easy int", value=30)
        g["6"] = node("PrimitiveFloat", value=4.5)
        info = extract(g)
        self.assertEqual((info["steps"], info["cfg"]), (30, 4.5))

    def test_reroute_on_a_scalar_edge(self):
        g = basic_graph(steps=ref(6))
        g["5"] = node("PrimitiveInt", value=30)
        g["6"] = node("Reroute", **{"*": ref(5)})
        self.assertEqual(extract(g)["steps"], 30)

    def test_widget_named_like_the_field_on_an_aggregator(self):
        g = basic_graph(steps=ref(5, 1), cfg=ref(5, 2))
        g["5"] = node("SomePipe", seed=1, steps=33, cfg=2.5)
        info = extract(g)
        self.assertEqual((info["steps"], info["cfg"]), (33, 2.5))


class ImageSaverHelpers(unittest.TestCase):
    PARAMS = {"seed": 5, "steps": 28, "cfg": 3.5, "sampler": "dpmpp_2m", "scheduler": "karras", "denoise": 1.0}

    def graph(self, **sampler):
        g = basic_graph(**sampler)
        g["5"] = node("Input Parameters (Image Saver)", **self.PARAMS)
        return g

    def test_slot_to_widget_table(self):
        g = self.graph(seed=ref(5, 0), steps=ref(5, 1), cfg=ref(5, 2), sampler_name=ref(5, 3), scheduler=ref(5, 4))
        info = extract(g)
        self.assertEqual(
            (info["seed"], info["steps"], info["cfg"], info["sampler_name"], info["scheduler"]),
            (5, 28, 3.5, "dpmpp_2m", "karras"),
        )

    def test_slot_wins_over_a_widget_named_like_the_field(self):
        # KSampler.sampler_name asks for 'sampler_name'; the node's slot 3 is the widget 'sampler'.
        g = self.graph(sampler_name=ref(5, 3))
        g["5"]["inputs"]["sampler_name"] = "decoy"
        self.assertEqual(extract(g)["sampler_name"], "dpmpp_2m")

    def test_widget_wired_from_another_node(self):
        g = self.graph(seed=ref(5, 0))
        g["5"]["inputs"]["seed"] = ref(6)
        g["6"] = node("Seed (rgthree)", seed=99)
        self.assertEqual(extract(g)["seed"], 99)

    def test_selectors(self):
        g = basic_graph(sampler_name=ref(5, 1), scheduler=ref(6, 0))
        g["5"] = node("Sampler Selector (Image Saver)", sampler_name="euler_ancestral")
        g["6"] = node("Scheduler Selector (Image Saver)", scheduler="beta")
        info = extract(g)
        self.assertEqual((info["sampler_name"], info["scheduler"]), ("euler_ancestral", "beta"))

    def test_literals(self):
        g = basic_graph(steps=ref(5), cfg=ref(6))
        g["5"] = node("Int Literal (Image Saver)", **{"int": 12})
        g["6"] = node("Cfg Literal (Image Saver)", cfg=6.0)
        info = extract(g)
        self.assertEqual((info["steps"], info["cfg"]), (12, 6.0))

    def test_any_to_string_passes_its_input(self):
        g = basic_graph(sampler_name=ref(6))
        g["5"] = node("Input Parameters (Image Saver)", **self.PARAMS)
        g["6"] = node("Any to String (Image Saver)", value=ref(5, 3))
        self.assertEqual(extract(g)["sampler_name"], "dpmpp_2m")
        g = basic_graph()
        g["6"] = node("Any to String (Image Saver)", value=ref(7))
        g["7"] = node("PrimitiveString", value="a green pear")
        g["2"]["inputs"]["text"] = ref(6)
        self.assertEqual(extract(g)["positive"], "a green pear")


class DisplayNodes(unittest.TestCase):
    def show_graph(self, cache):
        g = basic_graph(sampler_name=ref(6), scheduler=ref(7))
        g["5"] = node("Input Parameters (Image Saver)", seed=1, steps=20, cfg=7.0, sampler="dpmpp_2m",
                      scheduler="karras", denoise=1.0)
        g["6"] = node("easy showAnything", anything=ref(5, 3), text=cache)
        g["7"] = node("easy showAnything", anything=ref(5, 4), text=cache)
        return g

    def test_source_wins_over_a_stale_cache(self):  # was: the cached widget came first
        info = extract(self.show_graph("euler"))
        self.assertEqual((info["sampler_name"], info["scheduler"]), ("dpmpp_2m", "karras"))

    def test_cache_is_the_fallback_when_the_source_cannot_be_resolved(self):
        g = self.show_graph("euler")
        g["5"] = node("SomethingUnknown")
        info = extract(g)
        self.assertEqual((info["sampler_name"], info["scheduler"]), ("euler", "euler"))

    def test_empty_cache_is_no_value(self):
        g = basic_graph(sampler_name=ref(6))
        g["6"] = node("easy showAnything", text="")
        self.assertIsNone(extract(g)["sampler_name"])

    def test_text_through_a_display_node_follows_the_edge(self):
        g = basic_graph()
        g["5"] = node("PrimitiveString", value="a green pear")
        g["6"] = node("ShowText|pysssss", text="a stale text", **{"value": ref(5)})
        g["2"]["inputs"]["text"] = ref(6)
        self.assertEqual(extract(g)["positive"], "a green pear")
        g["5"] = node("SomethingUnknown")
        self.assertEqual(extract(g)["positive"], "a stale text")

    def test_a_cached_display_text_joins_like_any_text(self):
        g = basic_graph()
        g["5"] = node("StringConcatenate", string_a=ref(6), string_b="photo", delimiter=", ")
        g["6"] = node("easy showAnything", anything=ref(7), text="a cat on a sofa")
        g["7"] = node("SomethingUnknown")
        g["2"]["inputs"]["text"] = ref(5)
        self.assertEqual(extract(g)["positive"], "a cat on a sofa, photo")


class SizeRules(unittest.TestCase):
    def picker_graph(self, **widgets):
        g = basic_graph()
        g["4"]["inputs"]["width"] = ref(5, 0)
        g["4"]["inputs"]["height"] = ref(5, 1)
        g["5"] = node("ResolutionPreset", **widgets)
        return g

    def size(self, g):
        info = extract(g)
        return info["width"], info["height"]

    def test_resolution_preset_label_width_first(self):
        g = self.picker_graph(preset="Portrait 2:3 · 1152×1728 · 1.9 MP", custom_width=1, custom_height=2)
        self.assertEqual(self.size(g), (1152, 1728))
        g = self.picker_graph(preset="Landscape 832x480", custom_width=1, custom_height=2)
        self.assertEqual(self.size(g), (832, 480))

    def test_resolution_preset_custom_widgets(self):
        g = self.picker_graph(preset="Custom (uses custom_width / custom_height)", custom_width=640, custom_height=960)
        self.assertEqual(self.size(g), (640, 960))

    def test_label_with_two_sizes_takes_the_first(self):
        g = self.picker_graph(preset="1024×1024 (not 512×512)")
        self.assertEqual(self.size(g), (1024, 1024))

    def test_linked_strings_are_not_scanned(self):
        g = self.picker_graph(preset=ref(6), custom_width=640, custom_height=960)
        g["6"] = node("PrimitiveString", value="Portrait 1152×1728")
        self.assertEqual(self.size(g), (640, 960))

    def test_label_heuristic_is_limited_to_size_sources(self):  # was: any node, any field
        g = basic_graph(steps=ref(5), cfg=ref(5))
        g["5"] = node("SomeNoteNode", note="rendered at 1152×1728 px")
        info = extract(g)
        self.assertIsNone(info["steps"])
        self.assertIsNone(info["cfg"])
        # the same node as a size source is read
        g["4"]["inputs"]["width"] = ref(5)
        g["4"]["inputs"]["height"] = ref(5)
        self.assertEqual(self.size(g), (1152, 1728))

    def selector_graph(self, **widgets):
        g = basic_graph()
        g["4"]["inputs"]["width"] = ref(5, 0)
        g["4"]["inputs"]["height"] = ref(5, 1)
        g["5"] = node("ResolutionSelector", **widgets)
        return g

    def test_resolution_selector_is_calculated_as_the_node_does(self):
        # (aspect ratio, megapixels, multiple) -> (width, height), by the formula of comfy_extras/nodes_resolution.py
        for ratio, mp, multiple, expected in (
            ("3:2 (Photo)", 1.0, 8, (1256, 840)),
            ("1:1 (Square)", 1.0, 8, (1024, 1024)),
            ("16:9 (Widescreen)", 1.0, 8, (1368, 768)),
            ("2:3 (Portrait Photo)", 1.0, 8, (840, 1256)),
            ("21:9 (Ultrawide)", 2.0, 64, (2240, 960)),
            ("4:3 (Standard)", 0.25, 16, (592, 448)),
        ):
            with self.subTest(ratio=ratio, mp=mp, multiple=multiple):
                g = self.selector_graph(aspect_ratio=ratio, megapixels=mp, multiple=multiple)
                self.assertEqual(self.size(g), expected)

    def test_resolution_selector_knows_all_eight_aspect_ratios(self):
        # 1.0 MP, multiple 8: written out by hand from the node's formula, not from the table of the walker
        for ratio, expected in (
            ("1:1 (Square)", (1024, 1024)),
            ("2:3 (Portrait Photo)", (840, 1256)),
            ("3:2 (Photo)", (1256, 840)),
            ("3:4 (Portrait Standard)", (888, 1184)),
            ("4:3 (Standard)", (1184, 888)),
            ("9:16 (Portrait Widescreen)", (768, 1368)),
            ("16:9 (Widescreen)", (1368, 768)),
            ("21:9 (Ultrawide)", (1568, 672)),
        ):
            with self.subTest(ratio=ratio):
                g = self.selector_graph(aspect_ratio=ratio, megapixels=1.0, multiple=8)
                self.assertEqual(self.size(g), expected)
        self.assertEqual(len(graphwalk.RESOLUTION_ASPECT_RATIOS), 8)

    def test_resolution_selector_multiple_as_a_whole_float(self):
        g = self.selector_graph(aspect_ratio="3:2 (Photo)", megapixels=1.0, multiple=8.0)
        self.assertEqual(self.size(g), (1256, 840))

    def test_resolution_selector_never_divides_by_a_multiple_below_one(self):
        # the walker itself must say no (the extraction would catch an error, but then lose the other field too)
        for multiple in (0, -8, 0.0, -1):
            with self.subTest(multiple=multiple):
                g = self.selector_graph(aspect_ratio="3:2 (Photo)", megapixels=1.0, multiple=multiple)
                self.assertEqual(graphwalk.Walker(g).latent_size(ref(4)), (None, None))
                self.assertEqual(self.size(g), (None, None))

    def test_resolution_selector_without_multiple_gives_no_size(self):
        # ComfyUI before 2026-06-08 has no ``multiple``: the node's rounding then is not known here
        g = self.selector_graph(aspect_ratio="3:2 (Photo)", megapixels=1.0)
        self.assertEqual(self.size(g), (None, None))

    def test_resolution_selector_with_wired_inputs(self):
        g = self.selector_graph(aspect_ratio=ref(6), megapixels=ref(7), multiple=ref(8))
        g["6"] = node("PrimitiveString", value="3:2 (Photo)")
        g["7"] = node("PrimitiveFloat", value=1.0)
        g["8"] = node("PrimitiveInt", value=8)
        self.assertEqual(self.size(g), (1256, 840))

    def test_resolution_selector_only_height_wired(self):
        g = self.selector_graph(aspect_ratio="3:2 (Photo)", megapixels=1.0, multiple=8)
        g["4"]["inputs"]["width"] = 640
        self.assertEqual(self.size(g), (640, 840))

    def test_resolution_selector_with_something_missing_or_unknown_gives_no_size(self):
        full = dict(aspect_ratio="3:2 (Photo)", megapixels=1.0, multiple=8)
        for change in (
            {"aspect_ratio": "5:4 (Not in the node)"},
            {"aspect_ratio": ["6", 0]},
            {"aspect_ratio": {"a": 1}},
            {"megapixels": 0},
            {"megapixels": True},
            {"megapixels": "1.0"},
            {"multiple": 0},
            {"multiple": 8.5},
            {"multiple": None},
            {"multiple": ref(9)},  # nothing resolves there
        ):
            with self.subTest(change=change):
                g = self.selector_graph(**{**full, **change})
                self.assertEqual(self.size(g), (None, None))
        for key in full:  # a node without one of its inputs: no guessing of a default
            g = self.selector_graph(**{k: v for k, v in full.items() if k != key})
            self.assertEqual(self.size(g), (None, None), key)

    def test_resolution_selector_has_only_two_outputs(self):
        g = self.selector_graph(aspect_ratio="3:2 (Photo)", megapixels=1.0, multiple=8)
        g["4"]["inputs"]["width"] = ref(5, 2)
        self.assertEqual(self.size(g), (None, 840))

    def test_resolution_selector_answers_for_any_input_it_is_wired_to(self):
        g = self.selector_graph(aspect_ratio="3:2 (Photo)", megapixels=1.0, multiple=8)
        g["9"]["inputs"]["steps"] = ref(5, 0)
        self.assertEqual(extract(g)["steps"], 1256)  # what the graph says: output 0 is the width

    def cr_graph(self, mode, **widgets):
        g = basic_graph()
        if mode == "direct":
            g["9"]["inputs"]["latent_image"] = ref(5, 5)  # the empty latent, straight to the sampler
        else:
            g["4"]["inputs"]["width"] = ref(5, 0)
            g["4"]["inputs"]["height"] = ref(5, 1)
        g["5"] = node("CR Aspect Ratio", **widgets)
        return g

    def check_cr(self, widgets, expected, wired=None):
        # both ways the node can be connected give the same size
        for mode in ("direct", "wired"):
            with self.subTest(mode=mode):
                g = self.cr_graph(mode, **widgets)
                if wired is not None:
                    wired(g)
                self.assertEqual(self.size(g), expected)

    def test_cr_aspect_ratio_takes_the_size_of_its_label(self):
        # the widgets say 832x1248, the label says 896x1152: the label is what the node renders
        self.check_cr(
            dict(aspect_ratio="SDXL - 3:4 portrait 896x1152", swap_dimensions="Off", prescale_factor=1.0,
                 width=832, height=1248),
            (896, 1152),
        )

    def test_cr_aspect_ratio_custom_takes_the_widgets(self):
        # only ``custom`` reads the widgets, written or wired
        self.check_cr(
            dict(aspect_ratio="custom", swap_dimensions="Off", prescale_factor=1.0, width=832, height=1248),
            (832, 1248),
        )

        def wire(g):
            g["5"]["inputs"]["width"] = ref(6)
            g["6"] = node("PrimitiveInt", value=832)

        self.check_cr(
            dict(aspect_ratio="custom", swap_dimensions="Off", prescale_factor=1.0, width=999, height=1248),
            (832, 1248),
            wire,
        )

    def test_cr_aspect_ratio_preset_ignores_wired_widgets(self):
        def wire(g):
            g["5"]["inputs"]["width"] = ref(6)
            g["5"]["inputs"]["height"] = ref(7)
            g["6"] = node("PrimitiveInt", value=999)
            g["7"] = node("PrimitiveInt", value=999)

        self.check_cr(
            dict(aspect_ratio="SDXL - 3:4 portrait 896x1152", swap_dimensions="Off", prescale_factor=1.0,
                 width=100, height=100),
            (896, 1152),
            wire,
        )

    def test_cr_aspect_ratio_swaps_and_prescales_as_the_node_does(self):
        # 1152x896, swap -> 896x1152, then x 1.3 with int: 1164x1497, where rounding would give 1165x1498
        self.check_cr(
            dict(aspect_ratio="SDXL - 4:3 landscape 1152x896", swap_dimensions="On", prescale_factor=1.3),
            (1164, 1497),
        )

    def test_cr_aspect_ratio_with_something_unknown_gives_no_size(self):
        full = dict(aspect_ratio="SDXL - 3:4 portrait 896x1152", swap_dimensions="Off", prescale_factor=1.0)
        for change in (
            {"aspect_ratio": "SDXL - 3:4 portrait"},  # a label without a size at its end
            {"aspect_ratio": "something without a size"},
            {"aspect_ratio": ref(6)},  # nothing resolves there
            {"swap_dimensions": "Maybe"},
            {"swap_dimensions": ref(6)},
            {"prescale_factor": 0},
            {"prescale_factor": True},
            {"prescale_factor": -1.0},
            {"prescale_factor": "1.0"},
        ):
            with self.subTest(change=change):
                self.check_cr({**full, **change}, (None, None))
        # a missing factor: nothing is guessed
        self.check_cr({key: val for key, val in full.items() if key != "prescale_factor"}, (None, None))

    def test_cr_aspect_ratio_other_outputs_give_no_size(self):
        # with widgets, the node would otherwise read as a size source (``_is_size_source``)
        full = dict(aspect_ratio="SDXL - 3:4 portrait 896x1152", swap_dimensions="Off", prescale_factor=1.0,
                    width=100, height=100)
        for slot in (2, 3, 4, 6):
            with self.subTest(slot=slot):
                g = self.cr_graph("wired", **full)
                g["4"]["inputs"]["width"] = ref(5, slot)
                self.assertEqual(self.size(g), (None, 1152))  # the height still comes from slot 1
                g = self.cr_graph("direct", **full)
                g["9"]["inputs"]["latent_image"] = ref(5, slot)
                self.assertEqual(self.size(g), (None, None))

    def test_a_math_expression_switch_reaches_cr_aspect_ratio(self):
        # the trigger image, small: CR Aspect Ratio behind a switch behind a math comparison
        g = basic_graph()
        g["9"]["inputs"]["latent_image"] = ref(6)
        g["5"] = node("CR Aspect Ratio", aspect_ratio="SDXL - 3:4 portrait 896x1152",
                      swap_dimensions="Off", prescale_factor=1.0)
        g["7"] = node("ComfyMathExpression", expression="a == 1", **{"values.a": ref(8, 5)})
        g["8"] = node("Input Parameters (Image Saver)", **ImageSaverHelpers.PARAMS)
        g["6"] = node("ComfySwitchNode", switch=ref(7, 2), on_true=ref(5, 5))
        info = extract(g)
        self.assertEqual((info["width"], info["height"]), (896, 1152))

    def test_plain_value_node_as_size_source(self):
        g = basic_graph()
        g["4"]["inputs"]["width"] = ref(5)
        g["5"] = node("PrimitiveInt", value=896)
        self.assertEqual(self.size(g), (896, 768))

    def test_size_through_latent_passthrough_nodes(self):
        g = basic_graph()
        g["6"] = node("Reroute", **{"*": ref(4)})
        g["7"] = node("KSampler", latent_image=ref(6))
        g["9"]["inputs"]["latent_image"] = ref(7)
        self.assertEqual(self.size(g), (512, 768))

    def test_latent_from_an_image_has_no_size(self):
        g = basic_graph()
        g["6"] = node("VAEEncode", pixels=ref(7), vae=ref(1, 2))
        g["9"]["inputs"]["latent_image"] = ref(6)
        self.assertEqual(self.size(g), (None, None))


class LoraStacks(unittest.TestCase):
    def test_lora_manager_stack_comes_first(self):
        g = basic_graph(model_ref=ref(8))
        g["6"] = node("Lora Stacker (LoraManager)", loras={"__value__": [{"name": "one", "strength": 0.5, "active": True}]})
        g["7"] = node("Lora Stacker (LoraManager)", lora_stack=ref(6),
                      loras={"__value__": [{"name": "two", "strength": 0.7, "active": True},
                                           {"name": "off", "strength": 1.0, "active": False}]})
        g["8"] = node("Lora Loader (LoraManager)", model=ref(1), clip=ref(1, 1), lora_stack=ref(7),
                      loras={"__value__": [{"name": "three", "strength": 0.9, "active": True}]})
        self.assertEqual(extract(g)["loras"], [("one", 0.5), ("two", 0.7), ("three", 0.9)])

    def test_power_lora_loader_and_stack_loader(self):
        g = basic_graph(model_ref=ref(7))
        g["6"] = node("Power Lora Loader (rgthree)", model=ref(1), clip=ref(1, 1),
                      lora_1={"on": True, "lora": "one.safetensors", "strength": 0.4},
                      lora_2={"on": False, "lora": "off.safetensors", "strength": 1.0})
        g["7"] = node("Lora Loader Stack (rgthree)", model=ref(6), lora_1="two.safetensors", strength_1=0.6,
                      lora_2="None", strength_2=1.0)
        self.assertEqual(extract(g)["loras"], [("two.safetensors", 0.6), ("one.safetensors", 0.4)])

    def test_text_loader(self):
        g = basic_graph(model_ref=ref(6))
        g["6"] = node("LoRA Text Loader (LoraManager)", model=ref(1), clip=ref(1, 1),
                      lora_syntax="<lora:one:0.5> <lora:two:0.25:0.1>")
        self.assertEqual(extract(g)["loras"], [("one", 0.5), ("two", 0.25)])


class TextRules(unittest.TestCase):
    def test_text_passthrough_and_wildcard(self):
        # a node that hands one of its text inputs on is a rule the caller adds (a rules file)
        rules = graphwalk.DEFAULT_RULES.extend({"text_passthrough": {"MyPrompter": "prompt"}})
        g = basic_graph()
        g["5"] = node("MyPrompter", prompt=ref(6))
        g["6"] = node("ImpactWildcardProcessor", wildcard_text="__x__", populated_text="a red apple")
        g["2"]["inputs"]["text"] = ref(5)
        self.assertEqual(graphwalk.extract_from_prompt(g, rules)["positive"], "a red apple")

    def test_a_text_passthrough_node_without_a_rule_reads_no_text(self):
        # better empty than wrong: 'prompt' is no generic text key, no node is built in for it
        g = basic_graph()
        g["5"] = node("MyPrompter", prompt=ref(6))
        g["6"] = node("ImpactWildcardProcessor", wildcard_text="__x__", populated_text="a red apple")
        g["2"]["inputs"]["text"] = ref(5)
        self.assertEqual(extract(g)["positive"], "")
        self.assertEqual(graphwalk.extract_from_prompt(g, graphwalk.DEFAULT_RULES)["positive"], "")
        self.assertEqual(graphwalk.TEXT_PASSTHROUGH, {})

    def encode_graph(self, **inputs):
        """The positive prompt is an ImpactWildcardEncode node (5), as the Impact Pack's own nodes wire it."""
        g = basic_graph()
        g["5"] = node("ImpactWildcardEncode", mode="populate", seed=1, model=ref(1), clip=ref(1, 1), **inputs)
        g["9"]["inputs"]["positive"] = ref(5, 2)
        return g

    def test_impact_wildcard_encode_encodes_its_populated_text(self):
        g = self.encode_graph(wildcard_text="__x__", populated_text="a red apple")
        self.assertEqual(extract(g)["positive"], "a red apple")  # not the wildcard text, which is not expanded

    def test_impact_wildcard_encode_with_a_wired_populated_text(self):
        g = self.encode_graph(wildcard_text=ref(6), populated_text=ref(6))
        g["6"] = node("PrimitiveString", value="a red apple")
        self.assertEqual(extract(g)["positive"], "a red apple")

    def test_impact_wildcard_encode_without_populated_text_gives_none(self):
        # the wildcard text alone is not what was encoded: better empty than wrong
        self.assertEqual(extract(self.encode_graph(wildcard_text="__x__"))["positive"], "")
        self.assertEqual(extract(self.encode_graph(wildcard_text="__x__", populated_text=""))["positive"], "")

    def test_impact_wildcard_encode_text_output_is_the_populated_text(self):
        # the node's fourth output (slot 3) is the text; a consumer wired to it reads the same text
        g = self.encode_graph(wildcard_text="__x__", populated_text="a red apple")
        g["2"]["inputs"]["text"] = ref(5, 3)
        self.assertEqual(graphwalk.Walker(g).text(ref(5, 3)), "a red apple")
        self.assertEqual(extract(g)["negative"], NEGATIVE)

    def test_an_unknown_text_node_gives_no_prompt(self):
        # even with a text widget of its own: the walk reads nodes it knows (better empty than wrong)
        g = basic_graph()
        g["5"] = node("MyTextNode", prompt="a red apple", output_text="something else")
        g["2"]["inputs"]["text"] = ref(5)
        self.assertEqual(extract(g)["positive"], "")

    def test_cycle_through_a_switch_terminates(self):
        g = basic_graph()
        g["5"] = node("ImpactSwitch", select=1, input1=ref(5))
        g["2"]["inputs"]["text"] = ref(5)
        self.assertEqual(extract(g)["positive"], "")

    def test_cycle_through_merges_terminates(self):
        g = basic_graph(model_ref=ref(6))
        g["6"] = node("ModelMergeSimple", model1=ref(7), model2=ref(6))
        g["7"] = node("ModelMergeSimple", model1=ref(6), model2=ref(1))
        self.assertEqual(extract(g)["model_name"], "")
