import logging
import zipfile
from pathlib import Path
from typing import Any

import fitz

from ocr_to_epub.tools import pymupdf_tasks
from ocr_to_epub.tools.context import RunContext
from ocr_to_epub.tools.pdfcpu import Pdfcpu
from ocr_to_epub.tools.spec import (
    ToolExecutionError,
    ToolValidationError,
    get_tool_spec,
    page_selection,
    parse_page_range,
    validate_options,
)

LOGGER = logging.getLogger("tools.runner")
ZIP_TOOLS = {"extract-text", "extract-images", "pdf-to-images"}
JSON_TOOLS = {"info"}


def output_name(tool: str, options: dict[str, Any]) -> str:
    if tool in ZIP_TOOLS:
        return "output.zip"
    if tool in JSON_TOOLS:
        return "output.json"
    if tool == "watermark-analyze":
        return "analysis.json"
    if tool == "metadata" and options.get("action") == "read":
        return "output.json"
    return "output.pdf"


def media_type(path: Path) -> str:
    suffix = path.suffix.lower()
    if suffix == ".pdf":
        return "application/pdf"
    if suffix == ".zip":
        return "application/zip"
    if suffix == ".json":
        return "application/json"
    if suffix in {".png", ".jpg", ".jpeg"}:
        return f"image/{'jpeg' if suffix in {'.jpg', '.jpeg'} else 'png'}"
    return "application/octet-stream"


def run_tool(
    tool: str,
    inputs: list[Path],
    output: Path,
    options: dict[str, Any],
    ctx: RunContext,
    image: Path | None = None,
    pdfcpu: Pdfcpu | None = None,
) -> dict[str, Any]:
    spec = get_tool_spec(tool)
    normalized = validate_options(spec, options)
    if not inputs:
        raise ToolValidationError("缺少输入文件", "missing_input")
    if not spec.min_inputs <= len(inputs) <= spec.max_inputs:
        raise ToolValidationError(
            f"{spec.name}需要 {spec.min_inputs}~{spec.max_inputs} 个文件",
            "invalid_input_count",
        )
    for path in inputs:
        if not path.exists():
            raise ToolValidationError(f"输入文件不存在: {path.name}", "missing_input")
    output.parent.mkdir(parents=True, exist_ok=True)
    client = pdfcpu or Pdfcpu()
    total = 0 if tool == "decrypt" else _page_total(inputs[0])
    pages = _pages(normalized, total)
    selection = page_selection(str(normalized.get("pages") or "all"), total) if pages is not None else None
    workdir = ctx.task_dir / "segments"
    LOGGER.info("tool_start tool=%s inputs=%s output=%s", tool, len(inputs), output.name)
    result: dict[str, Any] = {}
    if tool == "merge":
        result = _merge(inputs, output, ctx, client)
    elif tool == "split":
        client.collect(inputs[0], output, selection or f"1-{total}")
        result = _pdf_result(output)
    elif tool == "rotate":
        client.rotate(inputs[0], output, str(normalized["angle"]), selection)
        result = _pdf_result(output)
    elif tool == "compress":
        client.optimize(inputs[0], output, normalized["mode"])
        result = _pdf_result(output)
    elif tool == "encrypt":
        _reject_encrypted(inputs[0])
        client.encrypt(inputs[0], output, normalized["user_password"], normalized.get("owner_password") or "")
        result = _pdf_result(output, password=normalized["user_password"])
    elif tool == "decrypt":
        client.decrypt(inputs[0], output, normalized["password"])
        result = _pdf_result(output, password=normalized["password"])
    elif tool == "watermark-add":
        _reject_encrypted(inputs[0])
        if image is not None:
            client.add_image_watermark(
                inputs[0],
                output,
                image,
                pages,
                total,
                workdir,
                normalized["position"],
                float(normalized["opacity"]),
                float(normalized["rotation"]),
            )
        else:
            text = str(normalized.get("text") or "").strip()
            if not text:
                raise ToolValidationError("请输入水印文字或上传水印图片", "missing_option")
            client.add_text_watermark(
                inputs[0],
                output,
                text,
                pages,
                total,
                workdir,
                normalized["position"],
                float(normalized["opacity"]),
                float(normalized["rotation"]),
                int(normalized["font_size"]),
            )
        result = _pdf_result(output)
    elif tool == "watermark-analyze":
        _reject_encrypted(inputs[0])
        result = pymupdf_tasks.analyze_watermarks(inputs[0], output, normalized, ctx)
    elif tool == "watermark-remove":
        _reject_encrypted(inputs[0])
        prepared = _strip_pdfcpu_watermark(inputs[0], normalized, pages, total, workdir, ctx, client)
        result = pymupdf_tasks.remove_watermarks(prepared, output, normalized, ctx)
    elif tool == "page-numbers":
        result = pymupdf_tasks.add_page_numbers(inputs[0], output, normalized, ctx)
        _validate_pdf(output)
    elif tool == "metadata":
        result = pymupdf_tasks.update_metadata(inputs[0], output, normalized)
        if normalized.get("action") != "read":
            _validate_pdf(output)
    elif tool == "extract-text":
        result = pymupdf_tasks.extract_text(inputs[0], output, normalized, ctx)
        _validate_zip(output)
    elif tool == "extract-images":
        result = pymupdf_tasks.extract_images(inputs[0], output, normalized, ctx)
        _validate_zip(output)
    elif tool == "pdf-to-images":
        result = pymupdf_tasks.pdf_to_images(inputs[0], output, normalized, ctx)
        _validate_zip(output)
    elif tool == "images-to-pdf":
        result = pymupdf_tasks.images_to_pdf(inputs, output, normalized, ctx)
        _validate_pdf(output)
    elif tool == "info":
        result = pymupdf_tasks.read_info(inputs[0], output)
        _validate_size(output)
    else:
        raise ToolValidationError(f"工具未实现: {tool}", "unknown_tool")
    if result and output.exists():
        result.setdefault("output", output.name)
        result["size"] = output.stat().st_size
    LOGGER.info("tool_done tool=%s output=%s size=%s", tool, output.name, result.get("size"))
    return result


