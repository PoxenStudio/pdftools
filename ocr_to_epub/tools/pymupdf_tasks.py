import html
import io
import json
import logging
import re
import zipfile
from pathlib import Path
from typing import Any

import fitz

from ocr_to_epub.tools.context import RunContext
from ocr_to_epub.tools.spec import (
    WATERMARK_KEYWORDS,
    ToolExecutionError,
    ToolValidationError,
    parse_page_range,
)

LOGGER = logging.getLogger("tools.pymupdf")
ANALYSIS_PAGE_LIMIT = 300
PREVIEW_LIMIT = 20
PREVIEW_ZOOM = 1.4
MIN_TEXT_LENGTH = 1
MAX_TEXT_LENGTH = 60
WHITE = (1.0, 1.0, 1.0)
XMP_FIELD = r"<{tag}[^>]*>(.*?)</{tag}>"
RDF_ITEM = re.compile(r"<rdf:li[^>]*>(.*?)</rdf:li>", re.DOTALL | re.IGNORECASE)


def open_pdf(path: Path, password: str | None = None) -> fitz.Document:
    try:
        document = fitz.open(path)
    except Exception as exc:
        raise ToolValidationError(f"无法打开 PDF: {exc}", "invalid_pdf") from exc
    if document.needs_pass:
        if not password:
            document.close()
            raise ToolValidationError("PDF 已加密，请提供打开密码", "password_required")
        if not document.authenticate(password):
            document.close()
            raise ToolValidationError("PDF 密码不正确", "invalid_password")
    return document


def pdf_page_count(path: Path, password: str | None = None) -> int:
    document = open_pdf(path, password)
    try:
        return document.page_count
    finally:
        document.close()


