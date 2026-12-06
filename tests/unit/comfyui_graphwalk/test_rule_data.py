"""Rules as data: ``Rules``, ``DEFAULT_RULES``, ``Rules.extend``, ``load_rules`` and ``RulesError``."""

import dataclasses
import re
import tempfile
import unittest
from pathlib import Path

from scripts.iib.parsers import graphwalk
from scripts.iib.parsers.graphwalk import DEFAULT_RULES, Rules, RulesError, load_rules

TABLES = [field.name for field in dataclasses.fields(Rules)]
SET_TABLES = [name for name in TABLES if graphwalk._TABLE_SHAPES[name] is None]
MAP_TABLES = [name for name in TABLES if graphwalk._TABLE_SHAPES[name] is not None]


def _entry_data(entry):
    if isinstance(entry, graphwalk.Guider):
        return {key: value for key, value in entry._asdict().items() if value is not None}
    if isinstance(entry, graphwalk.Switch):
        defaults = graphwalk.Switch._field_defaults
        return {key: value for key, value in entry._asdict().items() if key == "kind" or value != defaults[key]}
    return entry


def as_data(rules: Rules) -> dict:
    """``rules`` as the JSON data ``extend`` reads (what a file with every default class would hold)."""
    data = {}
    for name in TABLES:
        value = getattr(rules, name)
        if name in SET_TABLES:
            data[name] = sorted(value)
        else:
            data[name] = {cls: _entry_data(entry) for cls, entry in value.items()}
    return data


# One valid new entry per table, written as JSON would: (data, how it reads in the result).
NEW = {
    "sampler_classes": (["MySampler"], "MySampler"),
    "custom_samplers": ({"MySamplerCustom": "custom"}, "custom"),
    "save_classes": ({"MySave": "pictures"}, "pictures"),
    "preview_classes": (["MyPreview"], "MyPreview"),
    "cond_passthrough": (["MyCondPass"], "MyCondPass"),
    "text_encoders": ({"MyEncode": ["text_a", "text_b"]}, ("text_a", "text_b")),
    "cond_combine": (["MyCombine"], "MyCombine"),
    "cond_blank": (["MyBlank"], "MyBlank"),
    "model_loaders": ({"MyLoader": ["file"]}, ("file",)),
    "clip_sources": ({"MyClipSkip": "layer"}, "layer"),
    "clip_passthrough": (["MyClipPass"], "MyClipPass"),
    "latent_size_classes": (["MyEmptyThing"], "MyEmptyThing"),
    "guiders": (
        {"MyGuider": {"positive": "pos", "cfg": "scale"}},
        graphwalk.Guider("pos", None, "scale"),
    ),
    "noise_seeds": ({"MyNoise": "seed_here"}, "seed_here"),
    "sampler_nodes": ({"MySamplerNode": None}, None),
    "sampler_noise_device": (["MySdeNode"], "MySdeNode"),
    "schedulers": ({"MyScheduler": "mine"}, "mine"),
    "sigmas_passthrough": (["MySigmasPass"], "MySigmasPass"),
    "sigmas_resizers": (["MySigmasCut"], "MySigmasCut"),
    "show_passthrough": (["MyShow"], "MyShow"),
    "text_passthrough": ({"MyEnhancer": "prompt"}, "prompt"),
    "output_widgets": ({"MyMulti": ["seed", None, "steps"]}, ("seed", None, "steps")),
    "value_passthrough": ({"MyAnyToString": "value"}, "value"),
    "switches": (
        {"MyIndexSwitch": {"kind": "index", "select": "which", "prefixes": ["in"]}},
        graphwalk.Switch("index", select="which", prefixes=("in",)),
    ),
    "prompt_savers": ({"MyPromptSave": "meta"}, "meta"),
    "inversions": (["MyInversion"], "MyInversion"),
}

