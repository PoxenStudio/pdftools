# PDF 转 EPUB 与 PDF 工具箱设计

> 产品标识：MyBooks · PoxenStudio · https://mybooks.top
> 形态：独立 Docker 镜像，CLI 与内嵌 WebUI 两种入口
> 状态：设计评审中（v1.2，补充 PDF 工具箱）

## 1. 背景与目标

工具功能：把扫描 PDF 转成可读、可搜索的 EPUB，并在同一镜像里提供常用 PDF 处理工具。

目标：

- 输入扫描 PDF，输出 EPUB3，正文可选中、目录可跳转。
- 保留表格和插图，表格转成 HTML 表格，插图按阅读顺序嵌入。
- 不还原原页版面，不做固定版式。
- 中英混排为主。
- 同一套代码在 x86_64 和 arm64 上都能跑，按机器能力选引擎。
- 本地算力不足或识别失败时，可以切到远程 OpenAI 兼容视觉接口。
- 提供内嵌 WebUI：浏览器上传 PDF、查看页级进度和失败页、预览中间稿、下载 EPUB。
- 模型可自动下载：优先国内可用的镜像，内置可选镜像列表，同时保留离线预置模型的做法。
- 同一镜像内提供常用 PDF 工具，支持加水印和尽力而为的去水印。

验收基线是三本真实样本：纯中文扫描、中英混排、含表格和插图各一本。转换后正文可读、章节顺序正确、表格和插图不丢、内存峰值可控。PDF 工具另用一组样本：多文件合并、加密 PDF、文本水印、图片水印和扫描件水印各一份，验证页数、顺序、密码和擦除范围。WebUI 按入口到达率验收，所有功能入口都要有可执行的测试用例。

## 2. 范围与非目标

**做**

- 检测页面是否已有文字层，文字层干净时直接抽取，其余按图像页 OCR。
- 页面渲染、灰度/去噪/去斜预处理。
- 三个识别引擎：Docling、MinerU、OpenAI 兼容接口。
- 阅读顺序整理、页眉页脚和页码剔除、段落合并。
- 标题识别与章节切分，生成 EPUB 的 nav 和 ncx。
- 表格转 HTML table，插图提取并打包进 `OEBPS/images`。
- 页级报告、失败页清单、断点续跑。
- 内嵌 WebUI：任务创建、任务列表与页级进度、预览与单页重试、系统诊断、报告与 EPUB 下载。
- 模型自动下载与镜像选择：ModelScope、HF 镜像、Hugging Face 和自定义源，支持断点续传与校验。
- 常用 PDF 工具：合并、拆分、旋转、压缩、加解密、水印增删、页码、元数据、图片/文本提取。

**不做**

