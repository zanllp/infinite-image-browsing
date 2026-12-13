[中文更新日志](./CHANGELOG-zh.md)

# Changelog

## 2026-12-14
### ✨ [v1.13.0](./docs/releases/v1.13.0.md) · Topic Search remembers your settings
Reopen **Natural Language Categorization & Search** to pick up where you left off. IIB remembers the threshold and minimum cluster size. Change either value to see matching cached results. The tag graph follows the same results as the cards.

IIB also remembers whether you were viewing **Clusters** or **Tag Graph**. If there are no topics, you'll see Quick Start until topics are available again. Click the info button next to the title to review the requirements at any time.

If there's no match, you can keep browsing the previous results or click **Update cache** to run the analysis again. Click **Default** to restore the server defaults.

## 2026-12-13
### 🐛 Media playback and desktop icon
- Closing an audio or video preview releases the media so pressing Play on your keyboard won't restart it.
- The desktop app and browser tab now share a new icon.

## 2026-12-12
### ✨ Keep image details beside the grid
Open an image in full-screen preview and click **Pin to workspace**. Close the preview and the info panel stays on the right, shared across tabs and split panes. It hides temporarily in TikTok view. [#1052](https://github.com/zanllp/infinite-image-browsing/issues/1052)

- While pinned, click an image or video to see its details and double-click to open it. Unpin to go back to single-click preview, the default.
- Drag the divider to resize the panel. In **Panel Settings**, expand [Action Buttons](docs/imgs/workspace-panel-actions.jpg) to choose which buttons to show. Turning the group off keeps your choices.

<img width="800" alt="The selected image and its generation details in the pinned panel" src="docs/imgs/workspace-info-panel.jpg" />

### 🐛 Generation details and tag graphs
- The info panel now lists model, LoRA and embedding hashes separately, even when ComfyUI Image Saver stores them together. Each LoRA or embedding gets its own line.
- Reopening a tag graph no longer repeats the same analysis. IIB updates the graph when the clusters or AI settings change.

## 2026-12-10
### 🔒 Folder access restrictions also apply to metadata
With access control enabled, IIB now checks the allowed folders before reading generation details or EXIF data. Thanks to Peter Wilfahrt (@p-w) for reporting and fixing this in [#1054](https://github.com/zanllp/infinite-image-browsing/pull/1054).

Allowing access to a folder such as `photos` no longer grants access to a sibling such as `photos-backup`.

## 2026-12-06
### 🐛 Easier-to-read generation parameters
The info panel shows each FreeU stage on its own row and lists Civitai resources by model name and version. Hashes already shown in another row no longer appear twice. Editing other settings preserves these values.

### 🐛 More accurate ComfyUI details
IIB now reads image dimensions from CR Aspect Ratio and handles comparisons in ComfyMathExpression. Unresolved inputs no longer produce stray text in the prompt.

## 2026-12-05
### ✨ Read generation settings from ComfyUI workflows
IIB now follows connections in the workflow to find the prompt, model, LoRAs and sampling settings used for the image. This also works when values pass through switches or other nodes. If IIB can't resolve a prompt, it leaves it blank rather than guessing.

**Existing libraries:** Rebuilding the index refreshes tags but not the stored details used by the info panel and Image Variants. To update those details without losing likes or custom tags, see [Parse the images again](docs/comfyui-graph-walk.md#parse-the-images-again).

## 2026-12-03
### ✨ Remember how each folder is sorted
Sort one folder by name and another by date. IIB remembers each choice across tabs and restarts. Subfolders inherit the sort order until you choose a different one. When the order differs from the default, hover over the icon next to **More** to see which folder it came from. [Sorting per folder](./README.md#sorting-per-folder)

### 🐛 Folder filters in Image Variants
On Windows, folder names now match regardless of capitalization. The filter for groups spanning multiple folders also accounts for files that have disappeared since the last scan.

## 2026-12-02
### ✨ Compare images made with the same prompt
Open [Image Variants](./README.md#image-variants) from the start page. **Seed variants** show what changed with a different seed. **Parameter variants** keep the seed fixed so you can compare models, samplers, steps and other settings. You can narrow the results to specific folders or show only groups that span folders. This feature requires NumPy.

<img width="800" alt="Seed variants grouped by prompt" src="docs/imgs/image-variants-seed.png" />

### ✨ Folder covers from subfolders
A folder containing only subfolders can now show a cover with up to four thumbnails from those subfolders. The cover refreshes when their contents change.

## 2026-12-01
### ✨ Find duplicate and similar images
Open [Duplicate Images](./README.md#duplicate-images) from the start page to find identical images under different names or spot resized, re-encoded and slightly edited copies. Adjust the similarity threshold, then open a group to compare the images before deciding which to keep.

If 20,000 or fewer images still need processing, IIB starts automatically. For larger batches, click **Compute missing**. You can cancel and resume without losing completed work. This feature requires NumPy and Pillow.

<img width="800" alt="Groups of visually similar images" src="docs/imgs/duplicate-images.png" />

## 2026-11-27
### 🐛 Keep the grid and preview in sync
- Deleting or moving files from search results also removes their thumbnails from other panes showing the original folder.
- Tags stay visible while refreshing. Full-screen preview and TikTok view pick up tag changes even when the thumbnail is off screen.

## 2026-11-26
### ✨ Choose the starting zoom for previews
In **Global settings → Zoom when opening the preview**, choose **Fit, don't enlarge** (the default), **Fit to window** or **Actual size (100%)**. The same choice applies when you switch images. Double-click the preview to return to your chosen zoom.

## 2026-11-25
### 🐛 Navigate to newly created subfolders
Typing a path or using **Quick move** now finds subfolders created after you opened the parent folder. You no longer need to refresh it first.

## 2026-11-24
### ✨ Inspect details at 100% zoom
In full-screen preview, scroll to zoom around the pointer, or use `+` and `-`. Press `1` for actual size and `0` to fit the image to the window. Switching images resets the zoom, position and rotation.

### 🐛 Keep folders and search results up to date
- Background indexing now removes stale entries for files and folders that remain missing from disk.
- After flattening a folder or using Smart Organize, affected panes refresh their files and tags.

## 2026-11-22
### ✨ Desktop updates and faster macOS startup
- **[v1.12.0](./docs/releases/v1.12.0.md)** adds in-app updates on Windows and macOS. Click the update notice on the welcome page to review and confirm the download. If you're on v1.11.0 or earlier, install a newer version manually once.
- **[v1.12.1](./docs/releases/v1.12.1.md)** starts faster on macOS by keeping the backend unpacked. The installed app uses more disk space; your library and settings stay in place.

### 🐛 Folder navigation and tag searches
Going back to a folder now reloads its contents. Grid tags follow the correct files after a move or list refresh. Deleting a custom tag removes it from active search filters and flags affected searches in your history.

## 2026-11-21
### ✨ Move or copy files without setting up a shortcut
Move selected files up one level, or use the folder tree to choose any destination for a move or copy. You can also enter a path directly.

### 🐛 Full-screen preview
The info panel loads tags as you step through images, even beyond the visible thumbnails. The previous and next arrows stay inside the image area instead of overlapping the panel.

## 2026-11-20
### ✨ Refresh a saved view
Click **Refresh** in the view header to rerun its search against the latest index without reopening the view.

### 🐛 See which files were skipped
When moving or copying a batch, you can continue past errors and see which files were skipped instead of stopping at the first problem.

## 2026-11-19
### 🔒 Renaming and file changes
Renaming now accepts a file name, not a path. With access control enabled, operations that change files are restricted to allowed folders.

## 2026-11-18
### 🐛 Copying, moving and deleting files
IIB checks that the destination is allowed before copying or moving files. Deleting a batch now skips files that are already gone and continues with the rest.

## 2026-11-17
### 🐛 File name conflicts and long-press menus
- Copying files or flattening a folder no longer overwrites existing files with the same name. After you flatten a folder, the new paths stay in the index across restarts.
- When moving an image, if its companion `.txt` file would conflict at the destination, IIB skips the image too, keeping the pair together.
- With long-press menus enabled, opening a new context menu now closes the previous one.

## 2026-11-16
### 🐛 Going up one folder
Returning to the parent folder no longer leaves the grid blank until you reopen it.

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
