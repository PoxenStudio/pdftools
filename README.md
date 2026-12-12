# PDFTools

<p align="center">
  <img src="docs/logo.png" alt="logo" />
</p>

把扫描 PDF 转成可读、可搜索的 EPUB3，同时提供一组常用 PDF 工具和内置 WebUI。

![mainui](docs/main_ui.png)

## 功能

- PDF 文字层检测：文字层可用时直接抽取，否则按图像页 OCR。
- 本地与远程识别引擎：Docling、MinerU、PaddleOCR（文字识别与结构解析）、OpenAI 兼容接口、DeepSeek OCR。
- 页面渲染、灰度/去噪/去斜预处理，页眉页脚与页码剔除，段落合并。
- 标题识别与章节切分，生成 EPUB3 的 nav 和 ncx，支持封面、元数据和目录层级。
- 表格转 HTML 表格，插图按阅读顺序提取并打包。
- 页级报告、失败页清单、断点续跑和单页重试。
- 内嵌 WebUI：上传、任务队列、页级进度、中间稿预览、EPUB 下载、系统诊断。
- 模型自动下载，支持 ModelScope、HF 镜像、Hugging Face 和自定义源。
- 16 个 PDF 工具：合并、拆分、旋转、压缩、加解密、水印增删、页码、元数据、文本/图片提取、格式转换等。
- 支持 linux/amd64 与 linux/arm64。

## 快速开始

### Docker Compose

仓库根目录的 `docker-compose.yml`：

```yaml
services:
  pdftools:
    image: poxenstudio/pdftools:latest
    ports:
      - "8080:80"
    volumes:
      - ./data:/data
    restart: unless-stopped
```

```bash
docker compose up -d
```

启动后打开 http://127.0.0.1:8080 。任务、日志、模型都保存在 `./data` 下。

### 本地脚本

将代码下载后也可以在本地直接运行。先准备 Python 依赖和前端资源：

```bash
python3.12 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
make web
```

用 `run.sh` 在后台启动，`stop.sh` 停止，`cli.sh` 执行 CLI 命令：

```bash
./run.sh                          # 默认 8080 端口，数据目录 ./data
./run.sh --port 9000
./run.sh --data-dir ./workspace

./stop.sh

./cli.sh models list
./cli.sh convert book.pdf -o book.epub --engine mineru
```

`run.sh` 的 pid 和启动输出放在 `.run/` 下，服务日志仍在 `<data-dir>/logs/server.log`。脚本优先使用 `.venv/bin/python`，也可以用 `PYTHON` 指定解释器；检测到 `.venvs/paddleocr` 时会自动设置 `PADDLEOCR_VENV`，并把 `OCR_MODEL_DIR` 指向 `<data-dir>/models`。

## 构建与运行

### Docker

```bash
make build-base      # 首次构建基础镜像 poxenstudio/pdftools_base
make docker-local    # 基于本地基础镜像构建应用镜像

mkdir -p data
docker run -d --name pdftools -p 8080:80 \
  -v "$PWD/data:/data" \
  poxenstudio/pdftools:latest
```

也可以用仓库根目录的 `docker-compose.yml` 启动：

```bash
docker compose up -d
```

容器内服务监听 80 端口，compose 映射到宿主机 8080，启动后打开 http://127.0.0.1:8080 。任务和产物、日志、模型统一保存在 `/data` 下：日志在 `/data/logs`，模型在 `/data/models`；`/data` 需要可写才能自动下载模型。镜像内已经预装 Docling、MinerU、pdfcpu 和前端资源。

也可以在容器里直接跑命令：

```bash
docker run --rm -v "$PWD:/work" -v "$PWD/data/models:/data/models" \
  poxenstudio/pdftools:latest pdftools convert /work/book.pdf -o /work/book.epub
```

### 本地运行

要求 Python 3.12+。前端构建需要 Node 20，PDF 工具需要 pdfcpu。

```bash
python3.12 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"

make web
python -m backend serve --host 127.0.0.1 --port 8080 --data-dir ./data
```

也可以直接用 `make serve` 构建前端并启动服务：

```bash
make serve
```

本机装了 PaddleOCR 时，需要把 venv 和模型目录传给 make，否则默认会去找容器内的 `/opt/venv/paddleocr` 和 `/models`：

