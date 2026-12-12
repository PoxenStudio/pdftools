import argparse
import logging
import sys
from pathlib import Path

from backend import __version__
from backend.config import DEFAULT_DPI, load_runtime_config
from backend.errors import AppError, UsageError
from backend.log import setup_logging
from backend.service.options import ConvertOptions
from backend.service.pipeline import convert
from backend.tools.context import RunContext
from backend.tools.runner import run_tool
from backend.tools.spec import TOOL_SPECS, ToolCanceled, ToolExecutionError, ToolValidationError

LOGGER = logging.getLogger("cli")
SUBCOMMANDS = {"convert", "models", "tools", "serve"}


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="pdftools", description="PDFTools：PDF 转 EPUB 与 PDF 工具箱")
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    subparsers = parser.add_subparsers(dest="command")

    convert_parser = subparsers.add_parser("convert", help="扫描 PDF 转 EPUB")
    convert_parser.add_argument("input", type=Path)
    convert_parser.add_argument("-o", "--output", type=Path)
    convert_parser.add_argument(
        "--engine",
        default="auto",
        choices=["auto", "docling", "mineru", "paddleocr", "paddleocr-structure", "openai", "deepseek-ocr"],
    )
    convert_parser.add_argument("--fallback", action="store_true")
    convert_parser.add_argument("--allow-remote", action="store_true")
    convert_parser.add_argument("--dpi", type=int, default=DEFAULT_DPI)
    convert_parser.add_argument("--lang", default="zh")
    convert_parser.add_argument("--toc-depth", type=int, default=2)
    convert_parser.add_argument("--title")
    convert_parser.add_argument("--author")
    convert_parser.add_argument("--publisher")
    convert_parser.add_argument("--date")
    convert_parser.add_argument("--description")
    convert_parser.add_argument("--cover", type=Path)
    convert_parser.add_argument("--jobs", type=int, default=1)
    convert_parser.add_argument("--model-dir", type=Path)
    convert_parser.add_argument("--auto-download-models", dest="auto_download_models", action="store_true", default=True)
    convert_parser.add_argument("--no-auto-download-models", dest="auto_download_models", action="store_false")
    convert_parser.add_argument("--model-mirror", default="auto", choices=["auto", "modelscope", "hf-mirror", "huggingface", "custom"])
    convert_parser.add_argument("--model-mirror-url", default="")
    convert_parser.add_argument("--workdir", type=Path)
    convert_parser.add_argument("--keep-workdir", action="store_true")
    convert_parser.add_argument("--resume", dest="resume", action="store_true", default=True)
    convert_parser.add_argument("--no-resume", dest="resume", action="store_false")
    convert_parser.add_argument("--report", dest="report_path", type=Path)
    convert_parser.add_argument("--max-pages", type=int, default=0)
    convert_parser.add_argument("--no-images", action="store_true")
    convert_parser.add_argument("--no-tables", action="store_true")
    convert_parser.add_argument("--formula", action="store_true")
    convert_parser.add_argument("--chapter-split", default="auto", choices=["auto", "heading", "regex", "fixed"])
    convert_parser.add_argument("--fixed-chapter-pages", type=int, default=20)
    convert_parser.add_argument("--page-header-footer", default="auto", choices=["auto", "strip", "keep"])
    convert_parser.add_argument("--skip-pages", default="", help="不识别、直接以图片保留的页码，逗号分隔")
    convert_parser.add_argument("--drop-pages", default="", help="删除的页码，逗号分隔")
    convert_parser.add_argument("--log-level", default="INFO")
    convert_parser.set_defaults(handler=_handle_convert)

    models_parser = subparsers.add_parser("models", help="模型管理")
    models_sub = models_parser.add_subparsers(dest="models_command")
    list_parser = models_sub.add_parser("list")
    list_parser.add_argument("--model-dir", type=Path, default=None)
    download_parser = models_sub.add_parser("download")
    download_parser.add_argument("--mirror", default="auto")
    download_parser.add_argument("--mirror-url", default="")
    download_parser.add_argument("--model-dir", type=Path, default=None)
    download_parser.add_argument("--model", dest="models", action="append")
    models_parser.set_defaults(handler=_handle_models)

    tools_parser = subparsers.add_parser("tools", help="PDF 工具")
    tools_sub = tools_parser.add_subparsers(dest="tools_command")
    tools_sub.add_parser("list")
    run_parser = tools_sub.add_parser("run")
    run_parser.add_argument("tool")
    run_parser.add_argument("-i", "--input", dest="inputs", action="append", type=Path, required=True)
    run_parser.add_argument("-o", "--output", type=Path, required=True)
    run_parser.add_argument("--pages")
    run_parser.add_argument("--mode", default="auto")
    run_parser.add_argument("--keyword", action="append")
    run_parser.add_argument("--rect", action="append")
    run_parser.add_argument("--text")
    run_parser.add_argument("--image", type=Path)
    run_parser.add_argument("--password")
    run_parser.add_argument("--password-stdin", action="store_true")
    run_parser.add_argument("--confirm-authorized", action="store_true")
    tools_parser.set_defaults(handler=_handle_tools)

    serve_parser = subparsers.add_parser("serve", help="启动 WebUI")
    serve_parser.add_argument("--host", default="127.0.0.1")
    serve_parser.add_argument("--port", type=int, default=8080)
    serve_parser.add_argument("--data-dir", type=Path, default=Path("./data"))
    serve_parser.add_argument("--queue-size", type=int, default=3)
    serve_parser.add_argument("--log-level", default="INFO")
    serve_parser.set_defaults(handler=_handle_serve)
    return parser


