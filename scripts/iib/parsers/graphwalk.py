#!/usr/bin/env python3
"""
ComfyUI Graph-Walk core: generation parameters from a ComfyUI ``prompt`` graph.

Finds the sampler a picture was made by (from the output node back through decode
and upscale to the first pass, see ``_find_output_sampler``), walks the ComfyUI API
``prompt`` graph backwards from it, resolving the real values through Reroute /
LoRA-loader / conditioning / switch chains, and formats them as an A1111-style
``parameters`` string. KSampler-like samplers and SamplerCustom(Advanced) are read.

Standard library only, no IIB or PIL: the caller reads the ``prompt`` chunk from
the image and passes the parsed dict. The IIB adapter is a thin layer around this
module. Public interface:

- ``extract_from_prompt(prompt: dict, rules: Rules | None = None) -> dict | None``
- ``format_a1111(info: dict, resources: dict | None = None) -> str``
- ``DEFAULT_RULES``, ``Rules.extend(data)``, ``load_rules(path)``, ``RulesError``: the node classes
  the walk knows as data. The defaults are in this file; the caller can add classes of its own
  (see "Rules as data" below).

Command line (debugging, bug reports)::

    python3 graphwalk.py <image.png | prompt.json> [--trace] [--rules FILE]

prints the A1111 result, or with ``--trace`` the path taken for every field; ``--rules`` adds the
classes of a JSON rules file.

How it is built: one walker (``Walker``) follows an edge ``[node_id, slot]``
backwards through the nodes that merely pass a signal on, and stops at the first
node that really is the source. What "passes a signal on" means is decided per
signal type (CONDITIONING, MODEL, CLIP, LATENT, STRING, scalar, IMAGE and the custom
sampler's GUIDER, SAMPLER, SIGMAS, NOISE) by ``Walker._next_*`` and the rule tables
below (read from a ``Rules`` object, ``Walker.rules``). Consumers (``cond_text``, ``text``, ``scalar``, ``model_name``, ``loras``,
``clip_skip``, ``latent_size``) read the source node they arrive at. The walker does not know the
sampler: any edge can be resolved.

Principle: better empty than wrong. Where a rule is not known, the value stays
unresolved instead of being guessed.

The node classes the walk knows are the tables below (``DEFAULT_RULES``).

SPDX-License-Identifier: MIT
Copyright (c) 2026 knox
"""

import dataclasses
import difflib
import json
import math
import re
import reprlib
import struct
import sys
import zlib
from collections.abc import Mapping
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import PurePosixPath
from types import MappingProxyType
from typing import NamedTuple

__version__ = "2.2.0"

__all__ = [
    "extract_from_prompt",
    "format_a1111",
    "a1111_prompt_text",
    "a1111_params",
    "lora_entries",
    "model_basename",
    "trace_from_prompt",
    "image_saver_resources",
    "Rules",
    "DEFAULT_RULES",
    "RulesError",
    "load_rules",
]

# ---------------------------------------------------------------------------
# Signal types
# ---------------------------------------------------------------------------

COND = "CONDITIONING"
MODEL = "MODEL"
CLIP = "CLIP"  # the clip input of the first text encoder, back to the CLIPSetLastLayer that set its layer
LATENT = "LATENT"
TEXT = "STRING"
SCALAR = "SCALAR"  # seed, steps, cfg, names, flags, sizes: a literal widget value
LORA_STACK = "LORA_STACK"  # LoraManager's stack of LoRAs, passed from Stacker to Stacker
IMAGE = "IMAGE"  # a picture on its way back from an output node through the decode to the first latent
# The inputs of the custom samplers (SamplerCustom, SamplerCustomAdvanced), each a node of its own.
GUIDER = "GUIDER"
SAMPLER = "SAMPLER"
SIGMAS = "SIGMAS"
NOISE = "NOISE"

# ---------------------------------------------------------------------------
# Rule tables: which node classes do what
# ---------------------------------------------------------------------------

# KSampler-like samplers: ``model``, ``positive``, ``negative``, ``latent_image``, a seed and
# ``steps`` as widgets. Known classes; any other node with that signature counts as well
# (see ``_sampler_kind``).
SAMPLER_CLASSES = {
    "KSampler",
    "KSamplerAdvanced",
    # efficiency-nodes
    "KSampler (Efficient)",
    "KSamplerAdvanced (Efficient)",
    "Tiled KSampler",
    "BNK_Unsampler",
}
# Samplers whose guider, sampler, sigmas and noise are nodes of their own.
CUSTOM_SAMPLERS = {"SamplerCustom": "custom", "SamplerCustomAdvanced": "advanced"}
# The signatures (all of these inputs, plus a seed and ``steps`` for the KSampler kind).
SAMPLER_SIGNATURE = frozenset({"model", "positive", "negative", "latent_image", "steps"})
CUSTOM_SIGNATURE = frozenset({"model", "positive", "negative", "sampler", "sigmas", "latent_image", "noise_seed"})
ADVANCED_SIGNATURE = frozenset({"noise", "guider", "sampler", "sigmas", "latent_image"})

# --- Output nodes (where the search for the sampler starts) ----------------

# Nodes that save pictures: class -> the input that takes them. Any other node with an
# ``images`` input that nothing else uses is an output node as well (a video combiner, say).
SAVE_CLASSES = {
    # core
    "SaveImage": "images",
    "SaveImageAdvanced": "images",
    "SaveAnimatedWEBP": "images",
    "SaveAnimatedPNG": "images",
    "SaveWEBM": "images",
    "SaveVideo": "video",
    # ComfyUI-Image-Saver
    "Image Saver": "images",
    "Image Saver Simple": "images",
    "Image Saver (From Pipe)": "images",
    # ComfyUI-Lora-Manager, comfyui-kjnodes, ComfyUI-Easy-Use
    "Save Image (LoraManager)": "images",
    "SaveImageKJ": "images",
    "SaveImageWithAlpha": "images",
    "easy imageSave": "images",
}
# Nodes that only show pictures. IIB indexes saved images, so these are used only when
# no save node leads to a sampler.
PREVIEW_CLASSES = {
    "PreviewImage",
    "PreviewAnimation",  # comfyui-kjnodes
    "PreviewBridge",  # Impact Pack
    "ImageSender",  # Impact Pack
    "SaveImageWebsocket",  # saves nothing
}
# Save nodes that hold the prompt texts (ComfyUI-Image-Saver). Where the way back from the sampler's
# conditioning ends in something unknown, these texts are read instead, see ``Walker.saver_text``.
# Class -> None where the node has the inputs ``positive`` and ``negative`` itself, else the name of
# its input that is wired to a node of this table that has them (``Image Saver Simple`` takes its
# prompts from the ``metadata`` of an ``Image Saver Metadata``). ``Image Saver (From Pipe)`` is not
# here: its pipe can be edited on the way (``Edit Image Saver Pipe``), the texts are not at one node.
PROMPT_SAVERS = {
    "Image Saver": None,
    "Image Saver Simple": "metadata",
    "Image Saver Metadata": None,
}
# Inversions: a sampler of these classes, or a custom sampler whose sigmas pass through one of these
# nodes (FlipSigmas), turns a picture back into noise. It is never the first pass of a generation:
# the search for the first pass stops there and takes the sampler after it.
INVERSIONS = {
    "BNK_Unsampler",
    "FlipSigmas",
}
# Inputs a node on the picture's way back takes its picture (or latent) from; the first
# one that is connected is followed. VAEDecode(Tiled) takes ``samples``, VAEEncode
# ``pixels``, upscalers ``image``, CreateVideo ``images``, GetVideoComponents ``video``.
IMAGE_INPUTS = ("images", "image", "pixels", "video")

# --- CONDITIONING ----------------------------------------------------------

# Nodes that pass the ``conditioning`` input on unchanged (no text of their own).
# Unknown nodes with a ``conditioning`` input are followed as well (marked
# "generic" in the trace), this list is the known part.
COND_PASSTHROUGH = {
    "ConditioningSetTimestepRange",
    "ConditioningSetArea",
    "ConditioningSetAreaPercentage",
    "ConditioningSetAreaStrength",
    "ConditioningSetMask",
    "unCLIPConditioning",
    # Flux: FluxGuidance only stores a ``guidance`` value, which is not extracted
    "FluxGuidance",
    "FluxKontextMultiReferenceLatentMethod",
    "ReferenceLatent",
}

# Text encoders (the end of the conditioning chain): class -> the inputs holding the
# prompt, in the order they are read. Equal texts count once, different ones are
# joined with a line break (SDXL's global and local prompt, Flux's CLIP-L and T5 prompt).
_LEGACY_TEXT_KEYS = ("text_g", "text_l", "text")  # smZ, BNK: read as before
TEXT_ENCODERS = {
    "CLIPTextEncode": ("text",),
    "CLIPTextEncodeSDXL": ("text_g", "text_l"),
    "CLIPTextEncodeSDXLRefiner": ("text",),
    "smZ CLIPTextEncode": _LEGACY_TEXT_KEYS,
    "BNK_CLIPTextEncodeAdvanced": _LEGACY_TEXT_KEYS,
    "CLIPTextEncodeFlux": ("clip_l", "t5xxl"),
    "CLIPTextEncodeSD3": ("clip_l", "clip_g", "t5xxl"),
    "CLIPTextEncodeHiDream": ("clip_l", "clip_g", "t5xxl", "llama"),
    "CLIPTextEncodeHunyuanDiT": ("bert", "mt5xl"),
    "CLIPTextEncodeKandinsky5": ("clip_l", "qwen25_7b"),
    "CLIPTextEncodeLumina2": ("user_prompt",),
    "CLIPTextEncodePixArtAlpha": ("text",),
    # Impact Pack: encodes its ``populated_text`` (the wildcards already expanded), as the
    # ImpactWildcardProcessor outputs it; the node also applies the <lora:…> tags in it to
    # its model and clip, which is not read
    "ImpactWildcardEncode": ("populated_text",),
    "TextEncodeHunyuanVideo_ImageToVideo": ("prompt",),
    "TextEncodeQwenImageEdit": ("prompt",),
    "TextEncodeQwenImageEditPlus": ("prompt",),
}

# Nodes that merge several conditioning inputs into one: the texts of all of them.
COND_COMBINE = {
    "ConditioningCombine",
    "ConditioningConcat",
    "ConditioningAverage",
}
COND_COMBINE_KEYS = ("conditioning_1", "conditioning_2", "conditioning_to", "conditioning_from")

# Conditioning sources without text, whatever feeds them: ConditioningZeroOut
# blanks the conditioning.
COND_BLANK = {"ConditioningZeroOut"}

# Generic rule, no class list: a node with both a ``positive`` and a ``negative``
# input (ControlNetApplyAdvanced / SD3, InstructPix2PixConditioning,
# WanImageToVideo, SD_4XUpscale_Conditioning, …) passes output slot 0 from
# ``positive`` and output slot 1 from ``negative``; later slots are not conditioning.
POS_NEG_SLOTS = ("positive", "negative")

# --- MODEL -----------------------------------------------------------------

# Loader classes that end the model chain: class -> widgets holding the file name.
MODEL_LOADERS = {
    "CheckpointLoaderSimple": ("ckpt_name",),
    "CheckpointLoader": ("ckpt_name",),
    "unCLIPCheckpointLoader": ("ckpt_name",),
    "ImageOnlyCheckpointLoader": ("ckpt_name",),
    "Checkpoint Loader": ("ckpt_name",),
    "CheckpointLoaderNF4": ("ckpt_name",),
    "Checkpoint Loader (LoraManager)": ("ckpt_name",),
    "Random Checkpoint Loader (LoraManager)": ("ckpt_name",),
    "CheckpointLoaderSimpleMultiGPU": ("ckpt_name",),
    "Checkpoint Loader with Name (Image Saver)": ("ckpt_name",),
    "UNETLoader": ("unet_name",),
    "UNet loader with Name (Image Saver)": ("unet_name",),
    "UnetLoaderGGUF": ("unet_name",),
    "UnetLoaderGGUFAdvanced": ("unet_name",),
    "Unet Loader (LoraManager)": ("unet_name",),
    "Random Unet Loader (LoraManager)": ("unet_name",),
    "UNETLoaderMultiGPU": ("unet_name",),
    "UnetLoaderGGUFMultiGPU": ("unet_name",),
}
# A node of an unknown class at the end of the model chain (no ``model`` input at
# all, so it must create the model) is read through these widgets. Not
# ``model_name``: upscale models, detectors and many others use it.
MODEL_SOURCE_WIDGETS = ("ckpt_name", "unet_name")

# --- CLIP ------------------------------------------------------------------

# Nodes that set the last CLIP layer (clip skip): class -> the widget holding it. The first
# one on the way back from a text encoder counts, the walk ends there. The widget is -clip skip.
CLIP_SOURCES = {
    "CLIPSetLastLayer": "stop_at_clip_layer",
}
# Nodes that pass the ``clip`` input on to their CLIP output (the LoRA loaders). Unknown
# nodes with a ``clip`` input are followed as well (marked "generic" in the trace), this
# list is the known part. A loader that creates the CLIP model ends the walk without a value.
CLIP_PASSTHROUGH = {
    "LoraLoader",
    "Power Lora Loader (rgthree)",
    "Lora Loader Stack (rgthree)",
    "Lora Loader (LoraManager)",
    "LoRA Text Loader (LoraManager)",
}

# --- LATENT ----------------------------------------------------------------

