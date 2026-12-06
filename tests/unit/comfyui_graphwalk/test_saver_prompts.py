"""A save node that holds the prompt texts (Image Saver) gives them where the conditioning path ends without text."""

import unittest

from scripts.iib.parsers import graphwalk
from .graphs import NEGATIVE, POSITIVE, basic_graph, node, ref, with_output

APPLE = "a red apple"
PEAR = "a green pear"


def extract(graph):
    return graphwalk.extract_from_prompt(graph)


def get(graph, key, ext=None):
    rules = graphwalk.DEFAULT_RULES.extend(ext) if ext else None
    return graphwalk.extract_from_prompt(graph, rules)[key]


def saver_graph(save_class="Image Saver", **saver_inputs):
    """
    The sampler's positive and negative conditioning come from encoders no rule knows (no text), the
    texts come to the save node as strings: positive from node 6, negative from node 7.
    """
    g = basic_graph()
    g["2"] = node("SomeEncoder", prompt=ref(6), clip=ref(1, 1))
    g["3"] = node("SomeEncoder", prompt=ref(7), clip=ref(1, 1))
    g["6"] = node("PrimitiveString", value=APPLE)
    g["7"] = node("PrimitiveString", value=PEAR)
    g = with_output(g, save_class=save_class)
    g["21"]["inputs"].update({"positive": ref(6), "negative": ref(7), **saver_inputs})
    return g