def _page_total(path: Path) -> int:
    try:
        document = fitz.open(path)
    except Exception as exc:
        raise ToolValidationError(f"无法打开 PDF: {exc}", "invalid_pdf") from exc
    try:
        if document.needs_pass:
            raise ToolValidationError("PDF 已加密，请先使用解密工具", "encrypted_pdf")
        return document.page_count
    finally:
        document.close()


def _pages(options: dict[str, Any], total: int) -> list[int] | None:
    if "pages" not in options:
        return None
    return parse_page_range(str(options.get("pages") or "all"), total)


def _reject_encrypted(path: Path) -> None:
    document = fitz.open(path)
    try:
        if document.needs_pass:
            raise ToolValidationError("PDF 已加密，请先使用解密工具", "encrypted_pdf")
    finally:
        document.close()


def _merge(inputs: list[Path], output: Path, ctx: RunContext, client: Pdfcpu) -> dict[str, Any]:
    if client.available:
        client.merge(inputs, output)
        _validate_pdf(output)
        return _pdf_result(output)
    LOGGER.warning("pdfcpu_missing fallback=pymupdf")
    result = pymupdf_tasks.merge_pdfs(inputs, output, ctx)
    _validate_pdf(output)
    return result


def _strip_pdfcpu_watermark(
    source: Path,
    options: dict[str, Any],
    pages: list[int] | None,
    total: int,
    workdir: Path,
    ctx: RunContext,
    client: Pdfcpu,
) -> Path:
    if options.get("mode") not in {"auto", "layer"} or not client.available:
        return source
    temporary = ctx.task_dir / "pdfcpu-clean.pdf"
    temporary.unlink(missing_ok=True)
    try:
        client.remove_watermark(source, temporary, pages, total, workdir)
        if temporary.exists() and temporary.stat().st_size > 0:
            return temporary
    except ToolExecutionError as exc:
        LOGGER.warning("pdfcpu_watermark_remove_skipped reason=%s", exc)
    temporary.unlink(missing_ok=True)
    return source


def _pdf_result(output: Path, password: str | None = None) -> dict[str, Any]:
    document = fitz.open(output)
    try:
        if document.needs_pass and password:
            document.authenticate(password)
        pages = document.page_count if not document.needs_pass else None
    finally:
        document.close()
    return {"output": output.name, "size": output.stat().st_size, "pages": pages}


def _validate_pdf(path: Path) -> None:
    try:
        document = fitz.open(path)
    except Exception as exc:
        raise ToolExecutionError(f"输出 PDF 无法打开: {exc}") from exc
    try:
        if document.page_count <= 0:
            raise ToolExecutionError("输出 PDF 没有页面")
    finally:
        document.close()


def _validate_zip(path: Path) -> None:
    if not path.exists() or path.stat().st_size == 0:
        raise ToolExecutionError("输出压缩包为空")
    try:
        with zipfile.ZipFile(path):
            pass
    except zipfile.BadZipFile as exc:
        raise ToolExecutionError(f"输出压缩包损坏: {exc}") from exc


def _validate_size(path: Path) -> None:
    if not path.exists() or path.stat().st_size == 0:
        raise ToolExecutionError("输出文件为空")
