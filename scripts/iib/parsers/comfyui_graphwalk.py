"""
IIB side of the graph-walk ComfyUI parser (see ``graphwalk.py``, which has no IIB
dependency): builds what IIB stores for an image from the fields ``graphwalk``
extracted from the ComfyUI ``prompt`` graph. Reading the ``prompt`` chunk from the
image and falling back to the older parsing code is up to ``ComfyUIParser``.

- the prompt tags come from IIB's ``parse_prompt``; meta and the LoRA list are built
  from the extracted fields directly
"""

import re

from scripts.iib.parsers import graphwalk
from scripts.iib.parsers.model import ImageGenerationInfo, ImageGenerationParams
from scripts.iib.tool import parse_prompt, re_parens, unique_by

_RE_IMAGESIZE = re.compile(r"^(\d+)x(\d+)$")


def read_resources(img) -> dict:
    """
    Resources (model hash, hashes, Civitai resources) from the A1111 ``parameters``
    chunk some ComfyUI PNGs carry next to the ``prompt`` graph (Image Saver), or {}.
    Nothing but resources is taken from it, and a missing or broken chunk never
    fails the parse.
    """
    try:
        if img.format != "PNG":
            return {}
        return graphwalk.image_saver_resources(img.info.get("parameters"))
    except Exception:  # noqa: BLE001 - resources are optional
        return {}


def _meta_from_info(info: dict, resources: dict) -> dict:
    """
    IIB's ``meta`` dict, built from the extracted fields. Same keys and string
    values as ``parse_generation_parameters`` yields from the parameters line
    (an ``WxH`` value is split into ``Size-1`` / ``Size-2``), but independent of
    how many parameters could be resolved.
    """
    meta = {}
    for key, value in graphwalk.a1111_params(info, resources):
        size = _RE_IMAGESIZE.match(value)
        if size:
            meta[f"{key}-1"], meta[f"{key}-2"] = size.group(1), size.group(2)
        else:
            meta[key] = value
    meta["Source Identifier"] = "ComfyUI"
    return meta


def _iib_lora_name(stem: str) -> str:
    """A LoRA name the way IIB's parse_prompt turns it into a tag name."""
    return re_parens.sub("", stem.replace("-", " ").replace("_", " "))


def _prompt_tags(info: dict) -> dict:
    """
    ``pos_prompt``, ``lora`` and ``lyco`` as ``parse_generation_parameters`` yields
    them for the positive prompt: IIB's ``parse_prompt`` on the prompt text, then
    the same de-duplication. IIB splits tags at commas only, so the LoRA tags get a
    comma in front: without it the last phrase and the first ``<lora:…>`` tag
    would form one tag, and the phrase be lost.
    """
    text = graphwalk.a1111_prompt_text(info | {"negative": ""}, lora_separator=", ")
    parsed = parse_prompt("\n".join(line.strip() for line in text.split("\n")))
    return {
        "pos_prompt": unique_by(parsed["pos_prompt"]),
        "lora": unique_by(parsed["lora"], lambda x: x["name"].lower()),
        "lyco": unique_by(parsed["lyco"], lambda x: x["name"].lower()),
    }


def _merge_loras(info: dict, text_loras) -> list:
    """
    The LoRA list for IIB's indexer (``[{"name", "value"}]``): the graph's LoRAs
    first, then those IIB found as ``<lora:…>`` tags in the prompt text, de-duplicated
    by lower-case name. IIB's own tag regex misses negative weights and names with
    characters like ``+`` or ``'``, so the graph's LoRAs are not left to it.
    """
    merged, seen = [], set()
    graph = [{"name": _iib_lora_name(stem), "value": w} for stem, w in graphwalk.lora_entries(info)]
    for entry in graph + list(text_loras or []):
        key = entry["name"].lower()
        if entry["name"].strip() and key not in seen:
            seen.add(key)
            merged.append(entry)
    return merged


def parse(prompt: dict, resources: dict, width: int, height: int) -> ImageGenerationInfo | None:
    """
    The result for a ComfyUI ``prompt`` graph, or None when it has no sampler graphwalk
    knows (the caller then parses the image the older way).
    """
    info = graphwalk.extract_from_prompt(prompt)
    if not info:
        return None
    a1111 = graphwalk.format_a1111(info, resources)
    # "Source Identifier" must appear on the metadata line to match ComfyUIParser behaviour.
    a1111 = (a1111 + ", Source Identifier: ComfyUI") if a1111 else "Source Identifier: ComfyUI"

    # The parameters line may hold fewer than the three ``key: value`` pairs IIB
    # needs to recognise it, so prompt tags come from IIB's ``parse_prompt`` on
    # the prompt text and meta and LoRAs from the extracted fields.
    meta = _meta_from_info(info, resources)
    params = {"meta": meta, **_prompt_tags(info)}
    params["lora"] = _merge_loras(info, params["lora"])
    # Structured resources for consumers of ``extra``; not tags (IIB tags only
    # the meta keys it lists), and the meta strings carry them too.
    params.update(resources)
    return ImageGenerationInfo(
        a1111,
        ImageGenerationParams(
            meta=meta | {"final_width": width, "final_height": height},
            pos_prompt=params["pos_prompt"],
            extra=params,
        ),
    )
