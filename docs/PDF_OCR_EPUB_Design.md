# PDF OCR 转 EPUB 工具设计

> 位置：`tools/pdf/ocr_to_epub`
> 形态：独立 Docker 镜像，CLI 调用
> 状态：设计评审中

## 1. 背景与目标

MyBooks 现有的 `tools/pdf` 只处理已有文字层的 PDF：压缩、渲染、图像后处理。扫描件整页是图，没有文字层，既不能搜索也不能重排。这个工具补上这一段：把扫描 PDF 转成可读、可搜索的 EPUB。

目标：

- 输入扫描 PDF，输出 EPUB3，正文可选中、目录可跳转。
- 保留表格和插图，表格转成 HTML 表格，插图按阅读顺序嵌入。
- 不还原原页版面，不做固定版式。
- 中英混排为主。
- 同一套代码在 x86_64 和 arm64 上都能跑，按机器能力选引擎。
- 本地算力不足或识别失败时，可以切到远程 OpenAI 兼容视觉接口。

验收基线是三本真实样本：纯中文扫描、中英混排、含表格和插图各一本。转换后正文可读、章节顺序正确、表格和插图不丢、内存峰值可控。

## 2. 范围与非目标

**做**

- 检测页面是否已有文字层，有文字层的页直接抽取，只对图像页做 OCR。
- 页面渲染、灰度/去噪/去斜预处理。
- 三个识别引擎：Docling、MinerU、OpenAI 兼容接口。
- 阅读顺序整理、页眉页脚和页码剔除、段落合并。
- 标题识别与章节切分，生成 EPUB 的 nav 和 ncx。
- 表格转 HTML table，插图提取并打包进 `OEBPS/images`。
- 页级报告、失败页清单、断点续跑。

**不做**