# Empty-latent nodes: where a generation starts, and the source of width/height. Any
# other node named ``Empty…Latent…`` with ``width`` and ``height`` inputs counts as a
# size source as well (see ``_is_size_source``); these are the known ones.
LATENT_SIZE_CLASSES = {
    "EmptyLatentImage",
    "EmptySD3LatentImage",
    "EmptyHunyuanLatentVideo",
    "EmptyHunyuanVideo15Latent",
    "EmptyHunyuanImageLatent",
    "EmptyFlux2LatentImage",
    "EmptyQwenImageLayeredLatentImage",
    "EmptyChromaRadianceLatentImage",
    "EmptyHiDreamO1LatentImage",
    "EmptyLTXVLatentVideo",
    "EmptyMochiLatentVideo",
    "EmptyCosmosLatentVideo",
    "EmptyARVideoLatent",
    "EmptyMiniMaxH3LatentAV",
}
# Inputs a latent-to-latent node (upscale, VAE round-trips, samplers, …) takes its
# latent from; the first one that is connected is followed.
LATENT_INPUTS = ("latent", "latent_image", "samples", "LATENT")

# ComfyUI's ResolutionSelector (comfy_extras/nodes_resolution.py) has no width and height widgets: it
# computes them, output 0 and 1, from ``aspect_ratio`` (a label from this table), ``megapixels`` and
# ``multiple``. The walker does the same sum (``Walker._resolution_of``); a label that is not here
# leaves the size unresolved.
RESOLUTION_SELECTOR = "ResolutionSelector"
RESOLUTION_ASPECT_RATIOS = {
    "1:1 (Square)": (1, 1),
    "2:3 (Portrait Photo)": (2, 3),
    "3:2 (Photo)": (3, 2),
    "3:4 (Portrait Standard)": (3, 4),
    "4:3 (Standard)": (4, 3),
    "9:16 (Portrait Widescreen)": (9, 16),
    "16:9 (Widescreen)": (16, 9),
    "21:9 (Ultrawide)": (21, 9),
}

# Comfyroll's "CR Aspect Ratio" (nodes/nodes_aspect_ratio.py) has no width and height of its own: it
# calculates them, output 0 and 1, from ``aspect_ratio``. The ``custom`` label takes the ``width`` and
# ``height`` widgets, any other label carries a size at its end ("SDXL - 3:4 portrait 896x1152");
# ``swap_dimensions`` then swaps the sides and ``prescale_factor`` scales them with ``int``. Output 5
# is an empty latent. The walker does the same sum (``Walker._cr_aspect_size``); a label that is
# neither ``custom`` nor carrying a size leaves the size unresolved.
CR_ASPECT_RATIO = "CR Aspect Ratio"

# ComfyUI's ComfyMathExpression (comfy_extras/nodes_math.py) evaluates an expression and outputs it:
# output 0 the float, output 1 the int, output 2 the bool. The walker evaluates only a simple
# comparison (``<operand> <comparison> <operand>`` with a letter variable or a number on each side,
# variables from the ``values.<name>`` inputs); anything else leaves every slot empty.
MATH_EXPRESSION = "ComfyMathExpression"
MATH_EXPRESSION_PATTERN = re.compile(
    r"^\s*(?P<left>[a-z]|-?(?:\d+(?:\.\d+)?|\.\d+))\s*(?P<op>==|!=|<=|>=|<|>)\s*(?P<right>[a-z]|-?(?:\d+(?:\.\d+)?|\.\d+))\s*$"
)

# A "W×H" / "WxH" size inside a label, e.g. "Portrait 2:3 · 1152×1728 · 1.9 MP".
SIZE_IN_LABEL = re.compile(r"(\d+)\s*[×x]\s*(\d+)")

# --- Inputs of the custom samplers ---------------------------------------------


class Guider(NamedTuple):
    """The inputs of a guider node that hold the positive and negative conditioning and the CFG."""

    positive: str | None
    negative: str | None = None
    cfg: str | None = None


# Guiders (SamplerCustomAdvanced's ``guider``); the model is always the ``model`` input.
# Anything that is not here is not read. DualCFGGuider has two CFG scales and a second
# conditioning with no counterpart in an A1111 line: only ``cond1`` and ``negative`` are read.
GUIDERS = {
    "CFGGuider": Guider("positive", "negative", "cfg"),
    "BasicGuider": Guider("conditioning"),  # no negative prompt, no CFG
    "DualCFGGuider": Guider("cond1", "negative"),
    "DualModelGuider": Guider("positive", "negative", "cfg"),
    "PerpNegGuider": Guider("positive", "negative", "cfg"),
    "LTXVDualCFGGuider": Guider("positive", "negative", "video_cfg"),
    "ScheduledCFGGuidance": Guider("positive", "negative", "cfg"),  # comfyui-kjnodes
}

# Noise nodes (``noise``): class -> the widget holding the seed (None: no noise, no seed).
NOISE_SEEDS = {
    "RandomNoise": "noise_seed",
    "DisableNoise": None,
}

# Sampler nodes (``sampler``): class -> the sampler name, None where the node has a
# ``sampler_name`` widget. The SDE samplers add ``_gpu`` unless their ``noise_device`` is
# ``cpu``, as the nodes do themselves.
SAMPLER_NODES = {
    "KSamplerSelect": None,
    "SamplerEulerAncestral": "euler_ancestral",
    "SamplerEulerAncestralCFGPP": "euler_ancestral_cfg_pp",
    "SamplerDPMPP_2S_Ancestral": "dpmpp_2s_ancestral",
    "SamplerLMS": "lms",
    "SamplerDPMAdaptative": "dpm_adaptive",
    "SamplerER_SDE": "er_sde",
    "SamplerDPMPP_3M_SDE": "dpmpp_3m_sde",
    "SamplerDPMPP_2M_SDE": "dpmpp_2m_sde",
    "SamplerDPMPP_SDE": "dpmpp_sde",
}
SAMPLER_NOISE_DEVICE = {"SamplerDPMPP_3M_SDE", "SamplerDPMPP_2M_SDE", "SamplerDPMPP_SDE"}

# Scheduler nodes (``sigmas``): class -> the name shown as the scheduler, None where the
# node has a ``scheduler`` widget. The names are those of ComfyUI's own schedulers where
# there is one (``karras``, ``exponential``, ``beta``; A1111 has the same), else the
# node's short name. All of them have a ``steps`` input.
SCHEDULERS = {
    "BasicScheduler": None,
    "KarrasScheduler": "karras",
    "ExponentialScheduler": "exponential",
    "PolyexponentialScheduler": "polyexponential",
    "LaplaceScheduler": "laplace",
    "BetaSamplingScheduler": "beta",
    "VPScheduler": "vp",
    "SDTurboScheduler": "sd_turbo",
    "AlignYourStepsScheduler": "align_your_steps",
    "GITSScheduler": "gits",
    "OptimalStepsScheduler": "optimal_steps",
    "Flux2Scheduler": "flux2",
    "LTXVScheduler": "ltxv",
    "Ideogram4Scheduler": "ideogram4",
}
# Nodes that take sigmas and give sigmas: the scheduler behind them is the source.
SIGMAS_PASSTHROUGH = {
    "FlipSigmas",
    "SetFirstSigma",
    "SplitSigmas",
    "SplitSigmasDenoise",
    "ExtendIntermediateSigmas",
}
# ... but these change the number of steps: the steps of the scheduler would be wrong.
SIGMAS_RESIZERS = {"SplitSigmas", "SplitSigmasDenoise", "ExtendIntermediateSigmas"}

# --- STRING / scalar -------------------------------------------------------

# Display / debug nodes that echo an upstream value into a cached widget and pass
# it through unchanged. The edge is followed first: what the source holds is what
# was executed. The cached widget is a leftover of an earlier run (it goes stale
# when the source is edited) and is read only when the source cannot be resolved.
SHOW_PASSTHROUGH = {
    "easy showAnything",
    "ShowText|pysssss",
    "ShowText",
    "Display Any (rgthree)",
    "DisplayAny",
    "PreviewAny",
    "Display Int (rgthree)",
    "Display Float (rgthree)",
}
SHOW_CACHE_KEYS = {
    TEXT: ("text", "value", "string"),
    SCALAR: ("text", "value", "int", "float", "string"),
}
SHOW_FOLLOW_KEYS = ("anything", "source", "input", "value", "text")  # the first one that is an edge

# Nodes that output one of their own text inputs unchanged, mapped to that input's
# name. For inputs not covered by the generic text keys ("value", "text", …) whose
# name can't be added there because it means something else on other nodes
# (TextGenerate's 'prompt' is the LLM's input, not its output).
# None are built in; the caller adds them (``Rules.extend``, ``load_rules``).
TEXT_PASSTHROUGH: dict = {}
TEXT_KEYS = ("value", "text", "string", "populated_text", "trigger_words")

# Nodes with several outputs whose widgets are the values: output slot -> widget
# (None: the slot carries something else). The widget may be wired from another
# node. Beats the generic rule "a widget named like the requested field".
OUTPUT_WIDGETS = {
    # ComfyUI-Image-Saver (RETURN_NAMES in nodes_selectors.py / nodes_loaders.py /
    # nodes_literals.py)
    "Input Parameters (Image Saver)": ("seed", "steps", "cfg", "sampler", "scheduler", "denoise"),
    "Sampler Selector (Image Saver)": ("sampler_name", "sampler_name"),
    "Scheduler Selector (Image Saver)": ("scheduler", "scheduler"),
    "Scheduler Selector (inspire) (Image Saver)": ("scheduler", "scheduler"),
    "Scheduler Selector (Eff.) (Image Saver)": ("scheduler", "scheduler"),
    "Checkpoint Loader with Name (Image Saver)": (None, None, None, "ckpt_name"),
    "UNet loader with Name (Image Saver)": (None, "unet_name"),
    "String Literal (Image Saver)": ("string",),
    "Int Literal (Image Saver)": ("int",),
    "Float Literal (Image Saver)": ("float",),
    "Cfg Literal (Image Saver)": ("cfg",),
    "Width/Height Literal (Image Saver)": ("size",),
}

# Nodes that output their input unchanged, for text and scalars: class -> input.
VALUE_PASSTHROUGH = {
    "Any to String (Image Saver)": "value",
}

# Keys under which a plain value node (Primitive, Seed, easy int/float, …) stores
# its value, by the kind of field being resolved. A ``seed`` widget answers only a
# request for a seed; a string field (sampler, scheduler, file names) takes only
# ``value``, not an ``int``.
VALUE_KEYS = ("value", "int", "float", "number", "result")
SEED_FIELDS = ("seed", "noise_seed")
SEED_KEYS = ("value", "int", "float", "seed", "number", "result")
STRING_FIELDS = ("sampler_name", "scheduler", "lora_name", "ckpt_name", "unet_name")
STRING_KEYS = ("value",)


def _value_keys(field: str):
    if field in SEED_FIELDS:
        return SEED_KEYS
    if field in STRING_FIELDS or re.fullmatch(r"lora_\d+", field):
        return STRING_KEYS
    return VALUE_KEYS


# --- Switches --------------------------------------------------------------


class Switch(NamedTuple):
    """
    How a known switch node picks its input. ``kind``:

    - ``bool``: ``on_true`` / ``on_false`` by the ``switch`` flag; ``soft``: the
      same, but the one connected input wins when only one is connected.
    - ``first``: the first connected input ``any_N`` (by N).
    - ``index``: ``<prefix><n>`` for the number ``n`` read from the ``select``
      input; a missing input gives nothing.
    - ``inversed``: one ``input``, several outputs; output slot ``select - base``
      carries it, the others nothing.
    """

    kind: str
    select: str = ""
    prefixes: tuple = ()
    input: str = ""
    base: int = 0


# Only these are switches. A node that merely has "Switch" in its name is not
# guessed at: an unknown switch is an ordinary unknown node.
SWITCHES = {
    # comfy-core If/Else
    "ComfySwitchNode": Switch("bool"),
    "ComfySoftSwitchNode": Switch("soft"),
    # rgthree: outputs the first non-empty of its any_01, any_02, … inputs
    "Any Switch (rgthree)": Switch("first"),
    # ComfyUI-Impact-Pack (input{select}; no such input = no output). LatentSwitch
    # is the same node there; older versions named the inputs latent{n}.
    "ImpactSwitch": Switch("index", select="select", prefixes=("input",)),
    "LatentSwitch": Switch("index", select="select", prefixes=("input", "latent")),
    "ImpactInversedSwitch": Switch("inversed", select="select", input="input", base=1),
    # ComfyUI-Easy-Use (0-based index; textSwitch is 1-based, input 1 or 2)
    "easy anythingIndexSwitch": Switch("index", select="index", prefixes=("value",)),
    "easy textIndexSwitch": Switch("index", select="index", prefixes=("text",)),
    "easy conditioningIndexSwitch": Switch("index", select="index", prefixes=("cond",)),
    "easy textSwitch": Switch("index", select="input", prefixes=("text",)),
    "easy anythingInversedSwitch": Switch("inversed", select="index", input="in", base=0),
}

# --- LoRA ------------------------------------------------------------------

# Matches <lora:name:weight> and <lora:name:model_weight:clip_weight> (same
# pattern as LoraManager's parse_lora_syntax); only the model weight is kept.
_LORA_TAG_RE = re.compile(r"<lora:([^:>]+):([^:>]+)(?::[^:>]+)?>", re.IGNORECASE)

# Weight-file extensions stripped from LoRA names. Not Path.stem: LoraManager
# names carry no extension, so a dot inside the name ("v1.5") must survive.
_LORA_EXTENSIONS = (".safetensors", ".ckpt", ".pt", ".pth", ".bin")

LM_LOADER = "Lora Loader (LoraManager)"
LM_TEXT_LOADER = "LoRA Text Loader (LoraManager)"
LM_STACKER = "Lora Stacker (LoraManager)"