# One wrong value per table.
WRONG_FORM = {
    "sampler_classes": "KSampler",
    "custom_samplers": {"MyCustom": "other"},
    "save_classes": {"MySave": ["images"]},
    "preview_classes": {"MyPreview": "images"},
    "cond_passthrough": [1],
    "text_encoders": {"MyEncode": "text"},
    "cond_combine": None,
    "cond_blank": [""],
    "model_loaders": {"MyLoader": []},
    "clip_sources": {"MyClip": None},
    "clip_passthrough": 5,
    "latent_size_classes": [["x"]],
    "guiders": {"MyGuider": {"positiv": "x"}},
    "noise_seeds": {"MyNoise": 3},
    "sampler_nodes": {"MySampler": ["x"]},
    "sampler_noise_device": "MySde",
    "schedulers": {"MySched": 1.5},
    "sigmas_passthrough": {"A": "b"},
    "sigmas_resizers": [None],
    "show_passthrough": "ShowText",
    "text_passthrough": {"MyEnhancer": None},
    "output_widgets": {"MyMulti": "seed"},
    "value_passthrough": {"MyValue": 1},
    "switches": {"MySwitch": {"select": "x"}},
    "prompt_savers": {"MySave": 5},
    "inversions": {"MyInversion": "x"},
}


class Tables(unittest.TestCase):
    def test_a_field_for_every_table_with_its_content(self):
        self.assertEqual(TABLES, list(graphwalk._TABLE_SHAPES))
        self.assertEqual(len(TABLES), 26)
        for name in TABLES:
            table = getattr(graphwalk, name.upper())
            value = getattr(DEFAULT_RULES, name)
            self.assertEqual(set(value), set(table), name)
            if name in MAP_TABLES:
                self.assertEqual(dict(value), dict(table), name)

    def test_the_test_data_covers_every_table(self):
        self.assertEqual(set(NEW), set(TABLES))
        self.assertEqual(set(WRONG_FORM), set(TABLES))

    def test_the_defaults_cannot_be_changed(self):
        for name in SET_TABLES:
            self.assertIsInstance(getattr(DEFAULT_RULES, name), frozenset, name)
        for name in MAP_TABLES:
            with self.assertRaises(TypeError, msg=name):
                getattr(DEFAULT_RULES, name)["Added"] = None
        with self.assertRaises(dataclasses.FrozenInstanceError):
            DEFAULT_RULES.save_classes = {}
        with self.assertRaises(AttributeError):
            DEFAULT_RULES.sampler_classes.add("Added")

    def test_the_rules_are_copies_of_what_they_were_made_from(self):
        table = {"A": "images"}
        rules = dataclasses.replace(DEFAULT_RULES, save_classes=table)
        table["B"] = "images"
        self.assertEqual(dict(rules.save_classes), {"A": "images"})

    def test_the_defaults_as_data_are_valid_and_change_nothing(self):
        self.assertEqual(DEFAULT_RULES.extend(as_data(DEFAULT_RULES)), DEFAULT_RULES)
        self.assertEqual(DEFAULT_RULES.extend({}), DEFAULT_RULES)

    def test_entry_count_and_repr(self):
        self.assertEqual(
            DEFAULT_RULES.entry_count(), sum(len(getattr(DEFAULT_RULES, name)) for name in TABLES)
        )
        self.assertEqual(repr(DEFAULT_RULES), f"Rules(<{DEFAULT_RULES.entry_count()} entries>)")


