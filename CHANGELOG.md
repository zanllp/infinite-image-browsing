[跳到中文](#中文)
# English

## Next
### ✨ ComfyUI: parameters read from the workflow graph
ComfyUI images are now parsed by walking the workflow graph stored in the image: from the node that saved the picture back to the sampler that made it, and from there to the nodes that supplied each value. The parser used to read steps and sampler name from the sampler node and the model from the node wired to its model input, and to guess prompts from the text widgets it found along the way. Seed, CFG scale, scheduler, clip skip and image size were not read from the graph, and a value that came through another node was wrong or missing (a LoRA loader between checkpoint and sampler, for example, hid the model).
- Prompts, model, LoRAs, seed, steps, CFG scale, sampler, scheduler, clip skip and image size are resolved through Reroute, LoRA loader, conditioning, switch and text nodes. With several samplers in a graph (hires fix, refiner, detailer), the one that made the saved picture is read, where the first pass starts at an empty latent the walker knows, everything comes from that pass, as A1111 writes it, and otherwise (img2img, a start the walker does not know) prompts, model and LoRAs come from the sampler nearest the output and only seed, steps, CFG scale, sampler and scheduler from the first pass. An inversion (`BNK_Unsampler`, flipped sigmas) is never a first pass. A value that cannot be resolved stays empty instead of being guessed. The size of a `ResolutionSelector` node is calculated from its aspect ratio, megapixels and multiple (a ComfyUI from before 2026-06-08 has no `multiple`: the size stays empty).
- Images without a sampler the walker knows, images it fails on, and all ComfyUI images when `IIB_COMFYUI_EXTRACT_ALL_PROMPTS=true` are parsed by the previous code.
- **Prompts of unknown text nodes are empty, not guessed.** The walker reads the text of a node it has no rule for only from its `value`, `text`, `string`, `populated_text` or `trigger_words` widget. If the prompt comes through a node that keeps its text elsewhere, for example a node `MyPrompter` with a `prompt` input, the prompt of those images is now empty where the previous code guessed it from any text-like widget. This is intended: no prompt is better than a wrong one. Adding the node to the rules file (`{"text_passthrough": {"MyPrompter": "prompt"}}`) reads it again.
- Where the conditioning path of a prompt is left open (it ends at a node the walker does not know, at a dead end, or at a text that does not resolve) and the picture was saved by an `Image Saver` node, or by an `Image Saver Simple` whose `metadata` comes from an `Image Saver Metadata`, the text at the connected `positive` or `negative` input is the prompt. It only fills what is open (not where the graph makes the text empty itself, where a node blanks the conditioning on purpose, where the sampler has no such input, for `Image Saver (From Pipe)` or for a literal in the widget); the A1111 text is not read for it.
- PNGs that carry an A1111 `parameters` text next to the graph (Image Saver and similar) are read from the graph; only model hash, hashes, LoRA hashes and Civitai resources are taken from the text, as `Model hash`, `Hashes`, `Lora hashes` and `Civitai resources`. Sampler and scheduler are the ComfyUI names, not the spelling in the text (`euler`, not `Euler`), and fields that only the text has (`Version`, `Denoising strength`) are no longer taken. Resources are read from PNG only: a WEBP or JPEG that carries an A1111 text in the EXIF UserComment next to the graph no longer gets `Model hash`, `Hashes`, `Lora hashes` and `Civitai resources`.
- The `Model` tag of a graph without such a text is the file name without folder and extension (`sd_xl_base_1.0`, not `SDXL/sd_xl_base_1.0.safetensors`).
- Nodes of your own can be added with a JSON rules file named by `IIB_COMFYUI_PARSER_RULES`, read once at the first ComfyUI image. A file that cannot be read or has any wrong entry is ignored as a whole, with a warning in the log. See the README and `.env.example`.
- Images that are already indexed keep their stored metadata until they are indexed again. Tags and the metadata that image variants read are made when an image is indexed, so in a library that is only partly re-indexed the `Model` and `Sampler` tags and the parameter variants mix the old and the new values. Rebuilding the index parses every image again and makes them uniform.

### ✨ Image variants: seed and parameter variants from the metadata
A second view next to Duplicate Images groups images generated from the same prompt: seed variants (same prompt, different seeds) and parameter variants (same prompt and seed, different model, sampler, steps, CFG or other settings).
- The groups come from the metadata in the index; no background job is needed. They are computed once per data state and cached.
- Filters: minimum number of seeds (default 3), folders, and only groups that span several folders.
- Inside a group, images are ordered by similarity where the image hashes of Duplicate Images exist, otherwise by date. Images without a positive prompt take no part and are counted; images without a seed take no part.
- Needs numpy, like Duplicate Images.

### ✨ Image groups: find pixel duplicates and near duplicates
A new view groups images that are the same picture: identical pixels (even with another file name, metadata or encoding) and near duplicates (resized, re-encoded or slightly edited copies).
- A background job computes one hash per image when the view is opened and only for new or changed images, in a few threads (`IIB_IMAGE_HASH_THREADS`, default 3, at most 8). The job can be cancelled; what is written stays. Each hash costs about 1.1 KB in the database.
- Pixel duplicates compare decoded pixels; the EXIF orientation is ignored, so a rotated copy is a different image. Near duplicates use a perceptual hash and a distance threshold of 0 to 12; plain-colour images take no part in near groups.
- The pairs of near images (up to the largest threshold) are stored in the database, and only new or changed images are compared with the others. Reopening the view, also after a restart, reads the stored pairs and compares nothing; comparing all images of a library once takes roughly 40 s for 140000 images.
- Needs numpy, which stays optional: without it the server starts normally and the routes answer with an error.
- Groups are shown as tiles with a preview of up to four images; opening a group lists all its members. The list is loaded page by page (`next_offset` and `has_more` tell where to continue), and files that were deleted since the last index are left out of the groups shown.
- The hash job starts by itself when the view is opened only for libraries of up to 20000 images; for larger ones a button starts it.

## 2026-11-15
### macOS desktop preview and release 1.11.0
- Added separate Apple Silicon and Intel macOS installers. These are ad-hoc signed preview builds, without Apple Developer ID signing or notarization; macOS may still block the first launch. See the README before installing.
- The macOS app stores its database, backups, configuration, and logs in the user's Application Support directory, so launching from Finder no longer requires writing into the launch directory.
- Fixed the macOS parent watchdog mistaking the extra process created by Python's onefile packaging for an exited desktop app and shutting down the backend immediately.
- The backend can still exit when the desktop app disappears after its log pipes have closed.
- Packaged Python resources are resolved from the extraction directory. Release builds check the bundled backend's startup, image thumbnails, video covers, and shutdown; sidecar termination logs now include the signal as well as the exit code.
- Fixed LoRA and hypernetwork name parsing in escaped prompts, closing image comparison, and structured-output requests to OpenAI-compatible services. Homepage and README changelog links now point to this file.

### 🐛 Tagging stays in sync across browser tabs
Tagging an image in one tab left every other tab opened on the same library showing the old state: the star stayed off, and the tag list and its counts on the search page went stale until the page was reloaded. Tabs now broadcast what changed and each one re-fetches only that.
- Tagging or untagging an image (single or batch) only drops the cached tags for those paths in the other tabs, so their grids re-fetch just the affected cells instead of the whole visible page.
- Adding, deleting, renaming or recoloring a tag invalidates the whole cache, which also refreshes the tag list and counts on the search pages.
- Notifications are coalesced over a 150 ms window, so dragging a tag's color picker does not make the other tabs re-query on every tick.
- Only same-origin tabs are involved, and the channel is skipped when `BroadcastChannel` is unavailable, so single-tab usage is unchanged.

## 2026-11-11
### ✨ Views: jump straight to pre-filtered images
Save keywords, tag filters, folder scope, media type, and related search conditions as reusable Views. Opening a View takes you directly to the matching image grid and re-runs the saved query against the latest index. Keyword Views use a compact one-line toolbar with editable filters and tags collapsed by default, keeping the page focused on browsing.
- Tag conditions are stored by name and type instead of mutable database IDs, so they still resolve correctly after an index rebuild. Missing tags fail explicitly instead of silently changing the query.

## 2026-11-01
### ✨ Fullscreen viewing is no longer interrupted by list refreshes
While an image is open in full screen, a background list refresh (new images written to the folder, polling refresh, coming back to the page, walk mode loading the next batch) could close the preview or switch it to a different image; deleting the viewed image also made the preview flash and reopen.
- The list keeps refreshing normally, the viewed image stays the same and the preview stays open; it only closes when that image is deleted.
- Deleting the viewed image now moves the preview straight to the next one, and it only closes when the folder is empty.
- Fixed while in there: in standalone mode, the "view this image" link logged an error in the console.

## 2026-10-31
### 🐛 No more "An error occurred" toast on the first desktop launch of the day
The desktop app sends its first requests as soon as the page is ready, which can be before the local service has started: the console shows connection errors and the "An error occurred" toast occasionally appears.
- Settings are now loaded after the local service is ready, so the cold start no longer shows that error.
- The desktop app no longer waits for a WebUI tab that only exists inside WebUI.

## 2026-10-30
### ⚡ Grid: upstream vue-virtual-scroller 3.x, thumbnail size levels, correct column math
- Migrated off the `@zanllp/vue-virtual-scroller` fork (2.0.0-beta.7 plus one patch) to upstream `vue-virtual-scroller@^3.0.5`. The fork had been frozen since 2023-01, so it missed the upstream fixes for fast-scroll gaps (#890, fixes #863 / #882), hidden views overlapping the visible ones (#837) and the view re-assignment rewrite (#743) — the first of those is the "blank cell in the middle of the grid" bug that showed up when scrolling quickly.
- Adapted to the rewritten composition-API scroller: the internal `$_startIndex` / `$_endIndex` fields are no longer exposed, so the render window is derived from the exposed `visiblePool` instead.
- Fixed the grid being one column too wide. The column count now comes from the scroller's own content box (padding and vertical scrollbar excluded) instead of the outer container. v3 sizes the item wrapper to `columns × stride`, so the old math surfaced as the rightmost column being pushed out of view plus a horizontal scrollbar. `gridView` and `batchDownload` also never bound the shared `scroller` ref, which the new measurement depends on.
- Thumbnail size is picked with an 8-step slider (geometrically spaced 64–1024, roughly 16/12/8/6/4/3/2/1 columns) instead of a pixel input. The slider only chooses a target width; the actual cell width auto-fits the row (integer stride, leftover smaller than the column count in px). It applies on release, so dragging does not re-lay-out the visible window on every tick.
- Existing `defaultGridCellWidth` values snap to the nearest level, so no migration is needed and the persisted key is unchanged.

### ⚡ Folder listing: stop stat-ing every file twice in `GET /files`
- `GET /files` called `os.path.exists()` on every entry before reading its stat, i.e. a full extra `os.stat()` per file on top of the `scandir` enumeration that had already returned the metadata. On Windows a fresh `os.stat()` opens a file handle (~70 µs per call on a machine with a filesystem filter driver, versus ~0.03 µs for `DirEntry.stat()` which is served from the scandir buffer), so a 6.9k-image folder spent ~0.5 s of pure overhead. The guard is now a `try/except OSError` around the `DirEntry` stat, which keeps the "file deleted mid-iteration" behaviour without the extra syscall.
- `is_file()` / `is_dir()` are evaluated from that same cached stat, and `os.scandir()` is used as a context manager so the directory handle is closed right away instead of whenever the GC gets to it.
- The endpoint is now a plain `def`, so FastAPI runs it in the threadpool: scanning a large folder no longer blocks the event loop, and thumbnail / image requests keep flowing during the scan.
- Measured on a 6,932-file folder: the listing loop dropped from 705 ms to 110 ms and the endpoint from ~1.2–1.6 s to ~0.4 s, with byte-identical JSON output. Linux/macOS still save one syscall per entry (`exists` + `stat` becomes a single `fstatat`); no behaviour change on any platform.

## 2026-10-18
### ✨ Experimental: silent background maintenance (index + thumbnail warm-up)
- New experimental feature, **off by default**. A banner on the start page opens a modal with two database-persisted switches: silent index update and silent thumbnail warm-up (the latter requires the former). The config lives in the `global_setting` table, so it is shared between the desktop app and the WebUI extension.
- Index updates no longer have to block the search page. A single background worker thread keeps scanning expired folders incrementally (chunked commits), paced by a duty-cycle governor that keeps the process around or below 20% CPU (it is a single thread, so at most one core), yields while the UI is active, and pauses during rebuild/organize jobs.
- Only images indexed after the feature was enabled get pre-generated thumbnails, with a 2 GB soft cap on the shared thumbnail cache; older images keep the existing on-demand path.
- `POST /db/update_image_data` no longer blocks the event loop (it runs in the threadpool), `basic_info`/`expired_dirs` use a 15 s cache instead of stat-ing every folder on each page mount, and the new `GET /db/index/status` + `POST /db/index/run` endpoints expose progress and allow an immediate run.
- Fixed while in there: the folder scan watermark was written after listing (files added during a scan could be missed forever), re-indexing a changed image no longer loses custom tags / manually edited metadata, `image.path` upserts keep the row id, `Tag.get_or_create` no longer churns tag ids, the DB uses a busy timeout with retries, the auto-tag matcher no longer shares a connection across threads, and `--update_image_index` now scans expired folders instead of only the roots.
- While the feature is on but the index is still catching up, the search pages show a single muted line ("The index may still be catching up; the newest images may not appear in results yet.") instead of any blocking prompt; it disappears automatically once the round finishes.

## 2026-10-09
### 🔒 Sidecar lifecycle: no more orphans, graceful shutdown, auto restart
- The api server is assigned to a Windows Job Object with kill-on-close, so if the app process dies for any reason (crash, Task Manager, power loss) the server is killed together with it. The server also watches the app process (`--parent_pid`) and exits on its own as soon as the app is gone.
- Closing the window now asks the server to shut down and waits up to 3 seconds for it to exit before force-killing it. Previously it was killed unconditionally, which skipped its cleanup and left a ~200 MB unpack directory behind on every launch.
- If the api server exits unexpectedly while the app is running, it is restarted automatically (1s/2s/4s backoff, up to 3 attempts).
- The desktop sidecar unpacks into a fixed cache directory (`{CACHE_DIR}/iib_api_server`) instead of a fresh `%TEMP%/onefile_{PID}_{TIME}_{RANDOM}` on every launch, so the ~200 MB self-extraction is paid once and reused afterwards. The startup timeline logs cover all of it.

### 🐛 Startup: wait hint, delayed daily backup, timing logs
- The desktop app now shows a "Starting the local service…" overlay with the elapsed seconds while it waits for the bundled api server, instead of a silent skeleton. The first launch has to unpack a ~50 MB self-extracting binary, which commonly takes 5–10 seconds.
- The daily database backup is delayed by `IIB_DB_FILE_BACKUP_DELAY` seconds (default 30) so it no longer competes with the cold start. It still runs in a background thread and still takes a consistent SQLite snapshot.
- Added a startup timeline: `[TIMELINE]` lines with millisecond timestamps in `iib_api_server.log`, covering the tauri shell, the sidecar process and the frontend (`fe_event`), so cold-start phases can be measured.

## 2026-10-08
### 🐛 Fix the spurious "An error occurred" toast on the first desktop launch
The desktop app fires its first API requests as soon as the webview is ready, which can be before the bundled api server (a self-extracting onefile binary) has bound its port. Such a request gets no HTTP response at all, so the frontend falls back to the generic "An error occurred" toast. It was most visible on the first launch of a day, where the server also copies the whole SQLite database (several hundred MB) as a daily backup before it starts listening.
- Startup requests now wait until the api server answers. The readiness probe retries every 500ms for up to 60s instead of failing, and no error toast is shown while waiting.
- The daily database backup now runs in a background thread and uses SQLite's online backup API for a consistent snapshot, so it no longer delays the server from listening. The once-a-day check, file naming and retention are unchanged.

## 2026-10-04
### ✨ Unified preview modal for more file types
Clicking a file that isn't an image, video, or audio no longer does nothing — it now opens a single preview modal. Text-based files (json, txt, md, yaml, csv, source code, ...) are read from the existing `/file` endpoint and rendered as text: JSON is pretty-printed, non-UTF-8 content (GBK / UTF-16) is decoded when possible, and only the first 512KB is read so huge files can't lock up the browser. PDFs open in an embedded viewer and SVG/ICO images render inline; anything unrecognized falls back to a dialog with download and open-with-default-app actions. File tiles also show a type-aware icon plus a hover "Preview" hint and pointer cursor, so it's obvious which files can be opened.

### ⏱️ Video duration on file cards
Video files now show a bold duration badge in the bottom-left corner of the thumbnail (like a player time chip), and the video player modal shows the duration as well. Durations are read lazily in the browser, cached per file, capped at 3 concurrent probes and debounced so fast scrolling doesn't fire requests. Formats the browser can't decode (mkv/avi/flv) simply show nothing.

### 🏷️ Tag filter (AND) in fuzzy search
The fuzzy search page has a tag multi-select next to the search scope: selecting several tags only returns files that contain all of them (AND), combined with the existing scope, media type and regex filters. The selection is stored in the search history too. The picker reuses the tag list the page already loads and filters the huge `pos` / `size` tag types out in the frontend.

## 2026-08-21
### 🔒 Fix path traversal in is_path_trusted (CWE-22/CWE-59)
Hardened the trusted-path check used by path operations. `os.path.realpath()` now resolves symlinks before the comparison, and a trailing `os.sep` is added to the `startswith()` check to prevent a prefix-collision bypass.

### ⚡ Faster thumbnail loading & generation
- Thumbnail loading is faster for large galleries.
- Thumbnail-generation locking is tightened so unrelated cache keys no longer serialize, and broken/deleted source images return 404 instead of a retried 500.

### 🐛 Fix search dropping images that share the exact same date-time
Images with an identical `date_time` timestamp were previously omitted from search results; they are now all returned correctly.

### 📚 Docs
The README now recommends and links SpindleStudio (formerly MuseStudio) from the same author.

## 2026-07-22
### 🔧 ComfyUI: extract prompts from workflows using custom sampler nodes
The ComfyUI parser used to locate the sampler node only by `class_type.startswith("KSampler")`, so workflows using a custom sampler (e.g. `ClownsharKSampler`) failed to parse. It now finds the sampler by input signature when no `KSampler*` node matches, resolves prompts generically across intermediate nodes (`FluxGuidance`, `ConditioningZeroOut`, ...), treats `ConditioningZeroOut` as discarding its prompt, and falls back to collecting all `CLIPTextEncode` texts when no sampler-like node exists.

### 🖼️ WebP metadata from the comfyui-image-saver
WebP images saved with the comfyui-image-saver maintained by Alexopus now display their metadata correctly.

## 2026-06-23
### 🔎 Optional TwelveLabs Marengo embedding backend
Added an opt-in TwelveLabs Marengo backend for prompt-text embeddings used by topic clustering and semantic search.

- Set `EMBEDDING_MODEL=marengo3.0` to route embeddings through TwelveLabs Marengo instead of an OpenAI-compatible endpoint.
- Set `TWELVELABS_API_KEY` to your TwelveLabs key (falls back to `OPENAI_API_KEY` if unset, for backward compatibility); `OPENAI_BASE_URL` is ignored for embeddings.
- Fully opt-in and non-breaking: the default OpenAI-compatible path is unchanged unless a Marengo model is selected.
- Requires the optional dependency `twelvelabs>=1.2.8`. Free API key at https://twelvelabs.io .

## 2026-06-09
### ⚙️ Option to hide the recent-files panel on the startup page
Added a `showRecentInStartup` global setting (default on) with a toggle in Global Settings under "Other", so you can hide the recent-files panel to save screen space.

## 2026-06-04
### 🗄️ Fix "too many SQL variables" on large folders
When scanning folders recursively with more than 999 images, `get_by_image_ids` hit SQLite's default 999-variable limit and failed. Queries are now batched into chunks of 900 to stay safely under it.

### 🧠 JSON schemas for LLM requests
Added JSON schemas (converted to a llama.cpp grammar) for `tag_graph` and `topic_cluster` LLM requests to enforce valid output, plus a fix for a heap `TypeError` when equal similarity scores tie in prompt search.

## 2026-05-17
### 📊 Trend & Statistics Panel
Added a new Trend & Statistics panel providing a visual overview of your image generation activity over time.

**Features:**
- **Contribution Heatmap**: GitHub-style heatmap showing daily image generation counts, with year/month labels and horizontal scroll
- **Monthly Trend**: Bar chart showing image generation volume per month
- **Top Models**: Distribution of your most-used generation models
- **Top Source**: Breakdown of which software/tools generated your images (ComfyUI, SD WebUI, Fooocus, etc.)
- **Total Images & Disk Usage**: Quick stats at a glance
- **Localized**: Day/month labels adapt to your language setting, supporting English, Chinese, German

**How to access:**
- On the startup page, click the 📊 icon button next to the TikTok toggle, or
- Find "Trend" under the Launch section

**Design notes:**
- Pure HTML/CSS heatmap for crisp rendering and native tooltips
- All data read-only, no database schema changes required
- Results are cached for fast subsequent access

## 2026-03-21
### 📁 Proper Filename When Saving Images
Fixed the issue where images saved via right-click menu were named "file" instead of their actual filenames. Now when you right-click to save or drag images to other apps, they keep their original filenames.

## 2026-03-19
### ⚙️ Customizable Panel Settings
Added the ability to customize which feature blocks are displayed in the full-screen info panel.

**Features:**
- **Panel Settings**: Click the settings icon to toggle visibility of individual feature blocks
- **Flexible Display**: Show/hide action buttons, file info tags, custom tags, layout controls, draggable image, and prompt tabs
- **Persistent Storage**: Settings are automatically saved to the backend and restored on next visit

**How to use:**
1. Open the full-screen info panel for any image
2. Click the settings icon (⚙️) in the top-right corner
3. Toggle the switches to show/hide different feature blocks
4. Settings are automatically saved and applied

**Use Case:**
Perfect for users who want a cleaner interface or only use specific features. Each user can customize their panel to match their workflow, showing only the blocks they need and hiding unused sections to reduce visual clutter.

**Note:** Settings are stored per-user in the backend, so your custom layout will be preserved across sessions and devices.

<img width="400" alt="Panel settings" src="docs/imgs/panel-settings.png" />

## 2026-03-17
### 🖼️ ComfyUI-Ready Image Dragging
Added drag-to-transfer functionality specifically designed for ComfyUI workflow integration.

**Features:**
- **One-Click Image Access**: Click to display original images ready for dragging
- **ComfyUI Integration**: Drag images directly into ComfyUI to restore complete workflows
- **Dual Placement**: Available in both full-screen info panel and file grid overlays


**How to use:**
1. Click the "Click to get original image, grab and drag to other apps" button
2. The original image appears instantly
3. Drag the image directly into ComfyUI
4. ComfyUI will automatically extract metadata and reconstruct the workflow

**Use Case:**
Perfect for moving images from IIB to ComfyUI. When you drag an image into ComfyUI:
- The original image is loaded
- Generation parameters are extracted from metadata
- The complete workflow is reconstructed automatically
- No manual parameter input required

**Note:** This feature preserves all generation metadata in the image, enabling seamless workflow transfer to ComfyUI and other compatible tools.

[Video Demo](https://github.com/user-attachments/assets/86ee87c8-887a-49ce-a3ed-07a4a2321253)

## 2026-03-15
### 📝 Editable Generation Information
Added the ability to edit image generation prompts and metadata directly in the UI.

**Features:**
- **Prompt Editor Modal**: Edit positive/negative prompts and generation parameters with a user-friendly interface
- **Key-Value Editor**: Add custom metadata fields with support for both string and JSON value modes
- **Smart Caching**: EXIF data is now cached in the database for faster subsequent retrieval
- **Edit Tracking**: Manually edited prompts are marked and preserved separately from original file metadata
- **Validation**: Built-in validation for required fields and unique key constraints

**How to use:**
1. Click the "Edit" button on any image's generation info panel
2. Modify positive/negative prompts and other parameters in the modal
3. Add custom metadata using the key-value editor if needed
4. Click "Save Prompt" to update the database
5. Edited prompts are marked and will override original file metadata

**Note:** Edited prompts are stored in the database and won't modify the original image files.

<img width="400" alt="Prompt editing" src="docs/imgs/prompt-edit.png" />

## 2026-02-23
### 🎬 Inline Video Playback
Added inline video playback feature for video items wider than 400px.

**Features:**
- **Play Here Button**: Hover over a video to see the "Play Here" button in the bottom-left corner
- **Inline Playback**: Click to play the video directly in the grid item without opening a modal
- **Auto-Stop Others**: Automatically stops any other playing videos when starting a new one
- **Smart Reset**: Automatically stops playback when the list is reordered or refreshed

**How to use:**
1. Make sure your grid cell width is greater than 400px (adjustable in settings)
2. Hover over any video thumbnail
3. Click the "Play Here" button in the bottom-left corner
4. The video plays inline with full controls
5. Click elsewhere or play another video to stop

**Note:** The center play icon still opens the modal player for full-screen viewing.

<img width="400" alt="Inline video playback" src="docs/imgs/file-item-play-here.png" />

## 2026-02-22
### 📝 Parse extra JSON metadata
Parse and mixin `extraJsonMetaInfo` field from image metadata.

### 🎡 Tips carousel
Added tips carousel component with 10 multilingual tips to help users discover features.

### 🗄️ Optimize database backup
Optimized database backup to run once per day and reduced max backups to 4.

### 📚 Docs improvements
Fixed URL encoding example with correct keywords and reorganized skill documentation.


## 2026-02-17
### 🗂️ Smart Organize - AI-Powered File Organization \

Automatically organize scattered images into meaningful folders using AI.

**Features:**
- **Semantic Clustering**: Groups images based on prompt similarity using AI embeddings
- **Auto-Generated Names**: AI creates meaningful folder names in your preferred language
- **Preview & Confirm**: Review the proposed organization before executing - skip or adjust any cluster
- **Background Processing**: Large folders process asynchronously without blocking your workflow
- **Flexible Options**: Move or copy, set minimum cluster size, include subfolders recursively

**How to use:**
1. Navigate to the folder you want to organize
2. Click **"Smart Organize"** button in the address bar
3. Configure options in the modal
4. Wait for AI analysis (embedding → clustering → title generation)
5. Preview the result - hover over filenames to see image thumbnails
6. Confirm to execute

<img width="500" alt="Smart Organize Config Modal" src="docs/imgs/smart-organize-config-modal.png" />

<img width="500" alt="Smart Organize Generate Title" src="docs/imgs/smart-organize-generate-title.png" />

<img width="800" alt="Smart Organize Preview" src="docs/imgs/smart-organize-preview.png" />

<img width="800" alt="Smart Organize Preview List" src="docs/imgs/smart-organize-preview-list.png" />

https://github.com/user-attachments/assets/c1279556-d255-4e71-b230-48523a4859bf

> Requirements: Same as Topic Search - `OPENAI_BASE_URL`, `OPENAI_API_KEY`, Python deps `numpy`, `hnswlib`

### Flatten Folder
New feature to move all files from subfolders to the current folder with conflict detection.



## 2026-02-01
### Drag-and-drop into folders and safer move/copy
- Support drag-and-drop into folders with right-panel open fixes and UI adjustments.
- Add "continue on error" option for move/copy and a preset shortcut guide.

## 2026-01-30
### Added log file output
App now writes logs to `log.log` for easier diagnostics; UI styling refinements.

## 2026-01-29
### Added EXIF metadata browser
Browse EXIF/metadata with nested JSON navigation and syntax highlighting.

## 2026-01-26
### Sync delete events in TikTok viewer
Deleting items now stays in sync in TikTok-style view.

## 2026-01-25
### Refined TikTok info panel
Backdrop/preview return behavior adjusted; panel layout polished.

## 2026-01-24
### Fixed video stream Range handling
Improved large-file streaming throughput.

## 2026-01-22
### Tag validation, cleanup, and performance
Validate tag names, optimize tag queries, and add null-safety for tag creation.

## 2026-01-18
### ComfyUI prompt extraction and tag relation graph improvements
Add option to extract all ComfyUI prompts; improve tag relation graph filtering, fullscreen, and i18n.

## 2026-01-10
### Added tag relationship graph visualization
Topic cluster graph now visualized with ECharts.

## 2026-01-06
### Optional dependency handling
Support `IIB_SKIP_OPTIONAL_DEPS` and better optional package errors.

## 2026-01-05
### Install script refactor
Simplified package install flow and improved error handling.

## 2026-01-04
### Downloads and dependency versioning fixes
Fix multi-downloads, remove hardcoded test path, and lock major versions for key deps with runtime version info.

## 2026-01-03
### Topic search and clustering improvements
Show cached topics by default, improve clustering defaults, and make LLM title generation more robust.

## 2026-01-01
### Auth modal fixes
Avoid duplicate prompts and use proper password input.

## 2025-12-31
### Faster topic clustering
Accelerate clustering with ANN (hnswlib).

## 2025-12-29
### Async clustering and cached results
Run clustering jobs asynchronously with progress UI, cache embedding failures, and persist cluster results.

## 2025-12-28
### Non-blocking embeddings for topics
Make topic embedding non-blocking and cap input length.

## 2025-12-18
### Fixed video cover generation failures

## 2025-12-15
### Added audio file playback support and improved TikTok view
Now you can play audio files directly in IIB, with playback controls integrated into the TikTok-style viewer.

## 2025-11-30
### Implemented auto-tagging feature with custom tag rules
Automatically apply tags to images based on customizable rules.

## 2025-11-10
### Added WebM video format support

## 2025-8-24
### Improved TikTok viewer UX
- Added toggle for navigation buttons in global settings
- Improved video display in TikTok view using fit-content
- Maintaining video's original aspect ratio for better vertical scrolling experience

## 2025-8-23
### Added video tag search and random sort with i18n support

## 2025-7-13
### Added media type filter support for search functionality
Filter search results by image or video type.

## 2025-5-25  
### Added TikTok-Like view for viewing videos and images

![image](https://github.com/user-attachments/assets/3019cf35-319c-47a1-a620-8aac9558b11b)

## 2025-3-12
### Added Stealth Infotext parser support
Parse hidden metadata embedded in images using stealth PNG info technique.

## 2025-2-23
### Added "Try My Luck" feature
A fun feature to randomly browse your image collection.

## 2025-1-28
### Added pause polling when in image preview mode

## 2025-1-26
### Added support for Invoke.AI
Now you can view and parse metadata from images generated by Invoke.AI.

## 2024-12-26
### Added support for disabling maximize and fuzzy search with path-only option

## 2024-11-24
### Added batch download with no compression option
Download multiple files without packaging them into a zip archive.

## 2024-11-16
### Added support for more shortcut keys

## 2024-11-7

### Add support for categorizing and displaying custom tags alphabetically by first letter

![image](https://github.com/user-attachments/assets/0bdc0f02-71ed-4c40-b544-a798fb47eca9)



## 2024-9-28
### Add support for custom tag colors

https://github.com/user-attachments/assets/bf80fcea-fbcf-4fb8-bba4-16063763d6a9


## 2024-9-7
###  Add quick entry for custom tags in more places
![image](https://github.com/user-attachments/assets/2577d677-1617-4c17-8dd5-ff9fe50d0ca6)
![image](https://github.com/user-attachments/assets/736cfd2d-bea5-4892-a0fd-e9fa2a11bc14)


## 2024-8-24
### iib_app_cli: a precompiled command-line version
![image](https://github.com/user-attachments/assets/5374db2b-9633-4106-907f-730eaf186ac7)

## 2024-8-18
### Add support for setting the current frame as the video cover

<img width="1009" alt="image" src="https://github.com/user-attachments/assets/f8655a20-54bb-4606-adb2-d8dd770f23b4">

![image](https://github.com/user-attachments/assets/9ca418b0-d16c-492c-aa16-d67f47209a21)


### Add support for disabling sync to implement simple settings isolation mechanism, storing related data only in the browser
![image](https://github.com/user-attachments/assets/b53df107-8e97-48ae-b2be-dd480f8309e8)


## 2024-8-7
### Add option to control comma display in generated information
![image](https://github.com/user-attachments/assets/74952bba-19f7-4404-95bf-dff53751477a)

## 2024-7-27
### Add option to control auto-refresh
![image](https://github.com/user-attachments/assets/1dd6a3b1-25a1-4a2b-9fda-7321fd751b6b)

## 2024-7-18
### Added polling refresh feature
<img width="1069" alt="image" src="https://github.com/user-attachments/assets/0a1bef25-58f1-405d-91d2-ce2bde658a8d">

## 2024-7-17
### Implemented automatic refresh in walk mode

It's important to note that if you scroll down too much, IIB will not automatically update. This is a consideration for performance reasons.

https://github.com/user-attachments/assets/8526b66a-35c6-426f-8ca1-99cdd30b1bec



## 2024-7-15
### Added WorkspaceSnapshot feature. Added support for customizing the startup page

![image](https://github.com/user-attachments/assets/127f7d61-22c0-4acd-8939-69558d1e2746)
<img width="650" alt="image" src="https://github.com/user-attachments/assets/6c27cd9a-5933-4db2-99ca-b5051b122e2c">

<img width="946" alt="image" src="https://github.com/user-attachments/assets/6fdc43e5-95cc-475c-90df-1f66f2f62825">

## 2024-7-10
### Added a PyInstaller-compiled version, significantly reducing the likelihood of false positives from antivirus software. 

[report](https://www.virustotal.com/gui/file/a23dda33e0e6b146938dac87310276e7a92849bcaee3af4198eba1398b8d1619?nocache=1)

## 2024-7-8

### Add support for pre-generating cache via startup parameters and specifying cache directory through environment variables
<img width="1260" alt="image" src="https://github.com/zanllp/sd-webui-infinite-image-browsing/assets/25872019/3014c47e-0afc-49fb-bcea-e05ddf43e476">
<img width="700" alt="image" src="https://github.com/zanllp/sd-webui-infinite-image-browsing/assets/25872019/2e8dd658-22bf-4656-9f67-4af395676faf">

## 2024-7-3
### Implemented a simple plugin system that supports custom plugins
I wrote a Pixiv plugin that allows you to view the image information of Pixiv images directly in IIB. If you are interested in this or need to write your own plugin, you can take a look at this https://github.com/zanllp/pixiv_iib_plugin
## 2024-7-1
### Added 'Move To', 'Copy To', 'Copy File Path', and 'Open File Location in New Tab' to context menu
![image](https://github.com/zanllp/sd-webui-infinite-image-browsing/assets/25872019/e28b2022-93ea-43b2-b255-9988303769bd)


## 2024-6-29
### Removed the restriction on deleting the first file in fullscreen preview, fixed potential issues with exiting via ESC, and added support for exiting by double-clicking an image.
<img width="1895" alt="image" src="https://github.com/zanllp/sd-webui-infinite-image-browsing/assets/25872019/b8d59b5c-9bfd-4281-8bb4-f8056834bf17">

## 2024-6-27
### Support for adjusting mask background opacity
<img src="https://github.com/zanllp/sd-webui-infinite-image-browsing/assets/25872019/ebf45564-0f95-4de4-86c0-f29984cb7adf" >
<img src="https://github.com/zanllp/sd-webui-infinite-image-browsing/assets/25872019/691ee05f-ada7-4840-ac42-fee6eb6bbbf2" width="512">
<img src="https://github.com/zanllp/sd-webui-infinite-image-browsing/assets/25872019/c2f0e750-498b-4a78-880a-2aadc5b7cb7c" width="512">

## 2024-6-26
### Added experimental side-by-side layout for fullscreen image browsing
![image](https://github.com/zanllp/sd-webui-infinite-image-browsing/assets/25872019/9731a72a-4e1c-4be3-972b-65f708fec285)

https://github.com/zanllp/sd-webui-infinite-image-browsing/assets/25872019/993bf6a9-f23e-4ade-91da-8ee44f99c496


## 2024-6-24
### Implemented automatic synchronization of global settings to the backend
Related issue: https://github.com/zanllp/sd-webui-infinite-image-browsing/issues/509
## 2024-6-22
### Added support for pinnable search history records
![image](https://github.com/zanllp/sd-webui-infinite-image-browsing/assets/25872019/24a30b4d-5fb5-4429-830a-fcb9921ece7e)
![image](https://github.com/zanllp/sd-webui-infinite-image-browsing/assets/25872019/6441e3ab-8423-4fe0-add2-c9bea6c4f1d7)
![image](https://github.com/zanllp/sd-webui-infinite-image-browsing/assets/25872019/0b11c3e6-44c4-46be-ae0e-a05166328436)


## 2024-6-15
### Added full screen view button to floating  panel
<img width="1906" alt="image" src="https://github.com/zanllp/sd-webui-infinite-image-browsing/assets/25872019/17a02fc0-2351-4778-886e-23d7e0783d18">

![image](https://github.com/zanllp/sd-webui-infinite-image-browsing/assets/25872019/73333e05-d51f-4ad1-8c3a-56ee41961e38)
### added support for .avif
<img width="788" alt="image" src="https://github.com/zanllp/sd-webui-infinite-image-browsing/assets/25872019/6e2e2f65-6233-437e-88dd-380f046e9b93">

## 2024-6-13
### Add support for StableSwarmUI
![image](https://github.com/zanllp/sd-webui-infinite-image-browsing/assets/25872019/55039781-fd28-454a-8645-959a160bdfc9)


![image](https://github.com/zanllp/sd-webui-infinite-image-browsing/assets/25872019/88e3e1a4-de59-42fa-953e-7223a9eea5e0)

## 2024-6-11
### Significant performance optimizations
Scrolling is now much smoother in Walk mode
### Improved compatibility

#### Added Fixed mode to address existing compatibility issues, offering faster initialization speeds.
<img width="409" alt="image" src="https://github.com/zanllp/sd-webui-infinite-image-browsing/assets/25872019/13ac8d79-25cc-40ad-bcf9-0fa544a0d162">

<img width="892" alt="image" src="https://github.com/zanllp/sd-webui-infinite-image-browsing/assets/25872019/798ab54c-9c66-4bf9-abf4-d96259737a5f">


#### Users can now directly open SMB and other protocol folders in both Walk and Fixed modes.
![image](https://github.com/zanllp/sd-webui-infinite-image-browsing/assets/25872019/61a5f1d0-6131-4be7-a3ca-34ddc22ee4d5)
![image](https://github.com/zanllp/sd-webui-infinite-image-browsing/assets/25872019/88d1ca37-1d44-4746-8fb2-358e6d0e386c)
### Added version information alerts
Users will be notified when a new release is available
<img width="971" alt="image" src="https://github.com/zanllp/sd-webui-infinite-image-browsing/assets/25872019/ab80f151-43b2-458b-b096-b8a6dcc6d375">
<img width="479" alt="image" src="https://github.com/zanllp/sd-webui-infinite-image-browsing/assets/25872019/f1ab2d30-0437-42d9-ad5b-1f84d5b72a2a">

## 2024-6-1
### Add support for NovelAI

![image](https://github.com/zanllp/sd-webui-infinite-image-browsing/assets/25872019/77c3842f-6c58-4920-b075-beb4d5ff0859)
![image](https://github.com/zanllp/sd-webui-infinite-image-browsing/assets/25872019/04720dc0-2b8a-4656-8c8b-18e3548b8284)

## 2024-5-30
### Support fast addition of tags to the specified search box


https://github.com/zanllp/sd-webui-infinite-image-browsing/assets/25872019/14e2b194-329e-494d-9c26-7deba3bcd3e3
<img width="479" alt="image" src="https://github.com/zanllp/sd-webui-infinite-image-browsing/assets/25872019/f829b09f-d4d1-4ca8-aea3-5cfad2e772e5">



## 2024-5-26
### Add folder cover preview functionality
![@U1J}S KF8`OJH(T{J)_Q9](https://github.com/zanllp/sd-webui-infinite-image-browsing/assets/25872019/e96afefd-3f54-42eb-88e6-fddd25e5b1c3)
## 2024-5-21
###  Added support for rename
![image](https://github.com/zanllp/sd-webui-infinite-image-browsing/assets/25872019/1c71483b-6845-4103-9f4c-2c781426e00f)
![image](https://github.com/zanllp/sd-webui-infinite-image-browsing/assets/25872019/ac618627-42f0-428d-a916-825baf128a2e)

## 2024-4-14
### Added a Script for Folder Migration

Details at: [Proper Folder Migration to Avoid Data Loss](https://github.com/zanllp/sd-webui-infinite-image-browsing/wiki/Proper-Folder-Migration-to-Avoid-Data-Loss---%E6%AD%A3%E7%A1%AE%E7%9A%84%E8%BF%81%E7%A7%BB%E6%96%87%E4%BB%B6%E5%A4%B9%E9%81%BF%E5%85%8D%E6%95%B0%E6%8D%AE%E4%B8%A2%E5%A4%B1)

## 2024-4-13
### Add support for adding aliases to paths
<img width="491" alt="image" src="https://github.com/zanllp/sd-webui-infinite-image-browsing/assets/25872019/1a8597df-4821-4698-aa4a-134e5bd7b909">

![image](https://github.com/zanllp/sd-webui-infinite-image-browsing/assets/25872019/65c4bbfa-7d43-465f-9c3e-ebdb0708cc69)
## 2024-3-28
### Support Keep Multi-selected

https://github.com/zanllp/sd-webui-infinite-image-browsing/assets/25872019/823c9c8b-decb-4830-95d4-4b1f01ea298e


## 2024-3-27
### Added support for Fooocus
![image](https://github.com/zanllp/sd-webui-infinite-image-browsing/assets/25872019/1e43e4dd-23e3-4679-b749-635391fe5eb8)
![image](https://github.com/zanllp/sd-webui-infinite-image-browsing/assets/25872019/7b88bacd-e011-44f5-9c9c-7582f43297d2)
![image](https://github.com/zanllp/sd-webui-infinite-image-browsing/assets/25872019/638af745-ee4a-4134-af1b-18118afcb837)


## 2024-3-22
### Add support for video streaming, video thumbnail generation, video search functionality, and video tagging
![image](https://github.com/zanllp/sd-webui-infinite-image-browsing/assets/25872019/ed8967c2-56c2-46ef-b8d6-577ded932761)
![image](https://github.com/zanllp/sd-webui-infinite-image-browsing/assets/25872019/20a45b0b-0605-43bf-b973-1a3afeba7659)
![image](https://github.com/zanllp/sd-webui-infinite-image-browsing/assets/25872019/b675b959-09c8-49b2-91ff-322131cf7e2f)
![image](https://github.com/zanllp/sd-webui-infinite-image-browsing/assets/25872019/04866813-b5fc-4e7a-be9b-9e808364013c)

## 2024-3-21
### Added support for opening files with the system default application and saving selected file information as JSON

<img width="939" alt="image" src="https://github.com/zanllp/sd-webui-infinite-image-browsing/assets/25872019/170e86cc-3d6c-4795-871e-e00c2f11d8d3">

<img width="1593" alt="image" src="https://github.com/zanllp/sd-webui-infinite-image-browsing/assets/25872019/e4c8095c-6017-4131-883e-68565378f403">

<img width="822" alt="image" src="https://github.com/zanllp/sd-webui-infinite-image-browsing/assets/25872019/826648ff-00df-4dee-988e-4e7c8d321562">


## 2024-3-15
### Add Support for WebUI's --subpath Option 
![image](https://github.com/zanllp/sd-webui-infinite-image-browsing/assets/25872019/ebd3c77f-f040-48c8-8227-539bac770046)

![image](https://github.com/zanllp/sd-webui-infinite-image-browsing/assets/25872019/ae0e9e35-c1df-449b-8c74-b47798a27d0f)
###  Add more isolation mechanisms and export functions for easier use as a library
https://github.com/zanllp/sd-webui-infinite-image-browsing/blob/main/vue/usage.md
## 2024-3-3
### Change indicators in grid view to determine which parameters were changed between images
Thanks to @fg-uulm for the contribution

![image](https://github.com/zanllp/sd-webui-infinite-image-browsing/assets/25872019/e71bc957-1cb8-478a-8891-4a57edb4a531)


## 2024-1-24
### Support manual control of dark mode
<img width="562" alt="image" src="https://github.com/zanllp/sd-webui-infinite-image-browsing/assets/25872019/cfcbedd8-c981-430e-97ed-617617141baa">

### Support floating information panel for viewing structured prompts
Thanks to @fg-uulm for the contribution

<img width="1037" alt="image" src="https://github.com/zanllp/sd-webui-infinite-image-browsing/assets/25872019/b14226f8-00f1-48ff-bc50-154b456aa528">

### Support simultaneous comparison of prompts during image comparison

Thanks to @fg-uulm for the contribution

![image](https://github.com/zanllp/sd-webui-infinite-image-browsing/assets/25872019/6980604d-d106-4527-9b54-d1882cb351f1)


## 2023-12-11
### Add support for opening page in new tab or side on the start page
Context Menu
![image](https://github.com/zanllp/sd-webui-infinite-image-browsing/assets/25872019/aca45f77-2722-4437-9d20-85d0b84bcb43)

## 2023-11-15
### Added support for searching within a specified folder.Removed the requirement for exact matching during searches. 

<img width="961" alt="image" src="https://github.com/zanllp/sd-webui-infinite-image-browsing/assets/25872019/b45e5193-ea18-4882-b334-037da51a03eb">

https://github.com/zanllp/sd-webui-infinite-image-browsing/assets/25872019/35347107-dd0c-403a-b6ed-576a3a1edcc2



## 2023-10-29
### Support batch adding/removing tags to images

https://github.com/zanllp/sd-webui-infinite-image-browsing/assets/25872019/8a3382bf-7b98-4f15-96f0-fbad9cd5ee97


## 2023-10-1
### Support removing unused tags by rebuilding image index

<img width="943" alt="image" src="https://github.com/zanllp/sd-webui-infinite-image-browsing/assets/25872019/b190963b-3a30-47cd-915e-48780af62d32">

<img width="414" alt="image" src="https://github.com/zanllp/sd-webui-infinite-image-browsing/assets/25872019/3ec986a2-6612-4b9c-a56c-d2547730654c">

## 2023-9-23
### Add support for using regular expressions in fuzzy search

<img width="466" alt="image" src="https://github.com/zanllp/sd-webui-infinite-image-browsing/assets/25872019/51a489b3-08ab-4c98-b171-df105f53e46b">

## 2023-9-12
### Added support for video playback

https://github.com/zanllp/sd-webui-infinite-image-browsing/assets/25872019/213bc40b-94f4-4290-8e5d-914c5e5d15e8


## 2023-9-10
### Added support for custom walk mode folder path
![image](https://github.com/zanllp/sd-webui-infinite-image-browsing/assets/25872019/d001e86c-e5d5-4cdd-92b7-7914a5c75f52)

## 2023-9-8
### Add Traditional Chinese i18n support
<img width="343" alt="image" src="https://github.com/zanllp/sd-webui-infinite-image-browsing/assets/25872019/932088f3-858e-45e6-9594-f01bbe725724">

## 2023-9-1
### Change image search to use pagination based on cursor instead of fixed maximum of 500 images. 
The modifications for this update include "Image Search" and "Fuzzy Search."
## 2023-8-31
### Add a new way to add tags

Clicking on the 'heart' icon or the tag list should both allow users to add tags to the image. 

<img width="266" alt="image" src="https://github.com/zanllp/sd-webui-infinite-image-browsing/assets/25872019/393925dc-8ac7-4e1a-a044-c983805a0b0c">

## 2023-8-27
### If IIB is not running in a separate browser tab, then it will only send the file to the page it resides on. 
Related issue [#385](https://github.com/zanllp/sd-webui-infinite-image-browsing/issues/385).
## 2023-8-9
### Allows you to delete a single image without confirmation
<img width="916" alt="image" src="https://github.com/zanllp/sd-webui-infinite-image-browsing/assets/25872019/9a7a8a62-46ce-4389-829c-62803eaf76fd">

## 2023-7-30
### More intuitive tag management
Color assignment based on text hash

![LBTXK}1Y$HEI V{R8JIKM 0](https://github.com/zanllp/sd-webui-infinite-image-browsing/assets/25872019/0b4e6300-552e-44e8-b43d-c2412a32ce35)


### Added more convenient operations
#### Open the current folder with walk mode
<img width="344" alt="image" src="https://github.com/zanllp/sd-webui-infinite-image-browsing/assets/25872019/8f137dfd-cf3c-47f2-af80-7aa2af9de644">

#### Copy only positive prompts
<img width="1235" alt="image" src="https://github.com/zanllp/sd-webui-infinite-image-browsing/assets/25872019/b1ce8034-7bd0-4c14-96d0-4f8d357808fa">

#### Ability to directly delete an item from the quick move list on the home page, supports clearing "recent"

<img width="1526" alt="image" src="https://github.com/zanllp/sd-webui-infinite-image-browsing/assets/25872019/0d54bc12-9d67-4057-ad12-7dea646e52ee">

### Basic support for ComfyUI has been implemented
Details can be found at https://github.com/zanllp/sd-webui-infinite-image-browsing/issues/202
## 2023-7-28
### Refactored the walk mode
The original walk function only supported a file structure with two levels of folders. I refactored this functionality so that it no longer has any requirements on the folder structure. Additionally, you no longer need to worry about the size of the folders significantly impacting the speed, as everything is loaded on demand.

In addition to the homepage, you can also enable the walk function in the folder's right-click menu.

![image](https://github.com/zanllp/sd-webui-infinite-image-browsing/assets/25872019/03785079-9bb4-40af-8d4e-df6c16628349)

## 2023-7-23
### Add support for specialized access control paths and permissions
```.env
IIB_ACCESS_CONTROL=enable
IIB_ACCESS_CONTROL_ALLOWED_PATHS=save,extra
IIB_ACCESS_CONTROL_PERMISSION=read-only
```
For more details, please refer to https://github.com/zanllp/sd-webui-infinite-image-browsing/blob/main/.env.example.
## 2023-7-22
### Add batch download feature, support collecting selected images from other pages for download and archiving

https://github.com/zanllp/sd-webui-infinite-image-browsing/assets/25872019/94adc089-1e86-4915-931e-78c15e8bcdef


## 2023-7-21
### IIb layout has been readjusted to perfectly fill the space excluding the top tab
This fundamentally avoids the existence of double scroll bars, which used to rely on "open in new tab" to solve. I believe this can bring a significant improvement to the experience.

![image](https://github.com/zanllp/sd-webui-infinite-image-browsing/assets/25872019/43023b1e-a5c8-4460-844a-a6d82ceda99e)

## 2023-7-19
### Improved custom tag display for better user experience. 
Allowing you to directly see which custom tags have been added. Currently set to activate only when the grid cell width is 
 more than 128px .


<img width="927" alt="image" src="https://github.com/zanllp/sd-webui-infinite-image-browsing/assets/25872019/50aeb7f2-74f3-46fd-ae29-9c438c061c23">
<img width="493" alt="image" src="https://github.com/zanllp/sd-webui-infinite-image-browsing/assets/25872019/0810000e-7d0b-48b2-a6df-22293c730bfd">


## 2023-7-17
### Added support for Lyco
![XR11935Y71XP@ZE2$O(9`RV](https://github.com/zanllp/sd-webui-infinite-image-browsing/assets/25872019/7838c278-a941-4372-8476-6e3a96c7ce10)

### Added support for send to openOutpaint and for using send to ControlNet in a separate tab.


https://github.com/zanllp/sd-webui-infinite-image-browsing/assets/25872019/d89e7408-38a7-4eeb-84d1-cdcd01f090c9

## 2023-7-16
### Added new feature: copying files and creating folders.
<img width="1471" alt="image" src="https://github.com/zanllp/sd-webui-infinite-image-browsing/assets/25872019/8c093288-133a-4969-9c37-352a848bed59">
<img width="455" alt="image" src="https://github.com/zanllp/sd-webui-infinite-image-browsing/assets/25872019/e3cf3e0f-71f5-4a56-ad24-f9d497412b74">


## 2023-7-14

### Added support for custom grid image size

https://github.com/zanllp/sd-webui-infinite-image-browsing/assets/25872019/ac1519a2-1271-4f47-8912-a4d023bf669b


## 2023-7-10
Added support for using Ctrl+A to select all
## 2023-7-8
### The desktop app version has been released
see  https://github.com/zanllp/sd-webui-infinite-image-browsing/releases/tag/v0.0.1 for more infomation.
<img width="1727" alt="image" src="https://github.com/zanllp/sd-webui-infinite-image-browsing/assets/25872019/cfe1907b-2dcd-49d7-a3f2-630760c60c25">

## 2023-6-28
### Added the `--sd_webui_path_relative_to_config` parameter 
```
--sd_webui_path_relative_to_config
                        Use the file path of the sd_webui_config file as the base for all relative paths provided within the sd_webui_config file.
```
Added the `--sd_webui_path_relative_to_config` parameter to solve the issue of unexpected behavior of relative paths in the input "config.json".
```bash
python app.py --sd_webui_config="C:\Users\zanllp\Desktop\stable-diffusion-webui\config.json" --port=7866 --sd_webui_path_relative_to_config
```
## 2023-6-27
### Added display of some basic information.


<img width="830" alt="image" src="https://github.com/zanllp/sd-webui-infinite-image-browsing/assets/25872019/541bb538-42a2-4c78-b175-1b0d5636a1a2">

## 2023-6-26
### Added image comparison feature similar to imgsli

https://github.com/zanllp/sd-webui-infinite-image-browsing/assets/25872019/bedf1218-838c-49ce-9899-64e6ef34e01c



## 2023-6-24
### added support for opening folder via URL query params
```
http://127.0.0.1:7866/?action=open&path=extra
http://127.0.0.1:7866/?action=open&path=save
http://127.0.0.1:7866/?action=open&path=txt2img
http://127.0.0.1:7866/?action=open&path=img2img
http://127.0.0.1:7866/?action=open&path=C:\Users\zanllp\Desktop\sd-remote-save
```
https://github.com/zanllp/sd-webui-infinite-image-browsing/assets/25872019/c03a9c00-1f4f-40b1-8aff-f23fedd4181d



### Improve the user experience of using the path bar

https://github.com/zanllp/sd-webui-infinite-image-browsing/assets/25872019/aa3d8e4b-6eac-43f6-8891-121fdc5115f5


## 2023-6-18
### Support adding Extra paths to Quick Move through CLI.


```bash
python app.py --extra_paths /path/to/img/dir/1  /path/to/img/dir/2
```

## 2023-6-17
### Added default sorting method and viewing mode to global settings.
<img width="1913" alt="image" src="https://github.com/zanllp/sd-webui-infinite-image-browsing/assets/25872019/bab67ef8-b1ff-4ac1-87af-81ea192338eb">

## 2023-6-10
### Added access control to ensure data security
By default, it is automatically enabled when the file system can be accessed externally. For a more detailed introduction, please [click here](https://github.com/zanllp/sd-webui-infinite-image-browsing/blob/main/.env.example)
<img width="1352" alt="image" src="https://github.com/zanllp/sd-webui-infinite-image-browsing/assets/25872019/d6e78bbd-df86-4df1-9856-0f4bff021ae6">

## 2023-6-1
### Two new methods added to open the context menu
If you don't need to view generation information, I recommend collapsing the panel.

<img width="599" alt="image" src="https://github.com/zanllp/sd-webui-infinite-image-browsing/assets/25872019/f26abe8c-7a76-45c3-9d7f-18ae8b6b6a91">


<img width="227" alt="image" src="https://github.com/zanllp/sd-webui-infinite-image-browsing/assets/25872019/f2005ad3-2d3b-4fa7-b3e5-bc17f26f7e19">

### Support for more shortcut key operations

### Enhanced display of current folder location
![image](https://github.com/zanllp/sd-webui-infinite-image-browsing/assets/25872019/eb2b1f87-a109-4b31-be09-a3afb6eb17d2)

## 2023-5-30
### Support custom shortcut keys for deletion and favoriting
See demo at #159.

## 2023-5-27
### Added `Send to ControlNet `
<img width="445" alt="image" src="https://github.com/zanllp/sd-webui-infinite-image-browsing/assets/25872019/7d7f6be0-6c8b-430a-b18f-3c05415bb0c9">


## 2023-5-24
### Added support for authentication
You just need to create a `.env` file under the root directory of this extension and enter your key.
<img width="298" alt="image" src="https://github.com/zanllp/sd-webui-infinite-image-browsing/assets/25872019/0d2b4e14-b50b-4d08-b031-d89376538fb8">
Then you will be prompted to enter your key when you open the extension.
<img width="546" alt="image" src="https://github.com/zanllp/sd-webui-infinite-image-browsing/assets/25872019/c8a8b66f-e1a3-45dd-82bb-ddb4bc87fdd7">

If the authentication fails, all your requests will be rejected.
## 2023-5-22
## Add support for German language
Thanks to @KominoStyle for the contribution
## 2023-5-21
## Support for collapsing tag list

https://github.com/zanllp/sd-webui-infinite-image-browsing/assets/25872019/4dbf051e-4b4d-4148-964d-1dd99fe9c9aa
## Support adding current folder to quick move and search scan path

After adding, it will be possible to tag images in this folder and search for them using the search function.

Please add only necessary search scopes to avoid slow index updates.
<img width="533" alt="image" src="https://github.com/zanllp/sd-webui-infinite-image-browsing/assets/25872019/690b294a-10ae-47ef-b46c-abd786e326ef">


![image](https://github.com/zanllp/sd-webui-infinite-image-browsing/assets/25872019/8ad135c2-5757-41d7-a8a2-36afc933b297)


## Support open with Local File Browser
In the right-click menu and the "More" menu in the upper right corner.

## 2023-5-18
### Introducing a new caching control mechanism

The good news is that it is no longer necessary to set the file name pattern separately, and this extension can now detect and ignore expired image cache in a timely manner.

The bad news is that all previous cache will need to be regenerated.


## 2023-5-16
### Add fuzzy search, supports searching by a part of the filename or generated information

The existing tag search is powerful and can perform precise filtering, but it is powerless for some natural language prompts. Fuzzy search is added as a supplement to address this issue.
## 2023-5-14
### 1. Support for using 'send to' in a tab opened with 'open in new tab'
Thanks to @wfjsw for the contribution
### 2. Advanced search support
Similar to Google, check it out at https://www.google.com/advanced_search

<img width="1109" alt="image" src="https://github.com/zanllp/sd-webui-infinite-image-browsing/assets/25872019/62d1ffe3-2d1f-4449-803a-970273753855">

## 2023-5-12
### 1. Tree structure support for viewing with automatic refresh
When you return to the extension from elsewhere triggers. see https://github.com/zanllp/sd-webui-infinite-image-browsing/issues/120
### 2. Image search support for automatic detection of expired indexes
Triggered under the same circumstances as above, there will be a button to update the index when it expires.


# 中文

## Next
### ✨ ComfyUI：从工作流图读取参数
ComfyUI 图片现在通过遍历图片中保存的工作流图来解析：从保存图片的节点反向追溯到生成它的采样器，再追溯到为每个值提供数据的节点。此前的解析器从采样器节点读取步数和采样器名称，从接在其 model 输入上的节点读取模型，并从沿途找到的文本控件中猜测提示词。种子、CFG、调度器、Clip skip 和图片尺寸不会从工作流图读取，而经过其他节点得到的值会出错或缺失（例如检查点与采样器之间的 LoRA 加载器会使模型丢失）。
- 提示词、模型、LoRA、种子、步数、CFG、采样器、调度器、Clip skip 和图片尺寸会穿过 Reroute、LoRA 加载器、条件、开关和文本节点解析。工作流中有多个采样器（高清修复、精修、细节修复）时，读取生成最终保存图片的那个，第一遍采样从遍历器认识的空潜空间开始时，所有内容取自这一遍，与 A1111 的写法一致；否则（图生图，或遍历器不认识的起点）提示词、模型和 LoRA 取自最靠近输出的采样器，只有种子、步数、CFG、采样器和调度器取自第一遍采样。反演（`BNK_Unsampler`、翻转的 sigmas）从不算第一遍采样。无法确定的值保持为空，不做猜测。`ResolutionSelector` 节点的尺寸由其宽高比、百万像素数和 `multiple` 计算得出（2026-06-08 之前的 ComfyUI 没有 `multiple`：尺寸保持为空）。
- 没有已知采样器的图片、解析出错的图片，以及设置 `IIB_COMFYUI_EXTRACT_ALL_PROMPTS=true` 时的所有 ComfyUI 图片，使用此前的代码解析。
- **未知文本节点的提示词为空，而不是猜测。**对于没有规则的节点，遍历器只从其 `value`、`text`、`string`、`populated_text` 或 `trigger_words` 控件读取文本。如果提示词经过把文本放在别处的节点（例如带有 `prompt` 输入的节点 `MyPrompter`），这些图片的提示词现在为空，而此前的代码会从任意类似文本的控件中猜测。这是有意为之：没有提示词好过错误的提示词。把该节点加入规则文件（`{"text_passthrough": {"MyPrompter": "prompt"}}`）即可重新读取。
- 如果某个提示词的条件路径没有定论（止于遍历器不认识的节点、死路，或无法解析的文本），而保存图片的是 `Image Saver` 节点，或 `metadata` 来自 `Image Saver Metadata` 的 `Image Saver Simple`，则已连接的 `positive` 或 `negative` 输入的文本即为提示词。它只补全尚无定论的部分，不适用于：工作流图本身已使文本为空的情况、条件路径止于有意清空条件的节点（`ConditioningZeroOut`）、采样器或引导器没有该输入（`BasicGuider` 没有负向提示词）、`Image Saver (From Pipe)`，以及保存节点控件中的字面值；也不会读取 A1111 文本。
- 在工作流图之外还带有 A1111 `parameters` 文本的 PNG（Image Saver 等）从工作流图读取；只有模型哈希、哈希、LoRA 哈希和 Civitai 资源取自该文本，对应 `Model hash`、`Hashes`、`Lora hashes` 和 `Civitai resources`。采样器和调度器使用 ComfyUI 中的名称，而不是文本中的写法（`euler`，而不是 `Euler`），只存在于文本中的字段（`Version`、`Denoising strength`）不再读取。资源信息只从 PNG 读取：在工作流图之外还在 EXIF UserComment 中带有 A1111 文本的 WEBP 或 JPEG 不再得到 `Model hash`、`Hashes`、`Lora hashes` 和 `Civitai resources`。
- 没有此类文本的工作流图，其 `Model` 标签是不含文件夹和扩展名的文件名（`sd_xl_base_1.0`，而不是 `SDXL/sd_xl_base_1.0.safetensors`）。
- 自定义节点可通过 `IIB_COMFYUI_PARSER_RULES` 指定的 JSON 规则文件添加，文件在解析第一张 ComfyUI 图片时读取一次。无法读取或含有错误条目的文件整体被忽略，并在日志中给出警告。详见 README 和 `.env.example`。
- 已索引的图片在重新索引之前保留原有的元数据。标签以及图像变体读取的元数据都是在索引图片时生成的，因此在只重新索引了一部分的图库中，`Model` 和 `Sampler` 标签以及参数变体会混杂新旧值。重建索引会重新解析所有图片，使其统一。

### ✨ 图像变体：从元数据中查找种子变体与参数变体
在重复图像旁新增视图，把同一提示词生成的图片归为一组：种子变体（提示词相同，种子不同）和参数变体（提示词和种子相同，模型、采样器、步数、CFG 或其他设置不同）。
- 分组来自索引中的元数据，无需后台任务；每个数据状态只计算一次并缓存。
- 筛选：最少种子数（默认 3）、文件夹，以及仅显示跨多个文件夹的分组。
- 组内图片在已有重复图像的图片哈希时按相似度排序，否则按日期排序。没有正向提示词的图片不参与分组，但会被计数；没有种子的图片也不参与。
- 与重复图像一样需要 numpy。

### ✨ 图片分组：查找像素重复与近似重复
新增视图，把同一张图的不同副本归为一组：像素完全相同的图片（即使文件名、元数据或编码不同），以及近似重复的图片（缩放、重新编码或轻微修改的副本）。
- 打开视图时由后台任务为新增或变更的图片各计算一个哈希，使用少量线程（`IIB_IMAGE_HASH_THREADS`，默认 3，最多 8）。任务可以取消，已写入的结果会保留。每个哈希在数据库中约占 1.1 KB。
- 像素重复比较解码后的像素；EXIF 方向会被忽略，因此旋转过的副本视为不同图片。近似重复使用感知哈希，距离阈值 0 到 12；纯色图片不参与近似分组。
- 近似图片对（直至最大阈值）保存在数据库中，只有新增或已修改的图片才与其他图片比较。再次打开视图（包括重启之后）只读取已保存的图片对，不做任何比较；首次比较整个图库，14 万张图片约需 40 秒。
- 需要 numpy，但它仍是可选依赖：没有 numpy 时服务器照常启动，相关接口返回错误。
- 分组以卡片形式显示，每组预览最多四张图片，打开分组可查看全部成员。列表分页加载（`next_offset` 和 `has_more` 指明从何处继续），自上次索引以来已删除的文件不会出现在显示的分组中。
- 仅当图库不超过 20000 张图片时，打开视图会自动启动哈希任务；更大的图库需点击按钮启动。

## 2026-11-15
### macOS 桌面预览版与 1.11.0 发布准备
- 新增 Apple Silicon 和 Intel 独立安装包。这些是仅作 ad-hoc 签名的预览版本，没有 Apple Developer ID 签名，也未经公证；首次打开仍可能被 macOS 拦截，安装前请阅读 README。
- macOS 版将数据库、备份、配置和日志存入用户的 Application Support 目录，从 Finder 启动不再依赖启动目录的写权限。
- 修复 macOS 看门狗将 Python 单文件打包产生的中间进程误判为桌面主程序已退出，导致后端刚启动就自行退出的问题。
- 主程序消失、日志管道已关闭时，后端仍能正常退出，不会因为写日志失败而留下进程。
- 修正 Python 打包资源的查找位置。发布构建会实际检查包内后端的启动、图片缩略图、视频封面与退出，后端终止日志也增加了信号记录。
- 修复转义提示词中的 LoRA 和 hypernetwork 名称解析、关闭图片对比、OpenAI 兼容服务的结构化输出请求。首页及 README 的更新日志链接改为直达本文件。

### 🐛 多标签页打标签不再不同步
在一个标签页里给图片打了标签，另一个开在同一图库上的标签页仍然显示旧状态：星星不亮，搜索页的标签列表和计数也要刷新页面才更新。现在各标签页之间会广播失效通知，各自只重拉真正变了的那部分。
- 给图片打/取消标签（单张或批量）只让其他标签页丢掉这几个路径的缓存，网格只补拉受影响的格子，不会整屏重查。
- 新增、删除、改名、改色标签会让整份缓存失效，搜索页的标签列表和计数也跟着刷新。
- 通知在 150ms 窗口内合并，拖标签颜色选择器不会让别的标签页每动一下都重查一遍。
- 只在同源标签页之间生效；`BroadcastChannel` 不可用时自动跳过，单标签页使用没有变化。

## 2026-11-11
### ✨ 视图：直达预筛选图片
可将关键词、标签、目录、媒体类型等搜索条件保存为可复用视图。打开视图会直接进入匹配的图片列表，并按最新索引重新查询。关键词视图默认收起筛选栏和标签输入，只保留一行摘要与操作，方便专注看图。
- 标签条件按名称和类型保存，不依赖易变的数据库 ID，重建索引后仍能正确恢复；标签不存在时会明确提示，不会悄悄改变查询条件。

## 2026-11-01
### ✨ 全屏查看不再被列表刷新打断
全屏看图时，列表在后台刷新（目录里写入了新图片、轮询刷新、切回页面、walk 模式加载下一批）会关闭预览或把它切到别的图；删除正在查看的图片时，预览也会闪一下再重新打开。
- 现在列表照常刷新，正在查看的图片保持不变、预览也不会关闭；只有这张图被删掉时才关闭。
- 删除正在查看的图片后，预览会直接顺到下一张，删到目录为空才关闭。
- 顺带修复独立运行时通过「查看这张图」链接打开图片会在控制台报错的问题。

## 2026-10-31
### 🐛 桌面版当天第一次打开不再弹「发生了个错误」
桌面版当天第一次打开时，本地服务还在启动，界面却已经先发出了请求，控制台出现连接失败，偶尔还会弹出「发生了个错误」。
- 现在界面会等本地服务就绪后再加载配置，冷启动不再出现该报错。
- 桌面版不再等待 WebUI 里才有的标签页。

## 2026-10-30
### ⚡ 网格：切回上游 vue-virtual-scroller 3.x、缩略图档位、列数计算修正
- 从 `@zanllp/vue-virtual-scroller`（2.0.0-beta.7 + 一个补丁）迁回上游 `vue-virtual-scroller@^3.0.5`。该 fork 停更于 2023-01，缺少上游对快速滚动空洞（#890，修复 #863 / #882）、隐藏 view 遮挡可见内容（#837）以及 view 分配重写（#743）的修复——其中第一条正是快速滚动时「网格中间空一格」那个 bug。
- 适配重写后的组合式实现：内部字段 `$_startIndex` / `$_endIndex` 不再暴露，渲染窗口改由 expose 出来的 `visiblePool` 推算。
- 修正「网格多算一列」：列数改为按 scroller 自身内容盒宽度计算（扣掉 padding 与竖向滚动条），不再使用外层容器宽度。v3 会把包装层撑到「列数 × 步长」，旧算法表现为最右一列被挤出可视区并出现横向滚动条。顺带补上 `gridView` / `batchDownload` 未绑定共享 `scroller` ref 的遗漏（新的测量依赖它）。
- 缩略图尺寸从像素输入改成 8 档滑块（64~1024 几何分布，约合 16/12/8/6/4/3/2/1 列）：滑块只选目标宽度，实际格宽按整行 auto-fit（整数步长，右侧余量小于列数 px）。松手才应用，避免拖动过程中反复重排可见区域。
- 旧的 `defaultGridCellWidth` 像素值会自动吸附到最近档位，无需迁移，持久化 key 不变。

### ⚡ 目录列表：`GET /files` 不再对每个文件多 stat 一次
- `GET /files` 在读取每个条目的 stat 之前还会调一次 `os.path.exists()`，等于在 `scandir` 已经批量返回元数据之后，又逐个补一次完整的 `os.stat()`。Windows 上一次 `os.stat()` 要打开文件句柄（装有文件系统过滤驱动时本机实测 ~70μs，而 `DirEntry.stat()` 直接复用 scandir 读回的数据，只要 ~0.03μs），6932 个文件的目录因此白花约 0.5s。现在改为直接复用 `DirEntry.stat()`，用 `try/except OSError` 保留「迭代期间文件被删就跳过」的语义，不再多发系统调用。
- `is_file()` / `is_dir()` 同样复用这份已缓存的 stat；`os.scandir()` 改用 `with` 上下文管理器，目录句柄及时关闭，不再依赖 GC。
- 端点改成同步 `def`，由 FastAPI 放到线程池执行：大目录扫描期间不再阻塞事件循环，缩略图/图片请求不会被卡住。
- 6932 个文件的目录实测：列表循环 705ms → 110ms，端点整体约 1.2~1.6s → 约 0.4s，返回 JSON 逐字节一致。Linux/macOS 上收益较小（每个条目由 `exists` + `stat` 两次调用降为一次 `fstatat`），行为无差异。

## 2026-10-18
### ✨ 实验性功能：后台静默维护（索引 + 缩略图预热）
- 新实验性功能，**默认关闭**。启动页顶部有提示条，点开是说明弹窗，里面两个开关：静默更新索引、静默预热缩略图（后者需先开启前者）。配置持久化在 `global_setting` 表，桌面端与 WebUI 扩展共用。
- 索引更新不再阻塞搜索页：后台单线程 worker 增量扫描过期目录（分片提交），由 duty-cycle 限速器把整机 CPU 压在大约 20% 以内（单线程最多一个核），前台有操作时让路，重建索引/整理文件期间自动暂停。
- 只预热"开启功能之后新加入索引"的图片缩略图，共享缩略图缓存有 2GB 软上限；老图片仍走原来的按需生成。
- `POST /db/update_image_data` 不再阻塞事件循环（改到线程池执行）；`basic_info`/`expired_dirs` 用 15 秒缓存，页面挂载时不再对每个目录做 stat；新增 `GET /db/index/status`、`POST /db/index/run` 两个端点用于看进度和立即触发。
- 顺带修复：扫描水位写在列目录之后（扫描期间新增的文件可能永久漏掉）、重扫变更图片会丢自定义标签/手动编辑信息、`image.path` 改为 upsert 保留行 id、`Tag.get_or_create` 不再更换 tag id、数据库加 busy timeout 与重试、自动标签匹配器不再跨线程共享连接、`--update_image_index` 改为扫描过期目录而不是只扫根目录。
- 功能开启但索引还在追平时，搜索页只显示一行灰色提示（“索引可能还没更新完，新图片可能暂未出现在结果里”），不阻塞任何操作，追平后自动消失。

## 2026-10-09
### 🔒 后端进程生命周期：不再有孤儿、优雅退出、崩溃自动重启
- 后端进程被放进一个「关闭即杀」的 Windows Job Object：app 进程无论是崩溃、被任务管理器强杀还是断电，后端都会跟着一起结束；后端同时会盯着 app 进程（`--parent_pid`），app 一消失就自己退出。
- 关窗时会先请求后端优雅退出，最多等 3 秒，实在不退才强杀。以前是无条件强杀，后端来不及收尾，而且每次启动都会在 `%TEMP%` 留下一个约 200MB 的解压目录。
- app 运行期间后端意外退出会自动重启（1s/2s/4s 退避，最多 3 次）。
- 桌面版后端的解压目录改为固定缓存路径（`{CACHE_DIR}/iib_api_server`），不再每次启动都解压到新的 `%TEMP%/onefile_{PID}_{TIME}_{RANDOM}`：约 200MB 的自解压只付一次，之后直接复用。以上都会写进启动时间线日志。

### 🐛 启动：等待提示、每日备份延后、耗时日志
- 桌面版等待内置后端就绪时会显示「正在启动本地服务…」和已等待秒数，不再只是静默的骨架屏（首次启动要自解压一个约 50MB 的 onefile 程序，通常 5–10 秒）。
- 每日数据库备份延后 `IIB_DB_FILE_BACKUP_DELAY` 秒（默认 30）执行，不再和冷启动抢磁盘 I/O；仍在后台线程里用 SQLite 在线备份接口取一致性快照。
- 增加启动时间线日志：`iib_api_server.log` 里的 `[TIMELINE]` 行（毫秒时间戳，覆盖 tauri 壳 / sidecar / 前端 `fe_event` 三端），方便量化冷启动各阶段耗时。

## 2026-10-08
### 🐛 修复桌面版首次打开误报"发生了个错误"
桌面版 webview 一就绪就会发启动请求，此时自带的后端（onefile 自解压程序）可能还没监听端口，请求拿不到任何 HTTP 响应，前端于是弹出通用的"发生了个错误"。当天第一次打开时最明显：后端还要先整库复制一份几百 MB 的数据库备份，才会开始监听。
- 启动请求现在会先等后端能响应：探活每 500ms 重试一次、最多等 60 秒，等待期间不再弹错误提示。
- 每日数据库备份改为后台线程执行，并使用 SQLite 在线备份接口做一致性快照，不再阻塞端口监听；每天一次、文件命名、保留份数等逻辑不变。

## 2026-10-04
### ✨ 更多文件类型支持统一预览
点击非图片/视频/音频的文件不再毫无反应，而是打开同一个预览弹窗。文本类文件（json、txt、md、yaml、csv、代码等）从已有的 `/file` 接口读取后按文本展示：JSON 自动格式化，GBK / UTF-16 等非 UTF-8 编码会尝试解码，并且只读取前 512KB，避免超大文件卡住浏览器。PDF 用内置阅读器打开，SVG/ICO 直接内联展示；无法识别的类型则回退到带「下载」和「使用默认应用打开」的弹窗。文件卡片还增加了按类型区分的图标、悬停「预览」提示和手型光标，能一眼看出哪些文件可以打开。

### ⏱️ 文件卡片显示视频时长
视频文件现在会在封面左下角显示加粗的时长角标（类似播放器的时间胶囊），视频播放弹窗里也会显示。时长由浏览器懒加载，按文件缓存、最多 3 个并发，并做了延迟触发，快速滚动时不会打请求。浏览器无法解码的格式（mkv/avi/flv）就不显示。

### 🏷️ 模糊搜索支持标签筛选（AND）
模糊搜索页的「搜索范围」左边新增标签多选：选中多个标签时只返回同时含有全部标签的文件（AND），并与已有的范围、媒体类型、正则等条件叠加。筛选条件也会一起存进搜索历史。标签选项直接用页面本来就拉到的标签列表，在前端过滤掉 `pos` / `size` 这两类海量标签。

## 2026-08-21
### 🔒 修复 is_path_trusted 的路径穿越问题（CWE-22/CWE-59）
加固路径操作所用的可信路径检查。比较前先通过 `os.path.realpath()` 解析符号链接，并在 `startswith()` 判断中追加结尾的 `os.sep`，避免前缀碰撞导致绕过。

### ⚡ 更快地加载与生成缩略图
- 大型图库的缩略图加载更快。
- 收紧了缩略图生成的锁，使无关的缓存键不再互相串行；损坏/已删除的源图现在返回 404，而不是被反复重试的 500。

### 🐛 修复搜索遗漏相同时间戳图片的问题
此前 `date_time` 完全相同的图片在搜索结果中被漏掉；现在会全部正确返回。

### 📚 文档
README 现在推荐并链接同一作者开发的 SpindleStudio（原 MuseStudio）。

## 2026-07-22
### 🔧 ComfyUI：从使用自定义采样器节点的 workflow 提取提示词
此前 ComfyUI 解析器只按 `class_type.startswith("KSampler")` 定位采样器节点，使用自定义采样器（如 `ClownsharKSampler`）的 workflow 会解析失败。现在当没有 `KSampler*` 节点命中时，会按输入签名（positive/negative 条件及典型采样器输入）定位采样器，并跨中间节点（`FluxGuidance`、`ConditioningZeroOut` 等）通用地解析提示词；`ConditioningZeroOut` 被视为丢弃其提示词；若完全不存在类似采样器的节点，则回退为收集所有 `CLIPTextEncode` 文本。

### 🖼️ comfyui-image-saver 保存的 WebP 元数据
由 Alexopus 维护的 comfyui-image-saver 保存的 WebP 图片，现在能正确显示其元数据。

## 2026-06-23
### 🔎 可选的 TwelveLabs Marengo 向量后端
为主题聚类与语义搜索所用的提示词文本向量，新增可选的 TwelveLabs Marengo 后端。

- 设置 `EMBEDDING_MODEL=marengo3.0`，即可将向量计算改为走 TwelveLabs Marengo，而非 OpenAI 兼容接口。
- 设置 `TWELVELABS_API_KEY` 为你的 TwelveLabs Key（未设置时回退到 `OPENAI_API_KEY`，以保持向后兼容）；向量计算会忽略 `OPENAI_BASE_URL`。
- 完全可选且不影响现有行为：未选择 Marengo 模型时，默认的 OpenAI 兼容路径保持不变。
- 需要可选依赖 `twelvelabs>=1.2.8`。可在 https://twelvelabs.io 获取免费 API Key。

## 2026-06-09
### ⚙️ 启动页隐藏最近文件面板的选项
新增 `showRecentInStartup` 全局设置（默认开启），可在全局设置的 “Other” 下切换，以便不需要该功能的用户隐藏启动页的最近文件面板、节省屏幕空间。

## 2026-06-04
### 🗄️ 修复大文件夹下 "too many SQL variables" 的问题
递归扫描超过 999 张图片时，`get_by_image_ids` 会触发 SQLite 默认的 999 个绑定变量上限而失败。现在查询会按 900 个一批进行分批，安全地保持在该上限之下。

### 🧠 为 LLM 请求加入 JSON Schema
为 `tag_graph` 和 `topic_cluster` 的 LLM 请求加入 JSON Schema（会转换成 llama.cpp grammar）以强制输出合法 JSON；同时修复了提示词搜索结果相似度相等时堆排序抛 `TypeError` 的问题。

## 2026-05-17
### 📊 趋势与统计面板
新增趋势与统计面板，直观展示图像生成活动的历史变化。

**功能:**
- **贡献热力图**: GitHub 风格的日历热力图，显示每日图像生成数量，支持年月标签和横向滚动
- **月度趋势**: 柱状图展示每月图像生成量变化
- **Top 模型**: 最常用的生成模型分布
- **Top 来源**: 不同软件/工具的图像生成来源分布（ComfyUI、SD WebUI、Fooocus 等）
- **总数与磁盘占用**: 快速查看图片总数和磁盘使用量
- **多语言**: 日期/月份标签自动适配语言设置

**入口:**
- 启动页 TikTok 开关旁的 📊 图标按钮
- Launch 区域下的 "趋势" 选项

**设计说明:**
- 热力图使用纯 HTML/CSS 实现，渲染清晰，支持原生 tooltip
- 纯只读查询，不修改数据库结构
- 结果缓存以加速后续访问

## 2026-03-21
### 📁 修复右键保存图片文件名问题
修复了通过右键菜单保存图片时，文件名显示为"file"而不是实际文件名的问题。现在右键保存图片或拖拽到其他应用时，都会保留原始文件名。

## 2026-03-19
### ⚙️ 自定义面板设置
新增了自定义全屏信息面板功能区块显示的功能。

**功能特性：**
- **面板设置**：点击设置图标即可开关各个功能区块的显示
- **灵活显示**：可显示/隐藏操作按钮、文件信息标签、自定义标签、布局控制、可拖拽图片、提示词标签页
- **持久化存储**：设置自动保存到后端，下次访问时恢复

**使用方法：**
1. 打开任意图片的全屏信息面板
2. 点击右上角的设置图标（⚙️）
3. 切换开关来显示/隐藏不同的功能区块
4. 设置会自动保存并生效

**使用场景：**
非常适合需要简洁界面或只使用特定功能的用户。每个用户都可以根据自己的工作流程自定义面板，只显示需要的区块，隐藏不使用的部分以减少视觉干扰。

**注意：** 设置按用户存储在后端，因此您的自定义布局将在不同会话和设备间保持。

<img width="400" alt="面板设置" src="docs/imgs/panel-settings.png" />

## 2026-03-17
### 🖼️ 专为ComfyUI设计的图片拖拽功能
新增了专为ComfyUI工作流还原设计的图片拖拽传输功能。

**功能特性：**
- **一键获取原图**：点击即可显示原始图片，随时准备拖拽
- **ComfyUI集成**：可直接将图片拖拽到ComfyUI中，自动还原完整工作流
- **双重入口**：在全屏信息面板和文件网格中均可使用）

**使用方法：**
1. 点击"点击获取原图，抓取拖拽至其他应用"按钮
2. 原始图片立即显示
3. 将图片直接拖拽到ComfyUI界面中
4. ComfyUI会自动提取元数据并重建工作流

**使用场景：**
完美支持从IIB到ComfyUI的图片转移。当您将图片拖拽到ComfyUI时：
- 原始图片被加载
- 从元数据中提取生成参数
- 自动重建完整工作流
- 无需手动输入参数

**注意：** 此功能保留图片中的所有生成元数据，实现与ComfyUI及其他兼容工具的无缝工作流传输。

[视频演示](https://github.com/user-attachments/assets/86ee87c8-887a-49ce-a3ed-07a4a2321253)

## 2026-03-15
### 📝 可编辑的生成信息
新增了在界面中直接编辑图片生成提示词和元数据的功能。

**功能特性：**
- **提示词编辑器模态框**：通过友好的界面编辑正负向提示词和生成参数
- **键值对编辑器**：添加自定义元数据字段，支持字符串和JSON值模式
- **智能缓存**：EXIF数据现在会被缓存到数据库中，以便更快地后续检索
- **编辑标记**：手动编辑的提示词会被标记，并与原始文件元数据分开保存
- **数据验证**：对必填字段和唯一键约束进行内置验证

**使用方法：**
1. 点击任意图片生成信息面板上的"编辑"按钮
2. 在模态框中修改正负向提示词和其他参数
3. 如需要，使用键值对编辑器添加自定义元数据
4. 点击"保存提示词"更新数据库
5. 编辑过的提示词会被标记，并将覆盖原始文件元数据

**注意：**编辑过的提示词存储在数据库中，不会修改原始图片文件。

<img width="400" alt="Prompt editing" src="docs/imgs/prompt-edit.png" />

## 2026-02-23
### 🎬 视频原地播放功能
为宽度超过 400px 的视频 item 添加了原地播放功能。

**功能特性：**
- **"在此播放"按钮**：鼠标悬停在视频上时，左下角会显示播放按钮
- **原地播放**：点击按钮直接在网格 item 内播放视频，无需打开弹窗
- **自动停止其他视频**：播放新视频时，会自动停止其他正在播放的视频
- **智能重置**：列表重新排序或刷新时，自动停止播放

**使用方法：**
1. 确保网格单元格宽度大于 400px（可在设置中调整）
2. 将鼠标悬停在任意视频缩略图上
3. 点击左下角的"在此播放"按钮
4. 视频将在 item 内播放，带有完整的控制条
5. 点击其他位置或播放其他视频即可停止

**注意：** 中心的播放图标仍然可以打开模态框播放器进行全屏查看。

<img width="400" alt="视频原地播放" src="docs/imgs/file-item-play-here.png" />
## 2026-02-22
### 📝 解析额外 JSON 元数据
解析并混入图片元数据中的 `extraJsonMetaInfo` 字段。

### 🎡 提示轮播
新增提示轮播组件，包含 10 条多语言提示，帮助用户发现功能。

### 🗄️ 优化数据库备份
优化数据库备份为每天一次，并减少最大备份数为 4 个。

### 📚 文档改进
修复 URL 编码示例中的关键词，并重组技能文档。


## 2026-02-17
### 🗂️ 智能整理 - AI 驱动的文件整理

使用 AI 自动将零散图片整理到有意义的文件夹中。

**功能特性：**
- **语义聚类**：基于 AI 向量化技术，自动将语义相似的图片分组
- **智能命名**：AI 自动生成有意义的文件夹名称，支持多语言
- **预览确认**：执行前可预览整理方案，支持跳过或调整特定分组
- **后台处理**：大文件夹在后台异步处理，不影响继续使用
- **灵活配置**：支持移动/复制、设置最小聚类大小、递归处理子文件夹

**使用方法：**
1. 进入需要整理的文件夹
2. 点击地址栏中的「智能整理」按钮
3. 在弹窗中配置选项
4. 等待 AI 分析（向量化 → 聚类 → 生成标题）
5. 预览整理方案 - 鼠标悬停文件名可查看缩略图
6. 确认执行

<img width="500" alt="智能整理配置弹窗" src="docs/imgs/smart-organize-config-modal.png" />

<img width="500" alt="智能整理生成标题" src="docs/imgs/smart-organize-generate-title.png" />

<img width="800" alt="智能整理预览" src="docs/imgs/smart-organize-preview.png" />

<img width="800" alt="智能整理预览列表" src="docs/imgs/smart-organize-preview-list.png" />

https://github.com/user-attachments/assets/c1279556-d255-4e71-b230-48523a4859bf

> 前置条件：与自然语言搜索相同 - `OPENAI_BASE_URL`、`OPENAI_API_KEY`、Python 依赖 `numpy`、`hnswlib`

### 压平文件夹
新功能：将所有子文件夹中的文件移动到当前文件夹，支持文件名冲突检测。


## 2026-02-01
### 支持拖拽到文件夹与更安全的移动/复制
- 支持拖拽文件到文件夹，并修复右侧打开文件夹与界面细节。
- 新增移动/复制“出错继续”选项与预设快捷键指引。

## 2026-01-30
### 新增日志文件输出
程序会写入 `log.log` 便于排查问题，同时优化了部分 UI 样式。

## 2026-01-29
### 新增 EXIF 元数据浏览器
支持 EXIF/元数据分层浏览与高亮显示。

## 2026-01-26
### TikTok 视图删除同步
删除操作在 TikTok 风格视图中保持同步。

## 2026-01-25
### TikTok 信息面板优化
调整背景遮罩与预览返回逻辑，优化面板布局。

## 2026-01-24
### 修复视频流 Range 解析
提升大文件视频流吞吐。

## 2026-01-22
### 标签校验、清理与性能优化
新增标签名校验与清理，优化标签查询，并补充空值安全处理。

## 2026-01-18
### ComfyUI 提示词导出与标签关系图优化
新增一次性提取全部 ComfyUI 提示词；改进标签关系图筛选、全屏与多语言。

## 2026-01-10
### 新增标签关系图可视化
为 Topic 聚类提供关系图可视化（ECharts）。

## 2026-01-06
### 可选依赖处理优化
支持 `IIB_SKIP_OPTIONAL_DEPS`，并改进可选依赖报错信息。

## 2026-01-05
### 安装脚本重构
简化依赖安装流程并增强错误处理。

## 2026-01-04
### 下载与依赖版本修复
修复多文件下载、移除硬编码测试路径，并锁定关键依赖主版本与运行时版本信息。

## 2026-01-03
### Topic 搜索与聚类改进
默认展示缓存主题、优化聚类默认参数，并增强 LLM 标题生成稳定性。

## 2026-01-01
### 认证弹窗修复
避免重复提示并使用密码输入框。

## 2025-12-31
### Topic 聚类加速
使用 ANN（hnswlib）提升聚类性能。

## 2025-12-29
### 异步聚类与结果缓存
聚类任务异步执行并展示进度，缓存 embedding 失败，并持久化聚类结果。

## 2025-12-28
### Topic embedding 非阻塞
Topic embedding 改为非阻塞并限制输入长度。

## 2025-12-18
### 修复视频封面生成失败

## 2025-12-15
### 新增音频文件播放支持，改进TikTok视图
现在可以直接在IIB中播放音频文件，播放控件已集成到TikTok风格的查看器中。

## 2025-11-30
### 实现自动打标签功能
支持基于自定义规则自动为图片添加标签。

## 2025-11-10
### 新增WebM视频格式支持

## 2025-8-24
### 改进TikTok查看器体验
- 全局设置中添加导航按钮开关
- 使用fit-content改进视频显示
- 保持视频原始纵横比，改善垂直滚动体验

## 2025-8-23
### 新增视频标签搜索和随机排序，支持多语言

## 2025-7-13
### 新增媒体类型筛选器
搜索结果支持按图片或视频类型筛选。

## 2025-5-25
### 新增TikTok视图用于查看视频和图片
![image](https://github.com/user-attachments/assets/3019cf35-319c-47a1-a620-8aac9558b11b)

## 2025-3-12
### 新增Stealth Infotext解析器
支持解析使用隐写PNG信息技术嵌入的隐藏元数据。

## 2025-2-23
### 新增"试试手气"功能
随机浏览图片集合的趣味功能。

## 2025-1-28
### 图片预览模式下暂停轮询刷新

## 2025-1-26
### 新增Invoke.AI支持
支持查看和解析Invoke.AI生成的图片元数据。

## 2024-12-26
### 支持禁用最大化和仅路径模糊搜索选项

## 2024-11-24
### 新增批量下载无压缩选项
下载多个文件时可选择不打包成zip压缩包。

## 2024-11-16
### 支持更多快捷键

## 2024-11-7

### 自定义tag支持以首字母分类排列展示

![image](https://github.com/user-attachments/assets/0bdc0f02-71ed-4c40-b544-a798fb47eca9)


## 2024-9-28
### 支持自定义tag颜色

https://github.com/user-attachments/assets/bf80fcea-fbcf-4fb8-bba4-16063763d6a9


## 2024-9-7
### 添加更多自定义tag的入口
![image](https://github.com/user-attachments/assets/2577d677-1617-4c17-8dd5-ff9fe50d0ca6)
![image](https://github.com/user-attachments/assets/736cfd2d-bea5-4892-a0fd-e9fa2a11bc14)




## 2024-8-24
### iib_app_cli: 预编译的命令行版本
![image](https://github.com/user-attachments/assets/5374db2b-9633-4106-907f-730eaf186ac7)
## 2024-8-18
### 支持设置当前帧作为视频封面

<img width="1009" alt="image" src="https://github.com/user-attachments/assets/f8655a20-54bb-4606-adb2-d8dd770f23b4">

![image](https://github.com/user-attachments/assets/9ca418b0-d16c-492c-aa16-d67f47209a21)


### 支持关闭同步，以实现简单的设置隔离机制，仅在浏览器中存储相关数据

![image](https://github.com/user-attachments/assets/0cab4ee6-1682-43d3-af00-e68f9e7b7f7f)




## 2024-8-7
### 添加选项控制生成信息面板的逗号
![image](https://github.com/user-attachments/assets/1ce804e3-fab9-4578-a121-3c408a32edfa)


## 2024-7-27
### 添加选项来控制自动刷新
![image](https://github.com/user-attachments/assets/18cb8af8-c642-41d8-9480-6a4f59255fc4)



## 2024-7-18
### 新增轮询刷新功能
<img width="1069" alt="image" src="https://github.com/user-attachments/assets/0a1bef25-58f1-405d-91d2-ce2bde658a8d">

## 2024-7-17
### 实现了walk模式下的自动更新

需要注意的是如果你向下滚动太多的话IIB将不会自动更新，这是出于性能的考虑

https://github.com/user-attachments/assets/8526b66a-35c6-426f-8ca1-99cdd30b1bec


## 2024-7-15
### 添加了工作区快照的功能，支持自定义启动页面


![image](https://github.com/user-attachments/assets/53e34866-8a93-41f0-bcbd-b01897374966)
<img width="650" alt="image" src="https://github.com/user-attachments/assets/a64b396a-e129-4028-aa35-2db466950e23">


![image](https://github.com/user-attachments/assets/7df6dcd0-2a72-4b9b-b6f8-21be453d0261)



## 2024-7-10
### 新增了pyinstaller编译的版本，大幅度降低了杀毒软件误报的概率。

[report](https://www.virustotal.com/gui/file/a23dda33e0e6b146938dac87310276e7a92849bcaee3af4198eba1398b8d1619?nocache=1)

## 2024-7-8

### 支持通过启动参数提前生成缓存 ，支持通过环境变量特化缓存文件夹
<img width="1260" alt="image" src="https://github.com/zanllp/sd-webui-infinite-image-browsing/assets/25872019/3014c47e-0afc-49fb-bcea-e05ddf43e476">
<img width="700" alt="image" src="https://github.com/zanllp/sd-webui-infinite-image-browsing/assets/25872019/2e8dd658-22bf-4656-9f67-4af395676faf">


## 2024-7-3

### 实现了个简单的插件系统，支持自定义插件

我还写个Pixiv插件，可以直接在IIB里面看Pixiv图片的图形信息了。如果你对这个感兴趣，或者你需要写自己个插件，可以看看这个

[插件](https://github.com/zanllp/pixiv_iib_plugin）

## 2024-7-1
### 添加 移动到/ 复制到 / 复制文件路径 和在新标签页打开文件位置 到上下文菜单
![image](https://github.com/zanllp/sd-webui-infinite-image-browsing/assets/25872019/e28b2022-93ea-43b2-b255-9988303769bd)

## 2024-6-29
### 去除全屏预览下第一个文件不能删除的限制，修复ESC可能无法退出，新增支持双击图片退出


<img width="1895" alt="image" src="https://github.com/zanllp/sd-webui-infinite-image-browsing/assets/25872019/b8d59b5c-9bfd-4281-8bb4-f8056834bf17">

## 2024-6-27
### 支持调整遮罩透明度


<img src="https://github.com/zanllp/sd-webui-infinite-image-browsing/assets/25872019/ebf45564-0f95-4de4-86c0-f29984cb7adf" >
<img src="https://github.com/zanllp/sd-webui-infinite-image-browsing/assets/25872019/691ee05f-ada7-4840-ac42-fee6eb6bbbf2" width="512">
<img src="https://github.com/zanllp/sd-webui-infinite-image-browsing/assets/25872019/c2f0e750-498b-4a78-880a-2aadc5b7cb7c" width="512">

## 2024-6-26
### 新增全屏浏览时的实验性并排布局
![image](https://github.com/zanllp/sd-webui-infinite-image-browsing/assets/25872019/9731a72a-4e1c-4be3-972b-65f708fec285)

https://github.com/zanllp/sd-webui-infinite-image-browsing/assets/25872019/993bf6a9-f23e-4ade-91da-8ee44f99c496

## 2024-6-24
### 实现自动同步全局设置到后端
相关issue: https://github.com/zanllp/sd-webui-infinite-image-browsing/issues/509


## 2024-6-22
### 添加了带固定功能的搜索历史
![image](https://github.com/zanllp/sd-webui-infinite-image-browsing/assets/25872019/24a30b4d-5fb5-4429-830a-fcb9921ece7e)
![image](https://github.com/zanllp/sd-webui-infinite-image-browsing/assets/25872019/6441e3ab-8423-4fe0-add2-c9bea6c4f1d7)
![image](https://github.com/zanllp/sd-webui-infinite-image-browsing/assets/25872019/0b11c3e6-44c4-46be-ae0e-a05166328436)


## 2024-6-15
### 浮动面板增加全屏查看按钮
<img width="1906" alt="image" src="https://github.com/zanllp/sd-webui-infinite-image-browsing/assets/25872019/17a02fc0-2351-4778-886e-23d7e0783d18">

![image](https://github.com/zanllp/sd-webui-infinite-image-browsing/assets/25872019/73333e05-d51f-4ad1-8c3a-56ee41961e38)
### 支持.avif
<img width="788" alt="image" src="https://github.com/zanllp/sd-webui-infinite-image-browsing/assets/25872019/6e2e2f65-6233-437e-88dd-380f046e9b93">

## 2024-6-13
### 支持StableSwarmUI


![image](https://github.com/zanllp/sd-webui-infinite-image-browsing/assets/25872019/55039781-fd28-454a-8645-959a160bdfc9)

![image](https://github.com/zanllp/sd-webui-infinite-image-browsing/assets/25872019/88e3e1a4-de59-42fa-953e-7223a9eea5e0)

## 2024-6-11
### 显著的性能优化
在Walk模式下，滚动现在更加流畅
### 提高兼容性

#### 添加了Fixed模式以解决现有的兼容性问题，提供更快的初始化速度。
<img width="409" alt="image" src="https://github.com/zanllp/sd-webui-infinite-image-browsing/assets/25872019/13ac8d79-25cc-40ad-bcf9-0fa544a0d162">

<img width="892" alt="image" src="https://github.com/zanllp/sd-webui-infinite-image-browsing/assets/25872019/798ab54c-9c66-4bf9-abf4-d96259737a5f">

#### 用户现在可以在Walk模式和Fixed模式下直接打开SMB等协议文件夹。
![image](https://github.com/zanllp/sd-webui-infinite-image-browsing/assets/25872019/61a5f1d0-6131-4be7-a3ca-34ddc22ee4d5)
![image](https://github.com/zanllp/sd-webui-infinite-image-browsing/assets/25872019/88d1ca37-1d44-4746-8fb2-358e6d0e386c)
### 新增版本信息提醒
用户将在有新版本可用时收到通知
<img width="971" alt="image" src="https://github.com/zanllp/sd-webui-infinite-image-browsing/assets/25872019/ab80f151-43b2-458b-b096-b8a6dcc6d375">
<img width="479" alt="image" src="https://github.com/zanllp/sd-webui-infinite-image-browsing/assets/25872019/f1ab2d30-0437-42d9-ad5b-1f84d5b72a2a">
## 2024-6-1
### 添加对NovelAI的支持

![image](https://github.com/zanllp/sd-webui-infinite-image-browsing/assets/25872019/77c3842f-6c58-4920-b075-beb4d5ff0859)
![image](https://github.com/zanllp/sd-webui-infinite-image-browsing/assets/25872019/04720dc0-2b8a-4656-8c8b-18e3548b8284)
## 2024-5-30
### 支持快速添加tag到指定搜索框


https://github.com/zanllp/sd-webui-infinite-image-browsing/assets/25872019/14e2b194-329e-494d-9c26-7deba3bcd3e3



## 2024-5-26
### 文件夹封面预览
![@U1J}S KF8`OJH(T{J)_Q9](https://github.com/zanllp/sd-webui-infinite-image-browsing/assets/25872019/e96afefd-3f54-42eb-88e6-fddd25e5b1c3)
## 2024-5-21
### 支持重命名
![image](https://github.com/zanllp/sd-webui-infinite-image-browsing/assets/25872019/1c71483b-6845-4103-9f4c-2c781426e00f)
![image](https://github.com/zanllp/sd-webui-infinite-image-browsing/assets/25872019/ac618627-42f0-428d-a916-825baf128a2e)
## 2024-4-14
### 添加了一个脚本用于文件夹迁移

详情见：https://github.com/zanllp/sd-webui-infinite-image-browsing/wiki/Proper-Folder-Migration-to-Avoid-Data-Loss---%E6%AD%A3%E7%A1%AE%E7%9A%84%E8%BF%81%E7%A7%BB%E6%96%87%E4%BB%B6%E5%A4%B9%E9%81%BF%E5%85%8D%E6%95%B0%E6%8D%AE%E4%B8%A2%E5%A4%B1

## 2024-4-13
### 支持给路径添加别名
<img width="491" alt="image" src="https://github.com/zanllp/sd-webui-infinite-image-browsing/assets/25872019/1a8597df-4821-4698-aa4a-134e5bd7b909">

![image](https://github.com/zanllp/sd-webui-infinite-image-browsing/assets/25872019/65c4bbfa-7d43-465f-9c3e-ebdb0708cc69)

## 2024-3-28
### 支持保留多选

https://github.com/zanllp/sd-webui-infinite-image-browsing/assets/25872019/823c9c8b-decb-4830-95d4-4b1f01ea298e



### 支持Fooocus
![image](https://github.com/zanllp/sd-webui-infinite-image-browsing/assets/25872019/1e43e4dd-23e3-4679-b749-635391fe5eb8)
![image](https://github.com/zanllp/sd-webui-infinite-image-browsing/assets/25872019/7b88bacd-e011-44f5-9c9c-7582f43297d2)
![image](https://github.com/zanllp/sd-webui-infinite-image-browsing/assets/25872019/638af745-ee4a-4134-af1b-18118afcb837)


### 支持视频流式，视频封面自动生成，视频搜索，以及给视频打标签 

![image](https://github.com/zanllp/sd-webui-infinite-image-browsing/assets/25872019/ed8967c2-56c2-46ef-b8d6-577ded932761)
![image](https://github.com/zanllp/sd-webui-infinite-image-browsing/assets/25872019/20a45b0b-0605-43bf-b973-1a3afeba7659)
![image](https://github.com/zanllp/sd-webui-infinite-image-browsing/assets/25872019/b675b959-09c8-49b2-91ff-322131cf7e2f)
![image](https://github.com/zanllp/sd-webui-infinite-image-browsing/assets/25872019/04866813-b5fc-4e7a-be9b-9e808364013c)

## 2024-3-21
### 支持使用系统默认应用打开文件，支持保存选中的文件信息

<img width="939" alt="image" src="https://github.com/zanllp/sd-webui-infinite-image-browsing/assets/25872019/170e86cc-3d6c-4795-871e-e00c2f11d8d3">

<img width="1593" alt="image" src="https://github.com/zanllp/sd-webui-infinite-image-browsing/assets/25872019/e4c8095c-6017-4131-883e-68565378f403">

<img width="822" alt="image" src="https://github.com/zanllp/sd-webui-infinite-image-browsing/assets/25872019/826648ff-00df-4dee-988e-4e7c8d321562">


## 2024-3-15
### 支持sd webui的 --subpath 选项
![image](https://github.com/zanllp/sd-webui-infinite-image-browsing/assets/25872019/ebd3c77f-f040-48c8-8227-539bac770046)

![image](https://github.com/zanllp/sd-webui-infinite-image-browsing/assets/25872019/ae0e9e35-c1df-449b-8c74-b47798a27d0f)
###  导出更多函数支持方便控制IIB
https://github.com/zanllp/sd-webui-infinite-image-browsing/blob/main/vue/usage.md
## 2024-3-3
### 添加网格视图中的更改指示器，以确定图像之间更改了哪些参数
Thanks to @fg-uulm for the contribution

![image](https://github.com/zanllp/sd-webui-infinite-image-browsing/assets/25872019/e71bc957-1cb8-478a-8891-4a57edb4a531)


## 2024-1-24
### 支持手动控制深色模式
<img width="562" alt="image" src="https://github.com/zanllp/sd-webui-infinite-image-browsing/assets/25872019/cfcbedd8-c981-430e-97ed-617617141baa">

### 支持浮动信息面板支持查看结构化Prompt
感谢 @fg-uulm 的贡献
<img width="1037" alt="image" src="https://github.com/zanllp/sd-webui-infinite-image-browsing/assets/25872019/b14226f8-00f1-48ff-bc50-154b456aa528">
### 支持图像比较时同时支持比较Prompt
感谢 @fg-uulm 的贡献

![image](https://github.com/zanllp/sd-webui-infinite-image-browsing/assets/25872019/ad2f329d-59e0-446b-af1d-700675e31100)
## 2023-12-11
### 在启动页打开页面支持打开到新tab或者侧边
右键菜单
![image](https://github.com/zanllp/sd-webui-infinite-image-browsing/assets/25872019/aca45f77-2722-4437-9d20-85d0b84bcb43)


## 2023-11-15
### 支持在指定文件夹内进行搜索，并且搜索时不再要求精确匹配
<img width="961" alt="image" src="https://github.com/zanllp/sd-webui-infinite-image-browsing/assets/25872019/b45e5193-ea18-4882-b334-037da51a03eb">

https://github.com/zanllp/sd-webui-infinite-image-browsing/assets/25872019/35347107-dd0c-403a-b6ed-576a3a1edcc2

## 2023-10-29
### 支持给图像批量添加tag和移除tag
https://github.com/zanllp/sd-webui-infinite-image-browsing/assets/25872019/8a3382bf-7b98-4f15-96f0-fbad9cd5ee97

## 2023-10-1
### 支持重建图像索引来移除无用的tag

<img width="943" alt="image" src="https://github.com/zanllp/sd-webui-infinite-image-browsing/assets/25872019/b190963b-3a30-47cd-915e-48780af62d32">

<img width="414" alt="image" src="https://github.com/zanllp/sd-webui-infinite-image-browsing/assets/25872019/3ec986a2-6612-4b9c-a56c-d2547730654c">


## 2023-9-23
### 模糊搜索添加正则式支持

<img width="466" alt="image" src="https://github.com/zanllp/sd-webui-infinite-image-browsing/assets/25872019/51a489b3-08ab-4c98-b171-df105f53e46b">

## 2023-9-12
### 支持视频播放

https://github.com/zanllp/sd-webui-infinite-image-browsing/assets/25872019/213bc40b-94f4-4290-8e5d-914c5e5d15e8



## 2023-9-10
### 支持自定义walk模式的路径
![image](https://github.com/zanllp/sd-webui-infinite-image-browsing/assets/25872019/d001e86c-e5d5-4cdd-92b7-7914a5c75f52)

## 2023-9-8
### 支持繁体中文
<img width="343" alt="image" src="https://github.com/zanllp/sd-webui-infinite-image-browsing/assets/25872019/932088f3-858e-45e6-9594-f01bbe725724">

## 2023-9-1
### 图像搜索获取的图片从固定最大500个改成基于cursor的分页加载形式
本次修改包括”图像搜索“和”模糊搜索“
## 2023-8-31
### 新增一个添加tag方式
点击”爱心“ 图标或者tag列表都能给图片添加tag

<img width="266" alt="image" src="https://github.com/zanllp/sd-webui-infinite-image-browsing/assets/25872019/393925dc-8ac7-4e1a-a044-c983805a0b0c">

## 2023-8-27

### 如果IIB不是运行在一个单独的浏览器tab中的话，那么它将只会把文件发送到它所在的页面

相关issue [#385](https://github.com/zanllp/sd-webui-infinite-image-browsing/issues/385)

### 允许你删除单张图片而无需确认

<img width="473" alt="image" src="https://github.com/zanllp/sd-webui-infinite-image-browsing/assets/25872019/39b735a6-2317-40c6-b964-bd4dddcf968d">

## 2023-7-30
### 更直观的tag管理
基于文本hash分配颜色

![LBTXK}1Y$HEI V{R8JIKM 0](https://github.com/zanllp/sd-webui-infinite-image-browsing/assets/25872019/0b4e6300-552e-44e8-b43d-c2412a32ce35)

### 新增更多便利的操作
#### 使用walk模式打开当前文件夹

<img width="344" alt="image" src="https://github.com/zanllp/sd-webui-infinite-image-browsing/assets/25872019/8f137dfd-cf3c-47f2-af80-7aa2af9de644">


#### 仅复制正向的提示词


<img width="1235" alt="image" src="https://github.com/zanllp/sd-webui-infinite-image-browsing/assets/25872019/b1ce8034-7bd0-4c14-96d0-4f8d357808fa">

#### 可以直接在首页删除快速移动列表的某一项，支持清理`最近`

<img width="1526" alt="image" src="https://github.com/zanllp/sd-webui-infinite-image-browsing/assets/25872019/0d54bc12-9d67-4057-ad12-7dea646e52ee">

### 实现了对ComfyUI的一些基础支持
详情看 https://github.com/zanllp/sd-webui-infinite-image-browsing/issues/202
## 2023-7-27
### 重构walk功能
原有的walk仅支持2级的文件夹速度，我重构了这个功能现在对文件夹结构不再有要求。并且你不需要担心文件夹的大小会影响太多速度，一切都是按需加载。
除了首页外你还在文件夹右键菜单里面开启walk功能。

![image](https://github.com/zanllp/sd-webui-infinite-image-browsing/assets/25872019/03785079-9bb4-40af-8d4e-df6c16628349)

## 2023-7-23
### 增加特化访问控制路径和权限的支持
```.env
IIB_ACCESS_CONTROL=enable
IIB_ACCESS_CONTROL_ALLOWED_PATHS=save,extra
IIB_ACCESS_CONTROL_PERMISSION=read-only
```
有关更多详细信息，请参见 [https://github.com/zanllp/sd-webui-infinite-image-browsing/blob/main/.env.example ↗](https://github.com/zanllp/sd-webui-infinite-image-browsing/blob/main/.env.example)。
## 2023-7-22
### 新增批量下载功能，支持从其他页面收集选中图片进行打包下载和归档

https://github.com/zanllp/sd-webui-infinite-image-browsing/assets/25872019/94adc089-1e86-4915-931e-78c15e8bcdef
## 2023-7-21
### 重新调整了IIb的布局，让它能够刚好占满除顶部tab以外的空间
从根本上避免了双重滚动条的存在，以前都是依赖于“在新tab打开”来解决这个事情，我认为这能够给体验带来个非常大的进步
![image](https://github.com/zanllp/sd-webui-infinite-image-browsing/assets/25872019/43023b1e-a5c8-4460-844a-a6d82ceda99e)

## 2023-7-19
### 改进自定义tag的用户体验
允许你直接看到添加了哪些自定义的tag。目前设定在网格宽度在128px以上时才启用


<img width="927" alt="image" src="https://github.com/zanllp/sd-webui-infinite-image-browsing/assets/25872019/50aeb7f2-74f3-46fd-ae29-9c438c061c23">
<img width="493" alt="image" src="https://github.com/zanllp/sd-webui-infinite-image-browsing/assets/25872019/0810000e-7d0b-48b2-a6df-22293c730bfd">

## 2023-7-17
### 新增对lyco的支持
![XR11935Y71XP@ZE2$O(9`RV](https://github.com/zanllp/sd-webui-infinite-image-browsing/assets/25872019/7838c278-a941-4372-8476-6e3a96c7ce10)
### 支持发送到openOutpaint 和在单独tab使用 发送到ControlNet


https://github.com/zanllp/sd-webui-infinite-image-browsing/assets/25872019/d89e7408-38a7-4eeb-84d1-cdcd01f090c9
## 2023-7-16
### 新功能：创建文件夹和复制文件
<img width="1471" alt="image" src="https://github.com/zanllp/sd-webui-infinite-image-browsing/assets/25872019/8c093288-133a-4969-9c37-352a848bed59">
<img width="455" alt="image" src="https://github.com/zanllp/sd-webui-infinite-image-browsing/assets/25872019/e3cf3e0f-71f5-4a56-ad24-f9d497412b74">

## 2023-7-14

### 支持自定义网格图像尺寸

https://github.com/zanllp/sd-webui-infinite-image-browsing/assets/25872019/ac1519a2-1271-4f47-8912-a4d023bf669b

## 2023-7-10
支持使用ctrl+a全选
## 2023-7-8
### 桌面app版本发布
详情见  https://github.com/zanllp/sd-webui-infinite-image-browsing/releases/tag/v0.0.1  
<img width="1727" alt="image" src="https://github.com/zanllp/sd-webui-infinite-image-browsing/assets/25872019/cfe1907b-2dcd-49d7-a3f2-630760c60c25">
## 2023-6-28
### 添加了 `--sd_webui_path_relative_to_config` 参数 

```
--sd_webui_path_relative_to_config
                        Use the file path of the sd_webui_config file as the base for all relative paths provided within the sd_webui_config file.
```

添加了 `--sd_webui_path_relative_to_config` 参数用于 解决输入的"config.json"文件内部的相对路径表现不符合预期的行为
```bash
python app.py --sd_webui_config="C:\Users\zanllp\Desktop\stable-diffusion-webui\config.json" --port=7866 --sd_webui_path_relative_to_config
```
## 2023-6-27
### 添加了一些基础信息的显示


<img width="830" alt="image" src="https://github.com/zanllp/sd-webui-infinite-image-browsing/assets/25872019/541bb538-42a2-4c78-b175-1b0d5636a1a2">

## 2023-6-26
### 添加了类似imgsli的图像比较功能

https://github.com/zanllp/sd-webui-infinite-image-browsing/assets/25872019/bedf1218-838c-49ce-9899-64e6ef34e01c

## 2023-6-24
### 支持通过url query params直接打开文件夹
```
http://127.0.0.1:7866/?action=open&path=extra
http://127.0.0.1:7866/?action=open&path=save
http://127.0.0.1:7866/?action=open&path=txt2img
http://127.0.0.1:7866/?action=open&path=img2img
http://127.0.0.1:7866/?action=open&path=C%3A%2FUsers%2Fzanllp%2FDesktop%2Fstable-diffusion-webui%2Flog%2Fimages
```
https://github.com/zanllp/sd-webui-infinite-image-browsing/assets/25872019/c03a9c00-1f4f-40b1-8aff-f23fedd4181d

## 2023-6-24
### 改善路径栏的使用体验
https://github.com/zanllp/sd-webui-infinite-image-browsing/assets/25872019/aa3d8e4b-6eac-43f6-8891-121fdc5115f5


### 支持通过cli添加额外路径到快速移动
```bash
python app.py --extra_paths /path/to/img/dir/1  /path/to/img/dir/2
```
## 2023-6-17
### 全局设置新增默认排序方法和默认显示模式 
<img width="1071" alt="image" src="https://github.com/zanllp/sd-webui-infinite-image-browsing/assets/25872019/d66bf986-b7ae-42fa-a3fc-d0551b434d03">

## 2023-6-10
### 新增访问控制模式，以确保数据安全
默认在文件系统可能会被外部访问到时自动启用. [ 点这里查看更多](https://github.com/zanllp/sd-webui-infinite-image-browsing/blob/main/.env.example)
<img width="1352" alt="image" src="https://github.com/zanllp/sd-webui-infinite-image-browsing/assets/25872019/d6e78bbd-df86-4df1-9856-0f4bff021ae6">

## 2023-6-1
### 新增两种打开上下文菜单的方法
如果不需要生成信息我推荐将面板收起
<img width="599" alt="image" src="https://github.com/zanllp/sd-webui-infinite-image-browsing/assets/25872019/f26abe8c-7a76-45c3-9d7f-18ae8b6b6a91">


<img width="227" alt="image" src="https://github.com/zanllp/sd-webui-infinite-image-browsing/assets/25872019/f2005ad3-2d3b-4fa7-b3e5-bc17f26f7e19">

### 支持更多快捷键操作
### 增强当前文件夹位置显示

![image](https://github.com/zanllp/sd-webui-infinite-image-browsing/assets/25872019/eb2b1f87-a109-4b31-be09-a3afb6eb17d2)

## 2023-5-30
### 支持使用自定义快捷键进行删除和收藏
演示见 #159
## 2023-5-27
### 新增`发送到ControlNet`
<img width="269" alt="image" src="https://github.com/zanllp/sd-webui-infinite-image-browsing/assets/25872019/aaea68ce-d09f-43fc-b975-889b00437e1f">

### 2023-5-24
### 添加了对身份验证的支持
你只需要在插件下面创建一个.env，输入你的key。
<img width="298" alt="image" src="https://github.com/zanllp/sd-webui-infinite-image-browsing/assets/25872019/0d2b4e14-b50b-4d08-b031-d89376538fb8">
然后在你打开时就会要求你输入了
<img width="546" alt="image" src="https://github.com/zanllp/sd-webui-infinite-image-browsing/assets/25872019/0195a541-bdcc-47be-ac9a-e8c697aced1d">
如果没有验证超过，会拒绝掉你的所有请求

## 2023-5-21
## tag列表支持展开收起


https://github.com/zanllp/sd-webui-infinite-image-browsing/assets/25872019/4dbf051e-4b4d-4148-964d-1dd99fe9c9aa


## 支持添加当前文件夹到快速移动和搜索扫描路径

添加后允许对这里的图像也进行打标签，使用搜索也能搜出这边的图像了。

尽可能只添加需要的搜索范围，避免索引更新较慢。
![image](https://github.com/zanllp/sd-webui-infinite-image-browsing/assets/25872019/90430e05-4ab1-4fcd-ac84-775f19915b9c)
<img width="299" alt="image" src="https://github.com/zanllp/sd-webui-infinite-image-browsing/assets/25872019/4a502e4f-83a3-46fd-8f76-3954159da3f9">
## 支持使用文件浏览器打开当前文件夹
在右键菜单和右上角的“更多”里面
## 2023-5-18
### 引入新的缓存控制机制
好消息是不再需要单独设置也能及时发现并忽略掉过期的缓存。 坏消息是是之前的缓存都需要重新生成 
## 2023-5-16
### 新增模糊搜索，支持使用文件名或者生成信息的部分来进行搜索
原有的tag搜索很强大，可以进行很精确的匹配筛选，但对一些自然语言的prompt无能为力，新增模糊搜索作为补充
## 2023-5-14
### 1.支持在使用’在新tab打开‘打开的tab使用'发送到'
感谢 @wfjsw  的贡献
### 2. 支持高级搜索
和谷歌的差不多 https://www.google.com/advanced_search

<img width="1109" alt="image" src="https://github.com/zanllp/sd-webui-infinite-image-browsing/assets/25872019/ee86fb4d-7f9c-421f-8346-fa2ecda2d18a">

## 2023-5-12
### 1.使用树状图结构视图进行查看时支持自动刷新
当你从其他地方返回拓展时触发
### 2.图像搜索支持自动检测索引过期
触发时机同上，过期了会出现索引更新的按钮点一下就能更新了