# Classes the code of the walker treats by name, whatever the tables say (``Walker._next``,
# ``_text_of``, ``_node_loras``, ``_stack_loras``). Rules cannot add them to a table: that would
# change how they are read. A unit test checks the list against the source.
BUILT_IN_CLASSES = frozenset(
    {
        "Reroute",
        LM_LOADER,
        LM_TEXT_LOADER,
        LM_STACKER,
        "Power Lora Loader (rgthree)",
        "LoraLoader",
        "LoraLoaderModelOnly",
        "Lora Loader Stack (rgthree)",
        "ImpactWildcardProcessor",
        "RegexReplace",
        "StringFunction|pysssss",
        "StringFunction",
        "StringConcatenate",
        RESOLUTION_SELECTOR,
        CR_ASPECT_RATIO,
        MATH_EXPRESSION,
    }
)

# ---------------------------------------------------------------------------
# Rules as data
# ---------------------------------------------------------------------------
#
# The class tables above are the defaults. The walker does not read them directly but a
# ``Rules`` object, ``DEFAULT_RULES`` unless the caller passes another: ``DEFAULT_RULES.extend(data)``
# (or ``load_rules(path)``) adds classes of the caller's own. Only the class tables can be extended.
# The key and field lists (``TEXT_KEYS``, ``IMAGE_INPUTS``, the signatures, ...) apply to every node,
# and ``LM_*`` have code behind them: they stay constants, as extending them would change how other
# people's nodes are read.


class RulesError(ValueError):
    """
    Rules that cannot be used. ``errors`` lists every problem found (the whole data is checked, not
    up to the first), each naming the table and the class; ``source`` is the file, if the rules came
    from one. Nothing of such data applies: the rules are all or nothing.
    """

    def __init__(self, errors, source=None):
        self.errors = tuple(errors)
        self.source = None if source is None else str(source)
        super().__init__(self.summary(limit=None, width=None))

    def summary(self, limit: int | None = 10, width: int | None = 200) -> str:
        """
        The message with at most ``limit`` errors (the rest as "… and N more") of at most ``width``
        characters each, for a log. ``str(error)`` has all of them.
        """
        where = f" in {self.source}" if self.source else ""
        count = len(self.errors)
        lines = list(self.errors if limit is None else self.errors[:limit])
        if width is not None:
            lines = [line if len(line) <= width else line[: width - 1] + "…" for line in lines]
        if limit is not None and count > limit:
            lines.append(f"… and {count - limit} more")
        head = f"invalid rules{where} ({count} error{'' if count == 1 else 's'})"
        return head + "".join(f"\n  - {line}" for line in lines)


# Tables whose classes may be in another table as well, because they say something else about a
# class than what it is: a save node that holds the prompts, a sampler or a sigmas node that inverts.
_COMPATIBLE = {frozenset(("prompt_savers", "save_classes"))}
_FLAG_TABLES = {"inversions"}


def _compatible(table: str, other: str) -> bool:
    return table in _FLAG_TABLES or other in _FLAG_TABLES or frozenset((table, other)) in _COMPATIBLE


_SWITCH_KINDS = {
    # kind -> (fields it uses, fields that must be given)
    "bool": ((), ()),
    "soft": ((), ()),
    "first": ((), ()),
    "index": (("select", "prefixes"), ("select", "prefixes")),
    "inversed": (("select", "input", "base"), ("select", "input")),
}
_GUIDER_FIELDS = Guider._fields


_REPR = reprlib.Repr()
_REPR.maxstring = _REPR.maxother = 60


def _show(value) -> str:
    """``repr(value)`` for a message: cut off at about 60 characters and a few levels deep, so data of any size or nesting is safe."""
    return _REPR.repr(value)


def _describe(value) -> str:
    return "null" if value is None else type(value).__name__


def _name(value) -> str:
    if not isinstance(value, str) or not value:
        raise ValueError(f"expected a name (a non-empty string), got {_show(value)}")
    return value


def _optional_name(value):
    return None if value is None else _name(value)


def _sequence(value, item, what: str) -> tuple:
    if not isinstance(value, (list, tuple)) or not value:
        raise ValueError(f"expected a non-empty list of {what}, got {_show(value)}")
    return tuple(item(element) for element in value)


def _names(value) -> tuple:
    return _sequence(value, _name, "names")


def _slots(value) -> tuple:
    slots = _sequence(value, _optional_name, "names (null for a slot that carries nothing)")
    if all(slot is None for slot in slots):
        raise ValueError("only empty slots: the rule names no widget at all")
    return slots


def _choice(*options):
    def check(value):
        if value not in options:
            raise ValueError(f"expected one of {', '.join(map(_show, options))}, got {_show(value)}")
        return value

    return check


def _fields_of(value, allowed, what: str) -> dict:
    """``value`` (an object, or the NamedTuple itself) as a dict, its keys checked against ``allowed``."""
    if isinstance(value, tuple) and hasattr(value, "_asdict"):  # a Guider or a Switch: what it sets
        defaults = value._field_defaults
        value = {key: val for key, val in value._asdict().items() if key not in defaults or val != defaults[key]}
    if not isinstance(value, Mapping):
        raise ValueError(f"expected an object {what}, got {_describe(value)}")
    unknown = [key for key in value if key not in allowed]
    if unknown:
        raise ValueError(f"unknown field {', '.join(map(repr, unknown))} (known: {', '.join(allowed)})")
    return dict(value)


def _guider(value) -> Guider:
    given = _fields_of(value, _GUIDER_FIELDS, "with the input names positive, negative, cfg")
    guider = Guider(**{key: _optional_name(given.get(key)) for key in _GUIDER_FIELDS})
    if all(value is None for value in guider):
        raise ValueError("no input named: the rule reads nothing from the guider")
    return guider


def _switch(value) -> Switch:
    given = _fields_of(value, Switch._fields, "with the fields of Switch (kind, ...)")
    if "kind" not in given:
        raise ValueError("missing 'kind' (one of " + ", ".join(map(repr, _SWITCH_KINDS)) + ")")
    kind = _choice(*_SWITCH_KINDS)(given["kind"])
    used, required = _SWITCH_KINDS[kind]
    problems = [f"kind {_show(kind)} does not use {_show(key)}" for key in given if key != "kind" and key not in used]
    problems += [f"kind {_show(kind)} needs {_show(key)}" for key in required if key not in given]
    if problems:
        raise ValueError("; ".join(problems))
    values = {}
    for key in used:
        if key not in given:
            continue
        if key == "prefixes":
            values[key] = _names(given[key])
        elif key == "base":
            if isinstance(given[key], bool) or not isinstance(given[key], int):
                raise ValueError(f"'base' expected a whole number, got {_show(given[key])}")
            values[key] = given[key]
        else:
            values[key] = _name(given[key])
    return Switch(kind, **values)


# How each table of ``Rules`` is written: None is a set of class names, else the check of one
# entry of a table ``{class: entry}``. The keys are the field names of ``Rules``.
_TABLE_SHAPES = {
    "sampler_classes": None,
    "custom_samplers": _choice("custom", "advanced"),
    "save_classes": _name,
    "preview_classes": None,
    "cond_passthrough": None,
    "text_encoders": _names,
    "cond_combine": None,
    "cond_blank": None,
    "model_loaders": _names,
    "clip_sources": _name,
    "clip_passthrough": None,
    "latent_size_classes": None,
    "guiders": _guider,
    "noise_seeds": _optional_name,
    "sampler_nodes": _optional_name,
    "sampler_noise_device": None,
    "schedulers": _optional_name,
    "sigmas_passthrough": None,
    "sigmas_resizers": None,
    "show_passthrough": None,
    "text_passthrough": _name,
    "output_widgets": _slots,
    "value_passthrough": _name,
    "switches": _switch,
    "prompt_savers": _optional_name,
    "inversions": None,
}


def _parse_table(table: str, value, errors: list):
    """
    One table of rule data as a frozenset (class names) or a dict (class -> entry), holding what is
    valid of it (``errors`` gets the rest); None when the table has the wrong form altogether.
    """
    entry = _TABLE_SHAPES[table]
    if entry is None:
        if not isinstance(value, (list, tuple, set, frozenset)):
            errors.append(f"{table}: expected a list of class names, got {_describe(value)}")
            return None
        good = frozenset(item for item in value if isinstance(item, str) and item)
        errors.extend(
            f"{table}: {_show(item)} is not a class name (a non-empty string)"
            for item in value
            if not isinstance(item, str) or not item
        )
        return good
    if not isinstance(value, Mapping):
        errors.append(f"{table}: expected an object {{class: ...}}, got {_describe(value)}")
        return None
    parsed = {}
    for cls, raw in value.items():
        if not isinstance(cls, str) or not cls:
            errors.append(f"{table}: {_show(cls)} is not a class name (a non-empty string)")
            continue
        try:
            parsed[cls] = entry(raw)
        except ValueError as exc:
            errors.append(f"{table}[{_show(cls)}]: {exc}")
    return parsed


@dataclass(frozen=True, repr=False)
class Rules:
    """
    The class tables the walker reads, one field per table (the name of the table in lower case,
    ``TEXT_PASSTHROUGH`` -> ``text_passthrough``) and immutable (``frozenset``, read-only mappings),
    so the shared ``DEFAULT_RULES`` cannot be changed by accident. ``extend`` makes new ones.
    """

    sampler_classes: frozenset
    custom_samplers: Mapping
    save_classes: Mapping
    preview_classes: frozenset
    cond_passthrough: frozenset
    text_encoders: Mapping
    cond_combine: frozenset
    cond_blank: frozenset
    model_loaders: Mapping
    clip_sources: Mapping
    clip_passthrough: frozenset
    latent_size_classes: frozenset
    guiders: Mapping
    noise_seeds: Mapping
    sampler_nodes: Mapping
    sampler_noise_device: frozenset
    schedulers: Mapping
    sigmas_passthrough: frozenset
    sigmas_resizers: frozenset
    show_passthrough: frozenset
    text_passthrough: Mapping
    output_widgets: Mapping
    value_passthrough: Mapping
    switches: Mapping
    # the fields after these have defaults, so that Rules made with the 24 before them still work
    prompt_savers: Mapping = dataclasses.field(default_factory=dict)
    inversions: frozenset = frozenset()

    def __post_init__(self):
        for table, entry in _TABLE_SHAPES.items():
            value = getattr(self, table)
            if entry is None:
                # a str would be taken for a set of characters
                if not isinstance(value, (set, frozenset, list, tuple)):
                    raise TypeError(f"Rules.{table}: expected a set of class names, got {type(value).__name__}")
                frozen = frozenset(value)
            else:
                if not isinstance(value, Mapping):
                    raise TypeError(f"Rules.{table}: expected a mapping of class to entry, got {type(value).__name__}")
                frozen = MappingProxyType(dict(value))
            object.__setattr__(self, table, frozen)

    def __hash__(self):
        # the generated one fails on the read-only mappings
        return hash(tuple(
            frozenset(value.items()) if isinstance(value, Mapping) else value
            for value in (getattr(self, table) for table in _TABLE_SHAPES)
        ))

    def __repr__(self):
        return f"Rules(<{self.entry_count()} entries>)"

    def _claimed(self, table: str, listed) -> list:
        """Errors for the classes of ``listed`` that are new to ``table`` but already have a meaning elsewhere."""
        current = getattr(self, table)
        errors = []
        for cls in listed:
            if not isinstance(cls, str) or not cls or cls in current:
                continue  # not a class name (reported by the form check) or the same class again
            elsewhere = [
                other
                for other in _TABLE_SHAPES
                if other != table and cls in getattr(self, other) and not _compatible(table, other)
            ]
            if cls in BUILT_IN_CLASSES:
                elsewhere.append("the code of graphwalk")
            if elsewhere:
                errors.append(
                    f"{table}[{_show(cls)}]: already used in {', '.join(elsewhere)} "
                    "(rules add classes, they do not give known ones another meaning)"
                )
        return errors

    def entry_count(self) -> int:
        """The number of classes in all tables (a class in two tables counts twice)."""
        return sum(len(getattr(self, table)) for table in _TABLE_SHAPES)

    def extend(self, data) -> "Rules":
        """
        New ``Rules``: these plus the classes in ``data``, an object (a parsed JSON file) with the
        names of the tables as keys. A set table is a list of class names (``"cond_blank": ["MyZeroOut"]``);
        every other table maps a class to its entry: a name (``"text_passthrough": {"MyNode": "prompt"}``),
        a list of names (``text_encoders``, ``model_loaders``), a list with ``null`` for slots that carry
        nothing (``output_widgets``), ``null`` or a name (``noise_seeds``, ``sampler_nodes``,
        ``schedulers``, ``prompt_savers``), an object ``{"positive", "negative", "cfg"}`` (``guiders``) or the fields of
        ``Switch`` with ``kind`` (``switches``).

        The whole of ``data`` is checked before anything applies. Unknown keys (a typo such as
        ``text_passtrough``), wrong forms and entries that give a class of these rules another meaning
        than it has (adding is not overriding) are errors; the same entry again is fine. All errors
        are collected into one ``RulesError``. ``self`` is not changed.
        """
        try:
            return self._extend(data)
        except RecursionError:
            raise RulesError(["the data is nested too deeply"]) from None

    def _extend(self, data) -> "Rules":
        if not isinstance(data, Mapping):
            raise RulesError([f"expected an object with the rule tables as keys, got {_describe(data)}"])
        errors, merged = [], {}
        for key in data:
            if key not in _TABLE_SHAPES:
                close = difflib.get_close_matches(str(key), _TABLE_SHAPES, n=1)
                hint = f"did you mean {_show(close[0])}?" if close else f"known: {', '.join(_TABLE_SHAPES)}"
                errors.append(f"unknown table {_show(key)} ({hint})")
        for table, entry in _TABLE_SHAPES.items():
            if table not in data:
                continue
            parsed = _parse_table(table, data[table], errors)
            if parsed is None:
                continue
            current = getattr(self, table)
            if entry is None:
                merged[table] = current | parsed
                continue
            for cls, new in parsed.items():
                if cls in current and current[cls] != new:
                    errors.append(
                        f"{table}[{_show(cls)}]: already {_show(current[cls])}, not {_show(new)} "
                        "(rules add classes, they do not change known ones)"
                    )
            merged[table] = {**current, **parsed}
        for table in _TABLE_SHAPES:
            if table in data and isinstance(data[table], (list, tuple, set, frozenset, Mapping)):
                errors.extend(self._claimed(table, data[table]))
        if errors:
            raise RulesError(errors)
        return dataclasses.replace(self, **merged)