class SaverText(unittest.TestCase):
    def test_the_texts_of_the_save_node_are_the_fallback(self):
        info = extract(saver_graph())
        self.assertEqual((info["positive"], info["negative"]), (APPLE, PEAR))

    def simple_graph(self, link=None):
        """An Image Saver Simple, which has the texts through the ``metadata`` of an Image Saver Metadata (node 22)."""
        g = saver_graph("Image Saver Simple")
        g["21"]["inputs"] = {"images": ref(20), "metadata": link or ref(22, 0)}
        g["22"] = node("Image Saver Metadata", positive=ref(6), negative=ref(7), width=512, seed_value=1)
        return g

    def test_the_image_saver_classes(self):
        self.assertEqual(
            graphwalk.PROMPT_SAVERS,
            {"Image Saver": None, "Image Saver Simple": "metadata", "Image Saver Metadata": None},
        )
        self.assertEqual(extract(saver_graph("Image Saver"))["positive"], APPLE)

    def test_image_saver_simple_has_its_texts_through_the_metadata(self):
        info = extract(self.simple_graph())
        self.assertEqual((info["positive"], info["negative"]), (APPLE, PEAR))
        g = self.simple_graph(ref(23))  # through a Reroute
        g["23"] = node("Reroute", **{"*": ref(22, 0)})
        self.assertEqual(extract(g)["positive"], APPLE)

    def test_image_saver_simple_without_a_usable_metadata_gives_none(self):
        g = self.simple_graph()
        del g["21"]["inputs"]["metadata"]
        self.assertEqual(extract(g)["positive"], "")
        g = self.simple_graph()
        g["22"]["class_type"] = "Edit Metadata (Image Saver)"  # a node that changes the texts on the way
        self.assertEqual(extract(g)["positive"], "")
        g = self.simple_graph()
        del g["22"]["inputs"]["positive"]
        self.assertEqual(extract(g)["positive"], "")

    def test_image_saver_from_pipe_is_not_read(self):
        g = saver_graph("Image Saver (From Pipe)")
        self.assertEqual(extract(g)["positive"], "")
        self.assertNotIn("Image Saver (From Pipe)", graphwalk.PROMPT_SAVERS)

    def test_another_save_node_does_not_count(self):
        self.assertEqual(extract(saver_graph("SaveImage"))["positive"], "")

    def test_it_only_fills_what_the_conditioning_left_empty(self):
        g = saver_graph()
        g["2"] = node("CLIPTextEncode", text=POSITIVE, clip=ref(1, 1))  # a known encoder: its text, not the saver's
        info = extract(g)
        self.assertEqual((info["positive"], info["negative"]), (POSITIVE, PEAR))

    def test_a_text_is_never_overwritten_by_the_saver_also_for_merged_conditioning(self):
        g = saver_graph()
        g["5"] = node("CLIPTextEncode", text=NEGATIVE, clip=ref(1, 1))
        g["8"] = node("ConditioningCombine", conditioning_1=ref(2), conditioning_2=ref(5))
        g["9"]["inputs"]["positive"] = ref(8)
        self.assertEqual(extract(g)["positive"], NEGATIVE)

    def test_only_a_connected_input_counts(self):
        g = saver_graph(positive="a text in the widget", negative="")
        info = extract(g)
        self.assertEqual((info["positive"], info["negative"]), ("", ""))
        del g["21"]["inputs"]["positive"]
        self.assertEqual(extract(g)["positive"], "")

    def test_the_text_is_resolved_through_the_graph(self):
        g = saver_graph(positive=ref(8))
        g["8"] = node("StringConcatenate", string_a=ref(6), string_b="on a plate", delimiter=" ")
        self.assertEqual(extract(g)["positive"], f"{APPLE} on a plate")

    def test_a_text_joined_with_an_unresolved_part_is_filled_from_the_save_node(self):
        g = saver_graph()
        g["2"] = node("CLIPTextEncode", text=ref(8), clip=ref(1, 1))
        g["8"] = node("StringConcatenate", string_a=APPLE, string_b=ref(10))
        g["10"] = node("SomethingUnknown")
        g["11"] = node("PrimitiveString", value="a yellow banana")
        g["21"]["inputs"]["positive"] = ref(11)  # neither a part of the join nor the negative text
        self.assertEqual(extract(g)["positive"], "a yellow banana")  # the join is empty: the saver fills it

    def test_a_save_node_text_through_the_same_join_stays_empty(self):
        g = saver_graph()
        g["2"] = node("CLIPTextEncode", text=ref(8), clip=ref(1, 1))
        g["8"] = node("StringConcatenate", string_a=ref(10), string_b="on a plate", delimiter=" ")
        g["10"] = node("SomethingUnknown")
        g["21"]["inputs"]["positive"] = ref(8)  # the save node's text hangs on the same join
        self.assertEqual(extract(g)["positive"], "")

    def test_a_text_that_does_not_resolve_stays_empty(self):
        g = saver_graph(positive=ref(8))
        g["8"] = node("SomethingUnknown")
        self.assertEqual(extract(g)["positive"], "")

    def test_a_conditioning_blanked_on_purpose_is_not_filled(self):
        g = saver_graph()
        g["3"] = node("ConditioningZeroOut", conditioning=ref(2))
        info = extract(g)
        self.assertEqual((info["positive"], info["negative"]), (APPLE, ""))

    def test_a_blank_branch_anywhere_in_a_merge_blocks_the_fallback(self):
        for first_blank in (False, True):
            with self.subTest(first_blank=first_blank):
                g = saver_graph()
                g["5"] = node("SomeEncoder", prompt=ref(7), clip=ref(1, 1))
                g["8"] = node("ConditioningZeroOut", conditioning=ref(2))
                one, two = (ref(8), ref(5)) if first_blank else (ref(5), ref(8))
                g["4"] = node("ConditioningCombine", conditioning_1=one, conditioning_2=two)
                g["9"]["inputs"]["negative"] = ref(4)
                self.assertEqual(extract(g)["negative"], "")

    def test_a_blank_class_from_a_rules_file_blocks_the_fallback(self):
        g = saver_graph()
        g["3"] = node("MyZeroOut", conditioning=ref(2))
        self.assertEqual(get(g, "negative"), PEAR)  # unknown by default: an open end
        self.assertEqual(get(g, "negative", {"cond_blank": ["MyZeroOut"]}), "")

    def test_an_empty_text_is_empty_in_the_graph_and_is_not_filled(self):
        g = saver_graph()
        g["3"] = node("CLIPTextEncode", text="", clip=ref(1, 1))
        self.assertEqual(extract(g)["negative"], "")
        g["3"]["inputs"]["text"] = ref(7)  # an empty string node: the same
        g["7"] = node("PrimitiveString", value="")
        self.assertEqual(extract(g)["negative"], "")

    def test_a_text_that_does_not_resolve_is_open(self):
        g = saver_graph()
        g["3"] = node("CLIPTextEncode", text=ref(8), clip=ref(1, 1))
        g["8"] = node("SomethingUnknown")
        self.assertEqual(extract(g)["negative"], PEAR)
        del g["8"]  # not a node of the graph at all
        self.assertEqual(extract(g)["negative"], PEAR)
        g["3"]["inputs"]["text"] = ref(40)  # a switch that selects nothing
        g["40"] = node("ComfySwitchNode", switch=ref(8), on_true=ref(6), on_false=ref(6))
        self.assertEqual(extract(g)["negative"], PEAR)

    def test_an_encoder_with_none_of_its_texts_is_open(self):
        g = saver_graph()
        g["3"] = node("CLIPTextEncode", clip=ref(1, 1))
        self.assertEqual(extract(g)["negative"], PEAR)

    def test_a_dead_switch_in_the_conditioning_is_open(self):
        g = saver_graph()
        g["3"] = node("easy conditioningIndexSwitch", index=ref(8), cond1=ref(2))  # the index does not resolve
        self.assertEqual(extract(g)["negative"], PEAR)

    def test_the_sampler_must_have_the_input(self):
        # BasicGuider has no negative prompt at all: what the save node holds was not an input of the sampling
        g = {
            "1": node("CheckpointLoaderSimple", ckpt_name="flux.safetensors"),
            "2": node("SomeEncoder", prompt=ref(6), clip=ref(1, 1)),
            "4": node("EmptySD3LatentImage", width=1024, height=1024, batch_size=1),
            "5": node("BasicGuider", model=ref(1), conditioning=ref(2)),
            "6": node("PrimitiveString", value=APPLE),
            "7": node("PrimitiveString", value=PEAR),
            "8": node("KSamplerSelect", sampler_name="euler"),
            "9": node("BasicScheduler", model=ref(1), scheduler="simple", steps=20, denoise=1.0),
            "10": node("RandomNoise", noise_seed=5),
            "11": node("SamplerCustomAdvanced", noise=ref(10), guider=ref(5), sampler=ref(8), sigmas=ref(9),
                       latent_image=ref(4)),
        }
        g = with_output(g, sampler="11", save_class="Image Saver")
        g["21"]["inputs"].update({"positive": ref(6), "negative": ref(7)})
        info = extract(g)
        self.assertEqual((info["positive"], info["negative"]), (APPLE, ""))
        # a guider no rule knows: no prompt input is known either
        g["5"]["class_type"] = "SomeGuider"
        self.assertEqual((extract(g)["positive"], extract(g)["negative"]), ("", ""))

    def test_a_sampler_without_the_edge_is_not_filled(self):
        g = saver_graph()
        del g["9"]["inputs"]["negative"]
        self.assertEqual(extract(g)["negative"], "")

    def test_the_save_node_is_found_where_the_first_pass_has_no_known_start(self):
        # img2img with two samplers, and a two-pass graph from a start no rule knows
        g = saver_graph()
        g["5"] = node("LoadImage", image="apple.png")
        g["10"] = node("VAEEncode", pixels=ref(5), vae=ref(1, 2))
        g["9"]["inputs"]["latent_image"] = ref(10)
        self.assertEqual(extract(g)["positive"], APPLE)
        g = saver_graph()
        g["4"] = node("SomePicker", dimensions="512 x 768", batch_size=1)
        g["12"] = node("LatentUpscaleBy", samples=ref(9), upscale_method="bilinear", scale_by=1.5)
        g["13"] = node("KSampler", model=ref(1), positive=ref(2), negative=ref(3), latent_image=ref(12), seed=2,
                       steps=10, cfg=7.0, sampler_name="euler", scheduler="normal", denoise=0.5)
        g["20"]["inputs"]["samples"] = ref(13)
        info = extract(g)
        self.assertEqual((info["positive"], info["negative"]), (APPLE, PEAR))

    def test_the_save_node_is_the_one_the_picture_comes_from(self):
        g = saver_graph()
        g["22"] = node("Image Saver", images=ref(20), positive=ref(7), negative=ref(6))  # a second one, later by id
        self.assertEqual(extract(g)["positive"], APPLE)
        g = saver_graph()
        g["30"] = node("VAEDecode", samples=ref(9), vae=ref(1, 2))  # a preview of the same sampler: the save node still decides
        g["31"] = node("PreviewImage", images=ref(30))
        self.assertEqual(extract(g)["positive"], APPLE)

    def test_a_preview_node_is_not_a_prompt_saver(self):
        g = saver_graph()
        g["21"]["class_type"] = "PreviewImage"
        self.assertEqual(extract(g)["positive"], "")

    def test_without_an_output_node_there_is_no_saver(self):
        g = saver_graph()
        del g["21"]
        self.assertEqual(extract(g)["positive"], "")

    def test_the_trace_says_where_the_text_comes_from(self):
        lines = "\n".join(graphwalk.trace_from_prompt(saver_graph())[1])
        self.assertEqual(lines.count("[positive, from the save node]"), 1)
        self.assertEqual(lines.count("[positive]"), 1)  # the first look, not repeated
        self.assertIn("the save node's 'positive' input is read", lines)
        self.assertNotIn("from the save node", "\n".join(graphwalk.trace_from_prompt(basic_graph())[1]))

    def test_the_rules_can_name_more_save_nodes(self):
        g = saver_graph("MySave")
        g["21"]["inputs"]["images"] = ref(20)
        both = {"save_classes": {"MySave": "images"}, "prompt_savers": {"MySave": None}}
        rules = graphwalk.DEFAULT_RULES.extend(both)
        self.assertEqual(graphwalk.extract_from_prompt(g, rules)["positive"], APPLE)

    def test_a_save_class_may_be_a_prompt_saver_in_either_order(self):
        # prompt_savers says what a save node holds, not what it is: no conflict with save_classes
        rules = graphwalk.DEFAULT_RULES.extend({"save_classes": {"MySave": "images"}})
        rules = rules.extend({"prompt_savers": {"MySave": None}})
        self.assertIn("MySave", rules.prompt_savers)
        rules = graphwalk.DEFAULT_RULES.extend({"prompt_savers": {"MyOther": None}}).extend(
            {"save_classes": {"MyOther": "images"}}
        )
        self.assertIn("MyOther", rules.save_classes)
        with self.assertRaises(graphwalk.RulesError):  # but not another meaning in a table of its own kind
            rules.extend({"prompt_savers": {"MyOther": "metadata"}})

    def test_the_format_has_the_texts(self):
        text = graphwalk.format_a1111(extract(saver_graph()))
        self.assertTrue(text.startswith(f"{APPLE}\nNegative prompt: {PEAR}\n"))
