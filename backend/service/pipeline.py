import logging
import shutil
import tempfile
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from backend.engines import build_engine_chain
from backend.engines.base import Engine, PageArtifact, PageInput
from backend.epub.builder import EpubResult, build_epub
from backend.epub.metadata import resolve_metadata
from backend.errors import (
    AllPagesFailed,
    EngineUnavailable,
    FormulaRecognitionFailed,
    UsageError,
)
from backend.pdf.loader import PagePlan, PdfLoader, parse_page_selection
from backend.pdf.preprocess import PreprocessOptions, preprocess_image
from backend.pdf.render import render_page_image
from backend.postprocess.chapters import repair_chapter_headings, split_chapters
from backend.postprocess.furniture import strip_furniture
from backend.postprocess.paragraphs import compact_blank_lines, merge_paragraphs
from backend.report import PageRecord, Report
from backend.service.options import ConvertOptions
from backend.workdir import Workdir, build_run_key

LOGGER = logging.getLogger(__name__)
ProgressCallback = Callable[[int, int, PageRecord], None]
MAX_CONSECUTIVE_FAILURES = 10


@dataclass
class ConvertResult:
    report: Report
    content: str
    workdir: Workdir
    engine: str
    report_path: Path
    epub: EpubResult


def _workdir_root(options: ConvertOptions) -> tuple[Path, bool]:
    if options.workdir is not None:
        return options.workdir, False
    return Path(tempfile.mkdtemp(prefix="pdftools-")), True


def _preprocess_options() -> PreprocessOptions:
    return PreprocessOptions()


def _run_key(options: ConvertOptions, engine_name: str, engine_version: str) -> str:
    params = {
        "engine": engine_name,
        "engine_version": engine_version,
        "dpi": options.dpi,
        "lang": options.lang,
        "preprocess": _preprocess_options().__dict__,
        "images": not options.no_images,
        "tables": not options.no_tables,
        "formula": options.formula,
        "skip_pages": options.skip_pages,
        "drop_pages": options.drop_pages,
        "max_pages": options.max_pages,
    }
    return build_run_key(options.input_path, params)


def _ocr_page(
    engine: Engine,
    loader: PdfLoader,
    plan: PagePlan,
    workdir: Workdir,
    options: ConvertOptions,
) -> PageArtifact:
    image = render_page_image(loader.page(plan.page_number), options.dpi)
    image = preprocess_image(image, _preprocess_options())
    image_path = workdir.page_image_path(plan.page_number)
    image.save(image_path, format="PNG", dpi=(options.dpi, options.dpi))
    return engine.convert(
        PageInput(
            page_number=plan.page_number,
            image_path=image_path,
            assets_dir=workdir.assets_dir,
            lang=options.lang,
            text=plan.text,
            formula=options.formula,
        )
    )


def _page_image_markdown(
    loader: PdfLoader,
    plan: PagePlan,
    workdir: Workdir,
    options: ConvertOptions,
    label: str = "",
) -> str:
    image = render_page_image(loader.page(plan.page_number), options.dpi)
    image = preprocess_image(image, _preprocess_options())
    name = f"page_{plan.page_number:04d}.webp"
    image.save(workdir.assets_dir / name, format="WEBP", quality=85)
    text = f"![{label or '插图'}](assets/{name})"
    if label:
        return f"**{label}**\n\n{text}"
    return text


def _convert_with_retry(
    engine: Engine,
    loader: PdfLoader,
    plan: PagePlan,
    workdir: Workdir,
    options: ConvertOptions,
) -> PageArtifact:
    last_error: Exception | None = None
    for attempt in range(2):
        try:
            return _ocr_page(engine, loader, plan, workdir, options)
        except FormulaRecognitionFailed:
            raise
        except Exception as exc:
            last_error = exc
            LOGGER.warning(
                "page_ocr_retry page=%s attempt=%s reason=%s",
                plan.page_number,
                attempt + 1,
                exc,
            )
    raise last_error if last_error else RuntimeError("ocr failed")