DEFAULT_RULES = Rules(
    sampler_classes=SAMPLER_CLASSES,
    custom_samplers=CUSTOM_SAMPLERS,
    save_classes=SAVE_CLASSES,
    preview_classes=PREVIEW_CLASSES,
    cond_passthrough=COND_PASSTHROUGH,
    text_encoders=TEXT_ENCODERS,
    cond_combine=COND_COMBINE,
    cond_blank=COND_BLANK,
    model_loaders=MODEL_LOADERS,
    clip_sources=CLIP_SOURCES,
    clip_passthrough=CLIP_PASSTHROUGH,
    latent_size_classes=LATENT_SIZE_CLASSES,
    guiders=GUIDERS,
    noise_seeds=NOISE_SEEDS,
    sampler_nodes=SAMPLER_NODES,
    sampler_noise_device=SAMPLER_NOISE_DEVICE,
    schedulers=SCHEDULERS,
    sigmas_passthrough=SIGMAS_PASSTHROUGH,
    sigmas_resizers=SIGMAS_RESIZERS,
    show_passthrough=SHOW_PASSTHROUGH,
    text_passthrough=TEXT_PASSTHROUGH,
    output_widgets=OUTPUT_WIDGETS,
    value_passthrough=VALUE_PASSTHROUGH,
    switches=SWITCHES,
    prompt_savers=PROMPT_SAVERS,
    inversions=INVERSIONS,
)


def load_rules(path) -> Rules:
    """
    ``DEFAULT_RULES`` extended by the rules in the JSON file ``path`` (see ``Rules.extend`` for its
    form: an object whose keys are the names of the tables). An unreadable file raises ``OSError``;
    anything wrong with its content (not JSON, not an object, a key twice, an unknown table, a wrong
    entry) raises one ``RulesError`` listing all of it. The caller decides what a failure means.
    """
    with open(path, encoding="utf-8-sig") as fh:
        try:
            text = fh.read()
        except ValueError as exc:  # not UTF-8
            raise RulesError([f"not valid UTF-8 text: {exc}"], path) from None
    repeated = []

    def pairs(items):
        out = {}
        for key, value in items:
            if key in out:
                repeated.append(key)
            out[key] = value
        return out

    try:
        data = json.loads(text, object_pairs_hook=pairs)
    except (ValueError, RecursionError) as exc:
        raise RulesError([f"not valid JSON: {exc}"], path) from None
    errors = [f"key {_show(key)} appears twice in one object (the later one would win)" for key in repeated]
    rules = None
    try:
        rules = DEFAULT_RULES.extend(data)
    except RulesError as exc:
        errors.extend(exc.errors)
    if errors:
        raise RulesError(errors, path)
    return rules


# ---------------------------------------------------------------------------
# Small helpers
# ---------------------------------------------------------------------------


def _is_ref(val) -> bool:
    """True for a graph-edge reference ``[node_id, output_index]``."""
    return isinstance(val, list) and len(val) >= 1 and isinstance(val[0], (str, int))


def _truthy(val) -> bool:
    if isinstance(val, str):
        return val.strip().lower() not in ("", "0", "false", "no", "off")
    return bool(val)


def _flag(val):
    """``_truthy`` for a resolved flag, None when it could not be resolved."""
    return None if val is None or isinstance(val, (list, dict)) else _truthy(val)


def _is_empty_latent(class_type: str, rules: Rules) -> bool:
    """An empty-latent node: where a generation starts (``CR Aspect Ratio``, by table, or named ``Empty…Latent…``)."""
    return (
        class_type == CR_ASPECT_RATIO
        or class_type in rules.latent_size_classes
        or (class_type.startswith("Empty") and "Latent" in class_type)
    )


def _is_size_source(class_type: str, inputs: dict, rules: Rules) -> bool:
    """An empty-latent node whose ``width`` / ``height`` are the image size."""
    if class_type == CR_ASPECT_RATIO:
        # its ``width`` / ``height`` are widgets of its own calculation, not the image size
        return False
    return class_type in rules.latent_size_classes or (
        _is_empty_latent(class_type, rules) and "width" in inputs and "height" in inputs
    )


def _sampler_kind(class_type: str, inputs: dict, rules: Rules):
    """
    ``"ksampler"``, ``"custom"`` (SamplerCustom), ``"advanced"`` (SamplerCustomAdvanced) or
    None: by class where it is known, else by the inputs the node has.
    """
    if class_type in rules.sampler_classes:
        return "ksampler"
    if class_type in rules.custom_samplers:
        return rules.custom_samplers[class_type]
    keys = inputs.keys()
    if ADVANCED_SIGNATURE <= keys:
        return "advanced"
    if CUSTOM_SIGNATURE <= keys:
        return "custom"
    if SAMPLER_SIGNATURE <= keys and ("seed" in keys or "noise_seed" in keys):
        return "ksampler"
    return None


def _id_key(node_id: str):
    """Sort key for node ids by number (``"9"`` before ``"12"``; ``"5:3"``, a node in a subgraph, by its parts)."""
    return [(not part.isdigit(), int(part) if part.isdigit() else 0, part) for part in str(node_id).split(":")]


def _lora_stem(name: str) -> str:
    """Base name of a LoRA without folder and weight-file extension."""
    base = re.split(r"[\\/]", name.strip())[-1]
    if base.lower().endswith(_LORA_EXTENSIONS):
        base = base.rsplit(".", 1)[0]
    return base


def _lora_tags_in_text(text: str):
    """(name, model_weight) pairs from <lora:…> tags in a text."""
    out = []
    for m in _LORA_TAG_RE.finditer(text):
        try:
            out.append((m.group(1).strip(), float(m.group(2))))
        except ValueError:
            continue
    return out


def _lm_widget_loras(loras):
    """
    Active entries of a LoraManager ``loras`` widget, or None when the widget is
    missing or unreadable. Mirrors LoraManager's own loading: only entries with
    ``active: true`` are applied, the list may be wrapped as {"__value__": [...]}.
    """
    if isinstance(loras, dict):
        loras = loras.get("__value__")
    if not isinstance(loras, list):
        return None
    out = []
    for entry in loras:
        if not isinstance(entry, dict) or not entry.get("active", False):
            continue
        name = entry.get("name")
        if isinstance(name, str) and name.strip():
            out.append((name, entry.get("strength", 1.0)))
    return out


def _show_cache(inputs: dict, signal: str):
    """The value a display node cached from its last run (non-empty), or None."""
    for key in SHOW_CACHE_KEYS[signal]:
        val = inputs.get(key)
        if val is None or val == "" or isinstance(val, (list, dict)):
            continue
        if signal == TEXT and not isinstance(val, str):
            continue
        return val
    return None


# ---------------------------------------------------------------------------
# The walker
# ---------------------------------------------------------------------------


class Hop:
    """
    A node reached on a walk: ``node_id``, ``class_type``, ``inputs``, the output
    ``slot`` the edge came from, and ``seen``, the ids on the path so far (cycle
    guard). ``terminal``: the node is a source for the signal (nothing to follow),
    ``dead``: the signal stops here (a switch with no selected input, an unconnected
    input, an output slot that carries nothing).
    """

    __slots__ = ("node_id", "class_type", "inputs", "slot", "seen", "terminal", "dead")

    def __init__(self, node_id, class_type, inputs, slot, seen):
        self.node_id = node_id
        self.class_type = class_type
        self.inputs = inputs
        self.slot = slot
        self.seen = seen
        self.terminal = False
        self.dead = False