def _handle_convert(args: argparse.Namespace) -> int:
    runtime = load_runtime_config()
    setup_logging(args.log_level, console=True)
    output = args.output or args.input.with_suffix(".epub")
    options = ConvertOptions(
        input_path=args.input,
        output_path=output,
        engine=args.engine,
        fallback=args.fallback,
        allow_remote=args.allow_remote,
        dpi=args.dpi,
        lang=args.lang,
        toc_depth=args.toc_depth,
        title=args.title,
        author=args.author,
        publisher=args.publisher,
        date=args.date,
        description=args.description,
        cover=args.cover,
        jobs=args.jobs,
        model_dir=args.model_dir or runtime.model_dir,
        auto_download_models=args.auto_download_models,
        model_mirror=args.model_mirror,
        model_mirror_url=args.model_mirror_url,
        workdir=args.workdir,
        keep_workdir=args.keep_workdir,
        resume=args.resume,
        report_path=args.report_path,
        max_pages=args.max_pages,
        no_images=args.no_images,
        no_tables=args.no_tables,
        formula=args.formula,
        chapter_split=args.chapter_split,
        fixed_chapter_pages=args.fixed_chapter_pages,
        page_header_footer=args.page_header_footer,
        skip_pages=args.skip_pages,
        drop_pages=args.drop_pages,
        log_level=args.log_level,
    )
    result = convert(options)
    report = result.report
    print(
        f"pages={report.pages} ok={report.ok_pages} failed={len(report.failed_pages)} "
        f"chars={report.chars} tables={report.tables} images={report.images} "
        f"elapsed={report.elapsed_sec:.1f}s"
    )
    print(f"report={result.report_path}")
    print(f"epub={result.epub.path}")
    if result.workdir.path.exists():
        print(f"workdir={result.workdir.path}")
    return 6 if report.failed_pages else 0


def _handle_serve(args: argparse.Namespace) -> int:
    import uvicorn

    from backend.api.app import create_app

    data_dir = args.data_dir.expanduser().resolve()
    data_dir.mkdir(parents=True, exist_ok=True)
    setup_logging(args.log_level, log_dir=data_dir / "logs", name="server", console=True)
    app = create_app(data_dir, queue_size=args.queue_size)
    LOGGER.info("serve_start host=%s port=%s data_dir=%s", args.host, args.port, data_dir)
    uvicorn.run(app, host=args.host, port=args.port, log_config=None, access_log=False)
    return 0


def _handle_models(args: argparse.Namespace) -> int:
    import asyncio

    from backend.api.settings import SettingsManager
    from backend.api.store import DataStore
    from backend.models.downloader import DownloadManager
    from backend.models.manifest import MODELS, installed

    setup_logging("INFO", console=True)
    if args.models_command == "list":
        model_dir = (args.model_dir or load_runtime_config().model_dir).expanduser()
        for entry in MODELS:
            state = "已安装" if installed(model_dir, entry) else "未安装"
            print(f"{entry.id}\t{entry.engine}\t{entry.size / 1024 / 1024:.1f}MB\t{state}")
        return 0
    if args.models_command != "download":
        raise UsageError("请使用 models list 或 models download")
    model_dir = (args.model_dir or load_runtime_config().model_dir).expanduser()
    selected = args.models or [entry.id for entry in MODELS]
    store = DataStore(model_dir)
    manager = DownloadManager(SettingsManager(store), store, model_dir=model_dir)

    async def download() -> dict:
        record = manager.start(selected, args.mirror, args.mirror_url)
        return await manager.wait(record["id"])

    try:
        result = asyncio.run(download())
    except Exception as exc:
        raise AppError(str(exc)) from exc
    if result["status"] != "completed":
        raise AppError(result.get("error") or f"模型下载失败: {result['status']}")
    print(f"models={','.join(result['models'])} status=completed dir={model_dir}")
    return 0