- 固定版式、绝对定位、原页图 facsimile 三种输出。
- 公式转 MathML，公式按普通文本保留。
- 手写体、竖排古籍、双栏学术排版的专门优化，首版按已知限制处理。
- PDF 文字层回写、加密 PDF 破解、与主服务的集成。
- 多用户与权限体系、任务集群、在线编辑 EPUB 内容。
- 新的图像增强算法，直接复用现有 [pdf_image_processor.py](file:///Volumes/data/projects/reader/mybooks/tools/pdf/pdf_image_processor.py) 的能力(复制到当前项目使用)。
- Office/HTML 互转、PDF 正文编辑、表单填写、电子签名、扫描件 AI 去水印修复。
- 去水印的完全无痕保证，只做尽力而为。

## 3. 总体架构

```mermaid
flowchart TD
    U[CLI 命令] --> A
    W[WebUI 任务提交] --> A
    A[输入 PDF] --> B[文字层检测]
    B -->|文字层可用| C[PyMuPDF 直接抽取]
    B -->|无文字层或质量差| D[页面渲染 250dpi]
    D --> E[预处理 灰度/去噪/去斜]
    E --> F{引擎选择}
    F --> G[Docling]
    F --> H[MinerU]
    F --> I[OpenAI 兼容接口]
    C --> J[中间产物: Markdown + assets + pages.jsonl]
    G --> J
    H --> J
    I --> J
    J --> K[文本后处理: 页眉页脚/段落/章节]
    K --> L[Markdown 转 XHTML]
    L --> M[EbookLib 打包 EPUB3]
    M --> N[重新读取自检 + 质检报告]
```

CLI 与 WebUI 共用同一条 pipeline，WebUI 只负责任务入口、状态展示和产物浏览，不复制转换逻辑。

| 模块 | 职责 | 关键点 |
| --- | --- | --- |
| `service` | 串起检测到 EPUB 的完整流程，提供进度回调、取消和断点续跑 | CLI 与 WebUI 共用 |
| `api` | FastAPI 路由、任务队列、静态前端托管 | 单容器内嵌，单 worker |
| `loader` | 打开 PDF、判断文字层、规划需要 OCR 的页 | 混合页按文字量和文字质量逐页判断 |
| `render` | 页面渲染成图 | PyMuPDF，DPI 可配 |
| `preprocess` | 灰度、去噪、去斜 | 复用现有图像处理 |
| `engines` | 三个引擎的统一适配 | 输出同一套 Markdown 契约 |
| `postprocess` | 页眉页脚剔除、段落合并、章节切分 | 只依赖 Markdown，不依赖引擎 |
| `epub` | 组装 EPUB3 | EbookLib |
| `report` | 页级统计与失败清单 | JSON + 控制台摘要 |
| `tools` | 常用 PDF 操作与水印处理 | pdfcpu 做结构操作，PyMuPDF 做预览、注记和擦除 |

## 4. 引擎分层与自动选择

启动时探测以下信息，决定默认引擎：

| 探测项 | 来源 | 用途 |
| --- | --- | --- |
| CPU 架构 | `platform.machine()` | 排除不可用引擎 |
| 内存总量 | `psutil.virtual_memory()` | 限制并发、决定是否降采样 |
| GPU | `/dev/nvidia*` 或 `torch.cuda.is_available()` | 有 GPU 走加速 |
| 模型目录 | `OCR_MODEL_DIR` 下的文件与 manifest 校验 | 缺失且允许下载时先下载 |
| API 配置 | `OPENAI_BASE_URL` + `OPENAI_API_KEY` | 远程兜底是否可用 |
| 文字层比例 | 抽样前 10 页，再每 20 页抽 1 页 | 仅用于引擎预选，不决定单页是否 OCR |

`auto` 决策表：

| 条件 | 选择 | 说明 |
| --- | --- | --- |
| 有 NVIDIA GPU | `docling`（CUDA） | 最快 |
| x86_64 且内存 ≥ 8GB | `docling` | 默认 |
| arm64 且内存 ≥ 8GB | `docling` | `jobs=1` |
| 内存 4~6GB | `docling` + 降采样到 180dpi | 防 OOM |
| 内存 < 4GB 或模型缺失 | `openai` | 需显式允许外传 |
| 以上都不可用 | 退出码 3 | 提示安装模型或配置 API |

降级链只在 `--fallback` 打开时生效：

```text
docling 单页异常 → 重试 1 次 → mineru（已安装时）→ openai（已配置时）→ 该页标记失败，继续下一页
```

显式 `--engine docling` 时不自动切换，避免同一本书混用引擎导致风格不一致。`openai` 默认不启用，必须同时给 `--allow-remote`，扫描件外传要在日志里写明。`--fallback` 是显式例外：允许同一本书内逐页换引擎，但每页实际引擎写入 `pages.jsonl` 和报告，控制台提示混用范围。

引擎选择有两个层级：全局默认引擎（系统设置里的 `default_engine`）在任务创建时决定 `auto` 之外要不要固定某个引擎；任务级 `--engine` / 新建任务表单的引擎选择永远优先于全局默认。`auto` 仍按上表在任务创建时解析。系统设置里改成 `deepseek-ocr` 或 `openai` 而相关接口未配置时，创建任务前先提示，不静默降级。

### 4.1 引擎选型依据

选 Docling 作默认引擎，不是因为它 OCR 最强，而是它覆盖了从版面到 Markdown 的整条结构化链路，集成成本最低。

| 维度 | Docling | PaddleOCR / PP-Structure | Unified OCR |
| --- | --- | --- | --- |
| 定位 | 文档转换框架，OCR 可换后端 | OCR 加版面、表格组件，PP-Structure 可出 Markdown | 端到端 OCR 或文档解析模型 |
| 中文 | 版面模型偏英文，靠 RapidOCR 补 | 中文识别强 | 视具体模型而定 |
| 结构输出 | 版面、阅读顺序、TableFormer 表格、图片，直接出 Markdown | 有版面、表格和阅读顺序，输出契约与版本变动更频繁 | 多为纯文本或简单 JSON，标题、表格、图片要二次推断 |
| 运行环境 | Python + ONNX Runtime，x86/arm 都可跑 | PaddlePaddle 运行时，arm64 wheel 与镜像体积需要额外验证 | 常见 VLM 依赖 GPU，长书内存不可控 |
| 集成成本 | 低，统一 DocumentConverter | 中，需要自己拼页面、图片、章节和失败重试 | 中高，结构不稳定，排障困难 |
| 许可 | MIT | Apache-2.0 | 需逐个确认 |

结论：

- 默认 Docling：结构能力完整、CPU 可跑、依赖相对收敛，RapidOCR 只是其中的 OCR 环节。
- 中文质量由 MinerU 兜底；样本对比显示 Docling 和 MinerU 都不够时，再评估 PaddleOCR / PP-StructureV3，不在首版同时引入三套重运行时。
- Unified OCR 不作为首版引擎：输出结构不稳定，标题、表格、插图难以可靠映射，长书的内存和失败恢复也不好控制。如果指某个具体 UniOCR 模型，需要按它的输出契约单独评估。
- 如果 Docling 中文召回不达标，可以先换 OCR 后端，不必推翻整条流水线。

### 4.2 DeepSeek OCR 评估（候选）

PDF Craft 用的是 DeepSeek OCR / OCR 2。模型是 3B VLM，Hugging Face 标注 MIT；官方推理环境是 CUDA 11.8 + torch 2.6，公开资料给的单卡显存约 12GB（bf16）或 6GB（4-bit）。它不是完整的文档转换管线，阅读顺序、章节、EPUB 和翻译由 PDF Craft 自己补。

| 维度 | 结论 |
| --- | --- |
| 许可 | 模型 MIT，可商用；依赖和 OCR 服务各自许可 |
| 质量 | 复杂版面、公式、混排有优势；表格结构不是绝对最强，需中文样本对比 MinerU / PaddleOCR-VL |
| 硬件 | 本地必须 NVIDIA GPU；不适合当前 CPU/NAS 默认镜像 |
| 集成 | 官方 OCR API 可直接调用，但契约是 `/v1/tools/ocr` multipart，不是 Chat Completions；需要独立适配器。本地 GPU 版本单独 profile |
| 定位 | 补 OCR 能力，不替代 Docling/MinerU 的结构化流水线 |

**官方 API**

| 项 | 说明 |
| --- | --- |
| 端点 | `POST https://api.deepseek.com/v1/tools/ocr`，multipart |
| 认证 | `Authorization: Bearer <DEEPSEEK_API_KEY>` |
| 参数 | `file` + `purpose`：`text_recognition` 或 `rich_layout_recognition` |
| 输出 | `pages[].text` 按页返回；识别文本可能带 ref / box 坐标 token |
| 限制 | 100MB、1000 页、上传 120 秒、总 180 秒、账号 15 并发 |
| 计费 | 每 1000 页 0.225 美元，按成功识别页数计费 |

采纳方式：

1. 远程优先：新增 `deepseek-ocr` 适配器，直接调 OCR API，不复用现有 OpenAI Chat 引擎；超过 200 页按段上传，避免 180 秒总时限。
2. 本地可选：用 vLLM 或 transformers 起 3B 模型，需要 NVIDIA GPU；作为单独 CUDA profile，不进默认镜像。验证阶段也可以直接用 `pdf-craft[local]`。
3. M4 用同一批中文样本对比 Docling/RapidOCR、MinerU、DeepSeek OCR，指标看正文召回、表格结构、公式、耗时和单页成本。
4. 对比胜出再决定是否进入默认 `auto`；默认仍走 CPU 路线，Docling/MinerU 负责结构。
5. 借鉴 PDF Craft 的页级 OCR 提示词、预览/重试交互和失败恢复，不引入翻译、桌面端等整套能力。

## 5. 引擎适配层

三个引擎统一输出：

```text
workdir/<run-key>/
├── job.json               # 输入指纹、引擎版本、渲染与处理参数
├── pages/0001.png
├── assets/img_0001_01.png
├── pages/0001.md          # 单页 Markdown，首行注释 <!-- page: 1 -->
├── pages.jsonl            # 每页: 引擎、耗时、标题数、表格数、图片数、状态
└── content.md             # 合并后的中间稿
```

`run-key` 取输入文件字节、引擎名与版本、DPI、预处理开关、语言等关键参数的 `xxhash`；任一参数变化就换目录，不复用旧结果。

约定：

- 标题用 `#` / `##`，层级由引擎的 heading 标签映射。
- 表格用 HTML `<table>`，保留 `colspan` / `rowspan`。
- 图片用 `![](assets/xxx.png)` 相对路径，按阅读顺序出现。
- 每页带 `<!-- page: N -->` 标记，供后处理定位页码。
- 引擎能识别页眉页脚时，用 `<!-- furniture: header -->…<!-- /furniture -->` 和 footer 同名块标出；后处理只删这些块，不猜正文。
- 引擎不负责删页眉页脚和合并段落，这些统一在后处理做。

**Docling**

- 入口 `DocumentConverter` + `PdfFormatOption`。
- 版面模型 + TableFormer（accurate 模式）+ RapidOCR 作为 OCR 引擎。
- 开启 `generate_picture_images`，图片按 `ImageRefMode.REFERENCED` 导出到 assets。
- 模型离线路径由 `DOCLING_ARTIFACTS_PATH` 指定，镜像内预置。
- 版面模型对英文更友好，中文效果需要样本对比后决定是否作为默认。

**MinerU**

- 使用 pipeline 后端（CPU 可跑），语言参数 `ch`。
- 解析输出的 `content_list.json` 取页码、类型和 bbox，再转成统一 Markdown。
- 模型目录通过 `MINERU_MODEL_SOURCE=modelscope` 走国内源，镜像内预置。
- 内存峰值比 Docling 高，固定 `jobs=1`。

**OpenAI 兼容接口**

- 走 `/v1/chat/completions`，图片以 base64 data URL 传入。
- 要求模型返回 JSON：`{"markdown": "...", "figures": [{"bbox": [x0,y0,x1,y1]}]}`；解析失败时退化为纯 Markdown，图片丢失并记警告。
- 提示词固定四件事：按阅读顺序输出正文、标题用 `#` / `##`、表格用 HTML table、图片只给占位和 bbox。
- 默认 150dpi，并发 2~4，超时 120s，重试 2 次并指数退避。
- 需要在本地按 bbox 裁剪插图，模型不返回 bbox 时用整页图兜底。

## 6. 图像处理与资源管理

- 渲染：PyMuPDF，默认 250dpi；远程引擎 150dpi；`--dpi` 可覆盖。灰度渲染在水印、彩色插图场景会丢信息，默认保持 RGB。
- 预处理：灰度、去噪、二值化、去斜。二值化默认关闭，版面模型在二值图上会丢细线；只在识别质量差时手动开。
- 混合页：先抽文字层，再判定文字质量。可打印字符占比低于 60%、替换字符多或单页少于 50 字符时整页 OCR，避免 OCR 过的扫描件带着脏文字层被当成正文。
- 插图提取优先级：
  1. 引擎给出的图片块 bbox，用原图裁剪；
  2. 纯图页直接取 PDF 内嵌图像 XObject；
  3. 都拿不到时用整页图兜底，并在报告里标记。
- 去重：图片解码后缩到 256px 长边做灰度缩略图，`xxhash` 相同视为同一张；同一本书内只保留一份，多处引用指向同一文件。
- 尺寸：长边超过 1600px 等比缩小；线条图存 PNG，照片存 JPEG q85。
- 临时文件：`workdir` 默认放系统临时目录，`--keep-workdir` 保留，用于排障和断点续跑。

## 7. 文本后处理

- 页眉页脚：优先删引擎在单页 Markdown 里标的 `furniture` 块（见第 5 节）；没有标记时按规则兜底——页面上下 8% 区域内、在至少一半页面重复出现的短行视为页眉页脚，直接删除。
- 页码：首尾行匹配 `^\d{1,4}$`、`^[ivxlcdmIVXLCDM]+$`、`^第\s*\d+\s*页$` 的删除。
- 段落合并：上一行不以句末标点结尾、下一行不以大写字母或缩进开头、两行行距接近时合并。中英之间不自动加空格，避免改动原文。
- 英文断词：行尾 `-` 且下一行以小写开头时去掉连字符合并。
- 空行：连续空行压成一行，章节之间保留空行。
- 章节切分顺序：
  1. 引擎的 heading 标签；
  2. 正则 `第[一二三四五六七八九十百千0-9]+[章节卷篇]` 或 `Chapter\s+\d+`；
  3. 兜底每 20 页一章，页数由 `--fixed-chapter-pages` 控制。
- 目录页：前 10 页里连续出现“标题 + 页码”的行识别为目录页，保留为正文段落，不参与 nav 生成。
- 重复页：文本完全相同的连续页合并，报告里记录。

后处理只认 Markdown，不依赖具体引擎，换引擎不影响这一段。

## 8. EPUB 生成

- Markdown 转 HTML 用 `markdown-it-py`（项目已有依赖），开启表格。
- 章节：按 `h1` / `h2` 切成 XHTML，单章超过 5 万字符再按段落切。
- 目录：`EpubNav` + `EpubNcx`，层级由 `--toc-depth` 控制，默认 2 级。
- 元数据：字段包括书名、作者、出版社、出版时间、简介。解析顺序是显式参数 → PDF 元数据 → 留空。书名取 Info `/Title` 或 XMP `dc:title`；作者取 `/Author` 或 `dc:creator`；出版社取 XMP `dc:publisher`；出版时间取 XMP `dc:date`，没有则用 `/CreationDate`；简介取 `/Subject` 或 `dc:description`。读不到就留空，不自行编造。
- EPUB3 必填的 `dc:title` 为空时用文件名兜底，其余空字段不写；`belongs-to-collection` 固定 `MyBooks`，`dc:source` 固定 `https://mybooks.top`，`dc:contributor` 固定 `PoxenStudio`（role=bkp）；identifier 用 uuid4，语言默认 `zh`，封面取首页图或 `--cover` 指定。
- 表格：HTML table 原样嵌入；GFM 表格统一转成 HTML；宽表加横向滚动容器，阅读器不支持时退化为换行。
- 图片：按章节引用顺序重命名，重命名时同步改写章节 HTML 引用；只打包被引用到的图片，去重后的图片沿用首次出现的名称。
- 样式：一份最小 CSS，只处理图片自适应、表格边框、章节分页。
- 自检：EbookLib 写盘后重新 `read_epub` 读一遍，失败则保留 workdir 并返回退出码 5。

## 9. CLI 与配置

```bash
python -m ocr_to_epub input.pdf -o output.epub
python -m ocr_to_epub input.pdf -o output.epub --engine mineru --lang ch
python -m ocr_to_epub input.pdf -o output.epub --engine openai --allow-remote
python -m ocr_to_epub models list
python -m ocr_to_epub models download --mirror modelscope
python -m ocr_to_epub tools list
python -m ocr_to_epub tools run merge -i a.pdf -i b.pdf -o merged.pdf
python -m ocr_to_epub tools run watermark-remove -i in.pdf -o out.pdf --mode region --pages 1-3 --rect 100,100,400,200
python -m ocr_to_epub serve --host 127.0.0.1 --port 8080 --data-dir ./data
```

| 参数 | 默认 | 说明 |
| --- | --- | --- |
| `input` | 必填 | 输入 PDF |
| `-o, --output` | 同名 `.epub` | 输出路径 |
| `--engine` | `auto` | `auto` / `docling` / `mineru` / `openai` |
| `--fallback` | 关 | 开启引擎降级链 |
| `--allow-remote` | 关 | 允许把页面图发给远程接口 |
| `--dpi` | 250 | 渲染分辨率，远程引擎自动降到 150 |
| `--lang` | `zh` | EPUB 语言，同时传给 OCR |
| `--toc-depth` | 2 | 目录层级 |
| `--title` / `--author` / `--publisher` / `--date` / `--description` | 从 PDF 提取 | 覆盖自动提取值，读不到留空 |
| `--cover` | 首页图 | 封面图路径 |
| `--jobs` | 1 | 本地引擎固定 1；`openai` 默认 4，可用 `--jobs` 覆盖 |
| `--model-dir` | `/models` | 模型根目录，自动下载时需可写 |
| `--auto-download-models` | 开 | 模型缺失时自动下载；`--no-auto-download-models` 关闭 |
| `--model-mirror` | `auto` | `auto` / `modelscope` / `hf-mirror` / `huggingface` / `custom` |
| `--model-mirror-url` | 空 | `custom` 时的镜像地址，必须 HTTPS |
| `--workdir` | 临时目录 | 中间产物位置 |
| `--keep-workdir` | 关 | 保留中间产物 |
| `--resume` | 开 | workdir 存在且 run-key 未变时复用已完成页 |
| `--report` | `output.report.json` | 质检报告路径 |
| `--max-pages` | 0 | 只处理前 N 页，调试用 |
| `--no-images` / `--no-tables` | 关 | 排障用，关闭对应内容 |
| `--chapter-split` | `auto` | `auto` / `heading` / `regex` / `fixed` |
| `--fixed-chapter-pages` | 20 | `fixed` 模式的每章页数 |
| `--page-header-footer` | `auto` | `auto` / `strip` / `keep` |
| `--log-level` | `INFO` | 日志级别 |
| `--host` | `127.0.0.1` | 仅 `serve`，WebUI 监听地址 |
| `--port` | `8080` | 仅 `serve`，WebUI 端口 |
| `--data-dir` | `./data` | 仅 `serve`，任务与产物根目录；容器内默认 `/data/out` |
| `--queue-size` | 3 | 仅 `serve`，待处理任务上限，超出返回 409 |

`tools run` 参数：

| 参数 | 默认 | 说明 |
| --- | --- | --- |
| `<tool>` | 必填 | 工具名，见 `tools list` |
| `-i, --input` | 必填 | 输入 PDF，可重复 |
| `--pages` | 全部 | 页码，如 `1-3,5` |
| `--mode` | `auto` | 去水印模式：`auto` / `layer` / `keyword` / `region` |
| `--keyword` | 空 | 文本水印关键词，可重复 |
| `--rect` | 空 | 区域 `x0,y0,x1,y1`，单位 pt，可重复 |
| `--text` | 空 | 加水印文本 |
| `--image` | 空 | 加水印图片 |
| `--password` | 空 | 输入 PDF 密码 |
| `--password-stdin` | 关 | 从标准输入读密码，避免进程列表泄漏 |
| `--confirm-authorized` | 关 | 去水印必须显式带上 |

环境变量：`OPENAI_BASE_URL`、`OPENAI_API_KEY`、`OPENAI_MODEL`、`OCR_ENGINE`、`OCR_MODEL_DIR`、`DOCLING_ARTIFACTS_PATH`、`MINERU_MODEL_SOURCE`、`HF_HUB_OFFLINE`、`OCR_AUTO_DOWNLOAD`、`OCR_MODEL_MIRROR`、`OCR_MODEL_MIRROR_URL`、`HF_ENDPOINT`、`PDFCPU_BIN`（默认 `/usr/local/bin/pdfcpu`）、`WEB_MAX_UPLOAD_MB`（默认 500）、`WEB_JOB_RETENTION_DAYS`（默认 7）。

配置优先级：`settings.json`（WebUI 在线修改）> 环境变量 > 内置默认值。环境变量作为首次启动的种子，第一次运行时写入 `settings.json`；之后在线修改直接写 `settings.json` 并覆盖环境变量，两者不再互相回写。CLI 模式只读环境变量和命令行，不读 `settings.json`。

退出码：

| 码 | 含义 |
| --- | --- |
| 0 | 成功 |
| 2 | 参数错误 |
| 3 | 没有可用引擎 |
| 4 | 全部页面失败 |
| 5 | EPUB 写出或自检失败 |
| 6 | 部分页面失败，但已产出 EPUB |
| 7 | PDF 工具执行失败或输出校验失败 |
| 130 | 用户中断 |

## 10. WebUI 设计

### 10.1 定位与边界

- 单容器内嵌：FastAPI 提供 API 与静态资源，转换任务在容器内串行执行；镜像仍是一个，附带 WebUI 不改变 CLI 用法。
- CLI 与 WebUI 共用 `service` 层，任务参数收敛到同一个 `ConvertOptions` 数据结构，Web 不另写一套转换流程。
- 首版按单用户、无鉴权设计：CLI 默认监听 `127.0.0.1`；容器内监听 `0.0.0.0`，端口是否暴露给局域网由部署者决定。暴露到不可信网络时必须由反向代理加认证，文档里写明。
- 产品主路径是上传优先：首页先上传 PDF，再根据文件选择工具；工具目录只做发现入口，不作为首页主路径。
- 队列有界，默认 3 个待处理任务；同一时间只跑一个转换，避免本地引擎内存叠加。
- 不做：多用户、权限、任务集群、在线编辑 EPUB、浏览器内调模型参数。

行业参照：任务队列与逐页日志参考 Calibre 的 Jobs 面板；上传优先的工作台信息架构参考 PDF Craft；任务状态与磁盘清理参考 Immich 的 Activity 视图。

### 10.2 页面结构

| 页面 | 路由 | 主要内容 | 主要操作 |
| --- | --- | --- | --- |
| 首页工作台 | `/` | 上传区、文件摘要、工具选择、最近任务 | 上传 PDF、选择工具、继续最近任务 |
| 工作区 | `/workspace/:uploadId` | 已上传文件、工具参数、进度、结果 | 切换工具、执行、下载、删除会话 |
| 任务列表 | `/jobs` | 转换任务表、状态筛选、搜索、队列摘要 | 查看详情、取消、重试、下载、删除 |
| 新建任务 | `/jobs/new` | 高级转换表单，保留深链兼容 | 开始转换、取消 |
| 任务详情 | `/jobs/:id` | 概览、页面预览、报告、日志 | 取消、重试失败页、下载 EPUB、删除 |
| 工具目录 | `/tools` | 全部工具、分类筛选、搜索、说明 | 选择工具并回到工作台上传 |
| 系统 | `/system` | 能力探测、模型管理、远程接口配置、默认引擎 | 刷新、测试连接、保存设置 |

顶部导航左侧固定展示 `MyBooks · PoxenStudio`，链接到 `https://mybooks.top`；右侧为工作台、任务、PDF 工具、系统四项。没有登录入口。

### 10.3 页面内容

**首页工作台（空态）**

- 首屏只放三件事：一句价值说明、上传区、少量高频工具入口；不先铺完整工具目录。
- 上传区支持拖拽和多选，接受 1~10 个 `.pdf`，单文件不超过 `WEB_MAX_UPLOAD_MB`；上传后解析页数、大小和加密状态。
- 高频入口固定为“转 EPUB”“合并”“压缩”“去水印”四个，其余进 `/tools`。
- 最近任务显示最近 3 条转换或工具任务，提供继续和下载。

**首页工作台（已上传）**

- 上传完成后停留在首页或进入 `/workspace/:uploadId`，先显示文件摘要，再显示“这份文档，你想怎么用？”。
- 工具卡片按“转换 / 整理 / 安全 / 水印”分组，每组不超过 6 个；“转 EPUB”固定第一张并高亮。
- 多文件时仅“合并”默认启用；其他工具默认取第一个文件，参数面板允许切换。
- 选择工具后展开参数面板，不离开当前文件上下文；执行后在同一页显示进度和结果。
- 上传会话保留 24 小时；解析失败、加密、超限都在文件卡片内提示并给出下一步。

**工作区**

- 左侧文件摘要固定 280px，显示文件名、页数、大小、加密状态；多文件用紧凑列表。
- 右侧为工具选择、参数面板、进度和结果；切换工具不重新上传。
- 刷新页面用 `/api/uploads/{id}` 恢复；只有执行时才消费上传会话。
- 移动端文件摘要折叠成顶部条，参数面板用全屏抽屉。

**任务列表**

- 工具条：状态筛选（全部/排队中/转换中/部分完成/失败/已取消）、文件名搜索、刷新。
- 表格列：书名、状态、引擎、进度（已完成/总页数 + 条形）、耗时、创建时间、操作。
- 服务端分页，默认 20 条；存在进行中任务时每 3 秒轮询一次。
- 空态：一句说明加“回到工作台上传”主操作；错误态显示错误摘要和重试按钮。
- 行操作：查看、更多菜单（取消、重试、下载、删除）。下载仅在存在 EPUB 时可用。

**新建任务（高级转换）**

- 正常流程从首页工作台进入；直接访问 `/jobs/new` 时也允许上传单个 PDF。
- 上传区：拖拽或选择单个 `.pdf`，超过 `WEB_MAX_UPLOAD_MB` 直接拒绝；上传后展示文件名、大小、页数。
- 基本参数：引擎（auto/docling/mineru/openai）、DPI（150/200/250/300）、语言（zh/en）、目录层级（1/2/3）。
- 高级参数（默认折叠）：章节切分方式、每章页数、页眉页脚处理、只处理前 N 页、关闭图片/表格（排障用）。
- 元数据（可选）：书名、作者、出版社、出版时间、简介。留空则从 PDF 的 Info 与 XMP 读取，读不到保持为空；书名在 EPUB 打包时仍为空才用文件名兜底。
- 隐私开关：`allow_remote` 默认关闭。选 `openai` 且未开启时禁用提交，并提示“页面图会发送到远程接口”。系统未配置远程接口时，`openai` 选项禁用并说明原因。
- 提交中禁用按钮；失败保留已填内容并聚焦首个错误字段；成功后跳转任务详情。

**任务详情**

- 页头：文件名、状态、关键操作。转换中显示“取消转换”，部分完成或失败显示“重试失败页 (N)”，有产物时显示“下载 EPUB”。
- 进度区：页级进度条、“已完成 12/320 页”、已用时间；不做剩余时间估算，避免误导。
- 概览页签：页数、成功页、失败页、字符数、表格数、插图数、耗时；失败页列表；警告列表（引擎降级、bbox 兜底、重复页）。
- 页面页签：页码输入与前后翻页、该页 Markdown 渲染结果、原图缩略图、该页状态；未完成页显示“该页尚未完成”，失败页提供“重试此页”。
- 报告页签：report.json 摘要表和原始 JSON（只读代码块，可复制、下载）。
- 日志页签：任务日志尾部 200 行，2 秒轮询，自动滚动到底，可暂停与下载。

**系统状态**

- 能力表：CPU 架构、内存、GPU、各引擎可用性、模型目录检查结果、版本。
- 模型管理：按引擎列出模型清单（名称、体积、状态：已就绪/缺失/下载中/校验中/失败），镜像源下拉（`auto` / `modelscope` / `hf-mirror` / `huggingface` / `custom`），支持单个或全部下载、重新下载，下载中显示进度、速度和错误摘要。
- 磁盘：显示模型目录和 `data-dir` 可用空间；下载前按 manifest 体积检查空间，不够时禁用下载并提示。
- 远程接口：`base_url` 与模型名，API Key 只显示“已配置”；“测试连接”发送一张 64×64 测试图，返回耗时或错误摘要，不发送用户文件。
- 队列：进行中任务、等待任务、队列上限；模型下载与转换互斥，同一时间只跑一个。

**系统设置**

系统页分两个页签：「状态」只读展示能力表、磁盘和队列；「设置」可在线改配置。设置分三组：

- 常规：默认引擎、隐私开关。
- 远程接口：OpenAI 兼容接口、DeepSeek OCR 接口。
- 模型：镜像源、自动下载开关、模型清单与下载（与状态页的模型管理共用同一份数据）。

各字段与行为：

- 默认引擎：`auto` / `docling` / `mineru` / `openai` / `deepseek-ocr` 下拉，默认 `auto`。选非 `auto` 时固定引擎；选未安装或未配置的引擎时给出说明并禁用保存。只影响之后创建的任务，进行中任务不受影响。
- 隐私开关：`allow_remote` 全局默认，默认关。任务级仍可在新建任务时覆盖；任务级未开启时，即使全局开启也不外传。
- OpenAI 兼容接口：`base_url`、`model`、`api_key`、并发（2~4）、超时（默认 120s）。`api_key` 只写不回显，已配置时显示“已配置”并提供“清除”。
- DeepSeek OCR 接口：`base_url`（默认 `https://api.deepseek.com`）、`api_key`、`purpose`（`text_recognition` / `rich_layout_recognition`）。`api_key` 同样只写不回显。
- 模型：镜像源下拉（`auto` / `modelscope` / `hf-mirror` / `huggingface` / `custom`）、自动下载开关、模型清单、下载/重试/删除。
- 保存写 `settings.json`，立即对后续新任务生效，无需重启；保存失败回滚并提示，不半提交。
- 每个远程接口配“测试连接”，用当前保存的配置发最小请求（OpenAI 用一张 64×64 图，DeepSeek OCR 用一段最小文本），返回耗时或错误摘要，不发送用户文件。
- 配置有效性在保存时校验：URL 必须 http(s)、非法端口或域名拒绝；`api_key` 只存不校验格式，提交任务时再验证连通性。

### 10.4 状态、文案与交互

| 状态 | 界面文案 | 标签语义 |
| --- | --- | --- |
| `queued` | 排队中 | neutral |
| `running` | 转换中 | info |
| `canceling` | 取消中 | warning |
| `succeeded` | 已完成 | success |
| `partial` | 部分完成 | warning |
| `failed` | 失败 | danger |
| `canceled` | 已取消 | neutral |

- 轮询：列表 3 秒；详情进行中 1 秒、结束后停止；日志 2 秒。
- 破坏性操作：取消和删除都用 `AppConfirmDialog`，按钮文案为“取消转换”“删除任务”，不用“确定”。
- 删除只允许终态任务；删除会同时删掉 workdir、EPUB、报告和日志，确认框里写明。
- 重试复用原任务和 workdir，只重跑失败或未完成的页；改引擎、DPI 等参数必须新建任务。
- 加载、空态、错误态在列表、详情、预览、日志四处都要有；错误提示不展示堆栈。

### 10.5 前端技术栈与设计规范

- Vue 3 + TypeScript + Vite + Vuetify + Pinia + Vue Router。Vuetify 主题直接映射 `docs/DESIGN.md` 的 token，不保留默认主题色。
- 视觉以 `docs/DESIGN.md` 为唯一来源：颜色、字体、字号、圆角、间距、阴影和组件形态都取其中的定义，不新增色值，不另起一套风格。工程结构、表格与表单交互、可访问性沿用仓库编码规范第 15–18 节；两者冲突时视觉值以 DESIGN.md 为准。
- 目录：`api/`、`components/base/`、`components/business/`、`composables/`、`stores/`、`styles/`、`views/`。基础组件沿用 `App` 前缀（`AppPage`、`AppPanel`、`AppTable`、`AppForm`、`AppStatusTag`、`AppConfirmDialog` 等），内部样式按 DESIGN.md 实现；业务组件只组合，不复制样式。
- 颜色与背景令牌：

| 令牌 | 值 | DESIGN.md 来源 |
| --- | --- | --- |
| `--at-color-primary` | `#5645d4` | `primary` |
| `--at-color-primary-pressed` | `#4534b3` | `primary-pressed` |
| `--at-bg-page` | `#f6f5f4` | `surface` |
| `--at-bg-surface` | `#ffffff` | `canvas` |
| `--at-bg-elevated` | `#ffffff` | `canvas` |
| `--at-text-primary` | `#1a1a1a` | `ink` |
| `--at-text-secondary` | `#5d5b54` | `slate` |
| `--at-border` | `#e5e3df` | `hairline` |
| `--at-color-success` | `#1aae39` | `semantic-success` |
| `--at-color-warning` | `#dd5b00` | `semantic-warning` |
| `--at-color-danger` | `#e03131` | `semantic-error` |
| `--at-color-info` | `#0075de` | `link-blue` |
| `--at-font-family` | `Inter, "Noto Sans SC", system-ui` | Notion Sans 不可分发，降级到 Inter |
| `--at-radius-xs/sm/md/lg` | `4/6/8/12px` | `rounded.xs/sm/md/lg` |
| `--at-space-1/2/3/4/5/6/8` | `4/8/12/16/20/24/32px` | `spacing` |

- 字体层级：

| 用途 | DESIGN.md 令牌 | 值 |
| --- | --- | --- |
| 页面标题 | `heading-3` | 28px / 600 |
| 面板标题 | `heading-5` | 18px / 600 |
| 正文 | `body-md` | 16px / 400 |
| 次要文本 | `body-sm` | 14px / 400 |
| 标签 | `caption-bold` | 13px / 600 |

- 组件对应：

| 界面元素 | DESIGN.md 组件 |
| --- | --- |
| 主操作按钮 | `button-primary`，8px 圆角 |
| 次要操作 | `button-secondary`、`button-ghost` |
| 文字链接 | `button-link`（`link-blue`） |
| 面板与卡片 | `card-base`、`card-feature`；概览统计卡可用 `card-feature-sky/mint/peach/lavender` |
| 顶部导航 | 白色 `canvas` 背景、64px 高、底部 `hairline` |
| 输入框 | `text-input`，44px 高，聚焦 2px `primary` |
| 状态筛选 | `pill-tab` / `pill-tab-active` |
| 详情页签 | `segmented-tab` / `segmented-tab-active` |
| 状态标签 | `badge-tag-green`、`badge-tag-orange`、`badge-tag-purple`；失败态用 `semantic-error` 文字配 `card-tint-rose` 底 |
| 数据表 | `comparison-table` / `comparison-row` 的边框与行距 |
| 提示条 | `promo-banner` |
| 代码与日志 | `card-base` 内用等宽字体；DESIGN.md 无代码块组件，按 `body-sm` 等宽呈现 |

- 破坏性按钮：DESIGN.md 没有 danger 按钮，底色用 `semantic-error`，形态沿用 `button-primary`，文案用动词。
- 营销页专属的 pricing、testimonial、logo wall、FAQ 不进入 WebUI，其余 token 与组件按 DESIGN.md 使用。
- 暗色模式：DESIGN.md 未定义暗色令牌，首版不启用，不自行发明色值；规范补齐后再做。
- 状态标签只传语义，不传颜色；表格数字右对齐、文本左对齐；图标按钮带 Tooltip 和 `aria-label`。

### 10.6 后端 API

Base 路径 `/api`，JSON 交互，上传用 multipart。错误统一返回 `{"error": {"code": "...", "message": "..."}}`。

| 方法 | 路径 | 说明 | 主要错误 |
| --- | --- | --- | --- |
| POST | `/api/uploads` | 上传 1~10 个 PDF，返回 `upload_id` 和文件元信息 | 400、413、415、507 空间不足 |
| GET | `/api/uploads/{id}` | 上传会话状态、文件列表和过期时间 | 404 |
| DELETE | `/api/uploads/{id}` | 删除未消费的上传会话 | 404、409 已消费 |
| POST | `/api/jobs` | 用 `upload_id` 或直接 multipart 创建转换任务 | 400 参数或文件不合法、模型缺失且未开自动下载，409 队列满，413 文件过大 |
| GET | `/api/jobs` | 任务列表，参数 `status`、`q`、`page`、`page_size` | — |
| GET | `/api/jobs/{id}` | 任务详情与进度 | 404 |
| POST | `/api/jobs/{id}/cancel` | 取消排队或转换中的任务 | 404、409 非法状态 |
| POST | `/api/jobs/{id}/retry` | 重试失败页或未完成页 | 404、409 非法状态、409 队列满 |
| DELETE | `/api/jobs/{id}` | 删除终态任务与产物 | 404、409 仍在运行 |
| GET | `/api/jobs/{id}/pages/{n}` | 单页渲染结果：状态、HTML、图片地址 | 404、409 页面未就绪 |
| GET | `/api/jobs/{id}/assets/{path}` | 中间稿图片，仅限该任务目录 | 404 |
| GET | `/api/jobs/{id}/report` | report.json | 404 |
| GET | `/api/jobs/{id}/log?tail=200` | 日志尾部，纯文本 | 404 |
| GET | `/api/jobs/{id}/download` | EPUB 下载，`Content-Disposition` 用 RFC 5987 编码 | 404、409 无可下载产物 |
| GET | `/api/system/capabilities` | 硬件、引擎、模型、镜像与远程配置状态 | — |
| GET | `/api/system/settings` | 当前运行时配置；API Key 只返回 `configured` 布尔，不回显 | — |
| PUT | `/api/system/settings` | 更新运行时配置并写 `settings.json`；API Key 传空串表示不修改 | 400 非法值、409 有下载任务占用 |
| GET | `/api/health` | 存活检查，不探测引擎 | — |
| GET | `/api/system/models` | 模型清单、状态和可选镜像 | — |
| POST | `/api/system/models/download` | 按 `{models, mirror, mirror_url}` 启动下载 | 400、409 已有下载任务、507 空间不足 |
| GET | `/api/system/models/download/{id}` | 下载进度、速度与错误 | 404 |
| POST | `/api/system/models/download/{id}/cancel` | 取消下载 | 404、409 |
| POST | `/api/system/remote-test` | 用已保存的远程配置做连通性测试，`{provider}` 指定 openai 或 deepseek-ocr | 400 未配置、502 上游失败 |

PDF 工具的 API 见 18.5。创建接口接受可选 `Idempotency-Key`，同 key 在 24 小时内返回已有任务，避免重复点击产生多份产物。

任务对象：

```json
{
  "schema_version": 1,
  "id": "20261207153012-a1b2c3",
  "file_name": "book.pdf",
  "file_size": 48213012,
  "status": "running",
  "engine": "docling",
  "options": {"dpi": 250, "lang": "zh", "toc_depth": 2, "allow_remote": false},
  "metadata": {"title": "示例书名", "author": "", "publisher": "", "date": "", "description": ""},
  "progress": {"total": 320, "done": 12, "percent": 3.8},
  "stats": {"chars": 0, "tables": 0, "images": 0, "failed": 0},
  "failed_pages": [],
  "warnings": [],
  "error": null,
  "created_at": "2026-12-07T15:30:12+08:00",
  "started_at": "2026-12-07T15:30:20+08:00",
  "finished_at": null,
  "result": {"epub": "output.epub", "report": "output.report.json"}
}
```

- 单页预览由服务端用 `markdown-it-py` 转 HTML，再用 `nh3` 按白名单清洗（允许 `table/colspan/rowspan/img`），避免 OCR 内容里的脚本进入页面。
- 上传文件以 `input.pdf` 落盘，原始文件名只放在 `job.json`，不参与路径拼接。

### 10.7 任务状态机与生命周期

```text
queued ──启动──> running ──全部成功──> succeeded
  │                ├──部分失败但有 EPUB──> partial
  │                ├──全部失败──> failed
  │                └──取消确认──> canceling ──> canceled
  ├──取消──> canceled
  └──队列满时拒绝，不入队

partial / failed / canceled ──重试──> running
succeeded / partial / failed / canceled ──删除──> 删除产物
```

| 对象 | 创建 | 编辑 | 删除 | 状态流转 | 关联约束 |
| --- | --- | --- | --- | --- | --- |
| 上传会话 UploadSession | 上传通过校验后创建 | 不可编辑；追加文件需重新上传 | 未消费可删；消费后立即删除原目录，过期清理 | `uploaded` → `consumed`；超过 24 小时 → `expired` | `uploads/<id>/`；单会话最多 10 个文件、合计 500MB |
| 任务 Job | 上传通过校验后创建，初始 `queued`；参数和输入指纹在创建时固定 | 不支持改参数；重试只重跑失败页 | 仅终态可删，级联删除任务目录 | 按上图；非法流转返回 409 | 一个任务对应一个 `jobs/<id>/` 目录；队列满拒绝；重试要求 workdir 的 run-key 与参数一致 |
| 模型下载 ModelDownload | 选择模型与镜像后创建 | 不可编辑；换镜像需重新建任务 | 终态可删任务记录，模型文件保留 | `queued` → `downloading` → `verifying` → `ready` / `failed`；可取消 | 同一时间只允许一个下载任务；与转换任务互斥；目标目录必须可写 |
| 工具任务 ToolTask | 上传和参数校验后创建 | 不可编辑；失败重来 | 终态可删，级联删除目录 | `queued` → `running` → `succeeded` / `failed` / `canceled` | `tools/<id>/` 目录；并发 1；与转换共用全局 CPU 信号量 |

- 任务执行：主进程从队列取任务，拉起子进程执行转换；子进程把进度事件追加到 `events.jsonl`，主进程每秒读取并更新状态。
- 模型准备：任务启动时模型缺失且允许下载，先创建模型下载任务并等待；期间任务保持 `queued`，详情页显示“准备模型”，下载失败则任务标记 `failed`。
- 子进程崩溃或 OOM 只让当前任务失败，Web 服务不退出；退出码映射到 `failed` 或 `partial`。
- 取消：向子进程发 `SIGTERM`，10 秒未退出再 `SIGKILL`；workdir 保留，供重试复用。
- 服务重启：启动时把 `running` / `canceling` 标为 `failed`，错误写“服务重启中断”，workdir 保留可重试；`queued` 任务继续排队。
- 工具任务重启：`running` 标为 `failed`，未完成的输出删除；`queued` 继续排队。
- 上传消费：创建任务时先把文件移入 `jobs/<id>/` 或 `tools/<id>/`，成功后再删除 `uploads/<id>/`；移动失败保留会话，允许重试。

### 10.8 存储与保留

```text
<data-dir>/uploads/<upload-id>/
├── upload.json            # 文件列表、页数、过期时间
├── 0001.pdf
└── ...
```

```text
<data-dir>/jobs/<job-id>/
├── job.json              # 任务元数据与状态，唯一事实来源
├── input.pdf
├── workdir/              # 中间稿
├── output.epub
├── output.report.json
├── events.jsonl          # 进度事件
└── app.log
```

- 不用数据库：单进程、单 worker，启动时扫描 `jobs/*/job.json` 和 `tools/*/task.json` 恢复任务列表。
- `job.json` 和 `task.json` 带 `schema_version`；启动时遇到不支持的版本，标失败并提示，不做隐式迁移。
- 模型下载任务状态写 `downloads/<id>.json`；运行时配置写 `settings.json`，都放在 `data-dir` 下。
- `settings.json` 是 WebUI 运行时配置的唯一事实来源，含 `default_engine`、`allow_remote`、各远程接口（`openai`、`deepseek-ocr`）的 `base_url` / `model` / `api_key`、`mirror`、`auto_download`。首次启动由环境变量种子化，之后只读它。
- 工具任务单独放 `tools/<task-id>/`，结构和转换任务一致，输出不改原文件。

```text
<data-dir>/tools/<task-id>/
├── task.json
├── input.pdf
├── output.pdf
├── analysis.json          # 去水印候选
├── events.jsonl
└── app.log
```
- 保留策略：终态任务默认保留 7 天（`WEB_JOB_RETENTION_DAYS`），范围包括 `jobs/` 和 `tools/`；`running` 不动；`uploads/` 未消费会话 24 小时过期；`models/.download/` 超过 24 小时未更新就清理。
- 磁盘告警：系统状态页显示 `data-dir` 可用空间，低于 2GB 时提示。

### 10.9 安全

- 无鉴权是明确的部署前提：CLI 默认 `--host 127.0.0.1`；镜像 CMD 用 `--host 0.0.0.0`，用户通过端口映射决定暴露范围。
- 上传限制：只接受 `.pdf`，用 PyMuPDF 实际打开校验；单文件不超过 `WEB_MAX_UPLOAD_MB`，单会话合计 500MB；页数超过 5000 页拒绝。
- 上传会话只通过 `upload_id` 引用，原始文件名不参与路径；消费或过期后删除原目录。
- 路径：`assets` 接口把解析后的路径限制在任务目录内，拒绝 `..` 和符号链接。
- 远程接口：`allow_remote` 默认关闭；服务端再次校验，未开启时拒绝 `openai` / `deepseek-ocr` 任务；API Key 永不返回，只给“已配置”。
- `settings.json` 以 `0600` 权限写入，目录 `0700`；API Key 只以密文或明文存于该文件，不落日志、不进入错误消息、不随 `/api/system/settings` 返回。
- 页面预览按白名单清洗 HTML；日志和错误消息中不输出 API Key。
- 模型下载只接受内置镜像或显式配置的 HTTPS 自定义地址，拒绝 http 与未知域名；下载后按 manifest 校验文件列表和大小，失败不覆盖已有模型。
- PDF 工具以子进程调用 pdfcpu，带超时和输出目录隔离；参数用数组传递，`shell=False`，二进制路径固定，禁止把用户输入拼进命令行。
- 加密 PDF 的密码只放在请求内存和子进程环境，不落盘、不进日志；CLI 优先用 `--password-stdin`。
- 去水印必须由服务端校验 `confirm_authorized=true`，不能只依赖前端勾选；操作写入任务日志。
- 工具输出写盘后重新用 PyMuPDF 打开，并通过 `pdfcpu validate`；失败删除输出并标记 `failed`。
- 下载文件名只保留 basename，去掉控制字符和路径分隔符。
- 无 Cookie 会话，暂不涉及 CSRF；后续加登录时必须同时补 CSRF 与权限校验。

### 10.10 性能与可观测性

- Web 层常驻内存目标 < 150MB；转换内存占用与 CLI 一致，因为同一时间只跑一个任务。
- 上传流式写盘，不整文件读入内存；预览单页按需读取，不加载整本中间稿。
- 日志：任务日志沿用 CLI 的页级格式；API 访问日志记录方法、路径、状态码、耗时和 `job_id`。
- 服务日志写 `data-dir/logs/` 并按 7×5MB 轮转，同时输出到 stdout 供 supervisord 与 `docker logs` 查看，见 15。
- 模型下载日志：记录镜像、模型名、进度、速度和重试次数，失败时带 HTTP 状态。
- 运行时配置写 `settings.json` 是唯一在线改配置入口，覆盖镜像选择、模型下载开关、默认引擎和远程接口；其余进程级参数仍走环境变量，避免配置来源分裂。

### 10.11 测试要点

- API 集成测试：创建、列表、取消、重试、删除、下载、非法状态流转、队列满、超大文件。
- UI 入口覆盖：新建任务、列表筛选、详情四个页签、取消、重试失败页、下载、删除、系统刷新、远程测试、日志暂停，每个入口至少一条用例。
- 浏览器冒烟：用 Playwright 跑一次“上传样本 → 等转换 → 预览 → 下载”，断言 EPUB 文件存在。
- 异常场景：引擎不可用、远程未配置、子进程崩溃、服务重启后任务状态、磁盘空间不足提示。
- 上传优先：多文件上传 → 工具卡片 → 合并；加密 PDF 提示；上传会话过期后创建任务返回 404。
- 系统设置：保存默认引擎与远程接口、API Key 只写不回显、连通性测试、配置优先级（settings.json 覆盖环境变量）、保存失败回滚。

## 11. 代码目录结构

```text
├── Dockerfile
├── NOTICE
├── requirements-docling.txt
├── requirements-mineru.txt
├── pyproject.toml
├── conf/
│   └── supervisor/
│       └── ocr_to_epub.conf  # supervisord 保活配置，构建期 COPY 进镜像
├── Makefile                  # 前端、镜像、多架构构建
├── ocr_to_epub/
│   ├── __init__.py
│   ├── __main__.py
│   ├── cli.py                # 参数解析，convert 与 serve 两个子命令
│   ├── config.py             # 环境变量与默认值
│   ├── log.py                # RotatingFileHandler 配置，7×5MB
│   ├── detect.py             # 硬件与引擎探测
│   ├── errors.py
│   ├── service/
│   │   ├── options.py        # ConvertOptions，CLI 与 WebUI 共用
│   │   ├── pipeline.py       # 完整转换流程与进度回调
│   │   ├── worker.py         # 子进程入口，进度写入 events.jsonl
│   │   └── tool_worker.py    # PDF 工具子进程入口
│   ├── api/
│   │   ├── app.py            # FastAPI 应用与静态资源托管
│   │   ├── jobs.py           # 任务 API、队列、状态机
│   │   ├── tools.py          # PDF 工具 API 与工具任务
│   │   ├── system.py         # 能力探测与远程连通性测试
│   │   └── store.py          # job.json 读写与过期清理
│   ├── pdf/
│   │   ├── loader.py         # 文字层检测、页面规划
│   │   ├── render.py         # 页面渲染
│   │   └── preprocess.py     # 灰度/去噪/去斜
│   ├── engines/
│   │   ├── base.py           # Engine 协议与统一数据结构
│   │   ├── docling_engine.py
│   │   ├── mineru_engine.py
│   │   └── openai_engine.py
│   ├── postprocess/
│   │   ├── furniture.py      # 页眉页脚、页码
│   │   ├── paragraphs.py     # 行合并、断词、空行
│   │   └── chapters.py       # 标题与章节切分
│   ├── epub/
│   │   ├── builder.py
│   │   └── style.css
│   ├── tools/
│   │   ├── pdfcpu.py         # 合并/拆分/压缩/加密/水印
│   │   ├── watermark.py      # 水印候选分析与去除
│   │   └── redact.py         # 注记、图层、区域擦除
│   ├── workdir.py            # 断点续跑与中间产物
│   └── report.py
├── web/
│   ├── package.json
│   ├── package-lock.json
│   ├── vite.config.ts
│   ├── tsconfig.json
│   └── src/
│       ├── api/              # 请求封装与错误归一化
│       ├── components/base/  # AppPage/AppPanel/AppTable...
│       ├── components/business/
│       ├── composables/
│       ├── stores/
│       ├── styles/           # tokens.css、base.css
│       └── views/            # 任务列表/新建/详情/系统状态/PDF 工具
└── tests/
    ├── unit/
    ├── api/
    ├── e2e/
    └── samples/              # 样本不放仓库，测试时挂载
```

## 12. 镜像与模型分发

一个镜像，包含全部引擎、WebUI 和预置模型：

| 镜像 | 内容 | 预估体积 | 适用 |
| --- | --- | --- | --- |
| `poxenstudio/pdf2epub:latest` | Docling + MinerU + CPU PyTorch + RapidOCR + ONNX Runtime + pdfcpu + WebUI + 预置模型 | 4~6GB | x86/arm 通用 |

要点：

**构建阶段**

| 阶段 | 内容 |
| --- | --- |
| base | `python:3.12-slim-bookworm` + 系统库 + pdfcpu + supervisor |
| web-builder | `node:20` 构建 `web/dist` |
| docling-venv | `requirements-docling.txt` + Docling 模型 |
| mineru-venv | `requirements-mineru.txt` + MinerU 模型 |
| production | 合并 venv、前端和 pdfcpu，非 root 运行 |

- 基础镜像 `python:3.12-slim-bookworm`，补 `libgl1`、`libglib2.0-0`、`fonts-noto-cjk`、`supervisor`（apt 安装，用于保活 Web 主进程）。
- pdfcpu 静态二进制装到 `/usr/local/bin/pdfcpu`，版本由 `PDFCPU_VERSION` 固定，构建时校验 sha256；国内构建可配 `PDFCPU_BASE_URL`。
- 多架构：`docker buildx build --platform linux/amd64,linux/arm64`，两个架构都要在 CI 里跑 smoke test。
- 前端在构建阶段用 Node 20 构建 `web/`，`dist/` 拷进镜像由 FastAPI 托管；运行时不依赖 Node。
- Docling 与 MinerU 分别装在独立 venv（`/opt/venv/docling`、`/opt/venv/mineru`），worker 按引擎选解释器，避免 torch、transformers 版本互相顶掉；构建末段各自跑一次 import smoke test。
- 模型在构建期预下载到 `/opt/models`，默认离线运行；开启自动下载时把 `HF_HUB_OFFLINE=0`，并按所选镜像设置 `HF_ENDPOINT`、`MINERU_MODEL_SOURCE` 或 Docling 的本地模型路径，推理阶段仍只读本地文件。
- 模型目录挂载到 `/models`，需要可写才能自动下载；只读挂载时只能使用预置模型。
- 卷：`/data/in` 只读输入，`/data/out` 输出，`/models` 模型。
- 运行用户默认 uid 1000，可用 `--user` 覆盖，避免 NAS 上写出的文件属主不对。
- 镜像标签：`org.opencontainers.image.vendor=PoxenStudio`、`org.opencontainers.image.title=MyBooks PDF2EPUB`、`org.opencontainers.image.url=https://mybooks.top`。
- 镜像默认命令是 `supervisord -c /etc/supervisord.conf -n`，由 supervisord 保活 `python -m ocr_to_epub serve --host 0.0.0.0 --port 8080 --data-dir /data/out`；`conf/supervisor/ocr_to_epub.conf` COPY 到 `/etc/supervisor/conf.d/`。暴露 8080；`HEALTHCHECK` 请求 `GET /api/health`。

### 组件矩阵

“预装”指代码和运行时在镜像里，“预置”指模型文件已经在 `/opt/models`。

| 组件 | 镜像 | 说明 |
| --- | --- | --- |
| Docling | 预装 | 默认引擎，含版面分析与 TableFormer |
| MinerU pipeline | 预装 | 中文质量优先，含 MinerU 依赖 |
| CPU PyTorch | 预装 | Docling 版面模型依赖，MinerU 也使用 |
| RapidOCR + ONNX Runtime | 预装 | Docling 的 OCR 后端 |
| OpenAI 兼容接口 | 预装客户端 | 只有 HTTP 客户端，需要环境变量和 `--allow-remote` |
| WebUI | 预装 | FastAPI 加静态前端，CLI 模式可以不用 |
| supervisord | 预装 | 保活 Web 主进程，参考 mybooks |
| pdfcpu | 预装 | 合并、拆分、压缩、加密、水印增删 |
| Docling 模型 | 预置 | 默认全部打包 |
| MinerU 模型 | 预置 | 默认全部打包 |
| epubcheck | 不含 | 待确认是否附带 |
| Node 与 npm | 构建期 | 运行时不依赖 |
| Playwright | 开发期 | 不进镜像 |
| PaddleOCR | 不含 | 备选方案，未纳入首版 |
| GPU / CUDA | 可选 | 默认 CPU，CUDA 版本单独构建 |

### 模型自动下载与镜像

**获取顺序**

1. `--model-dir` 已有模型且 manifest 校验通过，直接使用；
2. 模型缺失且 `OCR_AUTO_DOWNLOAD=1`，按镜像顺序下载；
3. 关闭自动下载且模型缺失，引擎标记不可用：CLI 退出码 3，WebUI 提交任务返回 400；自动下载开启时任务先准备模型，下载失败再把任务标记为 failed。

**可选镜像**

| 选项 | 来源 | 说明 |
| --- | --- | --- |
| `auto` | ModelScope → hf-mirror → Hugging Face | 默认，国内优先，失败自动降级 |
| `modelscope` | ModelScope | 国内直连；覆盖不到的模型降级到下一源 |
| `hf-mirror` | `https://hf-mirror.com` | 设置 `HF_ENDPOINT`，适合国内访问 |
| `huggingface` | `https://huggingface.co` | 官方源，需要能直连或有代理 |
| `custom` | `OCR_MODEL_MIRROR_URL` | 自建或企业镜像，必须 HTTPS |

**实现约束**

- 镜像内置 `manifest.json`：逻辑模型 ID、所属引擎、体积、文件列表与大小、各镜像对应的仓库 ID 或相对路径。下载完成后按 manifest 校验，通过才原子改名到正式目录。
- 预置模型在 `/opt/models`，运行时优先用 `/models`；启动时把 `/opt/models` 里缺少的模型软链到 `/models`，新下载的模型写入 `/models`。
- 下载先写 `models/.download/<id>/`，支持断点续传；失败清理临时目录，不动已有模型。
- 同一时间只允许一个模型下载任务，下载与转换互斥：下载中不启动转换，转换中不启动下载；队列仍可接收任务。
- 下载前检查磁盘空间，至少预留模型体积的 1.2 倍；空间不足返回 507。
- 只走 HTTPS，带连接超时、读取超时和指数退避重试；代理沿用 `HTTP_PROXY` / `HTTPS_PROXY`。
- manifest 记录模型来源与许可，系统状态页展示；镜像内 `NOTICE` 同步更新。
- 完全离线环境：`OCR_AUTO_DOWNLOAD=0`、`HF_HUB_OFFLINE=1`，只用挂载的 `/models`。

**已知限制**：ModelScope 不一定覆盖 Docling 和 MinerU 的全部模型，`auto` 会继续尝试 hf-mirror 和官方源；三个源都不可达时只能使用预置模型。

### Makefile 与构建

根目录提供 `Makefile`，构建方式与 MyBooks 保持一致，使用同一个 buildx builder `shukubuilder`。

| 目标 | 作用 |
| --- | --- |
| `make web` | `npm ci` + `npm run build`，产出 `web/dist` |
| `make docker` | 本机架构构建完整镜像 |
| `make build-multiarch` | amd64 + arm64 构建并推送 |
| `make push` | 推送本地已构建的镜像标签 |
| `make setup-multiarch` | 安装 binfmt，创建或复用 `shukubuilder` |
| `make serve` | 本地构建前端并启动 WebUI |
| `make clean` | 删除 `web/dist` |

关键命令：

```make
BUILDER := shukubuilder
VER := $(shell git branch --show-current | tr '/' '-')
IMAGE := poxenstudio/pdf2epub
PDFCPU_VERSION ?= v0.16.4
PDFCPU_BASE_URL ?=

docker buildx build --pull --platform=linux/amd64,linux/arm64 \
  --builder $(BUILDER) \
  --build-arg BUILD_COUNTRY=CN --build-arg GIT_VERSION=$(VER) \
  --build-arg PDFCPU_VERSION=$(PDFCPU_VERSION) \
  -f Dockerfile -t $(IMAGE):latest -t $(IMAGE):$(VER) \
  --target production --push .
```

约定：

- 标签固定 `latest` 和 `$(VER)`，不再区分 lite/full。
- 镜像内同时包含 Docling、MinerU、WebUI、pdfcpu 和预置模型。
- 首次多架构构建前执行 `make setup-multiarch`，本机单架构构建不需要。
- Dockerfile 内部完成前端构建，`make web` 只用于本地预览和独立产物，两个目标互不依赖。
- `PDFCPU_BASE_URL` 为空时用官方 release，设置后从自建镜像下载，仍校验 sha256。

WebUI 启动方式：

```bash
docker run -d --name pdf2epub \
  -p 8080:8080 \
  -v /volume1/books:/data/in:ro \
  -v /volume1/epub:/data/out \
  -v /volume1/models:/models \
  poxenstudio/pdf2epub:latest
```

浏览器打开 `http://<NAS地址>:8080`。默认无鉴权，只应在可信内网暴露。

CLI 用法不变，覆盖镜像命令即可：

```bash
docker run --rm \
  -v /volume1/books:/data/in:ro \
  -v /volume1/epub:/data/out \
  poxenstudio/pdf2epub:latest \
  /data/in/book.pdf -o /data/out/book.epub
```

远程模式不需要换镜像，镜像已经包含 HTTP 客户端：

```bash
docker run --rm --network host \
  -e OPENAI_BASE_URL=http://192.168.1.10:8000/v1 \
  -e OPENAI_API_KEY=sk-xxx \
  -v /volume1/books:/data/in:ro -v /volume1/epub:/data/out \
  poxenstudio/pdf2epub:latest \
  /data/in/book.pdf -o /data/out/book.epub --engine openai --allow-remote
```

注意：`--engine openai` 也会用 PyMuPDF 渲染和裁图，完整镜像已经覆盖，不需要单独的精简镜像。

## 13. 依赖与许可

| 依赖 | 用途 | 许可 |
| --- | --- | --- |
| Docling | 版面、阅读顺序、表格、图片 | MIT（代码），模型单独声明 |
| RapidOCR + ONNX Runtime | OCR | Apache-2.0 / MIT |
| PyTorch（CPU） | Docling 版面与 TableFormer；MinerU 也依赖 | BSD-3-Clause |
| MinerU | 中文版面增强 | MinerU Open Source License（Apache-2.0 基础上加商用阈值） |
| PyMuPDF | 渲染、文字层、图像提取 | AGPL-3.0，沿用主项目现有依赖 |
| EbookLib | EPUB 打包 | AGPL-3.0，沿用主项目现有依赖 |
| pdfcpu | 合并、拆分、压缩、加密、水印增删 | Apache-2.0 |
| DeepSeek OCR（可选） | 远程 OCR 或 GPU 版本 | MIT（模型单独声明） |
| markdown-it-py | Markdown 转 HTML | MIT |
| nh3 | 预览 HTML 白名单清洗 | MIT |
| FastAPI + uvicorn + python-multipart | WebUI 后端与文件上传 | MIT / BSD-3 / Apache-2.0 |
| Vue 3 + Vuetify + Vite | WebUI 前端，构建期使用 | MIT |
| Playwright | 浏览器冒烟测试，开发期使用 | Apache-2.0 |
| huggingface_hub | Hugging Face 与 hf-mirror 下载 | Apache-2.0 |
| modelscope | ModelScope 模型下载 | Apache-2.0 |
| psutil / xxhash | 内存探测 / 图片去重 | BSD-3 / BSD-2 |

PyMuPDF 和 EbookLib 的 AGPL 影响与主项目现状一致，不因为新增这个工具而变化。Docling 的版面模型和 TableFormer 权重许可以官方仓库为准，镜像内附 `NOTICE` 汇总各模型来源与许可。MinerU 的许可有月活和营收阈值，个人和中小规模自用不受影响。

首次接入前要确认一件事：`docling-parse` 在 arm64 上是否有现成 wheel。没有的话需要 Rust 工具链在构建期编译，镜像构建时间会明显变长。

## 14. 性能与资源预期

以下数字是量级参考，实际取决于扫描质量、CPU 和页面密度：

| 引擎 | x86_64（N100 级） | arm64（4 核） | 内存峰值 |
| --- | --- | --- | --- |
| Docling + RapidOCR | 2~5 秒/页 | 4~10 秒/页 | 2~3GB |
| MinerU pipeline | 5~12 秒/页 | 10~20 秒/页 | 3~4GB |
| OpenAI 远程（并发 2~4） | 2~5 秒/页 | 同左 | < 500MB |

一本 300 页的书，x86 上 Docling 大约十几分钟到半小时；ARM 上翻倍。所以断点续跑是必需品，不是可选项。远程模式下主要成本是 API 调用，按页计费，一本 300 页的书要提前让用户知道大概花费。

磁盘：每页 PNG 约 1~3MB，300 页的 workdir 在 1GB 以内；转换结束后默认删除，`--keep-workdir` 才保留。

WebUI 只增加约 100~150MB 常驻内存；转换串行执行，单本耗时与 CLI 一致。上传、预览和日志轮询的额外开销可以忽略。任务产物默认保留 7 天，磁盘占用按任务累加，清理规则见 10.8。

模型下载耗时取决于带宽和镜像，体积以 manifest 为准。下载与转换互斥。

PDF 工具多数是秒级操作；压缩和超大文件合并随页数、图片量增长，单任务设 300 秒上限。

## 15. 错误处理与可观测性

- 日志：页级进度，格式 `[12/320] page=12 engine=docling 3.2s tables=1 images=2`；失败页单独打一行警告，带异常摘要。
- 单页失败重试 1 次，仍失败记入 `failed_pages`，不影响后续页。
- 连续失败超过 10 页直接中止，避免整本白跑。
- 中断：`SIGINT` 保存当前进度，退出码 130，`--resume` 可从已完成页继续。
- workdir 用 run-key（输入 xxhash + 引擎版本与参数）做目录名，输入或参数变化自动新建，不会误用旧结果。
- WebUI 任务日志写入 `jobs/<id>/app.log`，进度事件写 `events.jsonl`；API 访问日志带 `job_id`。

**服务日志（文件与轮转）**

- 进程级日志写文件，目录 `data-dir/logs/`：`server.log`（Web 主进程）、`worker.log`（转换子进程）、`tool-worker.log`（工具子进程）。
- 用 Python `RotatingFileHandler`：单文件上限 5MB，保留 7 个历史文件（`server.log.1` ~ `server.log.7`），超出覆盖最旧一个，即“7×5MB”轮转。
- 控制台 stdout/stderr 同时输出，supervisord `redirect_stderr=true` 汇入容器日志；文件与控制台双写，不二选一。
- 任务级日志 `jobs/<id>/app.log` 不参与 5MB 轮转，随任务删除清理。
- 日志目录属于 `data-dir`，随 `/data/out` 挂载持久化；只读挂载时退回 stdout，并打一行告警。
- API Key、加密密码不落日志（见 10.9）。

**supervisord 保活**

- 容器 PID 1 用 supervisord，参考 mybooks：只保活 Web 主进程 `python -m ocr_to_epub serve --host 0.0.0.0 --port 8080 --data-dir /data/out`，`autorestart=true`，崩溃自动拉起。
- 转换 worker 和工具 worker 是 service 层的子进程，由 service 自己管理，不进 supervisord，避免双重管理导致状态错乱。
- 配置放 `conf/supervisor/ocr_to_epub.conf`，构建期 COPY 到 `/etc/supervisor/conf.d/`；容器 CMD 改为 `supervisord -c /etc/supervisord.conf -n`。
- 退出码 130（SIGINT）由主进程正常转发；supervisord 收到 SIGTERM 时先停 Web 进程，worker 随主进程退出。

- 报告 `output.report.json`：

```json
{
  "input": "book.pdf",
  "engine": "docling",
  "pages": 320,
  "ok_pages": 318,
  "failed_pages": [12, 47],
  "chars": 182340,
  "headings": 24,
  "tables": 11,
  "images": 36,
  "elapsed_sec": 1264,
  "per_page": [{"page": 1, "engine": "docling", "sec": 3.2, "chars": 610, "tables": 0, "images": 1, "status": "ok"}]
}
```

- 控制台最后打印摘要：总页数、失败页、字符数、表格数、图片数、总耗时。

## 16. 测试与验收

**单元测试**

- 页眉页脚剔除：构造重复首尾行，断言被删除且正文不受影响。
- 段落合并：中英混排、英文断词、句末标点三种场景。
- 章节切分：heading 标签、正则命中、兜底固定页数三条路径。
- 元数据提取：Info/XMP 有值时正确填充，缺失时留空，书名空值用文件名兜底。
- 日志轮转：写入超过 5MB 触发轮转，保留 7 个历史文件，最旧一个被覆盖；轮转后继续写入新文件。
- 模型下载：manifest 校验、镜像按顺序回退、断点续传、失败不覆盖已有模型。
- PDF 工具：合并、拆分、加密解密、水印增删、注记/图层删除、区域擦除，详见 18.8。
- Markdown 转 EPUB：生成后重新读取，断言章数、表格数、图片数。

**集成样本**

| 样本 | 关注点 |
| --- | --- |
| 纯中文扫描书 | 正文召回、段落顺序、页眉页脚 |
| 中英混排书 | 断词、空格、标点 |
| 含表格和插图的书 | 表格转 HTML、图片提取与去重 |
| 已有文字层的 PDF | 文字层质量判定，脏文字层触发 OCR，干净文字层直接抽取 |

**PDF 工具样本**

| 样本 | 关注点 |
| --- | --- |
| 多文件合并 | 页数求和、顺序 |
| 加密 PDF | 无密码拒绝、正确密码解密 |
| 文本水印 PDF | 关键词、图层、区域三种模式 |
| 图片水印 PDF | 区域擦除、重复图片块 |
| 扫描件水印 | 区域擦除、色块、不破坏正文 |

**WebUI 测试**

- API 集成：创建、列表、取消、重试、删除、下载、非法状态流转、队列满、超大文件。
- UI 入口覆盖：新建任务、列表筛选、详情四个页签、取消、重试失败页、下载、删除、系统刷新、远程测试、日志暂停，每个入口至少一条用例。
- 浏览器冒烟：Playwright 跑一次“上传样本 → 等转换 → 预览 → 下载”，断言 EPUB 存在。
- 异常场景：引擎不可用、远程未配置、子进程崩溃、服务重启后的任务状态、磁盘空间不足提示。
- 模型下载：启动、取消、空间不足、下载中提交转换返回 409、离线模式提示。
- PDF 工具：工具卡片、参数表单、分析、候选勾选、预览、下载、取消、重试、删除。

**验收标准**

- 抽取字符数不低于人工转录基线的 90%。
- 表格数量与人工标注一致（跨页表格单独记录，不计入基线），插图数量不低于标注值。
- 章节顺序正确，nav 可跳转。
- 输出 EPUB 能重新读取，主流阅读器可打开。
- 峰值内存 < 4GB，单本 300 页不中断。
- WebUI 所有功能入口都有用例覆盖并通过；上传到下载全流程在 Chromium 跑通。
- amd64 和 arm64 镜像都能构建并完成一次完整转换。
- PDF 工具输出能重新打开；合并页数等于输入之和，顺序一致；加密/解密往返页数不变。
- 去水印在标注区域内命中目标，非目标页不变；原始文件 xxhash 不变；未勾选授权时服务端拒绝。
- 超过 5000 页或 300 秒的工具任务按失败处理，服务不崩溃。
- 服务日志落在 `data-dir/logs/`，超过 5MB 轮转、保留 7 个历史文件；容器内 supervisord 杀掉 Web 进程后能自动拉起，`docker logs` 可看到重启记录。

### 16.1 设计与验收映射

| 编号 | 设计点 | 设计落点 | 验证方式 |
| --- | --- | --- | --- |
| DS-1 | PDF 转 EPUB 主流程 | 3、5 | 三本集成样本 |
| DS-2 | 文字层检测与引擎自动选择 | 4、6 | 单元测试与文字层样本 |
| DS-3 | 文本后处理与章节切分 | 7 | 单元测试 |
| DS-4 | EPUB 组装与自检 | 8 | 重读 EPUB 断言 |
| DS-5 | CLI 与退出码 | 9 | CLI 用例 |
| DS-6 | WebUI 任务流 | 10.2–10.11 | Playwright 与 API 测试 |
| DS-7 | 模型自动下载与镜像回退 | 12 | 下载单元测试与离线用例 |
| DS-8 | PDF 工具集 | 18.1、18.2 | 工具样本与 API 测试 |
| DS-9 | 去水印候选与擦除 | 18.3 | 文本、图片、扫描件样本 |
| DS-10 | 安全与权限边界 | 10.9、18.3 | 未授权、路径穿越、密码用例 |
| DS-11 | 可观测性与错误处理 | 10.10、15 | 日志与失败注入 |
| DS-12 | 构建与发布 | 12、17 | `make web`、buildx、双架构 smoke |
| DS-13 | 系统设置：默认引擎与远程接口配置 | 4、9、10.3、10.6、10.8 | 设置 API 单测、连通性测试、配置优先级用例 |
| DS-14 | 服务日志与进程保活 | 10.10、12、15 | 日志轮转单测、supervisord 重启 smoke |

**回归**

每次改动后跑同一组样本，把 `report.json` 存档对比，字符数、表格数、图片数出现明显波动要排查。样本文件不入库，测试时通过目录挂载。

## 17. 里程碑

| 阶段 | 内容 | 完成标准 |
| --- | --- | --- |
| M1 | CLI 骨架、PDF 检测与渲染、Docling 引擎、Markdown 中间产物 | 单本能跑出 content.md 和 assets |
| M2 | 后处理、EPUB 组装、报告、断点续跑 | 单本能产出可读 EPUB |
| M3 | WebUI：service 任务化、FastAPI、任务列表/新建/详情/系统设置、日志落盘与轮转 | 浏览器完成上传到下载全流程；系统设置可改默认引擎和远程接口 |
| M4 | 引擎补全：OpenAI 远程引擎、MinerU、降级链、隐私开关、DeepSeek OCR 对比 | 断网无本地模型时仍能转换；中文样本达到验收线 |
| M5 | PDF 工具集：pdfcpu、水印增删、工具页 | 合并/拆分/加密/水印增删跑通 |
| M6 | Makefile、多架构构建、supervisord 保活、样本验收、文档 | 两个架构构建和转换全部通过；Web 进程崩溃自动拉起 |

每个里程碑先在本地跑通样本，再进入下一阶段。

## 18. PDF 工具集（pdfcpu + PyMuPDF）

定位：在同一镜像、同一 WebUI 里提供常用 PDF 操作，不另起 Java 服务。结构操作用 pdfcpu，预览、注记/图层清理和区域擦除用 PyMuPDF。

```mermaid
flowchart LR
    A[上传 PDF] --> B[工具任务]
    B --> C{工具类型}
    C -->|合并/拆分/压缩/加密/水印| D[pdfcpu]
    C -->|预览/注记/图层/擦除| E[PyMuPDF]
    D --> F[输出 PDF]
    E --> F
```

### 18.1 工具清单

| 工具 | 实现 | 说明 |
| --- | --- | --- |
| 合并 | pdfcpu | 多文件，按上传顺序 |
| 拆分/抽取页 | pdfcpu | 页码语法 `1-3,5` |
| 旋转 | pdfcpu | 按页或全部 |
| 压缩/优化 | pdfcpu | 可选图片重采样 |
| 加密/解密 | pdfcpu | 密码只在内存中使用，不写日志 |
| 加水印 | pdfcpu | 文本或图片，支持位置、透明度、旋转、页范围 |
| 去水印 | pdfcpu + PyMuPDF | 尽力而为，见 18.3 |
| 页码/印章 | pdfcpu | 文本模板、位置 |
| 元数据 | PyMuPDF | 标题、作者、出版社、日期、简介 |
| 图片/文本提取 | PyMuPDF | 按页导出 |
| PDF 信息/校验 | pdfcpu | 页数、版本、加密状态 |
| PDF 转图片 | PyMuPDF | PNG/JPEG，DPI 可配 |
| 图片转 PDF | PyMuPDF | 多图合并 |

首版不做：Office/HTML 互转、PDF 正文编辑、表单填写、电子签名、扫描件 AI 修复。需要这些能力时再评估 Stirling-PDF 侧车。

### 18.2 任务与资源

- 工具任务走独立队列，默认并发 1，与转换任务共用全局 CPU 信号量，避免同时跑重任务。
- 工具队列上限 3，超出返回 409；全局重任务信号量只有 1 个，转换和工具按 FIFO 取信号，避免饿死。
- 输入、输出和分析结果都放在 `tools/<task-id>/`，原始文件不改，输出另存。
- 限制：单文件 500MB、单会话最多 10 个文件或合计 500MB、5000 页、单任务 300 秒；超时终止子进程并保留日志。
- 加密 PDF 必须提供密码；密码只放在请求内存和子进程环境，不落盘、不进日志。
- 工具任务状态沿用 `queued/running/succeeded/failed/canceled`，终态默认保留 7 天。
- 上传后先跑 `pdfcpu validate` 或 PyMuPDF 打开检查，失败直接拒绝，避免把坏文件送进工具。
- 输出写盘后重新打开并通过 `pdfcpu validate`；失败删除输出并标记 `failed`。

### 18.3 去水印（尽力而为）

分析阶段返回候选，用户在预览里勾选后再执行，不直接自动删。

| 候选类型 | 识别方式 | 处理 |
| --- | --- | --- |
| 注记/印章 | PyMuPDF `page.annots()` | 删除注解 |
| 可选内容图层 | PyMuPDF `get_ocgs()` | 删除选中的 OCG |
| pdfcpu 水印层 | `pdfcpu watermark remove` | 先跑一遍，能识别的直接去掉 |
| 文本水印 | 用户关键词，或跨页重复短行 | `add_redact_annot` + `apply_redactions`，填充色取邻近背景 |
| 区域水印 | 用户在页面上框选 | 区域 redaction，填背景色 |
| 图片水印 | 用户框选，或识别跨页重复图片块 | 区域 redaction，不做图像修复 |

约束：

- 扫描件、已经拍平的水印只能区域擦除，可能出现色块；不做 AI 修补，不承诺完全无痕。
- 文字或图片水印叠在正文上时，擦除可能带走下层内容；必须先在预览里确认。
- 输出前要求勾选“我有权处理此文档”，操作写入 `tools/<id>/app.log`。
- 原始文件始终保留，输出是新文件；失败可回退。
- 第三方水印、版权水印不在支持承诺内。

### 18.4 WebUI

- 首页工作台是主入口：先上传，再显示工具卡片；`/tools` 只做目录发现，点击工具回到工作台并预选。
- 工作区显示文件摘要、工具切换、参数表单、进度和结果下载；参数由后端 schema 驱动，前端不硬编码。
- 去水印向导：上传 → 分析 → 候选列表与原图叠加预览 → 勾选、加关键词或框选 → 执行 → 前后对比与下载。
- 加水印提供实时预览，至少显示位置、透明度、旋转和页范围。
- 工具任务与转换任务分开列表，避免把短任务混进长任务队列。

### 18.5 API

工具任务使用 10.6 的 `/api/uploads` 会话；`POST /api/tools/{tool}` 接受 `upload_id`，也兼容直接 multipart 上传。

| 方法 | 路径 | 说明 | 主要错误 |
| --- | --- | --- | --- |
| GET | `/api/tools` | 工具清单和参数 schema | — |
| GET | `/api/tools/tasks` | 工具任务列表，参数 `status`、`page`、`page_size` | — |
| POST | `/api/tools/{tool}` | 用 `upload_id` 或 multipart 输入加参数，创建工具任务 | 400、409 全局忙、413、415、507 空间不足 |
| GET | `/api/tools/tasks/{id}` | 任务状态与结果 | 404 |
| POST | `/api/tools/tasks/{id}/cancel` | 取消 | 404、409 |
| POST | `/api/tools/tasks/{id}/retry` | 用相同输入和参数创建新任务 | 404、409 非失败态 |
| DELETE | `/api/tools/tasks/{id}` | 删除终态任务与产物 | 404、409 仍在运行 |
| GET | `/api/tools/tasks/{id}/download` | 下载结果 | 404、409 |
| POST | `/api/tools/watermark/analyze` | 创建水印分析任务，候选写入 `analysis.json` | 400、413 |
| POST | `/api/tools/watermark/remove` | 按候选、关键词或区域创建去水印任务，必须带 `confirm_authorized=true` | 400、409、422 |

工具任务对象：

```json
{
  "schema_version": 1,
  "id": "20261207160000-b2c3d4",
  "tool": "watermark-remove",
  "status": "running",
  "input": {"files": [{"name": "book.pdf", "size": 48213012, "pages": 320}]},
  "options": {"pages": "1-3", "mode": "region", "rects": [[100, 100, 400, 200]], "confirm_authorized": true},
  "progress": {"percent": 40},
  "result": {"file": "output.pdf", "size": 48100000},
  "error": null,
  "created_at": "2026-12-07T16:00:00+08:00",
  "started_at": "2026-12-07T16:00:01+08:00",
  "finished_at": null
}
```

工具参数由后端 schema 描述，前端按 schema 渲染，不硬编码字段。每个工具声明字段名、类型、是否必填、默认值和取值范围；未知字段返回 400。去水印的 `confirm_authorized` 必填，缺失或为 false 返回 422。

```json
{
  "tool": "watermark-remove",
  "fields": [
    {"name": "mode", "type": "enum", "values": ["auto", "layer", "keyword", "region"], "default": "auto"},
    {"name": "pages", "type": "page_range", "default": "all"},
    {"name": "keywords", "type": "string[]", "required": false},
    {"name": "rects", "type": "rect[]", "required": false},
    {"name": "confirm_authorized", "type": "bool", "required": true}
  ]
}
```

分析结果放在任务详情的 `analysis` 字段，同时写入 `analysis.json`。

### 18.6 CLI

```bash
python -m ocr_to_epub tools list
python -m ocr_to_epub tools run merge -i a.pdf -i b.pdf -o merged.pdf
python -m ocr_to_epub tools run watermark-add -i in.pdf -o out.pdf --text DRAFT
python -m ocr_to_epub tools run watermark-remove -i in.pdf -o out.pdf --mode region --pages 1-3 --rect 100,100,400,200
```

### 18.7 构建与依赖

- 镜像内下载 pdfcpu 静态二进制到 `/usr/local/bin/pdfcpu`，版本由 `PDFCPU_VERSION` 固定，构建时校验 sha256；国内构建可配 `PDFCPU_BASE_URL`。
- PyMuPDF 已在依赖里，不新增运行时；pdfcpu 约 20MB，对镜像体积影响很小。
- 许可：pdfcpu Apache-2.0，PyMuPDF AGPL-3.0（与现有主项目一致）。

### 18.8 测试

- 合并：输出页数等于各输入页数之和，页序与输入顺序一致。
- 拆分：各输出文件页数与指定页码范围一致。
- 加解密：无密码或错密码拒绝；正确密码解密后页数不变。
- 加水印：选中页可见，未选中页不变；pdfcpu 加的水印可由 `watermark remove` 去掉。
- 关键词和区域擦除：目标区域文本或图片不再命中，非目标页内容不变。
- 旋转、压缩、元数据、图片/文本提取：页数、方向、元数据字段和导出文件数量符合参数；压缩后文件仍能打开。
- 注记、OCG 图层删除。
- 加密 PDF 无密码/错密码、超大页数、超时、取消。
- 去水印未勾选授权时服务端拒绝；操作日志存在。
- 原始文件执行前后 xxhash 一致；输出重新打开并通过 `pdfcpu validate`，损坏输出视为失败。
- WebUI 入口覆盖：工具卡片、每个工具表单、分析、预览、下载、取消、重试、删除。

## 19. 风险与待验证项

| 风险 | 影响 | 应对 |
| --- | --- | --- |
| `docling-parse` 缺 arm64 wheel | 镜像构建失败 | M1 先在 arm64 上验证，必要时构建期编译 Rust |
| Docling 中文版面弱 | 章节和阅读顺序出错 | 样本对比 Docling、MinerU，必要时评估 PaddleOCR / PP-StructureV3；验收后再定默认引擎 |
| 模型无法离线获取 | NAS 上首次运行失败 | 构建期预下载，ModelScope 源，`/models` 可挂载 |
| 扫描件外传 | 隐私问题 | 默认关闭，必须显式 `--allow-remote`，日志提示 |
| 跨页表格 | EPUB 中表格被拆开 | 首版不合并跨页表，报告标记，后续再优化 |
| 超宽表格 | 小屏阅读器显示差 | 横向滚动容器 + 换行兜底 |
| 竖排、双栏书 | 阅读顺序错乱 | 首版不支持，文档中写明 |
| 长书耗时 | ARM 上一本书耗时较长 | 断点续跑、页范围参数、后续可选 GPU |
| 表格坐标丢失 | 图片裁错位置 | 无 bbox 时用整页图兜底并标记 |
| PDF 元数据缺失或不可靠 | 书名、作者等为空或误填 | 只读 Info/XMP，不猜内容；界面可覆盖；空值保持为空 |
| 国内镜像覆盖不全 | 部分模型在 ModelScope 缺失 | `auto` 依次回退 hf-mirror、官方源，界面显示实际来源和失败原因 |
| 模型下载中断或校验失败 | 首次使用失败或模型损坏 | 断点续传、临时目录、manifest 校验；失败不覆盖已有模型 |
| `/models` 只读 | 无法自动下载 | 启动时检测可写性，提示改为可写挂载或改用预置模型 |
| 模型来源可信性 | 下载到被替换的文件 | 只走 HTTPS 和内置镜像，按 manifest 校验文件列表与大小，记录来源与许可 |
| pdfcpu 二进制来源 | 下载到被替换的二进制 | 固定版本、只走 HTTPS、校验 sha256，可配自建镜像 |
| 去水印损伤正文 | 擦除区域带走下层文字或图像 | 预览确认、原文件保留、输出校验 |
| 工具输出损坏 | 下载到坏文件 | 写盘后重新打开并 `pdfcpu validate`，失败删除 |
| 工具接口误用 | 内网无鉴权被调用 | 与 WebUI 同一部署边界，默认只监听本机，反向代理加认证 |
| 镜像体积 | NAS 拉取慢 | 单镜像约 4~6GB，模型层放最后并利用构建缓存；后续需要再拆轻量镜像 |
| WebUI 无鉴权 | 误暴露后任何人都能上传或删除任务 | 默认只监听 `127.0.0.1`，容器端口由部署者控制，文档写明反向代理加认证 |
| 单 worker 排队 | 多任务时等待时间长 | 队列上限 3，界面显示排队位置；批量并发后续再做 |
| 转换子进程 OOM | 单任务失败 | 子进程隔离，Web 服务不退出，任务标失败后可重试 |
| 任务产物占盘 | NAS 空间被中间稿占满 | 默认 7 天清理，系统状态页显示可用空间 |
| 前端令牌冲突 | 视觉与规范不一致 | 固定 10.5 的映射表；暗色令牌待确认 |
| 引擎依赖冲突 | 镜像装不上或运行时报错 | Docling 与 MinerU 分 venv，构建期各自 import smoke test |
| 去水印不可靠 | 任意水印无法完全去除 | 只承诺尽力而为；候选先预览；原始文件保留；扫描件仅区域擦除 |
| 去水印合规 | 版权或隐私风险 | 仅限有权处理的文档，勾选确认，操作写日志 |
| PDF bomb 或超大文件 | 内存、磁盘被打满 | 大小和页数限制、子进程超时、输出目录隔离 |
| pdfcpu 功能缺口 | 某些 PDF 处理失败 | PyMuPDF 兜底；失败保留日志；不支持的格式明确报错 |
| 工具与转换抢资源 | 转换变慢或 OOM | 工具并发 1，与转换共用全局 CPU 信号量 |
| 加密 PDF 密码泄漏 | 密码进入日志或磁盘 | 密码只在内存和子进程环境，不落盘、不进日志 |
| DeepSeek OCR 本地 GPU 门槛 | CPU/NAS 跑不了 | 只做远程候选；本地 GPU 单独 profile，不进默认镜像 |
| DeepSeek OCR API 时限 | 大文件可能 180 秒超时 | 按 200 页分段上传，失败重试，记录未完成页 |
| VLM OCR 结构波动 | 表格、公式输出不稳定 | 样本对比后再接入；保留 Docling/MinerU 兜底 |

待确认项：

1. 远程接口的具体服务商和模型，影响提示词和 bbox 返回能力。
2. 是否需要在镜像里附带 `epubcheck`（需要 JRE，体积增加约 200MB）。
3. 样本 PDF 的来源和授权，用于集成测试。
4. 暗色模式：DESIGN.md 未定义暗色令牌，当前按首版不启用处理；如需暗色，先补设计规范再排期。
5. WebUI 是否需要随镜像提供反向代理与 HTTPS 示例，还是只在文档里说明。
6. 是否有自建模型镜像；当前内置 ModelScope、hf-mirror、Hugging Face 三个源。
7. pdfcpu 固定版本与升级策略；当前按 `v0.16.4` 设计。
8. 去水印是否需要记录操作者标识；当前单用户无鉴权，只记录时间和动作。