- 固定版式、绝对定位、原页图 facsimile 三种输出。
- 公式转 MathML，公式按普通文本保留。
- 手写体、竖排古籍、双栏学术排版的专门优化，首版按已知限制处理。
- PDF 文字层回写、加密 PDF 破解、Web UI、与主服务的集成。
- 新的图像增强算法，直接复用现有 [pdf_image_processor.py](file:///Volumes/data/projects/reader/mybooks/tools/pdf/pdf_image_processor.py) 的能力。

## 3. 总体架构

```mermaid
flowchart TD
    A[输入 PDF] --> B[文字层检测]
    B -->|有文字层| C[PyMuPDF 直接抽取]
    B -->|无或部分| D[页面渲染 250dpi]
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

| 模块 | 职责 | 关键点 |
| --- | --- | --- |
| `loader` | 打开 PDF、判断文字层、规划需要 OCR 的页 | 混合页按文字量判断 |
| `render` | 页面渲染成图 | PyMuPDF，DPI 可配 |
| `preprocess` | 灰度、去噪、去斜 | 复用现有图像处理 |
| `engines` | 三个引擎的统一适配 | 输出同一套 Markdown 契约 |
| `postprocess` | 页眉页脚剔除、段落合并、章节切分 | 只依赖 Markdown，不依赖引擎 |
| `epub` | 组装 EPUB3 | EbookLib |
| `report` | 页级统计与失败清单 | JSON + 控制台摘要 |

## 4. 引擎分层与自动选择

启动时探测以下信息，决定默认引擎：

| 探测项 | 来源 | 用途 |
| --- | --- | --- |
| CPU 架构 | `platform.machine()` | 排除不可用引擎 |
| 内存总量 | `psutil.virtual_memory()` | 限制并发、决定是否降采样 |
| GPU | `/dev/nvidia*` 或 `torch.cuda.is_available()` | 有 GPU 走加速 |
| 模型目录 | `OCR_MODEL_DIR` 下的文件检查 | 离线可用性 |
| API 配置 | `OPENAI_BASE_URL` + `OPENAI_API_KEY` | 远程兜底是否可用 |
| 文字层比例 | 抽样前 10 页 | 全有文字层时直接跳过 OCR |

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

显式 `--engine docling` 时不自动切换，避免同一本书混用引擎导致风格不一致。`openai` 默认不启用，必须同时给 `--allow-remote`，扫描件外传要在日志里写明。

## 5. 引擎适配层

三个引擎统一输出：

```text
workdir/<input-hash>/
├── pages/0001.png
├── assets/img_0001_01.png
├── pages/0001.md          # 单页 Markdown，首行注释 <!-- page: 1 -->
├── pages.jsonl            # 每页: 引擎、耗时、标题数、表格数、图片数、状态
└── content.md             # 合并后的中间稿
```

约定：

- 标题用 `#` / `##`，层级由引擎的 heading 标签映射。
- 表格用 HTML `<table>`，保留 `colspan` / `rowspan`。
- 图片用 `![](assets/xxx.png)` 相对路径，按阅读顺序出现。
- 每页带 `<!-- page: N -->` 标记，供后处理定位页码。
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
- 提示词固定三件事：按阅读顺序输出正文、表格用 HTML table、图片只给占位和 bbox。
- 默认 150dpi，并发 2~4，超时 120s，重试 2 次并指数退避。
- 需要在本地按 bbox 裁剪插图，模型不返回 bbox 时用整页图兜底。

## 6. 图像处理与资源管理

- 渲染：PyMuPDF，默认 250dpi；远程引擎 150dpi；`--dpi` 可覆盖。灰度渲染在水印、彩色插图场景会丢信息，默认保持 RGB。
- 预处理：灰度、去噪、二值化、去斜。二值化默认关闭，版面模型在二值图上会丢细线；只在识别质量差时手动开。
- 混合页：先抽文字层，单页文字少于 50 字符才整页 OCR，避免同一段文字出现两遍。
- 插图提取优先级：
  1. 引擎给出的图片块 bbox，用原图裁剪；
  2. 纯图页直接取 PDF 内嵌图像 XObject；
  3. 都拿不到时用整页图兜底，并在报告里标记。
- 去重：相邻页同尺寸且 `xxhash` 相同的图片只保留一份。
- 尺寸：长边超过 1600px 等比缩小；线条图存 PNG，照片存 JPEG q85。
- 临时文件：`workdir` 默认放系统临时目录，`--keep-workdir` 保留，用于排障和断点续跑。

## 7. 文本后处理

- 页眉页脚：优先用版面模型的 `page_header` / `page_footer` 标签；没有标签时按规则兜底——页面上下 8% 区域内、在至少一半页面重复出现的短行视为页眉页脚，直接删除。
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
- 元数据：标题默认取文件名，作者可空，语言默认 `zh`，identifier 用 uuid4，封面取首页图或 `--cover` 指定。
- 表格：HTML table 原样嵌入；GFM 表格统一转成 HTML；宽表加横向滚动容器，阅读器不支持时退化为换行。
- 图片：按章节引用顺序重命名，只打包被引用到的图片，避免 EPUB 膨胀。
- 样式：一份最小 CSS，只处理图片自适应、表格边框、章节分页。
- 自检：EbookLib 写盘后重新 `read_epub` 读一遍，失败则保留 workdir 并返回退出码 5。

## 9. CLI 与配置

```bash
python -m ocr_to_epub input.pdf -o output.epub
python -m ocr_to_epub input.pdf -o output.epub --engine mineru --lang ch
python -m ocr_to_epub input.pdf -o output.epub --engine openai --allow-remote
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
| `--title` / `--author` / `--cover` | 空 | EPUB 元数据 |
| `--jobs` | 1 | 远程引擎可开到 2~4，本地引擎固定 1 |
| `--model-dir` | `/models` | 模型根目录 |
| `--workdir` | 临时目录 | 中间产物位置 |
| `--keep-workdir` | 关 | 保留中间产物 |
| `--resume` | 开 | workdir 存在且输入未变时复用已完成页 |
| `--report` | `output.report.json` | 质检报告路径 |
| `--max-pages` | 0 | 只处理前 N 页，调试用 |
| `--no-images` / `--no-tables` | 关 | 排障用，关闭对应内容 |
| `--chapter-split` | `auto` | `auto` / `heading` / `regex` / `fixed` |
| `--fixed-chapter-pages` | 20 | `fixed` 模式的每章页数 |
| `--page-header-footer` | `auto` | `auto` / `strip` / `keep` |
| `--log-level` | `INFO` | 日志级别 |

环境变量：`OPENAI_BASE_URL`、`OPENAI_API_KEY`、`OPENAI_MODEL`、`OCR_ENGINE`、`OCR_MODEL_DIR`、`DOCLING_ARTIFACTS_PATH`、`MINERU_MODEL_SOURCE`、`HF_HUB_OFFLINE`。

退出码：

| 码 | 含义 |
| --- | --- |
| 0 | 成功 |
| 2 | 参数错误 |
| 3 | 没有可用引擎 |
| 4 | 全部页面失败 |
| 5 | EPUB 写出或自检失败 |
| 6 | 部分页面失败，但已产出 EPUB |
| 130 | 用户中断 |

## 10. 代码目录结构

```text
tools/pdf/ocr_to_epub/
├── Dockerfile
├── build.sh                  # buildx 多架构构建与推送
├── requirements-lite.txt
├── requirements-full.txt
├── pyproject.toml
├── ocr_to_epub/
│   ├── __init__.py
│   ├── __main__.py
│   ├── cli.py                # 参数解析与流程编排
│   ├── config.py             # 环境变量与默认值
│   ├── detect.py             # 硬件与引擎探测
│   ├── errors.py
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
│   ├── workdir.py            # 断点续跑与中间产物
│   └── report.py
└── tests/
    ├── unit/
    └── samples/              # 样本不放仓库，测试时挂载
```

## 11. 镜像与模型分发

两个镜像，共用 Dockerfile，用构建参数区分：

| 镜像 | 内容 | 预估体积 | 适用 |
| --- | --- | --- | --- |
| `mybooks/pdf-ocr:lite` | Docling + RapidOCR + ONNX Runtime | 1.2~1.5GB | 默认，x86/arm 通用 |
| `mybooks/pdf-ocr:full` | lite + MinerU + PyTorch | 4~5GB | 中文质量优先 |

要点：

- 基础镜像 `python:3.12-slim-bookworm`，补 `libgl1`、`libglib2.0-0`、`fonts-noto-cjk`。
- 多架构：`docker buildx build --platform linux/amd64,linux/arm64`，两个架构都要在 CI 里跑 smoke test。
- 模型在构建期预下载到 `/opt/models`，运行时不联网：Docling 用 `DOCLING_ARTIFACTS_PATH`，MinerU 用 `MINERU_MODEL_SOURCE=modelscope`，并设置 `HF_HUB_OFFLINE=1`。
- 模型目录挂载到 `/models`，允许用户替换或增量更新。
- 卷：`/data/in` 只读输入，`/data/out` 输出，`/models` 模型。
- 运行用户默认 uid 1000，可用 `--user` 覆盖，避免 NAS 上写出的文件属主不对。

```bash
docker run --rm \
  -v /volume1/books:/data/in:ro \
  -v /volume1/epub:/data/out \
  mybooks/pdf-ocr:lite \
  /data/in/book.pdf -o /data/out/book.epub
```

远程模式不需要换镜像，lite 已包含 HTTP 客户端：

```bash
docker run --rm --network host \
  -e OPENAI_BASE_URL=http://192.168.1.10:8000/v1 \
  -e OPENAI_API_KEY=sk-xxx \
  -v /volume1/books:/data/in:ro -v /volume1/epub:/data/out \
  mybooks/pdf-ocr:lite \
  /data/in/book.pdf -o /data/out/book.epub --engine openai --allow-remote
```

注意：`--engine openai` 也会用 PyMuPDF 渲染和裁图，所以 lite 镜像本身就够，不需要单独的精简镜像。

## 12. 依赖与许可

| 依赖 | 用途 | 许可 |
| --- | --- | --- |
| Docling | 版面、阅读顺序、表格、图片 | MIT（代码），模型单独声明 |
| RapidOCR + ONNX Runtime | OCR | Apache-2.0 / MIT |
| MinerU | 中文版面增强 | MinerU Open Source License（Apache-2.0 基础上加商用阈值） |
| PyMuPDF | 渲染、文字层、图像提取 | AGPL-3.0，沿用主项目现有依赖 |
| EbookLib | EPUB 打包 | AGPL-3.0，沿用主项目现有依赖 |
| markdown-it-py | Markdown 转 HTML | MIT |
| psutil / xxhash | 内存探测 / 图片去重 | BSD-3 / BSD-2 |

PyMuPDF 和 EbookLib 的 AGPL 影响与主项目现状一致，不因为新增这个工具而变化。Docling 的版面模型和 TableFormer 权重许可以官方仓库为准，镜像内附 `NOTICE` 汇总各模型来源与许可。MinerU 的许可有月活和营收阈值，个人和中小规模自用不受影响。

首次接入前要确认一件事：`docling-parse` 在 arm64 上是否有现成 wheel。没有的话需要 Rust 工具链在构建期编译，镜像构建时间会明显变长。

## 13. 性能与资源预期

以下数字是量级参考，实际取决于扫描质量、CPU 和页面密度：

| 引擎 | x86_64（N100 级） | arm64（4 核） | 内存峰值 |
| --- | --- | --- | --- |
| Docling + RapidOCR | 2~5 秒/页 | 4~10 秒/页 | 2~3GB |
| MinerU pipeline | 5~12 秒/页 | 10~20 秒/页 | 3~4GB |
| OpenAI 远程（并发 2~4） | 2~5 秒/页 | 同左 | < 500MB |

一本 300 页的书，x86 上 Docling 大约十几分钟到半小时；ARM 上翻倍。所以断点续跑是必需品，不是可选项。远程模式下主要成本是 API 调用，按页计费，一本 300 页的书要提前让用户知道大概花费。

磁盘：每页 PNG 约 1~3MB，300 页的 workdir 在 1GB 以内；转换结束后默认删除，`--keep-workdir` 才保留。

## 14. 错误处理与可观测性

- 日志：页级进度，格式 `[12/320] page=12 engine=docling 3.2s tables=1 images=2`；失败页单独打一行警告，带异常摘要。
- 单页失败重试 1 次，仍失败记入 `failed_pages`，不影响后续页。
- 连续失败超过 10 页直接中止，避免整本白跑。
- 中断：`SIGINT` 保存当前进度，退出码 130，`--resume` 可从已完成页继续。
- workdir 用输入文件 `xxhash` 做目录名，输入变化自动新建，不会误用旧结果。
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

## 15. 测试与验收

**单元测试**

- 页眉页脚剔除：构造重复首尾行，断言被删除且正文不受影响。
- 段落合并：中英混排、英文断词、句末标点三种场景。
- 章节切分：heading 标签、正则命中、兜底固定页数三条路径。
- Markdown 转 EPUB：生成后重新读取，断言章数、表格数、图片数。

**集成样本**

| 样本 | 关注点 |
| --- | --- |
| 纯中文扫描书 | 正文召回、段落顺序、页眉页脚 |
| 中英混排书 | 断词、空格、标点 |
| 含表格和插图的书 | 表格转 HTML、图片提取与去重 |
| 已有文字层的 PDF | 不触发 OCR，直接抽取 |

**验收标准**

- 抽取字符数不低于人工转录基线的 90%。
- 表格数量与人工标注一致，插图数量不低于标注值。
- 章节顺序正确，nav 可跳转。
- 输出 EPUB 能重新读取，主流阅读器可打开。
- 峰值内存 < 4GB，单本 300 页不中断。
- amd64 和 arm64 镜像都能构建并完成一次完整转换。

**回归**

每次改动后跑同一组样本，把 `report.json` 存档对比，字符数、表格数、图片数出现明显波动要排查。样本文件不入库，测试时通过目录挂载。

## 16. 里程碑

| 阶段 | 内容 | 完成标准 |
| --- | --- | --- |
| M1 | CLI 骨架、PDF 检测与渲染、Docling 引擎、Markdown 中间产物 | 单本能跑出 content.md 和 assets |
| M2 | 后处理、EPUB 组装、报告、断点续跑 | 单本能产出可读 EPUB |
| M3 | OpenAI 远程引擎、降级链、隐私开关 | 断网无模型时仍能完成转换 |
| M4 | MinerU 引擎、full 镜像 | 中文样本质量达到验收线 |
| M5 | 多架构构建、样本验收、文档 | 两个架构构建和转换全部通过 |

每个里程碑先在本地跑通样本，再进入下一阶段。

## 17. 风险与待验证项

| 风险 | 影响 | 应对 |
| --- | --- | --- |
| `docling-parse` 缺 arm64 wheel | 镜像构建失败 | M1 先在 arm64 上验证，必要时构建期编译 Rust |
| Docling 中文版面弱 | 章节和阅读顺序出错 | 用 MinerU 做对照，样本验收后再定默认引擎 |
| 模型无法离线获取 | NAS 上首次运行失败 | 构建期预下载，ModelScope 源，`/models` 可挂载 |
| 扫描件外传 | 隐私问题 | 默认关闭，必须显式 `--allow-remote`，日志提示 |
| 跨页表格 | EPUB 中表格被拆开 | 首版不合并跨页表，报告标记，后续再优化 |
| 超宽表格 | 小屏阅读器显示差 | 横向滚动容器 + 换行兜底 |
| 竖排、双栏书 | 阅读顺序错乱 | 首版不支持，文档中写明 |
| 长书耗时 | ARM 上一本书耗时较长 | 断点续跑、页范围参数、后续可选 GPU |
| 表格坐标丢失 | 图片裁错位置 | 无 bbox 时用整页图兜底并标记 |
| 镜像体积 | NAS 拉取慢 | lite/full 分层，远程模式只用 lite |

待确认项：

1. 远程接口的具体服务商和模型，影响提示词和 bbox 返回能力。
2. 是否需要在镜像里附带 `epubcheck`（需要 JRE，体积增加约 200MB）。
3. 样本 PDF 的来源和授权，用于集成测试。