```bash
PADDLEOCR_VENV="$PWD/.venvs/paddleocr" \
OCR_MODEL_DIR="$PWD/data/models" \
make serve
```

模型在 `./data/models` 下时，系统页会按该目录显示各模型的安装状态。

本地转换需要 Docling、MinerU 或 PaddleOCR 及其模型。推荐直接使用 Docker 镜像；如需本地安装，可分别创建独立 venv：

```bash
python3.12 -m venv /opt/venv/docling
/opt/venv/docling/bin/pip install -r requirements-docling.txt

python3.12 -m venv /opt/venv/mineru
/opt/venv/mineru/bin/pip install -r requirements-mineru.txt

python3.12 -m venv .venvs/paddleocr
.venvs/paddleocr/bin/pip install -r requirements-paddleocr.txt
```

代码默认从 `/opt/venv/docling`、`/opt/venv/mineru`、`/opt/venv/paddleocr` 加载引擎。venv 放在其他位置时，用 `DOCLING_VENV`、`MINERU_VENV`、`PADDLEOCR_VENV` 指向，例如上面把 PaddleOCR 建在 `.venvs/paddleocr`。pdfcpu 可以放到 `/usr/local/bin/pdfcpu`，或用 `PDFCPU_BIN` 指定。

`paddlepaddle` 只提供 Linux x86_64 与 macOS arm64 轮子，因此 PaddleOCR 引擎只在 amd64 镜像中安装；arm64 容器内该引擎显示为不可用。

## CLI

不写子命令时默认执行 `convert`。

```bash
# 转换
pdftools book.pdf -o book.epub
pdftools convert book.pdf --engine mineru --lang zh
pdftools convert book.pdf --engine openai --allow-remote

# 模型管理
pdftools models list
pdftools models download --mirror modelscope

# PDF 工具
pdftools tools list
pdftools tools run merge -i a.pdf -i b.pdf -o merged.pdf
pdftools tools run watermark-add -i in.pdf -o out.pdf --text DRAFT
pdftools tools run watermark-remove -i in.pdf -o out.pdf \
  --mode region --pages 1-3 --rect 100,100,400,200 --confirm-authorized

# WebUI
pdftools serve --host 127.0.0.1 --port 8080 --data-dir ./data
```

常用 `convert` 参数：

| 参数 | 默认 | 说明 |
| --- | --- | --- |
| `input` | 必填 | 输入 PDF |
| `-o, --output` | 同名 `.epub` | 输出路径 |
| `--engine` | `auto` | `auto` / `docling` / `mineru` / `paddleocr` / `paddleocr-structure` / `openai` / `deepseek-ocr` |
| `--fallback` | 关 | 开启逐页引擎降级 |
| `--allow-remote` | 关 | 允许把页面图发给远程接口 |
| `--dpi` | 250 | 渲染分辨率，远程引擎会降到 150 |
| `--lang` | `zh` | EPUB 语言，同时传给 OCR |
| `--toc-depth` | 2 | 目录层级 |
| `--title` / `--author` / `--publisher` / `--date` / `--description` | 从 PDF 提取 | 覆盖自动提取的元数据 |
| `--cover` | 首页图 | 封面图路径 |
| `--jobs` | 1 | 并发页数，本地引擎建议保持 1 |
| `--model-dir` | `/models` | 模型根目录 |
| `--no-auto-download-models` | 关 | 关闭模型自动下载 |
| `--model-mirror` | `auto` | `auto` / `modelscope` / `hf-mirror` / `huggingface` / `custom` |
| `--workdir` | 临时目录 | 中间产物目录 |
| `--keep-workdir` | 关 | 保留中间产物 |
| `--no-resume` | 关 | 关闭断点续跑 |
| `--report` | `output.report.json` | 质检报告路径 |
| `--max-pages` | 0 | 只处理前 N 页 |
| `--no-images` / `--no-tables` | 关 | 排障用，关闭插图或表格 |
| `--chapter-split` | `auto` | `auto` / `heading` / `regex` / `fixed` |
| `--page-header-footer` | `auto` | `auto` / `strip` / `keep` |
| `--skip-pages` | 空 | 不识别、直接以图片写入的页码，逗号分隔，支持负数从末页计数 |
| `--drop-pages` | 空 | 删除的页码，逗号分隔，支持负数从末页计数 |