class Walker:
    """
    Resolves edges of one ComfyUI ``prompt`` graph by the class tables in ``rules`` (default:
    ``DEFAULT_RULES``). ``trace``, a list, collects the path taken as text lines (class names and
    input names, the values read).
    """

    def __init__(self, prompt: dict, trace: list | None = None, rules: Rules | None = None):
        self.prompt = prompt
        self.trace = trace
        self.rules = DEFAULT_RULES if rules is None else rules
        self._depth = 0
        # How often a text could not be resolved (an unknown node, a dead end), see ``cond_open``.
        self.gaps = 0

    # --- trace -------------------------------------------------------------

    def log(self, line: str):
        if self.trace is not None:
            self.trace.append("  " * self._depth + line)

    @contextmanager
    def quiet(self):
        """Without a trace: for a look at the graph that is not a step of the extraction."""
        trace, self.trace = self.trace, None
        try:
            yield
        finally:
            self.trace = trace

    @contextmanager
    def nested(self):
        self._depth += 1
        try:
            yield
        finally:
            self._depth -= 1

    # --- the traversal -----------------------------------------------------

    def walk(self, ref, signal: str, field: str | None = None, branches: str = "first", seen=frozenset(), via=None):
        """
        Yield the nodes reached from edge ``ref``, depth first, the node itself
        before what it takes its signal from. ``branches``: ``"first"`` follows
        only the first input of a node that merges several (a model merge), so the
        walk is one path; ``"all"`` follows every one. ``field`` is the name of the
        value being resolved (scalars only).
        """
        hop = self._enter(ref, seen)
        if hop is None:
            return
        header = len(self.trace) if self.trace is not None else 0
        self.log(f"{via or '·'} -> #{hop.node_id} {hop.class_type}[{hop.slot}]")
        edges = self._next(hop, signal, field)
        hop.terminal = edges is None
        hop.dead = edges == []
        if hop.terminal and self.trace is not None:
            self.trace[header] += " (end)"
        if hop.dead:
            self.log("  (the signal stops here)")
        yield hop
        for key, nxt in (edges or [])[: 1 if branches == "first" else None]:
            yield from self.walk(nxt, signal, field, branches, hop.seen, key)

    def _enter(self, ref, seen) -> Hop | None:
        """The node an edge leads to as a Hop, None for no edge, an unknown node or one already on the path."""
        if not _is_ref(ref):
            return None
        node_id = str(ref[0])
        node = self.prompt.get(node_id)
        if node_id in seen or not isinstance(node, dict):
            return None
        class_type = node.get("class_type")
        inputs = node.get("inputs")
        slot = ref[1] if len(ref) > 1 and isinstance(ref[1], int) else 0
        return Hop(
            node_id,
            class_type if isinstance(class_type, str) else "",
            inputs if isinstance(inputs, dict) else {},
            slot,
            seen | {node_id},
        )

    def follow(self, ref, signal: str, field: str | None = None, seen=frozenset()):
        """The source node ``ref`` leads to through nodes that pass the signal on (a Hop), or None."""
        last = None
        for last in self.walk(ref, signal, field, "first", seen):
            pass
        return last if last is not None and last.terminal else None

    # --- what passes a signal on --------------------------------------------

    def _next(self, hop: Hop, signal: str, field: str | None):
        """
        Where the signal of ``hop`` comes from: None when the node is a source (end
        of the walk), else a list of ``(input_key, edge)`` (empty = dead end).
        """
        if hop.class_type == "Reroute":
            return self._edges(hop, "*")
        if hop.class_type in self.rules.switches:
            return self._switch(hop, self.rules.switches[hop.class_type])
        if signal == COND:
            return self._next_cond(hop)
        if signal == IMAGE:
            return self._next_image(hop)
        if signal == SIGMAS:
            return self._edges(hop, "sigmas") if hop.class_type in self.rules.sigmas_passthrough else None
        if signal in (GUIDER, SAMPLER, NOISE):  # sources only: no node passes these on
            return None
        if signal == CLIP:
            return self._next_clip(hop)
        if signal == MODEL:
            return self._edges(hop, "model") or self._edges(hop, "model1", "model2") or None
        if signal == LATENT:
            return self._next_latent(hop)
        if signal == LORA_STACK:
            return self._edges(hop, "lora_stack") if hop.class_type == LM_STACKER else None
        if signal in (TEXT, SCALAR):
            if hop.class_type == CR_ASPECT_RATIO:
                return None  # its outputs are calculated, not passed on
            if hop.class_type in self.rules.value_passthrough:
                return self._edges(hop, self.rules.value_passthrough[hop.class_type])
            widget = self._slot_widget(hop)
            if widget is None and signal == SCALAR and field in hop.inputs:
                # Rule of last resort for aggregator / pipe nodes: a widget named
                # like the requested field.
                widget = field
            if widget is not None:
                return self._edges(hop, widget) or None
        return None

    def _slot_widget(self, hop: Hop):
        """The widget an ``output_widgets`` node's output slot stands for (if it is stored)."""
        slots = self.rules.output_widgets.get(hop.class_type, ())
        widget = slots[hop.slot] if 0 <= hop.slot < len(slots) else None
        return widget if widget in hop.inputs else None

    @staticmethod
    def _edges(hop: Hop, *keys):
        return [(key, hop.inputs[key]) for key in keys if _is_ref(hop.inputs.get(key))]

    def _next_cond(self, hop: Hop):
        cls, rules = hop.class_type, self.rules
        if cls in rules.text_encoders or cls in rules.cond_blank:
            return None
        if cls in rules.cond_combine:
            return self._edges(hop, *COND_COMBINE_KEYS)
        if cls in rules.cond_passthrough:
            return self._edges(hop, "conditioning")
        if all(key in hop.inputs for key in POS_NEG_SLOTS):
            key = POS_NEG_SLOTS[hop.slot] if 0 <= hop.slot < len(POS_NEG_SLOTS) else None
            return self._edges(hop, key) if key else []
        generic = self._edges(hop, "conditioning")
        if generic:
            self.log("  (generic: unknown node, its 'conditioning' input is followed)")
        return generic or None

    def _next_clip(self, hop: Hop):
        if hop.class_type in self.rules.clip_sources:
            return None
        edges = self._edges(hop, "clip")
        if edges and hop.class_type not in self.rules.clip_passthrough:
            self.log("  (generic: unknown node, its 'clip' input is followed)")
        return edges or None

    def _next_latent(self, hop: Hop):
        if _is_size_source(hop.class_type, hop.inputs, self.rules):
            return None
        for key in LATENT_INPUTS:
            if _is_ref(hop.inputs.get(key)):
                return self._edges(hop, key)
        return None

    def _next_image(self, hop: Hop):
        """
        The way back from a picture to where it was made: through image nodes (``IMAGE_INPUTS``),
        decoders, encoders and samplers (``LATENT_INPUTS``), to the first node that has none of
        them connected (an empty latent, a loaded image). Every node takes its first connected input.
        """
        if _is_empty_latent(hop.class_type, self.rules):
            return None
        for key in IMAGE_INPUTS + LATENT_INPUTS:
            if _is_ref(hop.inputs.get(key)):
                return self._edges(hop, key)
        return None

    def _switch(self, hop: Hop, rule: Switch):
        """The input a known switch passes on: ``[(key, edge)]``, or ``[]`` when none is selected."""
        inputs = hop.inputs
        if rule.kind in ("bool", "soft"):
            true_edge, false_edge = self._edges(hop, "on_true"), self._edges(hop, "on_false")
            if rule.kind == "soft" and bool(true_edge) != bool(false_edge):
                return true_edge or false_edge
            flag = _flag(self.scalar(inputs.get("switch"), "switch", seen=hop.seen))
            if flag is None:
                self.log("  (switch flag not resolved: nothing selected)")
                return []
            self.log(f"  (switch={flag})")
            return true_edge if flag else false_edge
        if rule.kind == "first":
            slots = sorted(
                (int(key[4:]), key)
                for key, val in inputs.items()
                if re.fullmatch(r"any_\d+", key) and _is_ref(val)
            )
            return self._edges(hop, slots[0][1]) if slots else []
        try:
            number = int(self.scalar(inputs.get(rule.select), rule.select, seen=hop.seen))
        except (TypeError, ValueError):
            self.log(f"  ('{rule.select}' not resolved: nothing selected)")
            return []
        self.log(f"  ({rule.select}={number})")
        if rule.kind == "inversed":
            return self._edges(hop, rule.input) if hop.slot == number - rule.base else []
        for prefix in rule.prefixes:
            edges = self._edges(hop, f"{prefix}{number}")
            if edges:
                return edges
        return []

    # --- scalars -----------------------------------------------------------

    def scalar(self, val, field: str, size: bool = False, seen=frozenset()):
        """
        A scalar widget value: ``val`` as stored in an input, a literal or a graph
        edge. ``field`` is the name of the input being resolved ("steps", "cfg", …)
        and decides which widgets of a source node answer (see ``_value_keys``).
        ``size``: the value is a width/height wired into an empty-latent node, see
        ``_size_of``.
        """
        if val is None:
            return None
        if not _is_ref(val):
            return val if not isinstance(val, list) else None
        hop = self.follow(val, SCALAR, field, seen)
        if hop is None:
            return None
        result = self._scalar_of(hop, field, size)
        if self.trace is not None and result is not None:
            self.log(f"  = {result!r}")
        return result

    def _scalar_of(self, hop: Hop, field: str, size: bool):
        inputs = hop.inputs
        if hop.class_type == RESOLUTION_SELECTOR:
            return self._resolution_of(hop)
        if hop.class_type == CR_ASPECT_RATIO:
            if hop.slot not in (0, 1):
                return None
            dims = self._cr_aspect_size(hop)
            return None if dims is None else dims[hop.slot]
        if hop.class_type == MATH_EXPRESSION:
            return self._math_expression(hop)
        key = self._slot_widget(hop) or (field if field in inputs else None)
        if key is not None:
            val = inputs[key]
            return val if not isinstance(val, list) else None
        if hop.class_type in self.rules.show_passthrough:
            return self._show_value(hop, SCALAR, field, size)
        if size and field in ("width", "height"):
            found = self._size_of(hop, field)
            if found is not None:
                return found
        for key in _value_keys(field):
            val = inputs.get(key)
            if val is None:
                continue
            if not isinstance(val, list):
                return val
            found = self.scalar(val, field, size, hop.seen)
            if found is not None:
                return found
        return None

    def _show_value(self, hop: Hop, signal: str, field: str | None = None, size: bool = False):
        """A display node's value: what its passthrough edge resolves to, else its cached widget."""
        before = self.gaps
        for key in SHOW_FOLLOW_KEYS:
            edge = hop.inputs.get(key)
            if not _is_ref(edge):
                continue
            self.log(f"  (display node: following '{key}')")
            with self.nested():
                value = self.text(edge, hop.seen) if signal == TEXT else self.scalar(edge, field, size, hop.seen)
            if value not in (None, ""):
                return value
            self.log("  (source not resolved: the cached widget is used)")
            break
        cached = _show_cache(hop.inputs, signal)
        if cached is not None:
            self.log("  = cached widget")
            # The cached widget is the value: the gap of the source that did not resolve
            # does not count, the display node gives its text like any other source.
            self.gaps = before
        return cached

    def _resolution_of(self, hop: Hop):
        """
        Width (output 0) or height (output 1) of a ``ResolutionSelector``, calculated as the node does:
        the pixels of ``megapixels`` MP (of 1024 x 1024) in the ratio of ``aspect_ratio``, each side
        rounded to a ``multiple``. None when an input is missing, wired from something that does
        not resolve, or not one the node accepts (a ratio label that is not in the table, say).
        """
        if hop.slot not in (0, 1):
            return None
        label = self.scalar(hop.inputs.get("aspect_ratio"), "aspect_ratio", seen=hop.seen)
        ratio = RESOLUTION_ASPECT_RATIOS.get(label) if isinstance(label, str) else None
        megapixels = self.scalar(hop.inputs.get("megapixels"), "megapixels", seen=hop.seen)
        multiple = self.scalar(hop.inputs.get("multiple"), "multiple", seen=hop.seen)
        if isinstance(multiple, float) and multiple.is_integer():
            multiple = int(multiple)
        number = (int, float)
        if (
            ratio is None
            or isinstance(megapixels, bool) or not isinstance(megapixels, number) or not 0 < megapixels < float("inf")
            or isinstance(multiple, bool) or not isinstance(multiple, int) or multiple < 1
        ):
            return None
        scale = math.sqrt(megapixels * 1024 * 1024 / (ratio[0] * ratio[1]))
        self.log(f"  (calculated from {ratio[0]}:{ratio[1]}, {megapixels:g} MP, multiple {multiple})")
        return round(ratio[hop.slot] * scale / multiple) * multiple

    def _cr_aspect_size(self, hop: Hop):
        """
        Width and height of a ``CR Aspect Ratio`` node, calculated as the node does: ``custom`` takes
        the ``width`` and ``height`` widgets (wired or literal), any other label carries a size at
        its end; then ``swap_dimensions`` swaps the sides and ``prescale_factor`` scales each side
        with ``int``. None when the label is neither ``custom`` nor carrying a size, when
        ``swap_dimensions`` is not ``On``/``Off``, when ``prescale_factor`` is not a number above 0
        (a bool does not count), or when an input does not resolve. Unlike the node, an unknown
        label without a size does not fall back to the widgets: nothing is guessed.
        """
        number = (int, float)
        label = self.scalar(hop.inputs.get("aspect_ratio"), "aspect_ratio", seen=hop.seen)
        swap = self.scalar(hop.inputs.get("swap_dimensions"), "swap_dimensions", seen=hop.seen)
        factor = self.scalar(hop.inputs.get("prescale_factor"), "prescale_factor", seen=hop.seen)
        if not isinstance(label, str) or swap not in ("On", "Off"):
            return None
        if isinstance(factor, bool) or not isinstance(factor, number) or not factor > 0:
            return None
        if label == "custom":
            width = self.scalar(hop.inputs.get("width"), "width", seen=hop.seen)
            height = self.scalar(hop.inputs.get("height"), "height", seen=hop.seen)
            if (
                isinstance(width, bool) or not isinstance(width, number)
                or isinstance(height, bool) or not isinstance(height, number)
            ):
                return None
        else:
            match = SIZE_IN_LABEL.search(label)
            if match is None:
                return None
            width, height = int(match.group(1)), int(match.group(2))
        if swap == "On":
            width, height = height, width
        self.log(f"  (calculated from {label!r}, swap {swap}, prescale {factor:g})")
        return int(width * factor), int(height * factor)

    def _math_expression(self, hop: Hop):
        """
        Output 0 (float), 1 (int) or 2 (bool) of a ``ComfyMathExpression``: the result of a simple
        comparison, evaluated as the node does. Variables come from the ``values.<name>`` inputs;
        anything else — another form of expression, a missing or unresolved or non-numeric variable —
        leaves every slot empty.
        """
        expression = hop.inputs.get("expression")
        if hop.slot not in (0, 1, 2) or not isinstance(expression, str):
            return None
        match = MATH_EXPRESSION_PATTERN.match(expression)
        if match is None:
            return None
        left = self._math_operand(match.group("left"), hop)
        right = self._math_operand(match.group("right"), hop)
        if left is None or right is None:
            return None
        op = match.group("op")
        result = {
            "==": left == right,
            "!=": left != right,
            "<": left < right,
            "<=": left <= right,
            ">": left > right,
            ">=": left >= right,
        }[op]
        self.log(f"  (evaluated {expression!r} = {result})")
        if hop.slot == 0:
            return float(result)
        if hop.slot == 1:
            return int(result)
        return bool(result)

    def _math_operand(self, text, hop):
        """
        One operand of a comparison: a letter variable from ``values.<name>``, or a number. A bool
        counts as a number, as in the node (``True == 1``); anything else is no operand.
        """
        if text.isalpha():  # the pattern only ever gives one letter here
            value = self.scalar(hop.inputs.get(f"values.{text}"), "value", seen=hop.seen)
            return value if isinstance(value, (int, float)) else None
        try:
            return float(text)
        except ValueError:
            return None

    def _size_of(self, hop: Hop, field: str):
        """
        Width or height from a size picker, for nodes at the end of the width/height
        edge of an empty-latent node: the first "W×H" in a string widget (a preset
        label such as "Portrait 2:3 · 1152×1728 · 1.9 MP"; only literal strings,
        width first), else the widget whose name contains the field
        (``custom_width`` / ``custom_height``).
        """
        for val in hop.inputs.values():
            match = SIZE_IN_LABEL.search(val) if isinstance(val, str) else None
            if match:
                self.log("  (size read from a 'W×H' label)")
                return int(match.group(1 if field == "width" else 2))
        for key, val in hop.inputs.items():
            if field in key:
                found = self.scalar(val, key, True, hop.seen)
                if found is not None:
                    return found
        return None

    # --- text ----------------------------------------------------------------

    def text(self, ref, seen=frozenset()) -> str:
        """Resolve a string input (a literal or a graph edge) to its text."""
        if isinstance(ref, str):
            return ref
        if isinstance(ref, (int, float)):
            return str(ref)
        hop = self.follow(ref, TEXT, None, seen)
        if hop is None:
            self.gaps += 1
            return ""
        with self.nested():
            return self._text_of(hop)

    def _operands(self, hop: Hop, required, optional=()):
        """
        The texts of the inputs a node builds its text from, ``required`` first, then
        ``optional``, in the order given. None, with one trace line, when an input does not
        resolve: a node that builds its text from several inputs gives no text then, and the
        gap stays counted. A missing optional input is "" and counts no gap (``text`` on no
        edge would); a missing required one counts a gap.
        """
        before = self.gaps
        parts = [self.text(hop.inputs.get(key), hop.seen) for key in required]
        for key in optional:
            val = hop.inputs.get(key)
            parts.append(self.text(val, hop.seen) if val is not None else "")
        if self.gaps != before:
            self.log("  (an input does not resolve: no text)")
            return None
        return tuple(parts)

    def _text_of(self, hop: Hop) -> str:
        cls, inputs = hop.class_type, hop.inputs
        scalar = lambda key: self.scalar(inputs.get(key), key, seen=hop.seen)  # noqa: E731

        if cls in self.rules.show_passthrough:
            value = self._show_value(hop, TEXT)
            if value is not None:
                return value

        widget = self._slot_widget(hop)
        if widget is not None:
            return self.text(inputs[widget], hop.seen)

        # ImpactWildcardProcessor: 'populated_text' holds the already-resolved
        # wildcard text (when mode='reproduce').
        if cls == "ImpactWildcardProcessor":
            if "populated_text" not in inputs:
                self.gaps += 1
            populated = inputs.get("populated_text", "")
            if _is_ref(populated):
                return self.text(populated, hop.seen)
            return str(populated) if populated else ""

        # RegexReplace: follow the string input, then apply the regex substitution.
        # The pattern, replacement, count and flags may be wired from other nodes.
        if cls == "RegexReplace":
            operands = self._operands(hop, ("string", "regex_pattern", "replace"))
            if operands is None:
                return ""
            text, pattern, replace = operands
            if text:
                try:
                    count = int(scalar("count") or 0)
                except (TypeError, ValueError):
                    count = 0
                flags = 0
                for key, flag in (("case_insensitive", re.IGNORECASE), ("multiline", re.MULTILINE), ("dotall", re.DOTALL)):
                    if _truthy(scalar(key)):
                        flags |= flag
                try:
                    text = re.sub(pattern, replace, text, count=count, flags=flags)
                except (re.error, ValueError):
                    pass
            return text

        # StringFunction|pysssss: same logic as the node's ``exec``.
        if cls in ("StringFunction|pysssss", "StringFunction"):
            return self._string_function(hop)

        # StringConcatenate (comfy-core): ``delimiter.join((string_a, string_b))``;
        # the delimiter widget defaults to "" and empty parts are kept. A part that does
        # not resolve empties the whole text, so the Image Saver fallback can fill it.
        if cls == "StringConcatenate":
            operands = self._operands(hop, ("string_a", "string_b"), ("delimiter",))
            if operands is None:
                return ""
            part_a, part_b, delimiter = operands
            return delimiter.join((part_a, part_b))

        # Nodes that output one of their text inputs unchanged (``rules.text_passthrough``).
        if cls in self.rules.text_passthrough:
            return self.text(inputs.get(self.rules.text_passthrough[cls]), hop.seen)

        # Primitive / ShowText / Note and others: a text stored in a widget.
        for key in TEXT_KEYS:
            val = inputs.get(key)
            if isinstance(val, list):
                return self.text(val, hop.seen)
            if val is not None and not isinstance(val, dict):
                self.log(f"  = widget '{key}'")
                return str(val)
        self.gaps += 1  # a node that holds no text in a widget we know
        return ""

    def _string_function(self, hop: Hop) -> str:
        """``StringFunction|pysssss``: append or replace, then optionally tidy tags."""
        inputs = hop.inputs
        action = inputs.get("action", "append")
        tidy = inputs.get("tidy_tags", "yes") == "yes"
        operands = self._operands(hop, ("text_a",), ("text_b", "text_c"))
        if operands is None:
            return ""
        text_a, text_b, text_c = operands
        if action == "append":
            out = (", " if tidy else "").join(t for t in (text_a, text_b, text_c) if t)
        elif text_b.startswith("/") and text_b.endswith("/"):
            try:
                out = re.sub(text_b[1:-1], text_c, text_a)
            except re.error:
                out = text_a
        else:
            out = text_a.replace(text_b, text_c)
        if tidy:
            out = re.sub(r"\s{2,}", " ", out)
            out = out.replace(" ,", ",")
            out = re.sub(r",{2,}", ",", out)
            out = out.strip()
        return out

    # --- conditioning --------------------------------------------------------

    def cond_text(self, ref, seen=frozenset()) -> str:
        """The prompt text a conditioning edge was encoded from (merged conditioning: all texts, joined)."""
        parts = []
        for hop in self.walk(ref, COND, None, "all", seen):
            if hop.class_type not in self.rules.text_encoders:
                continue
            with self.nested():
                text = self._encode_text(hop)
            if text:
                parts.append(text)
        return ", ".join(parts)

    def cond_open(self, ref) -> bool:
        """
        Whether the conditioning edge ``ref`` leaves the text of its prompt open: some path ends at a
        node that is not a text encoder or a blank source (``rules.cond_blank``), at a dead end (a
        switch with nothing selected, a missing edge), or at an encoder whose text does not resolve. A text
        that resolves to nothing (an empty widget) is not open: the graph says it is empty. False as well where
        a path ends in a node that blanks the conditioning on purpose, whatever the other paths do.
        """
        with self.quiet():
            gaps, blank = self._cond_ends(ref, frozenset())
        return gaps > 0 and not blank

    def _cond_ends(self, ref, seen):
        """``(number of paths left open, whether one ends in a blank source)`` below the edge ``ref``."""
        hop = self._enter(ref, seen)
        if hop is None:
            return 1, False
        edges = self._next(hop, COND, None)
        if edges is None:
            if hop.class_type in self.rules.cond_blank:
                return 0, True
            if hop.class_type not in self.rules.text_encoders:
                return 1, False
            before = self.gaps
            self._encode_text(hop)
            held = any(hop.inputs.get(key) is not None for key in self.rules.text_encoders[hop.class_type])
            return (0 if held and self.gaps == before else 1), False
        gaps, blank = (0 if edges else 1), False
        for _key, nxt in edges:
            more, blanked = self._cond_ends(nxt, hop.seen)
            gaps, blank = gaps + more, blank or blanked
        return gaps, blank

    def _saver_inputs(self, saver: dict):
        """The inputs of the node that holds the prompt texts for ``saver`` (``rules.prompt_savers``), or None."""
        rules = self.rules
        via = rules.prompt_savers.get(saver.get("class_type"), False)
        inputs = saver.get("inputs")
        if via is False or not isinstance(inputs, dict):
            return None
        if via is None:
            return inputs
        hop = self.follow(inputs.get(via), "METADATA")  # through Reroute and switches to the node itself
        if hop is not None and rules.prompt_savers.get(hop.class_type, False) is None:
            return hop.inputs
        return None

    def saver_text(self, saver: dict, key: str, cond_ref) -> str:
        """
        The text the save node ``saver`` holds at its ``positive`` or ``negative`` input (``key``), for a
        prompt whose conditioning edge ``cond_ref`` left its text open (``cond_open``): the text its edge
        resolves to, else "". Only where the sampler or guider has the input (``cond_ref`` is an edge), only
        a connected input counts (the graph stays the source: a literal is a leftover of the widget), and not
        where the graph itself says the prompt is empty (an empty text, a node that blanks the conditioning
        on purpose): the text the saver is given there was not encoded.
        """
        if not _is_ref(cond_ref):
            return ""
        inputs = self._saver_inputs(saver)
        edge = inputs.get(key) if inputs is not None else None
        if not _is_ref(edge):
            return ""
        if not self.cond_open(cond_ref):
            self.log("  (the conditioning is empty in the graph itself: the save node's text is not used)")
            return ""
        self.log(f"  (the conditioning gives no text: the save node's '{key}' input is read)")
        with self.nested():
            return self.text(edge)

    def _encode_text(self, hop: Hop) -> str:
        parts = []
        for key in self.rules.text_encoders[hop.class_type]:
            val = hop.inputs.get(key)
            if val is None:
                continue
            text = self.text(val, hop.seen)
            if text and text not in parts:
                parts.append(text)
        return "\n".join(parts)

    # --- model ---------------------------------------------------------------

    def model_name(self, ref) -> str:
        """File name of the model at the end of the model chain: the first path through a merge."""
        for hop in self.walk(ref, MODEL, None, "first"):
            widgets = self.rules.model_loaders.get(hop.class_type)
            if widgets is None and hop.terminal:
                widgets = MODEL_SOURCE_WIDGETS
            if widgets is None:
                continue
            for widget in widgets:
                name = self.scalar(hop.inputs.get(widget), widget, seen=hop.seen)
                if isinstance(name, str) and name:
                    return name
            return ""
        return ""

    def loras(self, ref):
        """
        Every LoRA applied along the model chain (both inputs of a merge) as
        ``(name, weight)``, de-duplicated by file stem (first weight wins).
        """
        found = []
        for hop in self.walk(ref, MODEL, None, "all"):
            found.extend(self._node_loras(hop))
        result = []
        seen_stems = set()
        for name, weight in found:
            stem = _lora_stem(name).lower()
            if stem not in seen_stems:
                seen_stems.add(stem)
                result.append((name, weight))
        return result

    def _node_loras(self, hop: Hop):
        """(lora_name, weight) pairs configured directly on one node (the LoRA-loader variants)."""
        cls, inputs = hop.class_type, hop.inputs
        scalar = lambda key: self.scalar(inputs.get(key), key, seen=hop.seen)  # noqa: E731
        out = []

        # LoraManager loader: applies its incoming lora_stack, then the active
        # entries of its ``loras`` widget. The ``text`` widget is only an editor
        # mirror that still lists deactivated LoRAs, so it is read only when the
        # structured list is missing.
        if cls == LM_LOADER:
            out.extend(self._stack_loras(inputs.get("lora_stack"), hop.seen))
            widget = _lm_widget_loras(inputs.get("loras"))
            if widget is None:
                text = inputs.get("text")
                widget = _lora_tags_in_text(text) if isinstance(text, str) else []
            out.extend(widget)

        # LoraManager text loader: lora_stack, then the <lora:…> tags of lora_syntax.
        elif cls == LM_TEXT_LOADER:
            out.extend(self._stack_loras(inputs.get("lora_stack"), hop.seen))
            syntax = inputs.get("lora_syntax")
            if _is_ref(syntax):
                syntax = self.text(syntax, hop.seen)
            if isinstance(syntax, str):
                out.extend(_lora_tags_in_text(syntax))

        # rgthree Power Lora Loader: one entry per ``lora_N`` key, each a dict
        # {"on": bool, "lora": name, "strength": weight}.
        elif cls == "Power Lora Loader (rgthree)":
            for key, val in inputs.items():
                if not re.fullmatch(r"lora_\d+", key) or not isinstance(val, dict):
                    continue
                name = val.get("lora")
                if val.get("on", True) and isinstance(name, str) and name.lower() != "none":
                    out.append((name, val.get("strength", 1.0)))

        # Core LoraLoader / LoraLoaderModelOnly (strengths may be wired from other nodes).
        elif cls in ("LoraLoader", "LoraLoaderModelOnly"):
            name = scalar("lora_name")
            if isinstance(name, str) and name.lower() != "none":
                weight = scalar("strength_model")
                if weight is None:
                    weight = scalar("strength")
                if weight is None:
                    weight = 1.0
                # Strength 0 on model and clip = loader switched off (the idle
                # slot in img2prompt's gen graph): not applied, so not listed.
                clip = scalar("strength_clip")
                if clip is None:
                    clip = 0
                if not (weight == 0 and clip == 0):
                    out.append((name, weight))

        # rgthree Lora Loader Stack: lora_1..N / strength_1..N, "None" = empty slot.
        elif cls == "Lora Loader Stack (rgthree)":
            i = 1
            while f"lora_{i}" in inputs:
                name = scalar(f"lora_{i}")
                if isinstance(name, str) and name.lower() != "none":
                    weight = scalar(f"strength_{i}")
                    out.append((name, 1.0 if weight is None else weight))
                i += 1

        for name, weight in out:
            self.log(f"  = LoRA {name!r} {weight!r}")
        return out

    def _stack_loras(self, stack_ref, seen):
        """LoRAs of a LoraManager ``lora_stack`` link: the chained Stacker nodes, the innermost stack first."""
        stackers = [h for h in self.walk(stack_ref, LORA_STACK, None, "first", seen) if h.class_type == LM_STACKER]
        out = []
        for hop in reversed(stackers):
            out.extend(_lm_widget_loras(hop.inputs.get("loras")) or [])
        return out

    # --- clip skip -----------------------------------------------------------

    def clip_skip(self, ref):
        """
        The clip skip of the first text encoder the conditioning edge ``ref`` reaches: from its
        ``clip`` input back through the nodes that pass CLIP on (``rules.clip_passthrough``, any node
        with a ``clip`` input) to the first ``rules.clip_sources`` node, whose layer is negated
        (-2 gives 2). None when the walk ends at anything else (a loader, say), the layer is
        not resolved or it is not a negative whole number.
        """
        encoder = next((hop for hop in self.walk(ref, COND, None, "all") if hop.class_type in self.rules.text_encoders), None)
        if encoder is None:
            return None
        self.log(f"  (first text encoder: #{encoder.node_id}, its 'clip' input is followed)")
        source = self.follow(encoder.inputs.get("clip"), CLIP, None, encoder.seen)
        widget = self.rules.clip_sources.get(source.class_type) if source else None
        if widget is None:
            return None
        layer = self.scalar(source.inputs.get(widget), widget, seen=source.seen)
        try:
            number = float(layer)
        except (TypeError, ValueError):
            return None
        skip = -int(number) if number.is_integer() else 0
        return skip if skip >= 1 else None

    # --- latent size ---------------------------------------------------------

    def latent_size(self, ref):
        """(width, height) if the latent originates from an empty-latent node, otherwise (None, None)."""
        hop = self.follow(ref, LATENT)
        if hop is None:
            return None, None
        if hop.class_type == CR_ASPECT_RATIO and hop.slot == 5:
            # output 5 is the empty latent; outputs 0 and 1 are wired into a size picker, see ``_scalar_of``
            size = self._cr_aspect_size(hop)
            return (None, None) if size is None else size
        if not _is_size_source(hop.class_type, hop.inputs, self.rules):
            return None, None
        width = self.scalar(hop.inputs.get("width"), "width", size=True, seen=hop.seen)
        height = self.scalar(hop.inputs.get("height"), "height", size=True, seen=hop.seen)
        return width, height


