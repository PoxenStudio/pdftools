import argparse
import logging
import sys
from pathlib import Path

from ocr_to_epub import __version__
from ocr_to_epub.config import DEFAULT_DPI, load_runtime_config
from ocr_to_epub.errors import AppError, UsageError
from ocr_to_epub.log import setup_logging
from ocr_to_epub.service.options import ConvertOptions
from ocr_to_epub.service.pipeline import convert

LOGGER = logging.getLogger("cli")
SUBCOMMANDS = {"convert", "models", "tools", "serve"}


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="ocr-to-epub", description="MyBooks PDF 转 EPUB 与 PDF 工具箱")
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    subparsers = parser.add_subparsers(dest="command")

    convert_parser = subparsers.add_parser("convert", help="扫描 PDF 转 EPUB")
    convert_parser.add_argument("input", type=Path)
    convert_parser.add_argument("-o", "--output", type=Path)
    convert_parser.add_argument("--engine", default="auto", choices=["auto", "docling", "mineru", "openai", "deepseek-ocr"])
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
    convert_parser.add_argument("--chapter-split", default="auto", choices=["auto", "heading", "regex", "fixed"])
    convert_parser.add_argument("--fixed-chapter-pages", type=int, default=20)
    convert_parser.add_argument("--page-header-footer", default="auto", choices=["auto", "strip", "keep"])
    convert_parser.add_argument("--log-level", default="INFO")
    convert_parser.set_defaults(handler=_handle_convert)

    models_parser = subparsers.add_parser("models", help="模型管理")
    models_sub = models_parser.add_subparsers(dest="models_command")
    models_sub.add_parser("list")
    download_parser = models_sub.add_parser("download")
    download_parser.add_argument("--mirror", default="auto")
    models_parser.set_defaults(handler=_handle_not_implemented)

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
    tools_parser.set_defaults(handler=_handle_not_implemented)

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
        chapter_split=args.chapter_split,
        fixed_chapter_pages=args.fixed_chapter_pages,
        page_header_footer=args.page_header_footer,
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

    from ocr_to_epub.api.app import create_app

    data_dir = args.data_dir.expanduser().resolve()
    data_dir.mkdir(parents=True, exist_ok=True)
    setup_logging(args.log_level, log_dir=data_dir / "logs", name="server", console=True)
    app = create_app(data_dir, queue_size=args.queue_size)
    LOGGER.info("serve_start host=%s port=%s data_dir=%s", args.host, args.port, data_dir)
    uvicorn.run(app, host=args.host, port=args.port, log_config=None, access_log=False)
    return 0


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