跳过的页和识别失败的页会渲染成 WebP 图片写入对应章节，适合封面、插图等没有文字或识别异常的页面。

退出码：`0` 成功，`2` 参数错误，`3` 没有可用引擎，`4` 全部页面失败，`5` EPUB 写出或自检失败，`6` 部分页面失败但已产出 EPUB，`7` PDF 工具失败，`130` 用户中断。

## WebUI

WebUI 和 CLI 共用同一套转换流程，页面包括：

- 新建任务：上传 PDF，选择引擎和参数。
- 任务列表与详情：页级进度、失败页、日志、中间稿预览、报告和 EPUB 下载。
- PDF 工具：工具目录、表单、水印分析、处理结果预览与下载。
- 系统：硬件与引擎状态、模型下载、运行时配置。

默认按单用户、无鉴权设计。CLI 只监听 `127.0.0.1`；容器内监听 `0.0.0.0`。暴露到不可信网络前需要加反向代理和认证。

## PDF 工具

| 工具 | 引擎 | 说明 |
| --- | --- | --- |
| `merge` | pdfcpu | 按顺序合并多个 PDF |
| `split` | pdfcpu | 按页码抽取页面 |
| `rotate` | pdfcpu | 按页或全部旋转 |
| `compress` | pdfcpu | 优化文件结构与图像 |
| `encrypt` / `decrypt` | pdfcpu | 设置或移除密码 |
| `watermark-add` | pdfcpu | 添加文字或图片水印 |
| `watermark-analyze` | PyMuPDF | 分析注记、图层、重复文字和水印关键词 |
| `watermark-remove` | pdfcpu + PyMuPDF | 删除注记、隐藏图层，按关键词或区域擦除 |
| `page-numbers` | pdfcpu | 添加页码 |
| `metadata` | PyMuPDF | 读取或修改元数据 |
| `extract-text` | PyMuPDF | 按页导出文字层为 ZIP |
| `extract-images` | PyMuPDF | 导出内嵌图片为 ZIP |
| `pdf-to-images` | PyMuPDF | 页面渲染为 PNG/JPEG 并打包 |
| `images-to-pdf` | PyMuPDF | 多张图片合并为 PDF |
| `info` | PyMuPDF | 读取页数、版本、加密状态和元数据 |

去水印只做尽力而为：扫描件和拍平水印只能按区域擦除，可能出现色块，不做 AI 修补；处理前必须确认有权处理该文档。

## 配置

WebUI 配置保存在数据目录的 `settings.json`，优先级为 `settings.json` > 环境变量 > 内置默认值。CLI 只读环境变量和命令行。

| 环境变量 | 默认 | 说明 |
| --- | --- | --- |
| `OCR_MODEL_DIR` | `/models` | 模型目录 |
| `OCR_AUTO_DOWNLOAD` | `1` | 模型缺失时自动下载 |
| `OCR_MODEL_MIRROR` | `auto` | 模型镜像 |
| `OCR_MODEL_MIRROR_URL` | 空 | `custom` 镜像地址，必须 HTTPS |
| `OCR_DEFAULT_ENGINE` | `auto` | WebUI 默认引擎 |
| `OCR_ALLOW_REMOTE` | `0` | WebUI 默认允许远程引擎 |
| `OPENAI_BASE_URL` | 空 | OpenAI 兼容接口地址 |
| `OPENAI_API_KEY` | 空 | OpenAI 兼容接口密钥 |
| `OPENAI_MODEL` | 空 | 模型名 |
| `DEEPSEEK_BASE_URL` | `https://api.deepseek.com` | DeepSeek OCR 地址 |
| `DEEPSEEK_API_KEY` | 空 | DeepSeek OCR 密钥 |
| `DOCLING_VENV` | `/opt/venv/docling` | Docling 虚拟环境 |
| `MINERU_VENV` | `/opt/venv/mineru` | MinerU 虚拟环境 |
| `PADDLEOCR_VENV` | `/opt/venv/paddleocr` | PaddleOCR 虚拟环境（仅 amd64） |
| `PDFCPU_BIN` | `/usr/local/bin/pdfcpu` | pdfcpu 路径 |
| `WEB_MAX_UPLOAD_MB` | `500` | 上传大小上限 |
| `WEB_JOB_RETENTION_DAYS` | `7` | 任务保留天数 |
| `OCR_QUEUE_SIZE` | `3` | WebUI 待处理任务上限 |
| `OCR_LOG_DIR` | 数据目录下 `logs` | 日志目录 |
| `HF_HUB_OFFLINE` | 镜像内 `1` | 只使用本地模型 |