# ---------------------------------------------------------------------------
# Main extraction function
# ---------------------------------------------------------------------------


def _safe(func, default):
    """Run one field's extraction; a field that fails gets its "unresolved" value."""
    try:
        return func()
    except Exception:  # noqa: BLE001 - one broken node must not cost the other fields
        return default


def _is_inversion(walker: Walker, hop: Hop) -> bool:
    """A sampler that turns a picture back into noise: by class, or a custom sampler with such a node in its sigmas."""
    rules = walker.rules
    if hop.class_type in rules.inversions:
        return True
    if _sampler_kind(hop.class_type, hop.inputs, rules) in ("custom", "advanced"):
        with walker.quiet():
            return any(sigmas.class_type in rules.inversions for sigmas in walker.walk(hop.inputs.get("sigmas"), SIGMAS))
    return False


class _Pick(NamedTuple):
    """
    The sampler a graph is read from: ``node_id``, ``node`` and the ``reason`` (for the trace).
    ``first``: ``(node_id, node)`` of the first pass, set when seed, steps, CFG, sampler and
    scheduler are read from there and not from ``node``. ``saver``: the output node the
    picture was written by.
    """

    node_id: str
    node: dict
    reason: str
    first: tuple | None = None
    saver: dict | None = None


def _find_output_sampler(walker: Walker):
    """
    The sampler the saved pictures come from, as a ``_Pick``, or None.

    Starts at the output nodes: save nodes first (known classes, then any node with an
    ``images`` input that nothing uses), preview nodes only when no save node leads to a
    sampler; by node id within each group. The first output node with a sampler behind it
    decides. From there the picture is followed back (decode, upscale, encode, …) to the
    latent it started from. Of the samplers on that way, the first pass counts, as in A1111's
    hires fix: the one whose latent comes from an empty-latent node. Without such a start
    (img2img, or an empty latent the rules do not know), the sampler nearest the output
    gives prompt, model and LoRAs, and the one at the start of the way, the first pass,
    gives seed, steps, CFG, sampler and scheduler.
    """
    prompt, rules = walker.prompt, walker.rules
    nodes = {
        nid: node
        for nid, node in prompt.items()
        if isinstance(node, dict) and isinstance(node.get("class_type"), str) and isinstance(node.get("inputs"), dict)
    }
    used = {str(val[0]) for node in nodes.values() for val in node["inputs"].values() if _is_ref(val)}
    saves, others, previews = [], [], []
    for nid, node in sorted(nodes.items(), key=lambda item: _id_key(item[0])):
        cls = node["class_type"]
        if cls in rules.save_classes:
            saves.append((nid, node, rules.save_classes[cls]))
        elif _is_ref(node["inputs"].get("images")):
            if cls in rules.preview_classes:
                previews.append((nid, node, "images"))
            elif nid not in used:
                others.append((nid, node, "images"))
    for nid, node, key in saves + others + previews:
        walker.log(f"output #{nid} {node['class_type']}")
        samplers, start = [], None
        for hop in walker.walk(node["inputs"].get(key), IMAGE):
            if _sampler_kind(hop.class_type, hop.inputs, rules):
                samplers.append(hop)
            start = hop
        if not samplers:
            continue
        saver = node  # whether it holds prompt texts is for ``Walker.saver_text`` to say (``rules.prompt_savers``)
        if start.terminal and _is_empty_latent(start.class_type, rules):
            return _Pick(
                samplers[-1].node_id,
                prompt[samplers[-1].node_id],
                f"first pass: its latent starts at #{start.node_id} {start.class_type}",
                saver=saver,
            )
        nearest, earliest = samplers[0], samplers[-1]
        for index, hop in enumerate(samplers):
            if _is_inversion(walker, hop):  # not a pass of the generation: the first pass is the one after it
                earliest = samplers[index - 1] if index else nearest
                break
        reason = "nearest to the output: no empty latent at the start of its way back"
        first = None
        if earliest is not nearest:
            first = (earliest.node_id, prompt[earliest.node_id])
            reason += f"; seed, steps, CFG, sampler and scheduler of the first pass #{earliest.node_id}"
        return _Pick(nearest.node_id, prompt[nearest.node_id], reason, first, saver)
    return None