def _write_json(path: Path, data: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def _xmp_value(xmp: str, tag: str) -> str:
    match = re.search(XMP_FIELD.format(tag=re.escape(tag)), xmp, re.DOTALL | re.IGNORECASE)
    if not match:
        return ""
    items = RDF_ITEM.findall(match.group(1))
    value = items[0] if items else match.group(1)
    return html.unescape(re.sub(r"<[^>]+>", "", value)).strip()


def _metadata_payload(document: fitz.Document) -> dict[str, Any]:
    info = document.metadata or {}
    try:
        xmp = document.get_xml_metadata()
    except Exception:
        xmp = ""
    return {
        "pages": document.page_count,
        "version": getattr(document, "pdf_version", lambda: "")() or "",
        "encrypted": bool(document.needs_pass),
        "metadata": {
            "title": info.get("title", ""),
            "author": info.get("author", ""),
            "publisher": _xmp_value(xmp, "dc:publisher"),
            "date": _xmp_value(xmp, "dc:date") or info.get("creationDate", ""),
            "description": info.get("subject", ""),
        },
    }


def read_info(source: Path, output: Path) -> dict[str, Any]:
    document = open_pdf(source)
    try:
        payload = _metadata_payload(document)
    finally:
        document.close()
    payload["file"] = source.name
    payload["size"] = source.stat().st_size
    _write_json(output, payload)
    return payload


def update_metadata(source: Path, output: Path, options: dict[str, Any]) -> dict[str, Any]:
    if options.get("action") == "read":
        return read_info(source, output)
    document = open_pdf(source)
    try:
        current = document.metadata or {}
        metadata = {key: current.get(key, "") for key in ("title", "author", "subject", "keywords")}
        for field, key in (("title", "title"), ("author", "author"), ("description", "subject")):
            value = str(options.get(field) or "").strip()
            if value:
                metadata[key] = value
        if options.get("date"):
            metadata["creationDate"] = str(options["date"])
        document.set_metadata(metadata)
        xmp = _build_xmp(options)
        if xmp:
            document.set_xml_metadata(xmp)
        document.save(output, garbage=3, deflate=True)
    finally:
        document.close()
    return {"output": output.name, "size": output.stat().st_size}


def _build_xmp(options: dict[str, Any]) -> str:
    def esc(value: Any) -> str:
        return html.escape(str(value or "").strip())

    title = esc(options.get("title"))
    author = esc(options.get("author"))
    publisher = esc(options.get("publisher"))
    description = esc(options.get("description"))
    date = esc(options.get("date"))
    parts = []
    if title:
        parts.append(f"<dc:title><rdf:Alt><rdf:li xml:lang=\"x-default\">{title}</rdf:li></rdf:Alt></dc:title>")
    if author:
        parts.append(f"<dc:creator><rdf:Seq><rdf:li>{author}</rdf:li></rdf:Seq></dc:creator>")
    if publisher:
        parts.append(f"<dc:publisher><rdf:Seq><rdf:li>{publisher}</rdf:li></rdf:Seq></dc:publisher>")
    if description:
        parts.append(
            "<dc:description><rdf:Alt>"
            f"<rdf:li xml:lang=\"x-default\">{description}</rdf:li>"
            "</rdf:Alt></dc:description>"
        )
    if date:
        parts.append(f"<dc:date><rdf:Seq><rdf:li>{date}</rdf:li></rdf:Seq></dc:date>")
    if not parts:
        return ""
    return (
        "<?xpacket begin=\"\" id=\"W5M0MpCehiHzreSzNTczkc9d\"?>"
        "<x:xmpmeta xmlns:x=\"adobe:ns:meta/\">"
        "<rdf:RDF xmlns:rdf=\"http://www.w3.org/1999/02/22-rdf-syntax-ns#\">"
        "<rdf:Description rdf:about=\"\" "
        "xmlns:dc=\"http://purl.org/dc/elements/1.1/\" "
        "xmlns:xmp=\"http://ns.adobe.com/xap/1.0/\">"
        + "".join(parts)
        + "</rdf:Description></rdf:RDF></x:xmpmeta><?xpacket end=\"w\"?>"
    )


def add_page_numbers(
    source: Path, output: Path, options: dict[str, Any], ctx: RunContext
) -> dict[str, Any]:
    document = open_pdf(source)
    template = str(options.get("template") or "第 %d 页")
    position = str(options.get("position") or "bottom-center")
    font_size = int(options.get("font_size") or 12)
    try:
        pages = parse_page_range(options.get("pages", "all"), document.page_count)
        for index, page_number in enumerate(pages, start=1):
            ctx.report(index, len(pages), f"第 {page_number} 页")
            page = document[page_number - 1]
            text = template.replace("%d", str(page_number)).replace("{page}", str(page_number))
            fontname = "china-s" if re.search(r"[\u4e00-\u9fff]", text) else "helv"
            width = fitz.get_text_length(text, fontname=fontname, fontsize=font_size)
            margin = max(12, font_size)
            if position.endswith("left"):
                x = margin
            elif position.endswith("right"):
                x = page.rect.width - margin - width
            else:
                x = (page.rect.width - width) / 2
            if position.startswith("top"):
                y = margin + font_size
            elif position.startswith("bottom"):
                y = page.rect.height - margin
            else:
                y = (page.rect.height + font_size) / 2
            page.insert_text(
                (x, y),
                text,
                fontname=fontname,
                fontsize=font_size,
                color=(0.1, 0.1, 0.1),
            )
        document.save(output, garbage=3, deflate=True)
    finally:
        document.close()
    return {"output": output.name, "size": output.stat().st_size, "pages": len(pages)}


def extract_text(source: Path, output: Path, options: dict[str, Any], ctx: RunContext) -> dict[str, Any]:
    document = open_pdf(source)
    try:
        pages = parse_page_range(options.get("pages", "all"), document.page_count)
        content: list[str] = []
        with zipfile.ZipFile(output, "w", zipfile.ZIP_DEFLATED) as archive:
            for index, page_number in enumerate(pages, start=1):
                ctx.report(index, len(pages), f"第 {page_number} 页")
                text = document[page_number - 1].get_text("text")
                content.append(f"<!-- page: {page_number} -->\n{text}")
                archive.writestr(f"pages/{page_number:04d}.txt", text)
            archive.writestr("content.txt", "\n\n".join(content))
    finally:
        document.close()
    return {"output": output.name, "size": output.stat().st_size, "pages": len(pages)}


def extract_images(source: Path, output: Path, options: dict[str, Any], ctx: RunContext) -> dict[str, Any]:
    document = open_pdf(source)
    min_size = int(options.get("min_size") or 64)
    seen: set[int] = set()
    exported = 0
    try:
        pages = parse_page_range(options.get("pages", "all"), document.page_count)
        with zipfile.ZipFile(output, "w", zipfile.ZIP_DEFLATED) as archive:
            for index, page_number in enumerate(pages, start=1):
                ctx.report(index, len(pages), f"第 {page_number} 页")
                for seq, item in enumerate(document[page_number - 1].get_images(full=True), start=1):
                    xref = int(item[0])
                    if xref in seen:
                        continue
                    seen.add(xref)
                    try:
                        image = document.extract_image(xref)
                    except Exception:
                        continue
                    if image.get("width", 0) < min_size and image.get("height", 0) < min_size:
                        continue
                    suffix = image.get("ext", "png")
                    name = f"images/p{page_number:04d}-{seq:02d}.{suffix}"
                    archive.writestr(name, image["image"])
                    exported += 1
    finally:
        document.close()
    return {"output": output.name, "size": output.stat().st_size, "images": exported}


def pdf_to_images(source: Path, output: Path, options: dict[str, Any], ctx: RunContext) -> dict[str, Any]:
    document = open_pdf(source)
    dpi = int(options.get("dpi") or 150)
    image_format = options.get("format", "png")
    zoom = dpi / 72.0
    matrix = fitz.Matrix(zoom, zoom)
    exported = 0
    try:
        pages = parse_page_range(options.get("pages", "all"), document.page_count)
        with zipfile.ZipFile(output, "w", zipfile.ZIP_DEFLATED) as archive:
            for index, page_number in enumerate(pages, start=1):
                ctx.report(index, len(pages), f"第 {page_number} 页")
                pixmap = document[page_number - 1].get_pixmap(matrix=matrix, alpha=False)
                if image_format == "jpeg":
                    data = pixmap.tobytes("jpeg", jpg_quality=85)
                    suffix = "jpg"
                else:
                    data = pixmap.tobytes("png")
                    suffix = "png"
                archive.writestr(f"pages/{page_number:04d}.{suffix}", data)
                exported += 1
    finally:
        document.close()
    return {"output": output.name, "size": output.stat().st_size, "images": exported}


def images_to_pdf(inputs: list[Path], output: Path, options: dict[str, Any], ctx: RunContext) -> dict[str, Any]:
    document = fitz.open()
    a4 = options.get("page_size") == "a4"
    try:
        for index, path in enumerate(inputs, start=1):
            ctx.report(index, len(inputs), path.name)
            try:
                image = fitz.open(path)
            except Exception as exc:
                raise ToolValidationError(f"无法读取图片 {path.name}: {exc}", "invalid_image") from exc
            try:
                rect = image[0].rect
                width, height = (595, 842) if a4 else (rect.width, rect.height)
                page = document.new_page(width=width, height=height)
                page.insert_image(page.rect, filename=str(path), keep_proportion=True)
            finally:
                image.close()
        document.save(output, garbage=3, deflate=True)
    finally:
        document.close()
    return {"output": output.name, "size": output.stat().st_size, "pages": len(inputs)}


def analyze_watermarks(
    source: Path, output: Path, options: dict[str, Any], ctx: RunContext
) -> dict[str, Any]:
    document = open_pdf(source)
    try:
        total = document.page_count
        requested = parse_page_range(options.get("pages", "all"), total)
        pages = requested[:ANALYSIS_PAGE_LIMIT]
        candidates: dict[int, list[dict[str, Any]]] = {page: [] for page in pages}
        ocgs = {int(xref): info for xref, info in (document.get_ocgs() or {}).items()}
        for xref, info in ocgs.items():
            candidates.setdefault(pages[0] if pages else 1, []).append(
                {
                    "id": f"ocg-{xref}",
                    "type": "layer",
                    "label": info.get("name") or f"图层 {xref}",
                    "xref": xref,
                    "selected": True,
                }
            )
        occurrences: dict[str, dict[int, fitz.Rect]] = {}
        for index, page_number in enumerate(pages, start=1):
            page = document[page_number - 1]
            for seq, annot in enumerate(page.annots() or []):
                info = annot.info or {}
                candidates[page_number].append(
                    {
                        "id": f"annot-{page_number}-{seq}",
                        "type": "annotation",
                        "label": info.get("title") or str(annot.type[1]),
                        "rect": [round(value, 2) for value in annot.rect],
                        "selected": True,
                    }
                )
            for block in page.get_text("dict").get("blocks", []):
                if block.get("type") != 0:
                    continue
                for line in block.get("lines", []):
                    text = "".join(span.get("text", "") for span in line.get("spans", [])).strip()
                    if not MIN_TEXT_LENGTH <= len(text) <= MAX_TEXT_LENGTH:
                        continue
                    bucket = occurrences.setdefault(text, {})
                    if page_number not in bucket or len(bucket) < 500:
                        bucket[page_number] = fitz.Rect(line.get("bbox", (0, 0, 0, 0)))
            ctx.report(index, len(pages), f"第 {page_number} 页")
        threshold = max(2, (len(pages) + 1) // 2)
        frequent = {text for text, hits in occurrences.items() if len(hits) >= threshold}
        keyword_hits = {
            text
            for text in occurrences
            if any(keyword.lower() in text.lower() for keyword in WATERMARK_KEYWORDS)
        }
        for text in sorted(frequent | keyword_hits):
            for page_number, rect in occurrences[text].items():
                if page_number not in candidates:
                    continue
                candidates[page_number].append(
                    {
                        "id": f"text-{page_number}-{len(candidates[page_number])}",
                        "type": "text",
                        "label": text,
                        "rect": [round(value, 2) for value in rect],
                        "selected": False,
                    }
                )
        preview_dir = ctx.task_dir / "preview"
        preview_dir.mkdir(parents=True, exist_ok=True)
        preview_pages = [page for page in pages if candidates[page]][:PREVIEW_LIMIT]
        page_entries: list[dict[str, Any]] = []
        for page_number in pages:
            entry: dict[str, Any] = {"page": page_number, "candidates": candidates[page_number]}
            if page_number in preview_pages:
                page = document[page_number - 1]
                pixmap = page.get_pixmap(matrix=fitz.Matrix(PREVIEW_ZOOM, PREVIEW_ZOOM), alpha=False)
                preview_path = preview_dir / f"{page_number:04d}.png"
                pixmap.save(preview_path)
                entry["preview"] = f"preview/{page_number:04d}.png"
                entry["width"] = round(page.rect.width, 2)
                entry["height"] = round(page.rect.height, 2)
            if entry["candidates"] or "preview" in entry:
                page_entries.append(entry)
        analysis = {
            "schema_version": 1,
            "tool": "watermark-analyze",
            "page_count": total,
            "analyzed_pages": len(pages),
            "truncated": len(requested) > len(pages),
            "keywords": list(WATERMARK_KEYWORDS),
            "ocgs": [{"xref": xref, "name": info.get("name", "")} for xref, info in ocgs.items()],
            "pages": page_entries,
        }
        _write_json(output, analysis)
    finally:
        document.close()
    return {
        "output": output.name,
        "size": output.stat().st_size,
        "candidates": sum(len(page["candidates"]) for page in page_entries),
        "pages": len(page_entries),
    }


def remove_watermarks(
    source: Path, output: Path, options: dict[str, Any], ctx: RunContext
) -> dict[str, Any]:
    document = open_pdf(source)
    mode = options.get("mode", "auto")
    keywords = [item for item in options.get("keywords") or [] if item.strip()]
    rects = options.get("rects") or []
    removed_annotations = 0
    removed_ocgs = 0
    removed_hits = 0
    try:
        total = document.page_count
        pages = parse_page_range(options.get("pages", "all"), total)
        if mode in {"auto", "layer"} and options.get("remove_ocgs"):
            ocgs = list((document.get_ocgs() or {}).keys())
            if ocgs:
                try:
                    document.set_layer(-1, on=[], off=ocgs)
                    removed_ocgs = len(ocgs)
                except Exception as exc:
                    LOGGER.warning("ocg_hide_failed reason=%s", exc)
        for index, page_number in enumerate(pages, start=1):
            ctx.report(index, len(pages), f"第 {page_number} 页")
            page = document[page_number - 1]
            if mode in {"auto", "layer"} and options.get("remove_annotations"):
                for annot in list(page.annots() or []):
                    try:
                        page.delete_annot(annot)
                        removed_annotations += 1
                    except Exception:
                        continue
            targets: list[fitz.Rect] = []
            if mode in {"auto", "keyword"}:
                for keyword in keywords:
                    targets.extend(page.search_for(keyword))
            if mode in {"auto", "region"}:
                targets.extend(fitz.Rect(rect) for rect in rects)
            if targets:
                for rect in targets:
                    if rect.is_empty or rect.is_infinite:
                        continue
                    page.add_redact_annot(rect, fill=WHITE)
                try:
                    page.apply_redactions(images=fitz.PDF_REDACT_IMAGE_REMOVE)
                except TypeError:
                    page.apply_redactions()
                removed_hits += len(targets)
        document.save(output, garbage=3, deflate=True)
    finally:
        document.close()
    return {
        "output": output.name,
        "size": output.stat().st_size,
        "annotations": removed_annotations,
        "ocgs": removed_ocgs,
        "redactions": removed_hits,
    }


def merge_pdfs(inputs: list[Path], output: Path, ctx: RunContext) -> dict[str, Any]:
    merged = fitz.open()
    try:
        for index, path in enumerate(inputs, start=1):
            ctx.report(index, len(inputs), path.name)
            source = open_pdf(path)
            try:
                merged.insert_pdf(source)
            finally:
                source.close()
        pages = merged.page_count
        merged.save(output, garbage=3, deflate=True)
    finally:
        merged.close()
    return {"output": output.name, "size": output.stat().st_size, "pages": pages}