完全离线运行时设置 `OCR_AUTO_DOWNLOAD=0`、`HF_HUB_OFFLINE=1`，并挂载已准备好的 `/models`。

## 引擎自动选择

`--engine auto`（WebUI 默认）时，按“先逐页检测、再选引擎”的顺序处理。

### 页面检测

每页读取 PDF 文本层，按以下规则判断是否需要 OCR：

- 去掉空白后的字符数为 0
- 有效字符少于 50 个
- 可打印字符比例低于 0.6
- 文本里出现替换字符或 NUL

满足任意一条就标记为需要 OCR，交给引擎识别；否则直接使用文本层内容，不渲染页面、不加载模型。整本都有正常文本层时不会启动任何引擎，报告里 `engine` 为 `text`。

检测发生在 `max_pages` 截断之后、`drop_pages`/`skip_pages` 过滤之前：被删除的页不会处理，被跳过的页直接转图片。

### 引擎选择

需要 OCR 时，候选顺序固定为：

1. Docling（本地）
2. MinerU（本地）
3. PaddleOCR（本地，文字识别）
4. OpenAI 兼容接口（远程，需开启“允许远程”）
5. DeepSeek OCR（远程，需开启“允许远程”）

取第一个可用引擎。开启 `--fallback` 时保留整条可用链，某页在当前引擎重试后仍失败，会换下一个引擎识别该页。`paddleocr-structure` 不参与 `auto`，需要手动指定。

可用性判定：

- Docling / MinerU / PaddleOCR：引擎虚拟环境里能导入对应包或找到命令行入口
- OpenAI：`base_url`、`model`、`api_key` 都已配置
- DeepSeek OCR：配置了 `api_key`

任务提交时还有一层校验：显式指定引擎时必须可用，本地引擎还要求清单里的模型文件齐全；`auto` 且存在需 OCR 的页面时，要求至少一个“可用且模型齐全”的本地引擎，或者已配置远程接口，否则直接拒绝任务。

### 引擎能力概要

| 引擎 | 运行方式 | 主要能力 | 适用场景 |
| --- | --- | --- | --- |
| 文本层 | 无模型 | 直接复制 PDF 文本 | 电子版 PDF，最快最准 |
| Docling | 本地 | 版面分析、表格结构还原、RapidOCR 中文识别、插图提取 | 扫描书默认选择，离线可用 |
| MinerU | 本地 | 版面分析、OCR、表格与公式、插图提取 | 复杂版面、学术文档 |
| PaddleOCR 文字识别 | 本地 | PP-OCRv5 移动版检测与识别，按行输出并合并段落 | 只需要文字、追求速度 |
| PaddleOCR 结构解析 | 本地 | PP-StructureV3，版面、标题层级、表格与可选公式 | 需要保留版面结构 |
| OpenAI 兼容接口 | 远程 | 整页转 Markdown，附插图坐标 | 需要高质量语义排版且接受上传页面图 |
| DeepSeek OCR | 远程 | 文字识别或富版面识别两种模式 | 已有 DeepSeek 接口、批量识别 |

远程引擎会把整页图片发出去，只在开启“允许把页面图发送到远程接口”后才会参与自动选择。

## 模型输入尺寸

页面先按 `dpi` 渲染成整页图片，再依次经过版面、OCR 检测、OCR 识别三个阶段。各阶段的输入尺寸如下（以 A4 扫描件、`dpi=250`、Docling 默认参数为例）：

| 阶段 | 输入尺寸 | 说明 |
| --- | --- | --- |
| 页面渲染 | `dpi × 页面尺寸`，如 A4 在 250dpi 下约 2067×2923 | 由 `dpi` 参数控制，预处理默认不缩放 |
| Docling 页面图像 | 与渲染图一致 | `images_scale` 默认 1.0，不放大 |
| 版面模型 `docling-layout-heron` | 640×640 | RT-DETRv2 固定输入，整页缩放，用于定位版面和表格 |
| OCR 检测 `PP-OCRv6 det` | 按版面区域裁剪后 ×3，补齐到 32 的倍数 | 区域裁剪后按 `RapidOcrOptions.scale=3.0`（相对 72dpi）放大；`limit_side_len=736/min` 不会缩小大图 |
| OCR 识别 `PP-OCRv6 rec` | 每行文本 48×320 | 统一压到 48px 高，超长行压缩到 320px 宽 |