def _handle_tools(args: argparse.Namespace) -> int:
    if args.tools_command == "list":
        for spec in TOOL_SPECS.values():
            print(f"{spec.id}\t{spec.name}\t{spec.engine}\t输入 {spec.min_inputs}-{spec.max_inputs}")
        return 0
    if args.tools_command != "run":
        raise UsageError("请使用 tools list 或 tools run")
    setup_logging("INFO", console=True)
    options = _tool_options(args)
    image = args.image.expanduser() if args.image else None
    inputs = [path.expanduser() for path in args.inputs]
    output = args.output.expanduser()
    result_box: dict = {}

    def progress(done: int, total: int, note: str | None) -> None:
        if total:
            LOGGER.info("tool_progress done=%s total=%s note=%s", done, total, note or "")

    context = RunContext(
        task_dir=output.parent,
        progress=progress,
        is_canceled=lambda: False,
    )
    try:
        result_box = run_tool(args.tool, inputs, output, options, context, image=image)
    except ToolValidationError as exc:
        raise UsageError(str(exc)) from exc
    except ToolExecutionError as exc:
        raise AppError(str(exc)) from exc
    except ToolCanceled as exc:
        LOGGER.warning("tool_canceled reason=%s", exc)
        return 130
    print(f"output={output}")
    if result_box:
        details = " ".join(f"{key}={value}" for key, value in result_box.items() if key != "output")
        if details:
            print(details)
    return 0


def _tool_options(args: argparse.Namespace) -> dict:
    options: dict = {}
    if args.pages:
        options["pages"] = args.pages
    if args.mode and args.tool == "watermark-remove":
        options["mode"] = args.mode
    if args.keyword:
        options["keywords"] = args.keyword
    if args.rect:
        options["rects"] = [_parse_rect(value) for value in args.rect]
    if args.text:
        options["text"] = args.text
    if args.password_stdin:
        import getpass

        options["password"] = getpass.getpass("PDF 密码: ")
    elif args.password:
        options["password"] = args.password
    if args.tool == "encrypt":
        options["user_password"] = options.pop("password", "")
        options["owner_password"] = options["user_password"]
    if args.tool == "watermark-remove":
        if not args.confirm_authorized:
            raise UsageError("去水印需要 --confirm-authorized 确认有权处理该文档")
        options["confirm_authorized"] = True
    return options


def _parse_rect(value: str) -> list[float]:
    parts = value.split(",")
    if len(parts) != 4:
        raise UsageError("--rect 需要 x0,y0,x1,y1 四个数字")
    try:
        return [float(part) for part in parts]
    except ValueError as exc:
        raise UsageError("--rect 坐标必须是数字") from exc


def _handle_not_implemented(args: argparse.Namespace) -> int:
    raise UsageError(f"command is not implemented yet: {args.command}")


def _normalize_argv(argv: list[str]) -> list[str]:
    if not argv:
        return argv
    if argv[0] in SUBCOMMANDS or argv[0].startswith("-"):
        return argv
    return ["convert", *argv]


def main(argv: list[str] | None = None) -> int:
    setup_logging("INFO", console=True)
    args_list = _normalize_argv(list(sys.argv[1:] if argv is None else argv))
    parser = build_parser()
    if not args_list:
        parser.print_help()
        return 2
    args = parser.parse_args(args_list)
    handler = getattr(args, "handler", None)
    if handler is None:
        parser.print_help()
        return 2
    try:
        return handler(args)
    except AppError as exc:
        LOGGER.error("command_failed reason=%s", exc)
        return exc.exit_code
    except KeyboardInterrupt:
        LOGGER.warning("interrupted")
        return 130
    except Exception:
        LOGGER.exception("unexpected_failure")
        return 1
