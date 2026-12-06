# ComfyUI Graph Walk

IIB parses ComfyUI images by following the workflow graph that is stored in the image: from the node that saved the picture back to the sampler that made it, and from there to the nodes that supplied each value. This page describes what the walk reads, where it deliberately leaves a value empty, how images fall back to the previous code, and how to teach it nodes of your own.

The previous parser read steps and sampler name from the sampler node and the model from the node wired to its model input, and guessed prompts from the text widgets it found along the way. Seed, CFG scale, scheduler, clip skip and image size were not read from the graph, and a value that came through another node was wrong or missing (a LoRA loader between checkpoint and sampler, for example, hid the model).

- [How the walk works](#how-the-walk-works)
- [Several samplers: hires fix, refiner, detailer](#several-samplers-hires-fix-refiner-detailer)
- [Image size](#image-size)
- [Unknown text nodes](#unknown-text-nodes)
- [Prompts from an Image Saver node](#prompts-from-an-image-saver-node)
- [Image Saver and the A1111 text](#image-saver-and-the-a1111-text)
- [Tags and variants](#tags-and-variants)
- [Images that are already indexed](#images-that-are-already-indexed)
  - [Parse the images again](#parse-the-images-again)
- [Fallback to the previous code](#fallback-to-the-previous-code)
- [Nodes of your own](#nodes-of-your-own)
- [Debugging with `--trace`](#debugging-with---trace)

## How the walk works

The walk starts at the output nodes of the graph: save nodes first (known classes such as `SaveImage` or `Image Saver`, then any other node with an `images` input that nothing else uses), preview nodes only if no save node leads to a sampler. Within each group nodes are taken by id, and the first output node with a sampler behind it decides. From there the picture is followed back through decode, upscale and encode nodes to the latent it started from, and the sampler is read.

A sampler is a known sampler class (`KSampler`, `KSamplerAdvanced`, the Efficiency and Tiled variants, `SamplerCustom`, `SamplerCustomAdvanced`) or any other node with a sampler's inputs. If no output node leads to a sampler, the graph is searched for one: `KSampler` or `KSamplerAdvanced` first, then the other known classes, then any node with a sampler's inputs. A graph without any sampler the walker knows is parsed by the [previous code](#fallback-to-the-previous-code).

From the sampler, each value is followed back through the nodes that merely pass it on, until the node that really is its source. Reroute, LoRA loader, conditioning, switch, text and value nodes are passed through, so these fields are read where they come from:

- prompts (positive and negative), also joined from several encoders (SDXL's global and local prompt, Flux's CLIP-L and T5 prompt; equal texts count once)
- model (checkpoint or unet file) and LoRAs on the model chain
- seed, steps, CFG scale, sampler, scheduler (also from the nodes behind a custom sampler: guider, noise, sampler and sigmas nodes)
- clip skip (from the `CLIPSetLastLayer` on the clip path of the positive prompt)
- image size (see [Image size](#image-size))

A switch flag is read from a `ComfyMathExpression` node when its expression is a simple comparison (an operand — a letter variable, taken from the node's `values.<name>` inputs, or a number — then `==`, `!=`, `<`, `<=`, `>` or `>=`, then another operand); anything else leaves the flag empty.

IIB does not write hires fields. A value that cannot be resolved stays empty instead of being guessed: a node the walker has no rule for ends the path, and the value stays empty rather than being taken from a neighbouring widget (see [Unknown text nodes](#unknown-text-nodes)). A field that fails to resolve costs only itself; the other fields are still read.

The graph is read from the `prompt` data of PNG, WEBP and JPEG images.

## Several samplers: hires fix, refiner, detailer

If a graph has several samplers on the way from the output back to the latent, the one that made the saved picture is read, and which pass counts depends on where the way back ends:

- **The first pass starts at an empty latent the walker knows** (`EmptyLatentImage` and the other empty-latent nodes, and `CR Aspect Ratio` with its `empty_latent` output): everything comes from that pass, as A1111 writes it for a hires fix.
- **Otherwise** (img2img, or a start the walker does not know): prompts, model and LoRAs come from the sampler nearest the output, and only seed, steps, CFG scale, sampler and scheduler from the first pass, the sampler at the start of the way.

An inversion is never a first pass: a sampler such as `BNK_Unsampler`, or a custom sampler whose sigmas pass through a `FlipSigmas` node, turns a picture back into noise. The search for the first pass stops there and takes the sampler after it.

## Image size

The size is the size of the empty latent the sampler starts from (the empty-latent classes the walker knows, and any other node named `Empty…Latent…` with `width` and `height` inputs). It is not the size after a hires-fix upscale. If the latent does not come from such a node (img2img, for example), the walk gives no size; the size of the image file is stored separately as the final size.

Width and height can come from a size picker wired to the empty-latent node: the walker takes the first `W×H` in a string widget of the picker (a preset label such as `Portrait 2:3 · 1152×1728 · 1.9 MP`), else the widget whose name contains `width` or `height` (`custom_width`, `custom_height`).

The `ResolutionSelector` node of ComfyUI has no width and height widgets; it calculates them. The walker does the same sum from the node's inputs: the pixels of `megapixels` MP (of 1024 × 1024) in the ratio of `aspect_ratio`, each side rounded to `multiple`. The ratio labels are the eight ComfyUI offers (`1:1 (Square)`, `2:3 (Portrait Photo)`, `3:2 (Photo)`, `3:4 (Portrait Standard)`, `4:3 (Standard)`, `9:16 (Portrait Widescreen)`, `16:9 (Widescreen)`, `21:9 (Ultrawide)`). The size stays empty if an input is missing or does not resolve, if the label is not one of these, or if `multiple` is missing: a ComfyUI from before 2026-06-08 has no `multiple` input.

The `CR Aspect Ratio` node of Comfyroll sets its size from `aspect_ratio`: a `custom` label takes the `width` and `height` widgets (wired or literal), any other label carries a size at its end (`SDXL - 3:4 portrait 896x1152`). Then `swap_dimensions` with `On` swaps the sides, and `prescale_factor` multiplies each side with `int` (truncation, not rounding); `upscale_factor` is only passed on. The node can feed the sampler directly through its `empty_latent` output (slot 5), or act as a size picker, its `width` (slot 0) and `height` (slot 1) wired into an empty-latent node; both connections give the same size. The size stays empty if the label is neither `custom` nor carrying a size, if `swap_dimensions` is not `On` or `Off`, if `prescale_factor` is not a number above 0 (a bool does not count), or if an input does not resolve: unlike the node, an unknown label without a size does not fall back to the widgets. Outputs 2 to 4 (`upscale_factor`, `prescale_factor`, `batch_size`) and `show_help` carry no size.

## Unknown text nodes

For a node it has no rule for, the walker reads text only from its `value`, `text`, `string`, `populated_text` or `trigger_words` widget. If a prompt comes through a node that keeps its text elsewhere, for example a node `MyPrompter` with a `prompt` input, the prompt of those images is empty. The previous code guessed it from any text-like widget. This is intended: no prompt is better than a wrong one.

A node that builds its text from several inputs (`StringConcatenate`, `StringFunction`, `RegexReplace`) gives no text at all as soon as one of its inputs does not resolve: half a text looks like the whole one. The prompt stays empty; the Image Saver fallback can fill it, see [Prompts from an Image Saver node](#prompts-from-an-image-saver-node).

A rule for the node reads it again, see [Nodes of your own](#nodes-of-your-own): `{"text_passthrough": {"MyPrompter": "prompt"}}`. The trace shows where a path ends at a node like this (`(end)`), see [Debugging with `--trace`](#debugging-with---trace).

## Prompts from an Image Saver node

Where the conditioning path of a prompt is left open, the prompt is taken from the node that saved the picture, if it is an Image Saver node. The path is open when it

- ends at a node the walker does not know,
- ends at a dead end, or
- ends at a text that does not resolve.

The saver nodes are `Image Saver`, and `Image Saver Simple` whose `metadata` input comes from an `Image Saver Metadata`. The text at the saver's connected `positive` or `negative` input is then the prompt. It only fills what is open. It does not apply:

- to a text that the graph makes empty itself (an empty text),
- to a path that ends in a node that blanks the conditioning on purpose (`ConditioningZeroOut`),
- to a sampler or guider without that input (`BasicGuider` has no negative prompt),
- to `Image Saver (From Pipe)`, whose pipe can be edited on the way, so that the texts are not at one node,
- to a literal in the saver's widget: only a connected input counts, a literal is a leftover of the widget.

The A1111 text of the image is not read for the prompts.

## Image Saver and the A1111 text

PNGs that carry an A1111 `parameters` text next to the graph (Image Saver and similar nodes) are read from the graph. Only the resources in that text are taken from it:

| Text | Stored as |
|---|---|
| model hash | `Model hash` |
| hashes of model, LoRAs and embeddings | `Hashes` |
| LoRA hashes | `Lora hashes` |
| Civitai resources | `Civitai resources` |

Both forms of Image Saver are read: the older one has only `Civitai resources`, the newer one all four.

Sampler and scheduler are therefore the ComfyUI names (`euler`, `Schedule type: normal`), not the spelling in the text (`Euler`), and fields that only the text has (`Version`, `Denoising strength`) are not taken.

Resources are read from PNG only. A WEBP or JPEG with an A1111 text in the EXIF UserComment next to the graph has none of them: it gets no `Model hash`, `Hashes`, `Lora hashes` and `Civitai resources`.

## Tags and variants

The `Model` of a graph is the file name without folder and extension (`sd_xl_base_1.0`, not `SDXL/sd_xl_base_1.0.safetensors`), and so is the `Model` tag. The `Sampler` tag of an Image Saver image is the ComfyUI name (`euler`, not `Euler`).

Seeds of ComfyUI images come from the graph: an image has one when the walk can resolve it. It can be missing, for example when the seed comes from a node the walker does not know. Images without a seed take no part in seed variants and parameter variants.

## Images that are already indexed

Images that are already indexed keep the metadata they were indexed with until they are indexed again. Tags and the metadata that image variants read are made when an image is indexed. In a library that is only partly re-indexed, the `Model` and `Sampler` tags and the parameter variants therefore mix the old and the new values. "Rebuild image index" renews the automatic tags from a new parse, but not the metadata stored with the image, which the detail panel shows and the variants read; that is renewed only when the image is indexed again.

The same holds after a change to the rules file: images parsed before the change are not updated.

### Parse the images again

`reparse_comfyui.py` in IIB's root folder parses the ComfyUI images of an existing library again, in place. Custom tags and likes stay. You need it only if you want the images indexed before the update to show the new values; images indexed from now on are parsed anew anyway.

1. **Stop IIB.**
2. Open a terminal in IIB's folder (the one with `app.py`), with the Python environment IIB runs in.
3. Look first, nothing is changed:
   ```
   python reparse_comfyui.py
   ```
   It prints how many ComfyUI images the database holds and how many of their files it finds.
4. Parse them again:
   ```
   python reparse_comfyui.py --force
   ```
   It first copies the database next to the original (`iib.db.bak-<date>`), then prints its progress every 500 images. You can interrupt it and start it again.
5. **Start IIB.**

To try it on a few images first, add `--limit 20`. The database is the one IIB uses: `--db_path`, else the environment variable `IIB_DB_PATH`, else `iib.db` in the current folder. Images whose metadata you edited by hand in IIB are left alone. Images whose file is not found (moved, deleted, folder not mounted) are skipped.

<details>
<summary>IIB in Docker</summary>

The script has to see the same database and the same image folders as IIB, so run it in a container with the same volumes and environment, while IIB itself is stopped. With Docker Compose, in the folder of your `compose.yaml` and with the name of your IIB service:

```
docker compose stop <service>
docker compose run --rm <service> python reparse_comfyui.py
docker compose run --rm <service> python reparse_comfyui.py --force
docker compose start <service>
```

The script is in the image only if the image was built from a version that contains it.
</details>

<details>
<summary>What it does</summary>

For every ComfyUI image of the database whose file exists, it empties the stored date of the image and lets IIB's own indexer parse the file again. The indexer then removes the image's automatic tags (model, sampler, LoRA, prompt, ...), writes the new metadata and tags into the same row and restores the date, so custom tags and likes, which hang on the row, stay. Afterwards it counts the automatic tags again and removes those that no image has any more (an old sampler name, say), as the re-parse does not count them down. Custom tags are not touched.
</details>

## Fallback to the previous code

These images are parsed by the code that was used before the graph walk:

- images without a sampler the walker knows (the log gets an info line),
- images without a usable `prompt` graph (an A1111 text only, for example),
- images the walk fails on (the log gets a warning with the reason).

The previous code reads steps and sampler name from the sampler node and the model from the node wired to its model input, and guesses the prompts from the text widgets it finds along the way. It reads no seed, CFG scale, scheduler or size from the graph.

With `IIB_COMFYUI_EXTRACT_ALL_PROMPTS=true`, that code is used for every ComfyUI image: the graph walk is off, and with it the rules file. The setting is described in `.env.example`; note that it also merges all prompts into the positive prompt.

## Nodes of your own

Nodes that the walker does not know (your own, or from a node pack that is not covered) are added with a JSON rules file.

1. Write the file. The keys are the names of the rule tables, for example:

   ```json
   {
     "text_passthrough": {"MyPromptNode": "prompt"},
     "save_classes": {"MySaveNode": "images"},
     "cond_blank": ["MyZeroOutNode"]
   }
   ```

   Here `MyPromptNode` hands on the text of its `prompt` input, `MySaveNode` is an output node that takes its picture from `images`, and `MyZeroOutNode` discards the conditioning that goes through it.

2. Set `IIB_COMFYUI_PARSER_RULES` to the absolute path of the file (inside the container if IIB runs in one) and restart IIB.

3. Re-index the images that were parsed before; they are not updated by themselves.

The file is read once, when the first ComfyUI image is parsed, also when several images are parsed at the same time. If the variable is unset or empty, only the built-in node classes are known and there is no message. When the file is read, the log shows how many entries it added to the built-in ones.

### The rule tables

A table that is a set of classes is written as a list of class names. Every other table maps a class to an entry. The form of an entry:

| Table | Entry |
|---|---|
| `sampler_classes`, `preview_classes`, `cond_passthrough`, `cond_combine`, `cond_blank`, `clip_passthrough`, `latent_size_classes`, `sampler_noise_device`, `sigmas_passthrough`, `sigmas_resizers`, `show_passthrough`, `inversions` | list of class names |
| `custom_samplers` | `"custom"` or `"advanced"` |
| `save_classes`, `clip_sources`, `text_passthrough`, `value_passthrough` | a name (the input or widget) |
| `text_encoders`, `model_loaders` | list of names |
| `output_widgets` | list of names, `null` for an output slot that carries nothing |
| `noise_seeds`, `sampler_nodes`, `schedulers`, `prompt_savers` | a name or `null` |
| `guiders` | object with the input names `positive`, `negative`, `cfg` |
| `switches` | object with the fields of a switch, starting with `kind` |

What each table means, the built-in entries, and the exact form of the entries (`Rules.extend`) are in `scripts/iib/parsers/graphwalk.py`: the class tables at the top of the file and `Rules.extend`.

### What is checked

The file only adds classes. A class that a built-in rule already reads differently is an error, and so is a class the code of the walker treats by name (`Reroute`, the LoRA loaders, `ResolutionSelector`, `CR Aspect Ratio`, `ComfyMathExpression`, and others); the same entry that already exists is fine. Further errors are an unknown table name (a typo such as `text_passtrough`; the message suggests the closest name), a wrong form of an entry, a key that appears twice in one object, and a file that is not valid JSON or UTF-8.

The file is checked as a whole. If it cannot be read or has any wrong entry, none of it applies: the built-in classes are used, and the log shows a warning that lists the problems (the first ten, each cut short). The warning is also written if the variable names a file that does not exist. Loading the rules never keeps an image from being parsed.

## Debugging with `--trace`

`graphwalk.py` can be run on its own, with the Python standard library only, to see what the walk makes of a graph and which way it took for each field:

```bash
python3 scripts/iib/parsers/graphwalk.py <image.png | prompt.json> [--trace] [--rules FILE]
```

Run it from the IIB directory (inside the container if IIB runs in one). The input is a PNG with a ComfyUI `prompt` chunk or a JSON file with the graph in the API format, either the graph itself or wrapped in `{"prompt": {…}}` as ComfyUI's queue endpoint takes it.

- Without `--trace`, it prints the result as an A1111 text: the prompts and the parameter line (without the resources from an A1111 text, see above).
- With `--trace`, it prints the path taken for every field. `[positive]`, `[seed]` and so on start a field, `-> #6 KSampler[0]` is a node the path reaches (`#` is the node id, `[0]` the output slot, the word before the arrow the input the path came through), and `(end)` marks where the path stopped because the node is the source or is not known. Indented lines belong to a deeper step, `= value` is the result of the field, and notes in parentheses give the reason for a decision, for example `(generic: unknown node, its 'conditioning' input is followed)` or why a sampler was chosen. An empty `= ''` after a path that ends at a node of your own is the sign that it needs a rule.
- `--rules FILE` adds the classes of a rules file, so that a file can be tried before IIB reads it. A file with errors is reported with all of them.

The exit code is 0 on success, 1 if the file has no ComfyUI graph or no known sampler, and 2 for a wrong call or a file that cannot be read.

An example. A prompt that comes through the node `MyPrompter` stays empty:

```
[positive]
· -> #3 CLIPTextEncode[0] (end)
  · -> #2 MyPrompter[0] (end)
= ''
```

With `--rules` naming a file that has `{"text_passthrough": {"MyPrompter": "prompt"}}`, the same field reads `= 'a cat'`.