def _find_sampler(prompt: dict, rules: Rules):
    """
    The sampler when no output node leads to one, as ``(node_id, node)``, or None: the
    first of the known KSampler classes in the graph (``KSampler`` and ``KSamplerAdvanced``
    before the variants), else the first node by id that has a sampler's inputs.
    """
    sampler_nodes = [
        (nid, node)
        for nid, node in prompt.items()
        if isinstance(node, dict)
        and isinstance(node.get("class_type"), str)
        and node["class_type"] in rules.sampler_classes
    ]
    if sampler_nodes:
        # Prefer KSampler / KSamplerAdvanced over specialised variants
        return next(
            ((nid, n) for nid, n in sampler_nodes if n.get("class_type") in ("KSampler", "KSamplerAdvanced")),
            sampler_nodes[0],
        )
    for nid, node in sorted(prompt.items(), key=lambda item: _id_key(item[0])):
        if isinstance(node, dict) and isinstance(node.get("class_type"), str) and isinstance(node.get("inputs"), dict):
            if _sampler_kind(node["class_type"], node["inputs"], rules):
                return nid, node
    return None


def _ksampler_sources(inputs: dict) -> dict:
    """
    Where a sampler keeps what the extraction needs: edges for ``positive``,
    ``negative``, ``model`` and ``latent``, and for each scalar its stored value (a
    literal or an edge) together with the name of the field. A KSampler has all of
    them as inputs; the samplers below take them from the nodes they are wired to, but
    return the same: the values are those nodes' inputs, resolved to the edge or literal
    there.
    """
    # KSamplerAdvanced and its variants name the seed ``noise_seed``.
    seed_key = "noise_seed" if "noise_seed" in inputs else "seed"
    return {
        "positive": inputs.get("positive"),
        "negative": inputs.get("negative"),
        "model": inputs.get("model"),
        "latent": inputs.get("latent_image"),
        "seed": (inputs.get(seed_key), seed_key),
        **{key: (inputs.get(key), key) for key in ("steps", "cfg", "sampler_name", "scheduler")},
    }


def _sampler_name_source(walker: Walker, ref):
    """``sampler_name`` of a ``sampler`` edge (KSamplerSelect and the like), as a (value, field) pair."""
    hop = walker.follow(ref, SAMPLER)
    name = walker.rules.sampler_nodes.get(hop.class_type, False) if hop else False
    if name is False:
        return None, "sampler_name"
    walker.log(f"  sampler: #{hop.node_id} {hop.class_type}")
    if name is None:
        return hop.inputs.get("sampler_name"), "sampler_name"
    if hop.class_type in walker.rules.sampler_noise_device:
        device = walker.scalar(hop.inputs.get("noise_device"), "noise_device", seen=hop.seen)
        if device not in ("cpu", "gpu"):
            return None, "sampler_name"
        name += "_gpu" if device == "gpu" else ""
    return name, "sampler_name"


def _sigmas_sources(walker: Walker, ref) -> dict:
    """
    Steps and scheduler of a ``sigmas`` edge as (value, field) pairs, and the scheduler's
    ``model`` edge. The scheduler is the node the sigmas come from; passthrough nodes in
    between that change the number of steps leave the steps empty.
    """
    hops = list(walker.walk(ref, SIGMAS))
    source = hops[-1] if hops and hops[-1].terminal and hops[-1].class_type in walker.rules.schedulers else None
    if source is None:
        return {"steps": (None, "steps"), "scheduler": (None, "scheduler"), "model": None}
    walker.log(f"  sigmas: #{source.node_id} {source.class_type}")
    fixed = walker.rules.schedulers[source.class_type]
    resized = any(hop.class_type in walker.rules.sigmas_resizers for hop in hops)
    return {
        "steps": (None if resized else source.inputs.get("steps"), "steps"),
        "scheduler": (source.inputs.get("scheduler") if fixed is None else fixed, "scheduler"),
        "model": source.inputs.get("model"),
    }


def _custom_sources(walker: Walker, inputs: dict) -> dict:
    """``SamplerCustom``: ``sampler`` and ``sigmas`` are nodes, the rest are its own inputs."""
    sigmas = _sigmas_sources(walker, inputs.get("sigmas"))
    seed = (inputs.get("noise_seed"), "noise_seed")
    if _flag(walker.scalar(inputs.get("add_noise"), "add_noise")) is False:
        seed = (None, "noise_seed")  # without noise the seed does nothing
    return {
        "positive": inputs.get("positive"),
        "negative": inputs.get("negative"),
        "model": inputs.get("model"),
        "latent": inputs.get("latent_image"),
        "seed": seed,
        "steps": sigmas["steps"],
        "cfg": (inputs.get("cfg"), "cfg"),
        "sampler_name": _sampler_name_source(walker, inputs.get("sampler")),
        "scheduler": sigmas["scheduler"],
    }


def _advanced_sources(walker: Walker, inputs: dict) -> dict:
    """``SamplerCustomAdvanced``: noise, guider, sampler and sigmas are nodes."""
    sigmas = _sigmas_sources(walker, inputs.get("sigmas"))
    guider = walker.follow(inputs.get("guider"), GUIDER)
    rule = walker.rules.guiders.get(guider.class_type) if guider else None
    given = guider.inputs if rule else {}
    if rule:
        walker.log(f"  guider: #{guider.node_id} {guider.class_type}")
    noise = walker.follow(inputs.get("noise"), NOISE)
    seed_key = walker.rules.noise_seeds.get(noise.class_type) if noise else None
    if noise:
        walker.log(f"  noise: #{noise.node_id} {noise.class_type}")
    return {
        "positive": given.get(rule.positive) if rule and rule.positive else None,
        "negative": given.get(rule.negative) if rule and rule.negative else None,
        # the guider's model; without a known guider the scheduler's, if it has one
        "model": given.get("model") if rule else sigmas["model"],
        "latent": inputs.get("latent_image"),
        "seed": (noise.inputs.get(seed_key) if seed_key else None, "noise_seed"),
        "steps": sigmas["steps"],
        "cfg": (given.get(rule.cfg) if rule and rule.cfg else None, "cfg"),
        "sampler_name": _sampler_name_source(walker, inputs.get("sampler")),
        "scheduler": sigmas["scheduler"],
    }


def _sampler_sources(walker: Walker, node: dict) -> dict:
    """What ``_extract_fields`` reads, for a sampler node of any kind (see ``_sampler_kind``)."""
    inputs = node["inputs"] if isinstance(node.get("inputs"), dict) else {}
    kind = _sampler_kind(node["class_type"], inputs, walker.rules)
    if kind == "custom":
        return _custom_sources(walker, inputs)
    if kind == "advanced":
        return _advanced_sources(walker, inputs)
    return _ksampler_sources(inputs)


# The entries of the sources that are settings of a pass (the rest is prompt, model and latent).
_SETTINGS = ("seed", "steps", "cfg", "sampler_name", "scheduler")


def _extract_fields(walker: Walker, src: dict, saver: dict | None = None) -> dict:
    """
    The result dict for a sampler described by ``src`` (see ``_ksampler_sources``). ``saver``: the
    save node that holds the prompt texts, read where the conditioning gives none (``Walker.saver_text``).
    """

    def field(name, func, default):
        walker.log(f"[{name}]")
        value = _safe(func, default)
        if walker.trace is not None:
            walker.log(f"= {value!r}")
        return value

    def scalar(name):
        value, key = src[name]
        return field(name, lambda: walker.scalar(value, key), None)

    walker.log("[width, height]")
    width, height = _safe(lambda: walker.latent_size(src["latent"]), (None, None))
    walker.log(f"= {width!r} x {height!r}")

    def prompt(name):
        text = field(name, lambda: walker.cond_text(src[name]), "")
        if text or saver is None:
            return text
        return field(f"{name}, from the save node", lambda: walker.saver_text(saver, name, src[name]), "")

    return {
        "positive": prompt("positive"),
        "negative": prompt("negative"),
        "seed": scalar("seed"),
        "steps": scalar("steps"),
        "cfg": scalar("cfg"),
        "sampler_name": scalar("sampler_name"),
        "scheduler": scalar("scheduler"),
        "model_name": field("model_name", lambda: walker.model_name(src["model"]), ""),
        "width": width,
        "height": height,
        "loras": field("loras", lambda: walker.loras(src["model"]), []),
        "clip_skip": field("clip_skip", lambda: walker.clip_skip(src["positive"]), None),
    }


def _extract(prompt, trace: list | None, rules: Rules | None):
    if not isinstance(prompt, dict):
        return None
    if rules is not None and not isinstance(rules, Rules):
        raise TypeError(f"rules must be a Rules object (see load_rules), not {type(rules).__name__}")
    walker = Walker(prompt, trace, rules)
    walker.log("[sampler]")
    found = _safe(lambda: _find_output_sampler(walker), None)
    if found is None:
        fallback = _find_sampler(prompt, walker.rules)
        if fallback is None:
            return None
        found = _Pick(*fallback, "no output node leads to a sampler")
    walker.log(f"sampler #{found.node_id} {found.node['class_type']} ({found.reason})")
    src = _safe(lambda: _sampler_sources(walker, found.node), None)
    if src is None:  # the sampler's inputs could not be read: as if there were none
        walker.log("(the sampler's inputs could not be read)")
        return None
    if found.first is not None:
        first_id, first_node = found.first
        walker.log(f"first pass #{first_id} {first_node['class_type']}")
        first = _safe(lambda: _sampler_sources(walker, first_node), None)
        # the first pass or nothing: the settings of a later pass would be wrong
        src |= {key: (first[key] if first else (None, key)) for key in _SETTINGS}
    return _extract_fields(walker, src, found.saver)


def extract_from_prompt(prompt: dict, rules: Rules | None = None) -> dict | None:
    """
    Find the sampler that made the saved picture in the ComfyUI graph and extract all
    relevant generation parameters. Returns None when no sampler node is found or the
    input is not a prompt dict. Which sampler counts: see ``_find_output_sampler``
    (without an output node leading to one, ``_find_sampler``).

    ``prompt`` is the parsed ComfyUI API prompt (node id -> {"class_type", "inputs"}).
    ``rules`` are the node classes known to the walk: ``DEFAULT_RULES`` when None, else what
    ``DEFAULT_RULES.extend(data)`` or ``load_rules(path)`` made of them (a ``Rules`` object only,
    anything else is a ``TypeError``). The returned dict always has these keys; a value that cannot be resolved (or
    whose extraction fails) is "" (text fields), None (scalars) or [] (loras):

    - ``positive``, ``negative``: prompt text (str); where the conditioning gives none, the text at
      the ``positive`` / ``negative`` input of the Image Saver node that saved the picture (see
      ``Walker.saver_text``)
    - ``seed``, ``steps``, ``cfg``: as stored in the graph (int / float, rarely str)
    - ``sampler_name``, ``scheduler``: str or None

    These five are those of the first pass when the graph has several (see ``_find_output_sampler``).
    - ``model_name``: checkpoint / unet file name as in the graph (str)
    - ``width``, ``height``: latent size, None if not from an empty-latent node
    - ``loras``: list of (name, weight) tuples on the sampler's model chain
    - ``clip_skip``: int >= 1 from the ``CLIPSetLastLayer`` on the clip path of the positive
      prompt's first text encoder (-2 is 2), None without one
    """
    return _extract(prompt, None, rules)