class Extend(unittest.TestCase):
    def test_every_table_takes_a_new_class(self):
        for name, (data, expected) in NEW.items():
            with self.subTest(name):
                rules = DEFAULT_RULES.extend({name: data})
                value = getattr(rules, name)
                self.assertEqual(len(value), len(getattr(DEFAULT_RULES, name)) + 1)
                if name in SET_TABLES:
                    self.assertIn(expected, value)
                else:
                    (cls,) = data
                    self.assertEqual(value[cls], expected)
                self.assertEqual(
                    {n: getattr(rules, n) for n in TABLES if n != name},
                    {n: getattr(DEFAULT_RULES, n) for n in TABLES if n != name},
                )

    def test_all_tables_at_once_and_the_defaults_come_first(self):
        rules = DEFAULT_RULES.extend({name: data for name, (data, _) in NEW.items()})
        self.assertEqual(rules.entry_count(), DEFAULT_RULES.entry_count() + len(TABLES))
        self.assertEqual(list(rules.switches)[: len(DEFAULT_RULES.switches)], list(DEFAULT_RULES.switches))
        self.assertEqual(list(rules.switches)[-1], "MyIndexSwitch")

    def test_the_defaults_are_unchanged_after_extending(self):
        before = as_data(DEFAULT_RULES)
        DEFAULT_RULES.extend({name: data for name, (data, _) in NEW.items()})
        self.assertEqual(as_data(DEFAULT_RULES), before)

    def test_the_data_is_copied(self):
        data = {"save_classes": {"MySave": "pictures"}, "cond_blank": ["MyBlank"]}
        rules = DEFAULT_RULES.extend(data)
        data["save_classes"]["Other"] = "images"
        data["cond_blank"].append("Other")
        self.assertNotIn("Other", rules.save_classes)
        self.assertNotIn("Other", rules.cond_blank)

    def test_extending_again_builds_on_the_result(self):
        once = DEFAULT_RULES.extend({"save_classes": {"A": "images"}})
        twice = once.extend({"save_classes": {"B": "images"}, "cond_blank": ["C"]})
        self.assertEqual({"A", "B"} <= set(twice.save_classes), True)
        self.assertNotIn("B", once.save_classes)
        with self.assertRaises(RulesError):  # a class of the first extension is known now
            once.extend({"save_classes": {"A": "video"}})

    def test_the_same_entry_again_is_fine(self):
        data = {
            "save_classes": {"SaveImage": "images"},
            "cond_blank": ["ConditioningZeroOut"],
            "text_encoders": {"CLIPTextEncode": ["text"]},
            "guiders": {"BasicGuider": {"positive": "conditioning"}},
            "switches": {"ImpactSwitch": {"kind": "index", "select": "select", "prefixes": ["input"]}},
            "output_widgets": {"String Literal (Image Saver)": ["string"]},
            "noise_seeds": {"DisableNoise": None},
        }
        self.assertEqual(DEFAULT_RULES.extend(data), DEFAULT_RULES)

    def test_a_default_class_with_another_meaning_is_an_error(self):
        # no default text passthrough exists: the class the caller added first is the known one
        base = DEFAULT_RULES.extend({"text_passthrough": {"MyEnhancer": "prompt"}})
        cases = {
            "save_classes": {"SaveImage": "video"},
            "custom_samplers": {"SamplerCustom": "advanced"},
            "text_encoders": {"CLIPTextEncode": ["prompt"]},
            "model_loaders": {"UNETLoader": ["ckpt_name"]},
            "clip_sources": {"CLIPSetLastLayer": "layer"},
            "guiders": {"CFGGuider": {"positive": "positive"}},
            "noise_seeds": {"DisableNoise": "noise_seed"},
            "sampler_nodes": {"KSamplerSelect": "euler"},
            "schedulers": {"BasicScheduler": "basic"},
            "text_passthrough": {"MyEnhancer": "text"},
            "output_widgets": {"String Literal (Image Saver)": ["int"]},
            "value_passthrough": {"Any to String (Image Saver)": "text"},
            "switches": {"ComfySwitchNode": {"kind": "soft"}},
            "prompt_savers": {"Image Saver Simple": "pipe"},
        }
        for name, data in cases.items():
            with self.subTest(name):
                (cls,) = data
                with self.assertRaises(RulesError) as caught:
                    base.extend({name: data})
                (message,) = caught.exception.errors
                self.assertIn(f"{name}[{cls!r}]", message)
                self.assertIn("already", message)
        self.assertEqual(set(cases), set(MAP_TABLES))

    def test_every_wrong_form_is_an_error_naming_its_table(self):
        for name, value in WRONG_FORM.items():
            with self.subTest(name):
                with self.assertRaises(RulesError) as caught:
                    DEFAULT_RULES.extend({name: value})
                self.assertTrue(all(error.startswith(name) for error in caught.exception.errors))

    def test_the_form_of_each_entry(self):
        def bad(name, value):
            with self.assertRaises(RulesError) as caught:
                DEFAULT_RULES.extend({name: value})
            return "\n".join(caught.exception.errors)

        self.assertIn("'MyEncode'", bad("text_encoders", {"MyEncode": "text"}))  # a string is not a list of names
        self.assertIn("non-empty list", bad("model_loaders", {"MyLoader": []}))
        self.assertIn("name", bad("text_encoders", {"MyEncode": ["text", 3]}))
        self.assertIn("name", bad("text_passthrough", {"MyNode": ""}))
        self.assertIn("class name", bad("text_passthrough", {"": "prompt"}))
        self.assertIn("class name", bad("cond_blank", [""]))
        self.assertIn("class name", bad("cond_blank", [["x"]]))
        self.assertIn("object", bad("save_classes", ["SaveImage"]))
        self.assertIn("list of class names", bad("cond_blank", {"A": 1}))
        self.assertIn("one of 'custom', 'advanced'", bad("custom_samplers", {"MyNode": "simple"}))
        self.assertIn("unknown field 'positiv'", bad("guiders", {"MyGuider": {"positiv": "x"}}))
        self.assertIn("expected an object", bad("guiders", {"MyGuider": "positive"}))
        self.assertIn("name", bad("guiders", {"MyGuider": {"positive": 1}}))
        self.assertIn("list of names", bad("output_widgets", {"MyMulti": "seed"}))
        self.assertIn("name", bad("output_widgets", {"MyMulti": [1]}))
        self.assertIn("name", bad("noise_seeds", {"MyNoise": ""}))

    def test_a_switch_is_checked_by_its_kind(self):
        def bad(entry):
            with self.assertRaises(RulesError) as caught:
                DEFAULT_RULES.extend({"switches": {"MySwitch": entry}})
            return "\n".join(caught.exception.errors)

        self.assertIn("missing 'kind'", bad({"select": "x"}))
        self.assertIn("one of 'bool'", bad({"kind": "toggle"}))
        self.assertIn("needs 'select'", bad({"kind": "index", "prefixes": ["in"]}))
        self.assertIn("needs 'prefixes'", bad({"kind": "index", "select": "n"}))
        self.assertIn("needs 'input'", bad({"kind": "inversed", "select": "n"}))
        self.assertIn("does not use 'select'", bad({"kind": "bool", "select": "n"}))
        self.assertIn("does not use 'input'", bad({"kind": "index", "select": "n", "prefixes": ["a"], "input": "x"}))
        self.assertIn("unknown field 'kinds'", bad({"kinds": "bool"}))
        self.assertIn("whole number", bad({"kind": "inversed", "select": "n", "input": "i", "base": "1"}))
        self.assertIn("whole number", bad({"kind": "inversed", "select": "n", "input": "i", "base": True}))
        self.assertIn("list of names", bad({"kind": "index", "select": "n", "prefixes": "in"}))
        self.assertIn("expected an object", bad("bool"))
        for kind in ("bool", "soft", "first"):
            rules = DEFAULT_RULES.extend({"switches": {"Mine": {"kind": kind}}})
            self.assertEqual(rules.switches["Mine"], graphwalk.Switch(kind))
        rules = DEFAULT_RULES.extend(
            {"switches": {"Mine": {"kind": "inversed", "select": "n", "input": "i", "base": 1}}}
        )
        self.assertEqual(rules.switches["Mine"], graphwalk.Switch("inversed", select="n", input="i", base=1))

    def test_python_values_work_like_json_ones(self):
        rules = DEFAULT_RULES.extend(
            {
                "cond_blank": {"A"},
                "text_encoders": {"E": ("text",)},
                "guiders": {"G": graphwalk.Guider("p", "n", "c")},
                "switches": {"S": graphwalk.Switch("index", select="n", prefixes=("a",))},
            }
        )
        self.assertIn("A", rules.cond_blank)
        self.assertEqual(rules.text_encoders["E"], ("text",))
        self.assertEqual(rules.guiders["G"], graphwalk.Guider("p", "n", "c"))
        self.assertEqual(rules.switches["S"], graphwalk.Switch("index", select="n", prefixes=("a",)))

    def test_an_unknown_table_is_an_error_with_a_hint_for_a_typo(self):
        with self.assertRaises(RulesError) as caught:
            DEFAULT_RULES.extend({"text_passtrough": {"MyNode": "prompt"}})
        (message,) = caught.exception.errors
        self.assertIn("unknown table 'text_passtrough'", message)
        self.assertIn("did you mean 'text_passthrough'?", message)
        self.assertNotIn("known:", message)
        with self.assertRaises(RulesError) as caught:
            DEFAULT_RULES.extend({"zzz": 1})
        self.assertNotIn("did you mean", caught.exception.errors[0])
        self.assertIn("known: sampler_classes, ", caught.exception.errors[0])

    def test_data_that_is_no_object_is_an_error(self):
        for data in (None, [], ["save_classes"], "text", 3):
            with self.subTest(data=data):
                with self.assertRaises(RulesError) as caught:
                    DEFAULT_RULES.extend(data)
                self.assertIn("expected an object", caught.exception.errors[0])

    def test_all_errors_come_at_once_and_nothing_applies(self):
        data = {
            "save_classes": {"SaveImage": "video", "Fine": "images", "Bad": 1},
            "cond_blank": "ConditioningZeroOut",
            "text_passtrough": {},
            "switches": {"S": {"kind": "index"}},
        }
        with self.assertRaises(RulesError) as caught:
            DEFAULT_RULES.extend(data)
        errors = caught.exception.errors
        self.assertEqual(len(errors), 5, errors)
        for part in ("save_classes['SaveImage']", "save_classes['Bad']", "cond_blank", "text_passtrough",
                     "switches['S']"):
            self.assertTrue(any(part in error for error in errors), part)
        text = str(caught.exception)
        self.assertTrue(text.startswith("invalid rules (5 errors)"))
        self.assertEqual(text.count("\n  - "), 5)
        self.assertNotIn("Fine", DEFAULT_RULES.save_classes)

    def test_rules_error_reports_its_source_and_is_a_value_error(self):
        error = RulesError(["one"], "/some/rules.json")
        self.assertIsInstance(error, ValueError)
        self.assertEqual(error.source, "/some/rules.json")
        self.assertEqual(str(error), "invalid rules in /some/rules.json (1 error)\n  - one")