def _convert_with_fallback(
    engines: list[Engine],
    loader: PdfLoader,
    plan: PagePlan,
    workdir: Workdir,
    options: ConvertOptions,
) -> PageArtifact:
    last_error: Exception | None = None
    for index, engine in enumerate(engines):
        try:
            artifact = _convert_with_retry(engine, loader, plan, workdir, options)
        except FormulaRecognitionFailed:
            raise
        except Exception as exc:
            last_error = exc
            if not options.fallback or index == len(engines) - 1:
                raise
            LOGGER.warning(
                "engine_fallback page=%s from=%s to=%s reason=%s",
                plan.page_number,
                engine.name,
                engines[index + 1].name,
                exc,
            )
            continue
        if index > 0:
            LOGGER.info(
                "engine_fallback_used page=%s engine=%s", plan.page_number, engine.name
            )
        return artifact
    raise last_error if last_error else RuntimeError("ocr failed")


def convert(options: ConvertOptions, progress: ProgressCallback | None = None) -> ConvertResult:
    started = time.monotonic()
    loader = PdfLoader(options.input_path)
    try:
        plans = loader.plan(options.max_pages)
        if not plans:
            raise AllPagesFailed("pdf has no pages")
        try:
            skipped = parse_page_selection(options.skip_pages, loader.page_count)
            dropped = parse_page_selection(options.drop_pages, loader.page_count)
        except ValueError as exc:
            raise UsageError(str(exc)) from exc
        plans = [plan for plan in plans if plan.page_number not in dropped]
        if not plans:
            raise AllPagesFailed("all pages were removed by drop_pages")
        engines = (
            build_engine_chain(options.engine, options.allow_remote, options.fallback)
            if any(plan.needs_ocr for plan in plans)
            else []
        )
        engine_name = engines[0].name if engines else "text"
        engine_version = engines[0].version if engines else "text"
        root, temporary = _workdir_root(options)
        workdir = Workdir(root, _run_key(options, engine_name, engine_version)).prepare()
        workdir.write_job(
            {
                "input": str(options.input_path),
                "run_key": workdir.run_key,
                "engine": engine_name,
                "engine_version": engine_version,
                "dpi": options.dpi,
                "lang": options.lang,
                "max_pages": options.max_pages,
                "skip_pages": options.skip_pages,
                "drop_pages": options.drop_pages,
            }
        )
        report = Report(input=str(options.input_path), engine=engine_name)
        completed = workdir.completed_pages() if options.resume else set()
        old_records = {int(record["page"]): record for record in workdir.read_records()}
        consecutive_failures = 0
        ocr_attempted = 0
        ocr_succeeded = 0

        for index, plan in enumerate(plans, start=1):
            if plan.page_number in completed:
                record = PageRecord(**old_records[plan.page_number])
                report.add(record)
                if progress:
                    progress(index, len(plans), record)
                continue
            page_started = time.monotonic()
            markdown: str | None = None
            record: PageRecord | None = None
            if plan.page_number in skipped:
                markdown = _page_image_markdown(loader, plan, workdir, options)
                record = PageRecord(
                    page=plan.page_number,
                    engine="image",
                    sec=time.monotonic() - page_started,
                    chars=0,
                    tables=0,
                    images=1,
                )
                LOGGER.info("page_skipped page=%s reason=skip_pages", plan.page_number)
            else:
                try:
                    if plan.needs_ocr:
                        if not engines:
                            raise EngineUnavailable("ocr engine is not available")
                        ocr_attempted += 1
                        artifact = _convert_with_fallback(engines, loader, plan, workdir, options)
                        ocr_succeeded += 1
                        if artifact.markdown.strip():
                            markdown = artifact.markdown
                            record = PageRecord(
                                page=plan.page_number,
                                engine=artifact.engine,
                                sec=artifact.seconds,
                                chars=len(markdown),
                                tables=artifact.tables,
                                images=artifact.images,
                                headings=artifact.headings,
                                status=artifact.status,
                                error=artifact.error,
                            )
                        else:
                            LOGGER.info(
                                "page_image_fallback page=%s reason=empty_text",
                                plan.page_number,
                            )
                    else:
                        markdown = plan.text.strip()
                        record = PageRecord(
                            page=plan.page_number,
                            engine="text",
                            sec=time.monotonic() - page_started,
                            chars=len(markdown),
                            tables=0,
                            images=0,
                            headings=0,
                        )
                except FormulaRecognitionFailed as exc:
                    label = f"第 {plan.page_number} 页公式识别失败，已回退为原页图片"
                    markdown = _page_image_markdown(loader, plan, workdir, options, label=label)
                    record = PageRecord(
                        page=plan.page_number,
                        engine="image",
                        sec=time.monotonic() - page_started,
                        chars=0,
                        tables=0,
                        images=1,
                        status="fallback",
                        error=f"公式识别失败：{exc}",
                    )
                    LOGGER.warning(
                        "page_formula_fallback page=%s reason=%s", plan.page_number, exc
                    )
                except Exception as exc:
                    fallback_error: Exception | None = None
                    try:
                        markdown = _page_image_markdown(loader, plan, workdir, options)
                        record = PageRecord(
                            page=plan.page_number,
                            engine="image",
                            sec=time.monotonic() - page_started,
                            chars=0,
                            tables=0,
                            images=1,
                        )
                    except Exception as fallback_exc:
                        fallback_error = fallback_exc
                    if fallback_error is None:
                        LOGGER.warning(
                            "page_image_fallback page=%s reason=%s", plan.page_number, exc
                        )
                        consecutive_failures += 1
                        if consecutive_failures > MAX_CONSECUTIVE_FAILURES:
                            raise AllPagesFailed("too many consecutive page failures")
                    else:
                        consecutive_failures += 1
                        record = PageRecord(
                            page=plan.page_number,
                            engine=engine_name,
                            sec=time.monotonic() - page_started,
                            chars=0,
                            tables=0,
                            images=0,
                            status="failed",
                            error=str(exc),
                        )
                        workdir.append_record(record.to_dict())
                        report.add(record)
                        LOGGER.warning(
                            "page_failed page=%s consecutive=%s reason=%s fallback=%s",
                            plan.page_number,
                            consecutive_failures,
                            exc,
                            fallback_error,
                        )
                        if consecutive_failures > MAX_CONSECUTIVE_FAILURES:
                            raise AllPagesFailed("too many consecutive page failures")
                        if progress:
                            progress(index, len(plans), record)
                        continue
            if record is None:
                markdown = _page_image_markdown(loader, plan, workdir, options)
                record = PageRecord(
                    page=plan.page_number,
                    engine="image",
                    sec=time.monotonic() - page_started,
                    chars=0,
                    tables=0,
                    images=1,
                )
            workdir.write_page(plan.page_number, markdown or "")
            workdir.append_record(record.to_dict())
            report.add(record)
            consecutive_failures = 0
            LOGGER.info(
                "[%s/%s] page=%s engine=%s %.1fs tables=%s images=%s",
                index,
                len(plans),
                plan.page_number,
                record.engine,
                record.sec,
                record.tables,
                record.images,
            )
            if progress:
                progress(index, len(plans), record)

        if ocr_attempted and not ocr_succeeded and not report.fallback_pages:
            report.elapsed_sec = time.monotonic() - started
            raise AllPagesFailed("all pages failed")
        if report.ok_pages == 0:
            report.elapsed_sec = time.monotonic() - started
            raise AllPagesFailed("all pages failed")
        content = workdir.merge_pages([plan.page_number for plan in plans])
        page_texts = [
            workdir.read_page(plan.page_number)
            for plan in plans
            if workdir.page_path(plan.page_number).exists()
        ]
        cleaned = strip_furniture(page_texts, options.page_header_footer)
        content = compact_blank_lines(merge_paragraphs("\n\n".join(cleaned)))
        content = repair_chapter_headings(content)
        workdir.content_path.write_text(content, encoding="utf-8")
        chapters = split_chapters(content, options.chapter_split, options.fixed_chapter_pages)
        metadata = resolve_metadata(options, loader)
        epub_result = build_epub(
            chapters=chapters,
            assets_dir=workdir.assets_dir,
            output_path=options.output_path,
            metadata=metadata,
            toc_depth=options.toc_depth,
            cover=options.cover,
        )
        report.elapsed_sec = time.monotonic() - started
        report_path = options.report_path or options.output_path.with_suffix(".report.json")
        report.write(report_path)
        LOGGER.info(
            "convert_finished pages=%s ok=%s failed=%s chars=%s tables=%s images=%s elapsed=%.1fs",
            report.pages,
            report.ok_pages,
            len(report.failed_pages),
            report.chars,
            report.tables,
            report.images,
            report.elapsed_sec,
        )
        if temporary and not options.keep_workdir:
            shutil.rmtree(root, ignore_errors=True)
        return ConvertResult(
            report=report,
            content=content,
            workdir=workdir,
            engine=engine_name,
            report_path=report_path,
            epub=epub_result,
        )
    finally:
        loader.close()