def trace_from_prompt(prompt: dict, rules: Rules | None = None):
    """``(info, lines)``: ``extract_from_prompt`` (with the same ``rules``) and the path it took, as text lines."""
    trace: list = []
    return _extract(prompt, trace, rules), trace


# ---------------------------------------------------------------------------
# A1111 output formatting
# ---------------------------------------------------------------------------


def model_basename(model_name) -> str:
    """Checkpoint name without folder (``/`` or ``\\``) and final extension."""
    if not isinstance(model_name, str):
        return ""
    return PurePosixPath(model_name.replace("\\", "/")).stem


def lora_entries(info: dict):
    """
    The LoRAs of ``info`` as ``(stem, weight)`` pairs, ``weight`` a float: the
    name without folder and weight-file extension, the weight formatted with
    ``%g`` (1 when it is not a number). The single source for the prompt tags
    and for the IIB adapter's LoRA list.
    """
    out = []
    for name, weight in info.get("loras") or []:
        try:
            w = float(f"{float(weight):g}")
        except (TypeError, ValueError):
            w = 1.0
        out.append((_lora_stem(name), w))
    return out


def _lora_tags(info: dict) -> str:
    """Render collected LoRAs as A1111 ``<lora:name:weight>`` tags. IIB (and its
    webui "Resources" panel) reads LoRAs from these prompt tags, so emitting them
    surfaces the graph's LoRAs the same way A1111 metadata would."""
    return " ".join(f"<lora:{stem}:{w:g}>" for stem, w in lora_entries(info))


def a1111_prompt_text(info: dict, lora_separator: str = " ") -> str:
    """
    Positive prompt (with LoRA tags) and ``Negative prompt:`` line, no parameters
    line. ``lora_separator`` goes between the positive text and the LoRA tags.
    """
    lines = []
    positive = (info.get("positive") or "").strip()
    lora_tags = _lora_tags(info)
    if lora_tags:
        positive = f"{positive}{lora_separator}{lora_tags}" if positive else lora_tags
    if positive:
        lines.append(positive)

    neg = (info.get("negative") or "").strip()
    if neg:
        lines.append(f"Negative prompt: {neg}")
    return "\n".join(lines)


def a1111_params(info: dict, resources: dict | None = None):
    """The A1111 parameters line as ordered ``(key, value)`` string pairs (the
    keys ``Steps``, ``Sampler``, ``Schedule type`` (only with a sampler), ``CFG scale``,
    ``Seed``, ``Size``, ``Model``, ``Clip skip`` (only above 1, as A1111 writes it)).
    ``resources`` (see ``image_saver_resources``) adds ``Model hash`` before ``Model``
    and ``Hashes``, ``Lora hashes`` and ``Civitai resources`` after ``Clip skip``; the
    values are plain strings, JSON compact."""
    parts = []
    if info.get("steps") is not None:
        parts.append(("Steps", f"{info['steps']}"))
    if info.get("sampler_name"):
        parts.append(("Sampler", f"{info['sampler_name']}"))
        if info.get("scheduler"):
            parts.append(("Schedule type", f"{info['scheduler']}"))
    if info.get("cfg") is not None:
        parts.append(("CFG scale", f"{info['cfg']}"))
    if info.get("seed") is not None:
        parts.append(("Seed", f"{info['seed']}"))
    if info.get("width") and info.get("height"):
        parts.append(("Size", f"{info['width']}x{info['height']}"))
    res = _resource_values(resources)
    if "Model hash" in res:
        parts.append(("Model hash", res["Model hash"]))
    model = model_basename(info.get("model_name"))
    if model:
        parts.append(("Model", model))
    clip_skip = info.get("clip_skip")
    if isinstance(clip_skip, int) and not isinstance(clip_skip, bool) and clip_skip > 1:
        parts.append(("Clip skip", f"{clip_skip}"))
    parts.extend((key, res[key]) for key in _QUOTED_KEYS if key in res)
    return parts


def format_a1111(info: dict, resources: dict | None = None) -> str:
    """Format extracted generation fields as an A1111-style parameters string.
    The values of ``Hashes``, ``Lora hashes`` and ``Civitai resources`` are written
    as JSON strings, so that readers splitting the line at commas keep them whole."""
    lines = []
    text = a1111_prompt_text(info)
    if text:
        lines.append(text)
    params = a1111_params(info, resources)
    if params:
        lines.append(", ".join(
            f"{k}: {json.dumps(v, ensure_ascii=False) if k in _QUOTED_KEYS else v}" for k, v in params
        ))
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# Resources from an A1111 ``parameters`` chunk (Image Saver)
# ---------------------------------------------------------------------------
#
# Some ComfyUI images (node "Image Saver", comfyui-image-saver) carry a
# ``parameters`` text chunk next to the ``prompt`` graph. The graph stays the source
# of the generation fields; only the resources are taken from the text: model
# hash, hashes of model / LoRAs / embeddings and the Civitai resource list.

_QUOTED_KEYS = ("Hashes", "Lora hashes", "Civitai resources")
_RESOURCE_KEYS = {
    "model hash": "model_hash",
    "hashes": "hashes",
    "lora hashes": "lora_hashes",
    "civitai resources": "civitai_resources",
}
_RE_SETTING_KEY = re.compile(r"\s*([\w ]+):[ \t]*")
_RE_NEXT_SETTING = re.compile(r",\s*[\w ]+:(?:\s|$)")
_RE_VALUE_END = re.compile(r"\s*(?:,|$)")
_RE_NAME_HASH = re.compile(r"\s*([^,]+?):\s*([0-9A-Za-z]+)\s*(?:,|$)")
_JSON = json.JSONDecoder()


def _compact(value) -> str:
    return json.dumps(value, separators=(",", ":"), ensure_ascii=False)


def _settings_line(text: str):
    """The last line that starts with ``Steps: ``, else None."""
    for line in reversed(text.splitlines()):
        if line.startswith("Steps: "):
            return line
    return None


def _parse_settings(line: str) -> dict:
    """
    The ``Key: value`` pairs of an A1111 settings line, keys lower-case, the first
    of a repeated key wins. A value starting with ``{``, ``[`` or ``"`` is read as
    JSON (so commas inside it do not split it), if it is valid and followed by a
    comma or the end of the line; any other value ends at the next ``, Key: ``.
    JSON values come back decoded, the rest as stripped strings.
    """
    out = {}
    pos, end = 0, len(line)
    while pos < end:
        key = _RE_SETTING_KEY.match(line, pos)
        if not key:
            comma = line.find(",", pos)
            if comma < 0:
                break
            pos = comma + 1
            continue
        pos = key.end()
        value, after = None, None
        if pos < end and line[pos] in '{["':
            try:
                value, after = _JSON.raw_decode(line, pos)
            except (ValueError, RecursionError):  # deep nesting: RecursionError up to 3.11
                after = None
            tail = _RE_VALUE_END.match(line, after) if after is not None else None
            if tail:
                pos = tail.end()
            else:
                after = None
        if after is None:
            nxt = _RE_NEXT_SETTING.search(line, pos)
            stop = nxt.start() if nxt else end
            value = line[pos:stop].strip()
            pos = stop + 1
        out.setdefault(key.group(1).strip().lower(), value)
    return out


def _json_value(value):
    """``value`` itself, or what it decodes to when it is a string holding JSON."""
    if isinstance(value, str):
        try:
            return json.loads(value)
        except (ValueError, RecursionError):
            return None
    return value


def image_saver_resources(parameters) -> dict:
    """
    Resources from the A1111 ``parameters`` text of an image, as a dict that has
    only the entries found (``{}`` for no text, no settings line or nothing usable;
    never raises on malformed text):

    - ``model_hash``: str
    - ``hashes``: dict, name -> hash (``Hashes``: ``model``, ``LORA:<name>``, ``embed:<name>``)
    - ``lora_hashes``: dict, name -> hash (``Lora hashes: "name: hash, …"``)
    - ``civitai_resources``: list of dicts (``Civitai resources``), any element form

    Both forms of Image Saver are read: the older one has only ``Civitai resources``
    (JSON array, not quoted), the newer one all four, ``Hashes`` as compact JSON and
    ``Lora hashes`` quoted. Prompt, sampler, seed and the other settings are ignored.
    """
    if not isinstance(parameters, str):
        return {}
    try:
        line = _settings_line(parameters)
        settings = _parse_settings(line) if line else {}
        found = {name: settings[key] for key, name in _RESOURCE_KEYS.items() if key in settings}
        out = {}
        model_hash = found.get("model_hash")
        if isinstance(model_hash, str) and model_hash:
            out["model_hash"] = model_hash
        hashes = _json_value(found["hashes"]) if "hashes" in found else None
        if isinstance(hashes, dict):
            hashes = {str(k): str(v) for k, v in hashes.items() if isinstance(v, (str, int)) and str(v)}
            if hashes:
                out["hashes"] = hashes
        lora_hashes = found.get("lora_hashes")
        if isinstance(lora_hashes, str):
            pairs = {name.strip(): value for name, value in _RE_NAME_HASH.findall(lora_hashes)}
            if pairs:
                out["lora_hashes"] = pairs
        resources = _json_value(found["civitai_resources"]) if "civitai_resources" in found else None
        if isinstance(resources, list):
            resources = [item for item in resources if isinstance(item, dict) and item]
            if resources:
                out["civitai_resources"] = resources
        return out
    except Exception:  # noqa: BLE001 - a broken chunk must never fail the caller
        return {}


def _resource_values(resources) -> dict:
    """``image_saver_resources`` output as ``{A1111 key: string}``, plain (unquoted)."""
    if not isinstance(resources, dict):
        return {}
    out = {}
    if resources.get("model_hash"):
        out["Model hash"] = str(resources["model_hash"])
    if resources.get("hashes"):
        out["Hashes"] = _compact(resources["hashes"])
    if resources.get("lora_hashes"):
        out["Lora hashes"] = ", ".join(f"{name}: {value}" for name, value in resources["lora_hashes"].items())
    if resources.get("civitai_resources"):
        out["Civitai resources"] = _compact(resources["civitai_resources"])
    return out


# ---------------------------------------------------------------------------
# Command line: python3 graphwalk.py <image.png | prompt.json> [--trace] [--rules FILE]
# ---------------------------------------------------------------------------

PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"


def png_text_chunks(data: bytes):
    """``{keyword: text}`` of the tEXt, zTXt and iTXt chunks of a PNG (standard library only)."""
    chunks = {}
    pos = len(PNG_SIGNATURE)
    while pos + 8 <= len(data):
        length, kind = struct.unpack(">I4s", data[pos : pos + 8])
        body = data[pos + 8 : pos + 8 + length]
        pos += 12 + length  # length, type, data, crc
        try:
            if kind == b"tEXt":
                key, _, text = body.partition(b"\x00")
                chunks[key.decode("latin-1")] = text.decode("latin-1")
            elif kind == b"zTXt":
                key, _, rest = body.partition(b"\x00")
                chunks[key.decode("latin-1")] = zlib.decompress(rest[1:]).decode("latin-1")
            elif kind == b"iTXt":
                key, _, rest = body.partition(b"\x00")
                compressed = rest[0]
                _lang, _, rest = rest[2:].partition(b"\x00")
                _translated, _, text = rest.partition(b"\x00")
                chunks[key.decode("utf-8")] = (zlib.decompress(text) if compressed else text).decode("utf-8")
        except (ValueError, zlib.error, IndexError):
            continue
        if kind == b"IEND":
            break
    return chunks


def load_prompt(path: str):
    """The ``prompt`` graph from a PNG (its ``prompt`` chunk) or a JSON file, or None."""
    with open(path, "rb") as fh:
        data = fh.read()
    if data.startswith(PNG_SIGNATURE):
        raw = png_text_chunks(data).get("prompt")
        if raw is None:
            return None
        data = raw.encode("utf-8")
    graph = json.loads(data)
    if isinstance(graph, dict) and isinstance(graph.get("prompt"), dict) and "class_type" not in graph["prompt"]:
        graph = graph["prompt"]  # {"prompt": {...}} as ComfyUI's queue endpoint takes it
    return graph if isinstance(graph, dict) else None


USAGE = "usage: python3 graphwalk.py <image.png | prompt.json> [--trace] [--rules FILE]"


def main(argv=None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    trace, rules_path, rules_given, paths = False, None, 0, []
    while args:
        arg = args.pop(0)
        if arg == "--trace":
            trace = True
        elif arg == "--rules" and args:
            rules_path, rules_given = args.pop(0), rules_given + 1
        elif arg.startswith("--rules="):
            rules_path, rules_given = arg[len("--rules=") :], rules_given + 1
        else:
            paths.append(arg)
    if len(paths) != 1 or paths[0].startswith("-") or rules_path == "" or rules_given > 1:
        print(USAGE, file=sys.stderr)
        return 2
    rules = None
    if rules_path is not None:
        try:
            rules = load_rules(rules_path)
        except OSError as exc:
            print(f"cannot read {rules_path}: {exc}", file=sys.stderr)
            return 2
        except RulesError as exc:
            print(exc, file=sys.stderr)
            return 2
    try:
        prompt = load_prompt(paths[0])
    except (OSError, ValueError) as exc:
        print(f"cannot read {paths[0]}: {exc}", file=sys.stderr)
        return 2
    if prompt is None:
        print("no ComfyUI 'prompt' graph found", file=sys.stderr)
        return 1
    info, lines = trace_from_prompt(prompt, rules)
    if info is None:
        print("no known sampler node in the graph", file=sys.stderr)
        return 1
    print("\n".join(lines) if trace else format_a1111(info))
    return 0


if __name__ == "__main__":
    sys.exit(main())