class OneMeaningPerClass(unittest.TestCase):
    """A class that has a meaning in one table (or in the code) cannot be added to another: adding is not overriding."""

    def error_of(self, data):
        with self.assertRaises(RulesError) as caught:
            DEFAULT_RULES.extend(data)
        return "\n".join(caught.exception.errors)

    def test_a_class_of_another_table_is_an_error_naming_that_table(self):
        cases = [
            ({"save_classes": {"PreviewImage": "images"}}, "save_classes['PreviewImage']", "preview_classes"),
            ({"value_passthrough": {"Input Parameters (Image Saver)": "seed"}}, "value_passthrough", "output_widgets"),
            ({"sigmas_resizers": ["BasicScheduler"]}, "sigmas_resizers['BasicScheduler']", "schedulers"),
            ({"cond_blank": ["ConditioningSetArea"]}, "cond_blank['ConditioningSetArea']", "cond_passthrough"),
            ({"text_encoders": {"KSamplerSelect": ["text"]}}, "text_encoders['KSamplerSelect']", "sampler_nodes"),
            ({"sampler_noise_device": ["SamplerEulerAncestral"]}, "sampler_noise_device", "sampler_nodes"),
            ({"sigmas_resizers": ["FlipSigmas"]}, "sigmas_resizers['FlipSigmas']", "sigmas_passthrough"),
            ({"switches": {"CLIPTextEncode": {"kind": "bool"}}}, "switches['CLIPTextEncode']", "text_encoders"),
            ({"sampler_classes": ["SaveImage"]}, "sampler_classes['SaveImage']", "save_classes"),
        ]
        for data, where, other in cases:
            with self.subTest(data=data):
                message = self.error_of(data)
                self.assertIn(where, message)
                self.assertIn("already used in", message)
                self.assertIn(other, message)

    def test_a_class_the_code_treats_by_name_is_an_error_in_every_table(self):
        self.assertGreaterEqual(len(graphwalk.BUILT_IN_CLASSES), 13)
        for cls in sorted(graphwalk.BUILT_IN_CLASSES):
            for table, entry in (("model_loaders", {cls: ["lora_name"]}), ("cond_blank", [cls]),
                                 ("text_passthrough", {cls: "string"})):
                with self.subTest(cls=cls, table=table):
                    if cls in getattr(DEFAULT_RULES, table):
                        continue  # already there by default: listing it again is fine
                    message = self.error_of({table: entry})
                    self.assertIn(f"{table}[{cls!r}]", message)
                    self.assertIn("the code of graphwalk", message)

    def test_a_default_class_cannot_be_given_another_meaning(self):
        for data in (
            {"model_loaders": {"LoraLoader": ["lora_name"]}},
            {"save_classes": {"PreviewImage": "images"}},
            {"value_passthrough": {"Input Parameters (Image Saver)": "seed"}},
            {"sigmas_resizers": ["BasicScheduler"]},
            {"cond_blank": ["ConditioningSetArea"]},
        ):
            with self.subTest(data=data):
                self.error_of(data)

    def test_the_same_class_in_its_own_tables_again_is_fine(self):
        # a class that is in two tables by default (a loader that is also a multi-output node)
        both = [t for t in MAP_TABLES + SET_TABLES
                if "Checkpoint Loader with Name (Image Saver)" in getattr(DEFAULT_RULES, t)]
        self.assertGreaterEqual(len(both), 2)
        data = {t: ({"Checkpoint Loader with Name (Image Saver)": getattr(DEFAULT_RULES, t)[
            "Checkpoint Loader with Name (Image Saver)"]} if t in MAP_TABLES else
            ["Checkpoint Loader with Name (Image Saver)"]) for t in both}
        data = {t: ({k: _entry_data(v) for k, v in d.items()} if isinstance(d, dict) else d) for t, d in data.items()}
        self.assertEqual(DEFAULT_RULES.extend(data), DEFAULT_RULES)
        # and the built-in classes that are in a table by default (the LoRA loaders in clip_passthrough)
        self.assertEqual(DEFAULT_RULES.extend({"clip_passthrough": ["LoraLoader"]}), DEFAULT_RULES)

    def test_a_new_class_may_be_in_several_tables_when_they_come_together(self):
        rules = DEFAULT_RULES.extend({
            "sigmas_passthrough": ["MyCut"], "sigmas_resizers": ["MyCut"],
            "sampler_nodes": {"MySde": "my_sde"}, "sampler_noise_device": ["MySde"],
            "text_encoders": {"MyBoth": ["text"]}, "cond_blank": ["MyBoth"],
        })
        self.assertIn("MyCut", rules.sigmas_resizers)
        self.assertIn("MyBoth", rules.cond_blank)

    def test_a_class_added_before_counts_as_known(self):
        once = DEFAULT_RULES.extend({"sigmas_passthrough": ["MyCut"]})
        with self.assertRaises(RulesError) as caught:
            once.extend({"sigmas_resizers": ["MyCut"]})
        self.assertIn("sigmas_passthrough", caught.exception.errors[0])
        self.assertEqual(once.extend({"sigmas_passthrough": ["MyCut"]}), once)

    def test_the_list_of_built_in_classes_matches_the_source(self):
        source = (Path(graphwalk.__file__)).read_text(encoding="utf-8")
        found = set(re.findall(r'\b(?:cls|class_type) == "([^"]+)"', source))
        for group in re.findall(r'\b(?:cls|class_type) in \(([^)]*)\)', source):
            found |= set(re.findall(r'"([^"]+)"', group))
        self.assertTrue(found, "the pattern finds nothing")
        self.assertEqual(found - graphwalk.BUILT_IN_CLASSES, set())
        for constant in ("LM_LOADER", "LM_TEXT_LOADER", "LM_STACKER", "RESOLUTION_SELECTOR", "CR_ASPECT_RATIO", "MATH_EXPRESSION"):
            self.assertIn(getattr(graphwalk, constant), graphwalk.BUILT_IN_CLASSES)

    def test_rules_with_nodes_of_your_own_load(self):
        data = {"text_passthrough": {"MyPrompter": "prompt"}, "save_classes": {"MySaver": "images"}}
        rules = DEFAULT_RULES.extend(data)
        self.assertEqual(rules.text_passthrough["MyPrompter"], "prompt")
        self.assertEqual(rules.save_classes["MySaver"], "images")


