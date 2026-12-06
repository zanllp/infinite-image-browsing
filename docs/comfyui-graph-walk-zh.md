# ComfyUI 图遍历解析

IIB 通过图片中保存的工作流图来解析 ComfyUI 图片：从保存图片的节点反向追溯到生成它的采样器，再追溯到为每个值提供数据的节点。本文说明遍历读取什么、在哪些地方有意让值保持为空、图片如何回退到此前的代码，以及如何让遍历认识自定义节点。

此前的解析器从采样器节点读取步数和采样器名称，从接在其 model 输入上的节点读取模型，并从沿途找到的文本控件中猜测提示词。种子、CFG、调度器、Clip skip 和图片尺寸不会从工作流图读取，而经过其他节点得到的值会出错或缺失（例如检查点与采样器之间的 LoRA 加载器会使模型丢失）。

- [遍历的工作方式](#遍历的工作方式)
- [多个采样器：高清修复、精修、细节修复](#多个采样器高清修复精修细节修复)
- [图片尺寸](#图片尺寸)
- [未知文本节点](#未知文本节点)
- [来自 Image Saver 节点的提示词](#来自-image-saver-节点的提示词)
- [Image Saver 与 A1111 文本](#image-saver-与-a1111-文本)
- [标签和变体](#标签和变体)
- [已索引的图片](#已索引的图片)
  - [重新解析图片](#重新解析图片)
- [回退到此前的代码](#回退到此前的代码)
- [自定义节点](#自定义节点)
- [用 `--trace` 调试](#用---trace-调试)

## 遍历的工作方式

遍历从工作流图的输出节点开始：先是保存节点（已知的类，如 `SaveImage` 或 `Image Saver`，然后是任何带有 `images` 输入且没有被其他节点使用的节点），只有在没有任何保存节点通向采样器时才用预览节点。每一组内按节点 ID 排序，第一个后面有采样器的输出节点起决定作用。从那里把图片经过解码、放大和编码节点反向追溯到它起始的潜空间，并读取采样器。

采样器是已知的采样器类（`KSampler`、`KSamplerAdvanced`、Efficiency 和 Tiled 变体、`SamplerCustom`、`SamplerCustomAdvanced`），或任何具有采样器输入的其他节点。如果没有输出节点通向采样器，则在图中查找采样器：先是 `KSampler` 或 `KSamplerAdvanced`，然后是其他已知的类，最后是任何具有采样器输入的节点。图中没有遍历器认识的采样器时，使用[此前的代码](#回退到此前的代码)解析。

从采样器出发，每个值都沿着只负责传递的节点向后追溯，直到真正的来源节点。Reroute、LoRA 加载器、条件、开关、文本和数值节点都会被穿过，因此这些字段从其来源读取：

- 提示词（正向和负向），也包括由多个编码器合并的提示词（SDXL 的全局和局部提示词、Flux 的 CLIP-L 和 T5 提示词；相同的文本只算一次）
- 模型（检查点或 unet 文件）以及模型链上的 LoRA
- 种子、步数、CFG、采样器、调度器（也包括自定义采样器背后的节点：引导器、噪声、采样器和 sigmas 节点）
- Clip skip（取自正向提示词 clip 路径上的 `CLIPSetLastLayer`）
- 图片尺寸（见[图片尺寸](#图片尺寸)）

当表达式是简单比较时（一个操作数——字母变量，取自节点的 `values.<name>` 输入，或一个数字——接上 `==`、`!=`、`<`、`<=`、`>` 或 `>=`，再接另一个操作数），遍历器从 `ComfyMathExpression` 节点读取开关标志；其他情况下标志保持为空。

不写入高清修复字段。无法确定的值保持为空，不做猜测：遍历器没有规则的节点会使路径终止，值保持为空，而不是取自相邻的控件（见[未知文本节点](#未知文本节点)）。某个字段解析失败只影响它自己，其他字段仍会读取。

工作流图读取自 PNG、WEBP 和 JPEG 图片中的 `prompt` 数据。

## 多个采样器：高清修复、精修、细节修复

如果从输出回溯到潜空间的路径上有多个采样器，则读取生成最终保存图片的那个，具体取哪一遍采样取决于回溯路径的终点：

- **第一遍采样从遍历器认识的空潜空间开始**（`EmptyLatentImage`、其他空潜空间节点和带 `empty_latent` 输出的 `CR Aspect Ratio`）：所有内容取自这一遍，与 A1111 对高清修复的写法一致。
- **否则**（图生图，或遍历器不认识的起点）：提示词、模型和 LoRA 取自最靠近输出的采样器，只有种子、步数、CFG、采样器和调度器取自第一遍采样，即路径起点处的采样器。

反演从不算第一遍采样：`BNK_Unsampler` 这类采样器，或 sigmas 经过 `FlipSigmas` 节点的自定义采样器，会把图片还原为噪声。查找第一遍采样时在此停止，改取它之后的采样器。

## 图片尺寸

尺寸是采样器起始的空潜空间的尺寸（遍历器认识的空潜空间类，以及任何名为 `Empty…Latent…` 且带有 `width` 和 `height` 输入的节点），而不是高清修复放大之后的尺寸。如果潜空间不是来自这样的节点（例如图生图），遍历不给出尺寸；图片文件本身的尺寸另外作为最终尺寸保存。

宽和高也可以来自接在空潜空间节点上的尺寸选择器：遍历器取其字符串控件中的第一个 `W×H`（预设标签，如 `Portrait 2:3 · 1152×1728 · 1.9 MP`），否则取名称包含 `width` 或 `height` 的控件（`custom_width`、`custom_height`）。

ComfyUI 的 `ResolutionSelector` 节点没有宽和高控件，而是自行计算。遍历器根据节点的输入做同样的计算：`megapixels` 百万像素（按 1024 × 1024 计）、按 `aspect_ratio` 的宽高比，每条边取整到 `multiple` 的倍数。宽高比标签是 ComfyUI 提供的八个（`1:1 (Square)`、`2:3 (Portrait Photo)`、`3:2 (Photo)`、`3:4 (Portrait Standard)`、`4:3 (Standard)`、`9:16 (Portrait Widescreen)`、`16:9 (Widescreen)`、`21:9 (Ultrawide)`）。如果缺少输入或输入无法解析、标签不在其中，或缺少 `multiple`，尺寸保持为空：2026-06-08 之前的 ComfyUI 没有 `multiple` 输入。

Comfyroll 的 `CR Aspect Ratio` 节点根据 `aspect_ratio` 设置尺寸：`custom` 标签取 `width` 和 `height` 控件（连线或直接填写均可），其他标签则在标签末尾携带尺寸（`SDXL - 3:4 portrait 896x1152`）。随后 `swap_dimensions` 为 `On` 时交换两条边，`prescale_factor` 则按 `int`（截断，不是四舍五入）将每条边乘以该系数；`upscale_factor` 只会被原样传递。该节点可以通过 `empty_latent` 输出（槽位 5）直接接到采样器上，也可以通过 `width`（槽位 0）和 `height`（槽位 1）连接到空潜空间节点的 `width`/`height` 输入；两种连接方式给出同一个尺寸。如果标签既不是 `custom` 也不携带尺寸、`swap_dimensions` 不是 `On` 或 `Off`、`prescale_factor` 不是大于 0 的数字（布尔值不算）或某个输入无法解析，尺寸保持为空：与节点不同，未知且不携带尺寸的标签不会回退到控件。槽位 2 到 4（`upscale_factor`、`prescale_factor`、`batch_size`）和 `show_help` 不携带尺寸。

## 未知文本节点

对于没有规则的节点，遍历器只从其 `value`、`text`、`string`、`populated_text` 或 `trigger_words` 控件读取文本。如果提示词经过把文本放在别处的节点（例如带有 `prompt` 输入的节点 `MyPrompter`），这些图片的提示词为空，而此前的代码会从任意类似文本的控件中猜测。这是有意为之：没有提示词好过错误的提示词。

由多个输入构建文本的节点（`StringConcatenate`、`StringFunction`、`RegexReplace`）只要有一个输入无法解析，就不给出任何文本：半个文本看起来就像完整的文本。提示词保持为空，Image Saver 回退即可填充，见[来自 Image Saver 节点的提示词](#来自-image-saver-节点的提示词)。

为该节点添加规则即可重新读取，见[自定义节点](#自定义节点)：`{"text_passthrough": {"MyPrompter": "prompt"}}`。跟踪输出会显示路径在这类节点处终止（`(end)`），见[用 `--trace` 调试](#用---trace-调试)。

## 来自 Image Saver 节点的提示词

如果某个提示词的条件路径没有定论，而保存图片的是 Image Saver 节点，则提示词取自该节点。条件路径没有定论是指它：

- 止于遍历器不认识的节点，
- 止于死路，或
- 止于无法解析的文本。

这里的保存节点是 `Image Saver`，以及 `metadata` 来自 `Image Saver Metadata` 的 `Image Saver Simple`。保存节点已连接的 `positive` 或 `negative` 输入的文本即为提示词。它只补全尚无定论的部分，不适用于：

- 工作流图本身已使文本为空的情况（空文本），
- 条件路径止于有意清空条件的节点（`ConditioningZeroOut`），
- 采样器或引导器没有该输入（`BasicGuider` 没有负向提示词），
- `Image Saver (From Pipe)`：其 pipe 可在途中被编辑，文本不在同一个节点上，
- 保存节点控件中的字面值：只有已连接的输入才算，字面值是控件的遗留内容。

提示词不会从图片的 A1111 文本读取。

## Image Saver 与 A1111 文本

在工作流图之外还带有 A1111 `parameters` 文本的 PNG（Image Saver 等节点）从工作流图读取。只有文本中的资源信息取自该文本：

| 文本 | 保存为 |
|---|---|
| 模型哈希 | `Model hash` |
| 模型、LoRA 和嵌入的哈希 | `Hashes` |
| LoRA 哈希 | `Lora hashes` |
| Civitai 资源 | `Civitai resources` |

Image Saver 的两种格式都会读取：较旧的只有 `Civitai resources`，较新的有全部四项。

因此采样器和调度器使用 ComfyUI 中的名称（`euler`、`Schedule type: normal`），而不是文本中的写法（`Euler`），只存在于文本中的字段（`Version`、`Denoising strength`）不会读取。

资源信息只从 PNG 读取。在工作流图之外还在 EXIF UserComment 中带有 A1111 文本的 WEBP 或 JPEG 没有这些资源信息：不会得到 `Model hash`、`Hashes`、`Lora hashes` 和 `Civitai resources`。

## 标签和变体

工作流图中的 `Model` 是不含文件夹和扩展名的文件名（`sd_xl_base_1.0`，而不是 `SDXL/sd_xl_base_1.0.safetensors`），`Model` 标签也是如此。Image Saver 图片的 `Sampler` 标签是 ComfyUI 中的名称（`euler`，而不是 `Euler`）。

ComfyUI 图片的种子来自工作流图：遍历能解析出种子时图片才有种子。种子可能缺失，例如来自遍历器不认识的节点。没有种子的图片不参与种子变体和参数变体。

## 已索引的图片

已索引的图片在重新索引之前保留原有的元数据。标签以及图像变体读取的元数据都是在索引图片时生成的，因此在只重新索引了一部分的图库中，`Model` 和 `Sampler` 标签以及参数变体会混杂新旧值。“重建图像索引”会重新解析并更新自动标签，但不会更新随图片保存的元数据（详情面板显示、图像变体读取的内容）；这些只有在图片被重新索引时才会更新。

修改规则文件之后也是如此：修改之前解析的图片不会更新。

### 重新解析图片

IIB 根目录下的 `reparse_comfyui.py` 会就地重新解析现有图库中的 ComfyUI 图片，自定义标签和点赞不受影响。只有当你希望更新之前已索引的图片显示新的值时才需要它；之后索引的图片本来就会按新方式解析。

1. **停止 IIB。**
2. 在 IIB 所在文件夹（含有 `app.py` 的那个）打开终端，并使用 IIB 运行所用的 Python 环境。
3. 先查看，不会改动任何内容：
   ```
   python reparse_comfyui.py
   ```
   它会显示数据库中有多少张 ComfyUI 图片，以及其中能找到多少个文件。
4. 重新解析：
   ```
   python reparse_comfyui.py --force
   ```
   它会先在原文件旁复制一份数据库（`iib.db.bak-<日期>`），然后每处理 500 张图片显示一次进度。可以中断后重新运行。
5. **启动 IIB。**

想先在少量图片上试用，可加上 `--limit 20`。数据库即 IIB 使用的那个：`--db_path`，否则为环境变量 `IIB_DB_PATH`，否则为当前文件夹中的 `iib.db`。在 IIB 中手动编辑过元数据的图片不会被改动。找不到文件的图片（已移动、已删除、文件夹未挂载）会被跳过。

<details>
<summary>在 Docker 中运行 IIB</summary>

脚本必须能看到与 IIB 相同的数据库和图片文件夹，所以要在 IIB 停止的状态下，用相同的卷和环境变量在容器中运行。使用 Docker Compose 时，在 `compose.yaml` 所在文件夹、使用你的 IIB 服务名：

```
docker compose stop <service>
docker compose run --rm <service> python reparse_comfyui.py
docker compose run --rm <service> python reparse_comfyui.py --force
docker compose start <service>
```

只有镜像由包含该脚本的版本构建时，镜像中才有它。
</details>

<details>
<summary>它做了什么</summary>

对数据库中文件存在的每张 ComfyUI 图片，它先清空该图片保存的日期，再让 IIB 自己的索引器重新解析文件。索引器随后删除该图片的自动标签（模型、采样器、LoRA、提示词等），把新的元数据和标签写入同一条记录并恢复日期，因此挂在这条记录上的自定义标签和点赞得以保留。最后它重新统计自动标签，并删除已无图片使用的标签（例如旧的采样器名称），因为重新解析不会减少它们的计数。自定义标签不受影响。
</details>

## 回退到此前的代码

以下图片使用图遍历出现之前的代码解析：

- 没有已知采样器的图片（日志中有一条 info）；
- 没有可用 `prompt` 工作流图的图片（例如只有 A1111 文本）；
- 遍历出错的图片（日志中有带原因的警告）。

此前的代码从采样器节点读取步数和采样器名称，从接在其 model 输入上的节点读取模型，并从沿途找到的文本控件中猜测提示词；不会从工作流图读取种子、CFG、调度器或尺寸。

设置 `IIB_COMFYUI_EXTRACT_ALL_PROMPTS=true` 时，所有 ComfyUI 图片都使用该代码：图遍历随之关闭，规则文件也不再起作用。该设置在 `.env.example` 中有说明；注意它还会把所有提示词合并到正向提示词中。

## 自定义节点

遍历器不认识的节点（自己编写的节点，或未覆盖的节点包）通过 JSON 规则文件添加。

1. 编写文件。键是规则表的名称，例如：

   ```json
   {
     "text_passthrough": {"MyPromptNode": "prompt"},
     "save_classes": {"MySaveNode": "images"},
     "cond_blank": ["MyZeroOutNode"]
   }
   ```

   其中 `MyPromptNode` 传递其 `prompt` 输入的文本，`MySaveNode` 是从 `images` 取图片的输出节点，`MyZeroOutNode` 会丢弃经过它的条件。

2. 把 `IIB_COMFYUI_PARSER_RULES` 设为该文件的绝对路径（如果 IIB 在容器中运行，则为容器内的路径）并重启 IIB。

3. 重新索引此前解析过的图片；它们不会自动更新。

文件在解析第一张 ComfyUI 图片时读取一次，即使同时解析多张图片也是如此。如果该变量未设置或为空，则只认识内置的节点类，也没有任何提示。读取文件时，日志会显示它在内置条目之外添加了多少条目。

### 规则表

集合类型的表写成类名列表，其他所有表把类映射到条目。条目的形式：

| 表 | 条目 |
|---|---|
| `sampler_classes`、`preview_classes`、`cond_passthrough`、`cond_combine`、`cond_blank`、`clip_passthrough`、`latent_size_classes`、`sampler_noise_device`、`sigmas_passthrough`、`sigmas_resizers`、`show_passthrough`、`inversions` | 类名列表 |
| `custom_samplers` | `"custom"` 或 `"advanced"` |
| `save_classes`、`clip_sources`、`text_passthrough`、`value_passthrough` | 一个名称（输入或控件） |
| `text_encoders`、`model_loaders` | 名称列表 |
| `output_widgets` | 名称列表，不携带内容的输出槽用 `null` |
| `noise_seeds`、`sampler_nodes`、`schedulers`、`prompt_savers` | 一个名称或 `null` |
| `guiders` | 带有输入名称 `positive`、`negative`、`cfg` 的对象 |
| `switches` | 带有开关字段的对象，以 `kind` 开头 |

各个表的含义、内置条目以及条目的确切形式（`Rules.extend`）见 `scripts/iib/parsers/graphwalk.py`：文件开头的类表和 `Rules.extend`。

### 检查内容

该文件只能添加类。与内置规则含义不同的类会报错，遍历器代码按名称处理的类（`Reroute`、LoRA 加载器、`ResolutionSelector`、`CR Aspect Ratio`、`ComfyMathExpression` 等）也会报错；已经存在的相同条目则没有问题。其他错误包括：未知的表名（拼写错误，如 `text_passtrough`；提示信息会给出最接近的名称）、条目形式错误、同一个对象中同一个键出现两次，以及不是有效 JSON 或 UTF-8 的文件。

文件作为整体检查。如果无法读取或有任何错误条目，则整个文件不生效，使用内置的类，并在日志中给出列出问题的警告（最多前十条，每条截短）。变量指向不存在的文件时同样会给出警告。加载规则不会妨碍图片的解析。

## 用 `--trace` 调试

`graphwalk.py` 可以单独运行（只用 Python 标准库），查看遍历对某个工作流图的解析结果以及每个字段所走的路径：

```bash
python3 scripts/iib/parsers/graphwalk.py <image.png | prompt.json> [--trace] [--rules FILE]
```

在 IIB 目录中运行（如果 IIB 在容器中运行，则在容器内）。输入是带有 ComfyUI `prompt` 数据块的 PNG，或 API 格式的工作流图 JSON 文件，可以是工作流图本身，也可以像 ComfyUI 的队列接口那样包在 `{"prompt": {…}}` 中。

- 不带 `--trace` 时，以 A1111 文本形式输出结果：提示词和参数行（不含来自 A1111 文本的资源信息，见上文）。
- 带 `--trace` 时，输出每个字段所走的路径。`[positive]`、`[seed]` 等表示一个字段的开始，`-> #6 KSampler[0]` 是路径到达的节点（`#` 后是节点 ID，`[0]` 是输出槽，箭头前的词是路径经过的输入），`(end)` 标明路径在此终止，因为该节点是来源或遍历器不认识它。缩进的行属于更深一层的步骤，`= 值` 是该字段的结果，括号中的说明给出判断的原因，例如 `(generic: unknown node, its 'conditioning' input is followed)`，或为什么选中某个采样器。如果路径止于自定义节点之后出现空的 `= ''`，说明该节点需要规则。
- `--rules FILE` 添加规则文件中的类，因此可以在 IIB 读取之前先试用文件。有错误的文件会报告全部错误。

退出码：成功为 0；文件中没有 ComfyUI 工作流图或没有已知采样器为 1；调用错误或文件无法读取为 2。

示例。经过节点 `MyPrompter` 的提示词保持为空：

```
[positive]
· -> #3 CLIPTextEncode[0] (end)
  · -> #2 MyPrompter[0] (end)
= ''
```

用 `--rules` 指定包含 `{"text_passthrough": {"MyPrompter": "prompt"}}` 的文件后，同一字段显示为 `= 'a cat'`。