限制：

- 版面模型固定 640×640，页面越大缩放比例越高，细线和大间距的版面元素可能定位不到。
- 识别输入固定 48px 高，密集横画在小字号或低分辨率下容易粘连。
- OCR 检测对孤立的短横线（如“第一章”的“一”）可能不产生文本框，这类字符会整字丢失，无法靠调整 `dpi` 解决。

## 目录结构

```text
backend/
  api/          FastAPI 路由、任务队列、工具任务
  engines/      Docling、MinerU、PaddleOCR、OpenAI、DeepSeek OCR 适配
  pdf/          打开、渲染与图像预处理
  postprocess/  页眉页脚、段落、章节切分
  epub/         EPUB3 组装与元数据
  tools/        pdfcpu 与 PyMuPDF 工具、子进程 worker
  service/      转换流水线与参数
  models/       模型清单与下载
web/            Vue 3 + Vuetify 前端
tests/          pytest 单元与 API 测试
conf/           supervisord 配置
docker/         容器入口脚本
Dockerfile.base 基础镜像：系统包、pdfcpu、Docling/MinerU/PaddleOCR venv
```

## 构建镜像

镜像分两层：`poxenstudio/pdftools_base` 预置系统包、pdfcpu 以及 Docling/MinerU/PaddleOCR 独立 venv，变化较少；应用镜像只叠加本项目代码和前端资源。PaddleOCR 的 venv 只在 amd64 构建时安装。

```bash
make build-base      # 构建基础镜像 poxenstudio/pdftools_base（本地架构）
make docker          # 构建应用镜像，默认拉取 docker.1ms.run/poxenstudio/pdftools_base:latest
make docker-local    # 使用本地构建的 pdftools_base，无需先推送
make setup-multiarch # 安装 binfmt 并创建 buildx builder
make build-base-multiarch # 构建并推送 amd64/arm64 基础镜像
make build-multiarch      # 构建 amd64/arm64 应用镜像
make push            # 推送 latest 和当前分支标签
make push-base       # 推送基础镜像 latest 和当前分支标签
```

基础镜像只在系统包、pdfcpu 版本或 `requirements-docling.txt`、`requirements-mineru.txt` 变化时需要重建；日常改动重新执行 `make docker` 即可。

构建参数可在命令行覆盖，例如：

```bash
make docker REGISTRY=docker.io PDFCPU_VERSION=v0.16.4 PREFETCH_MODELS=1
make build-base BASE_IMAGE_NAME=registry.example.com/poxenstudio/pdftools_base
```

`PREFETCH_MODELS=1` 会在构建期把模型下载到 `/opt/models`，运行时通过入口脚本软链到 `/data/models`。

`BUILD_COUNTRY` 默认 `CN`，会把 npm 源换成 npmmirror、apt 源换成阿里云镜像；在境外构建可传 `BUILD_COUNTRY=` 使用官方源。

依赖 wheel 可按平台缓存，避免每次构建重复下载：

```bash
make wheels-arm64   # 下载到 packages/arm64
make wheels-amd64   # 下载到 packages/amd64
make wheels         # 当前构建平台
```

Dockerfile 通过 BuildKit bind mount 使用对应目录，不会把 wheel 写进最终镜像；目录为空时仍会回退到 PyPI。

pdfcpu 同样可以按平台预先下载，`make build-base` 会自动检查缓存：

```bash
make pdfcpu         # 当前构建平台，保存到 packages/<arch>/pdfcpu
make pdfcpu-amd64   # 只下载 amd64
make pdfcpu-arm64   # 只下载 arm64
```

本地没有缓存时，Docker 构建仍会从 GitHub release 下载，可用 `PDFCPU_BASE_URL` 指向镜像站。

## 开发与测试

```bash
pytest
cd web && npm test
```

前端构建：

```bash
cd web
npm ci
npm run build
```

## 许可

本项目以 BSD 2-Clause License 发布，完整文本见 [LICENSE](LICENSE)。镜像内第三方组件的来源与许可见 [NOTICE](NOTICE)。