class Robustness(unittest.TestCase):
    def deep(self, depth=200000):
        value = "x"
        for _ in range(depth):
            value = [value]
        return value

    def test_very_deep_data_is_a_rules_error(self):
        for data in ({"cond_blank": [self.deep()]}, {"text_passthrough": {"A": self.deep()}},
                     {"switches": {"A": {"kind": self.deep()}}}, {"text_encoders": {"A": [self.deep()]}}):
            with self.subTest(table=next(iter(data))):
                with self.assertRaises(RulesError):
                    DEFAULT_RULES.extend(data)

    def test_very_deep_json_is_a_rules_error(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        for name, text in (("a.json", "[" * 200000), ("b.json", '{"cond_blank": ' + "[" * 200000)):
            path = Path(folder.name) / name
            path.write_text(text, encoding="utf-8")
            with self.assertRaises(RulesError):
                load_rules(path)

    def test_messages_stay_short_whatever_the_data(self):
        long_name = "N" * 5000
        with self.assertRaises(RulesError) as caught:
            DEFAULT_RULES.extend({"text_passthrough": {long_name: 3}, "cond_blank": [long_name, 7],
                                  long_name: 1, "save_classes": {"SaveImage": long_name}})
        for error in caught.exception.errors:
            self.assertLess(len(error), 600, error[:100])

    def test_the_summary_lists_the_first_errors_and_counts_the_rest(self):
        errors = [f"cond_blank: {n} is wrong" + "!" * 500 for n in range(25)]
        error = RulesError(errors, "/some/rules.json")
        self.assertEqual(str(error).count("\n  - "), 25)
        summary = error.summary()
        self.assertTrue(summary.startswith("invalid rules in /some/rules.json (25 errors)"))
        self.assertEqual(summary.count("\n  - "), 11)
        self.assertTrue(summary.endswith("… and 15 more"))
        self.assertLess(max(len(line) for line in summary.splitlines()), 210)
        self.assertEqual(RulesError(["one"]).summary(), str(RulesError(["one"])))

    def test_rules_are_hashable_and_equal_rules_hash_alike(self):
        self.assertIsInstance(hash(DEFAULT_RULES), int)
        data = {name: data for name, (data, _) in NEW.items()}
        one, two = DEFAULT_RULES.extend(data), DEFAULT_RULES.extend(data)
        self.assertEqual((one, hash(one)), (two, hash(two)))
        self.assertNotEqual(one, DEFAULT_RULES)
        self.assertEqual(len({DEFAULT_RULES, one, two}), 2)

    def test_the_constructor_rejects_the_wrong_kind_of_table(self):
        values = {name: getattr(DEFAULT_RULES, name) for name in TABLES}
        for name in SET_TABLES:
            for bad in ("ConditioningZeroOut", None, 3, {"A": "b"}):
                with self.subTest(table=name, value=bad), self.assertRaises(TypeError) as caught:
                    Rules(**{**values, name: bad})
                self.assertIn(name, str(caught.exception))
        for name in MAP_TABLES:
            for bad in ("text", None, ["A"], {"A"}):
                with self.subTest(table=name, value=bad), self.assertRaises(TypeError):
                    Rules(**{**values, name: bad})
        self.assertEqual(Rules(**values), DEFAULT_RULES)

    def test_a_rule_that_names_nothing_is_an_error(self):
        for data in ({"output_widgets": {"X": [None]}}, {"output_widgets": {"X": [None, None]}},
                     {"guiders": {"X": {}}}, {"guiders": {"X": {"positive": None, "cfg": None}}}):
            with self.subTest(data=data), self.assertRaises(RulesError) as caught:
                DEFAULT_RULES.extend(data)
            self.assertIn("X", caught.exception.errors[0])
        DEFAULT_RULES.extend({"output_widgets": {"X": [None, "w"]}, "guiders": {"G": {"cfg": "c"}}})


class LoadRules(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)

    def file(self, text, name="rules.json", mode="w", **kwargs):
        path = self.folder / name
        if mode == "wb":
            path.write_bytes(text)
        else:
            path.write_text(text, encoding="utf-8", **kwargs)
        return path

    def test_a_valid_file_extends_the_defaults(self):
        path = self.file('{"text_passthrough": {"MyEnhancer": "prompt"}, "save_classes": {"MySave": "images"}}')
        rules = load_rules(path)
        self.assertEqual(rules.text_passthrough["MyEnhancer"], "prompt")
        self.assertEqual(rules.save_classes["MySave"], "images")
        self.assertEqual(rules.entry_count(), DEFAULT_RULES.entry_count() + 2)
        self.assertEqual(load_rules(str(path)), rules)

    def test_an_empty_object_gives_the_defaults(self):
        self.assertEqual(load_rules(self.file("{}")), DEFAULT_RULES)

    def test_a_utf8_bom_is_accepted(self):
        path = self.file(b'\xef\xbb\xbf{"cond_blank": ["MyBlank"]}', mode="wb")
        self.assertIn("MyBlank", load_rules(path).cond_blank)

    def test_a_missing_file_raises_os_error(self):
        with self.assertRaises(OSError):
            load_rules(self.folder / "nothing.json")
        with self.assertRaises(OSError):
            load_rules(self.folder)  # a folder

    def test_a_file_that_is_no_json(self):
        path = self.file('{"cond_blank": [}')
        with self.assertRaises(RulesError) as caught:
            load_rules(path)
        self.assertIn("not valid JSON", caught.exception.errors[0])
        self.assertEqual(caught.exception.source, str(path))
        self.assertIn(str(path), str(caught.exception))
        with self.assertRaises(RulesError):
            load_rules(self.file("", name="empty.json"))

    def test_a_file_that_is_no_utf8(self):
        with self.assertRaises(RulesError) as caught:
            load_rules(self.file(b'{"cond_blank": ["\xff"]}', mode="wb"))
        self.assertIn("UTF-8", caught.exception.errors[0])

    def test_a_file_that_is_no_object(self):
        for text in ("[]", '"text"', "null", "3"):
            with self.subTest(text):
                with self.assertRaises(RulesError) as caught:
                    load_rules(self.file(text))
                self.assertIn("expected an object", caught.exception.errors[0])

    def test_a_key_twice_in_one_object_is_an_error(self):
        path = self.file('{"cond_blank": ["A"], "cond_blank": ["B"], "save_classes": {"X": "images", "X": "video"}}')
        with self.assertRaises(RulesError) as caught:
            load_rules(path)
        errors = caught.exception.errors
        self.assertEqual(len(errors), 2)
        self.assertTrue(any("'cond_blank' appears twice" in error for error in errors))
        self.assertTrue(any("'X' appears twice" in error for error in errors))

    def test_content_errors_come_with_the_file_and_all_at_once(self):
        path = self.file('{"text_passtrough": {}, "save_classes": {"SaveImage": "video"}, "cond_blank": 1}')
        with self.assertRaises(RulesError) as caught:
            load_rules(path)
        self.assertEqual(len(caught.exception.errors), 3)
        self.assertEqual(caught.exception.source, str(path))
