[English](./CHANGELOG.md)

# 更新日志

## 2026-12-14
### ✨ [v1.13.0](./docs/releases/v1.13.0.md) · 主题搜索记住上次的设置
重新打开**自然语言分类 & 搜索**时，阈值和最小组会恢复到上次的设置。调整任意一项，就能查看这组参数对应的缓存结果。标签关系图和主题卡片显示的是同一组结果。

页面还会记住你上次看的是卡片还是图谱。没有主题时会显示快速上手，有了主题就会恢复上次的视图。点击标题旁的信息按钮，可以随时查看使用前置条件。

如果还没有对应的缓存，可以继续查看之前的结果，也可以点击**更新缓存**重新分析。点击**默认**即可恢复服务器的默认设置。

## 2026-12-13
### 🐛 媒体播放和应用图标
- 关闭音视频预览后，按键盘上的播放键不会再让刚才的音视频重新播放。
- 桌面应用和浏览器标签页换上了同一款新图标。

## 2026-12-12
### ✨ 把信息面板固定在工作区右侧
全屏预览图片时，点击图钉「固定到工作区」。退出预览后，信息面板会留在右侧，所有标签页和分屏共用同一个面板。进入抖音式浏览时，面板会暂时隐藏。[#1052](https://github.com/zanllp/infinite-image-browsing/issues/1052)

- 固定后，单击图片或视频查看信息，双击打开预览。取消固定后，恢复默认的单击预览。
- 拖动分隔条可以调整面板宽度。在**面板设置**中展开[操作按钮](docs/imgs/workspace-panel-actions.jpg)，可以单独选择要显示的按钮。关掉整组再打开，之前的选择仍会保留。

<img width="800" alt="选中图片后，右侧固定的信息面板显示这张图的生成参数" src="docs/imgs/workspace-info-panel.jpg" />

### 🐛 生成参数和标签关系图
- 信息面板会把 ComfyUI Image Saver 写在一起的哈希值分成模型、LoRA 和嵌入（TI）三类，每个 LoRA 和嵌入各占一行。
- 再次打开标签关系图时，不再重复分析。聚类结果或 AI 设置发生变化后，关系图会随之更新。

## 2026-12-10
### 🔒 文件夹访问限制同样适用于图片信息
开启访问控制后，IIB 只允许读取授权文件夹内图片的生成参数和 EXIF 信息。感谢 Peter Wilfahrt (@p-w) 发现并修复此问题。[#1054](https://github.com/zanllp/infinite-image-browsing/pull/1054)

授权范围也不再因文件夹名称相似而扩大。例如，允许访问 `photos` 不会同时放行同级的 `photos-backup`。

## 2026-12-06
### 🐛 生成参数更容易读了
信息面板会分行显示 FreeU 的各个阶段，Civitai 资源也会显示模型名称和版本。已单独列出的哈希值不再重复显示。编辑其他参数时，这些值会原样保留。

### 🐛 更准确地读取 ComfyUI 图片信息
现在可以从 CR Aspect Ratio 读取图片尺寸，也能识别 ComfyMathExpression 中的比较运算。无法解析的输入不再混入提示词。

## 2026-12-05
### ✨ 从 ComfyUI 工作流中读取生成参数
IIB 现在会沿着工作流中的连线，找到生成图片时实际使用的提示词、模型、LoRA 和采样设置。即使参数经过开关等中间节点，也能追溯到来源。无法确定的提示词会留空，不再猜测。

**已有图库请注意：** 重建索引只会刷新标签，不会更新信息面板和图像变体使用的生成参数。要更新这些参数并保留点赞和自定义标签，请参阅[重新解析图片](docs/comfyui-graph-walk-zh.md#重新解析图片)。

## 2026-12-03
### ✨ 按文件夹记住排序方式
一个文件夹按名称排，另一个按日期排，切换标签页或重启后仍会保留各自的顺序。子文件夹默认沿用上层的排序方式，也可以单独设置。当前排序与默认值不同时，把鼠标移到**更多**旁边的图标上，就能看到排序方式来自哪个文件夹。[按文件夹排序](./README-zh.md#按文件夹排序)

### 🐛 图像变体的文件夹筛选
在 Windows 上，筛选文件夹时不再区分大小写。选择**仅显示跨多个文件夹的分组**时，已从磁盘删除的图片不再影响筛选结果。

## 2026-12-02
### ✨ 对比用同一组提示词生成的图片
从启动页打开[图像变体](./README-zh.md#图像变体)。想看看换个种子效果如何，选**种子变体**；想固定提示词和种子，对比不同模型、采样器或步数的效果，选**参数变体**。可以指定文件夹，也可以只看跨多个文件夹的分组。此功能需要 NumPy。

<img width="800" alt="按提示词分组展示不同种子生成的图片" src="docs/imgs/image-variants-seed.png" />

### ✨ 用子文件夹里的图片做封面
文件夹里只有子文件夹时，IIB 会从中选取最多四张缩略图作为封面。子文件夹内容变化后，封面会随之更新。

## 2026-12-01
### ✨ 找出重复和相似的图片
从启动页打开[重复图像](./README-zh.md#重复图像)，既能找出文件名不同但像素完全相同的图片，也能找到缩放、重新编码或稍作修改的副本。可以调整相似度阈值，点开分组逐张对比，再决定保留哪张。

待计算的图片不超过 20,000 张时，IIB 会自动开始计算；超过时，点击**计算缺失项**即可。中途取消也会保留已完成的部分。此功能需要 NumPy 和 Pillow。

<img width="800" alt="按画面相似程度分组的图片" src="docs/imgs/duplicate-images.png" />

## 2026-11-27
### 🐛 缩略图和预览同步更新
- 在搜索结果里删除或移走文件后，其他正在显示原文件夹的分屏也会移除对应的缩略图。
- 刷新时，标签不再短暂消失。即使缩略图已经滚出屏幕，全屏预览和抖音式浏览也能显示最新的标签。

## 2026-11-26
### ✨ 选择打开预览时的缩放方式
在**全局设置 → 打开预览时的缩放**中，可以选择**适应窗口，不放大**（默认）、**适应窗口**或**原始大小 (100%)**。切换图片时也会沿用这个设置。双击预览图即可恢复到所选的缩放方式。

## 2026-11-25
### 🐛 新建的子文件夹可以直接访问
输入路径或使用**快速移动**时，现在可以直接找到刚创建的子文件夹，不必先刷新上层文件夹。

## 2026-11-24
### ✨ 按原始大小查看图片细节
全屏预览时，把鼠标移到想看清的地方，用滚轮就能以该点为中心缩放。也可以按 `+` 和 `-` 缩放，按 `1` 查看原始大小，按 `0` 适应窗口。切换图片时会重置缩放、位置和旋转角度。

### 🐛 文件夹和搜索结果及时更新
- 如果文件或文件夹一直不在磁盘上，IIB 会在后台更新索引时清理对应的记录。
- 使用「压平文件夹」或「AI整理」后，相关分屏会刷新文件列表和标签。

## 2026-11-22
### ✨ 桌面端支持应用内更新，macOS 启动更快
- **[v1.12.0](./docs/releases/v1.12.0.md)** 起，Windows 和 macOS 桌面端可以直接在应用内更新。点击欢迎页的更新提示，确认后才会下载。使用 v1.11.0 或更早版本的用户，需要先手动安装一次新版。
- **[v1.12.1](./docs/releases/v1.12.1.md)** 的 macOS 版不再每次启动都解压后端，启动等待时间更短。安装后会多占用一些磁盘空间，原有图库和设置不受影响。

### 🐛 返回文件夹和按标签搜索
返回文件夹时会重新加载内容。移动文件或刷新列表后，缩略图上的标签不再错位。删除自定义标签时，会同步移除当前搜索中的对应条件，并标出受影响的历史搜索。

## 2026-11-21
### ✨ 不设快捷路径也能移动和复制文件
选中文件后，可以直接移到上一级。要移动或复制到其他位置，可以从文件夹树中选择目标文件夹，也可以直接输入路径。

### 🐛 全屏预览
连续切换图片时，即使已经翻到缩略图可见范围之外，信息面板也会加载对应的标签。上一张、下一张按钮会留在图片区域内，不再遮挡信息面板。

## 2026-11-20
### ✨ 手动刷新已保存的视图
点击视图顶部的**刷新**，即可按最新索引重新搜索，不必关闭再打开视图。

### 🐛 查看哪些文件被跳过了
批量移动或复制文件遇到错误时，可以继续处理其余文件，并查看哪些文件被跳过。

## 2026-11-19
### 🔒 重命名和文件修改
重命名时只能输入文件名，不能输入路径。开启访问控制后，只能修改授权文件夹内的文件。

## 2026-11-18
### 🐛 复制、移动和删除文件
复制或移动文件前，IIB 会检查目标文件夹是否在允许范围内。批量删除时，已经不存在的文件会被跳过，其余文件仍会继续处理。

## 2026-11-17
### 🐛 文件重名和长按菜单
- 复制文件或压平文件夹时，不再覆盖已有的同名文件。压平后，重启 IIB 也能在索引中找到新路径。
- 移动图片时，如果配套的 `.txt` 文件在目标位置重名，图片也会一并跳过，避免两个文件分散到不同位置。
- 启用长按菜单后，打开新菜单时会自动关闭上一个菜单。

## 2026-11-16
### 🐛 返回上一级文件夹
修复了返回上一级时文件列表偶尔变空、需要重新打开文件夹才能看到内容的问题。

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
详情见  https://github.com/zanllp/sd-webui-infinite-image-browsing/releases/tag/v0.0.1<br>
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
