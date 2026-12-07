import json
import zipfile
from pathlib import Path

import fitz
import pytest
import xxhash
from PIL import Image

from ocr_to_epub.tools.context import RunContext
from ocr_to_epub.tools.pdfcpu import Pdfcpu
from ocr_to_epub.tools.runner import run_tool
from ocr_to_epub.tools.spec import ToolValidationError


def _context(tmp_path: Path) -> RunContext:
    return RunContext(task_dir=tmp_path, progress=lambda done, total, note: None, is_canceled=lambda: False)


def _pdf(path: Path, pages: int = 2) -> Path:
    document = fitz.open()
    for index in range(pages):
        page = document.new_page()
        page.insert_text((72, 72), f"page {index + 1}", fontsize=20)
        page.insert_text((72, 120), "DRAFT", fontsize=30, color=(1, 0, 0))
    document.set_metadata({"title": "T", "author": "A"})
    document.save(path)
    document.close()
    return path


def test_metadata_read_and_update(tmp_path: Path) -> None:
    source = _pdf(tmp_path / "a.pdf")
    ctx = _context(tmp_path)
    read_path = tmp_path / "meta.json"
    run_tool("metadata", [source], read_path, {"action": "read"}, ctx)
    data = json.loads(read_path.read_text(encoding="utf-8"))
    assert data["pages"] == 2
    assert data["metadata"]["title"] == "T"

    output = tmp_path / "updated.pdf"
    run_tool("metadata", [source], output, {"title": "New", "publisher": "Poxen"}, ctx)
    document = fitz.open(output)
    try:
        assert document.metadata["title"] == "New"
        assert "Poxen" in document.get_xml_metadata()
    finally:
        document.close()


def test_extract_text_writes_zip(tmp_path: Path) -> None:
    source = _pdf(tmp_path / "a.pdf")
    output = tmp_path / "text.zip"
    result = run_tool("extract-text", [source], output, {"pages": "1"}, _context(tmp_path))
    assert result["pages"] == 1
    with zipfile.ZipFile(output) as archive:
        names = set(archive.namelist())
        assert "content.txt" in names
        assert "pages/0001.txt" in names


def test_pdf_to_images(tmp_path: Path) -> None:
    source = _pdf(tmp_path / "a.pdf")
    output = tmp_path / "images.zip"
    result = run_tool("pdf-to-images", [source], output, {"dpi": 72, "format": "png"}, _context(tmp_path))
    assert result["images"] == 2
    with zipfile.ZipFile(output) as archive:
        assert len(archive.namelist()) == 2


def test_images_to_pdf(tmp_path: Path) -> None:
    image = tmp_path / "1.png"
    Image.new("RGB", (200, 300), "white").save(image)
    output = tmp_path / "images.pdf"
    result = run_tool("images-to-pdf", [image], output, {}, _context(tmp_path))
    assert result["pages"] == 1
    assert fitz.open(output).page_count == 1


def test_merge_falls_back_to_pymupdf(tmp_path: Path) -> None:
    first = _pdf(tmp_path / "a.pdf", 2)
    second = _pdf(tmp_path / "b.pdf", 3)
    output = tmp_path / "merged.pdf"
    client = Pdfcpu(binary=str(tmp_path / "missing"))
    result = run_tool("merge", [first, second], output, {}, _context(tmp_path), pdfcpu=client)
    assert result["pages"] == 5
    assert fitz.open(output).page_count == 5


def test_watermark_analyze_and_remove_keyword(tmp_path: Path) -> None:
    source = _pdf(tmp_path / "a.pdf", 2)
    ctx = _context(tmp_path)
    analysis_path = tmp_path / "analysis.json"
    run_tool("watermark-analyze", [source], analysis_path, {}, ctx)
    analysis = json.loads(analysis_path.read_text(encoding="utf-8"))
    candidates = [candidate for page in analysis["pages"] for candidate in page["candidates"]]
    assert any(candidate["label"] == "DRAFT" for candidate in candidates)

    output = tmp_path / "clean.pdf"
    run_tool(
        "watermark-remove",
        [source],
        output,
        {"keywords": ["DRAFT"], "confirm_authorized": True},
        ctx,
    )
    document = fitz.open(output)
    try:
        assert "DRAFT" not in document[0].get_text("text")
        assert "page 1" in document[0].get_text("text")
    finally:
        document.close()


def test_page_numbers_support_cjk_template(tmp_path: Path) -> None:
    source = _pdf(tmp_path / "a.pdf")
    output = tmp_path / "numbered.pdf"
    run_tool(
        "page-numbers",
        [source],
        output,
        {"template": "第 %d 页", "pages": "1", "position": "bottom-center"},
        _context(tmp_path),
    )
    document = fitz.open(output)
    try:
        assert "第 1 页" in document[0].get_text("text")
    finally:
        document.close()


def test_annotation_is_removed_without_touching_source(tmp_path: Path) -> None:
    source = tmp_path / "annotated.pdf"
    document = fitz.open()
    page = document.new_page()
    page.insert_text((72, 72), "body", fontsize=20)
    page.add_freetext_annot(fitz.Rect(50, 100, 240, 150), "MARK")
    document.save(source)
    document.close()
    before = xxhash.xxh3_64(source.read_bytes()).hexdigest()

    ctx = _context(tmp_path)
    analysis_path = tmp_path / "analysis.json"
    run_tool("watermark-analyze", [source], analysis_path, {}, ctx)
    analysis = json.loads(analysis_path.read_text(encoding="utf-8"))
    annotations = [
        candidate
        for page_data in analysis["pages"]
        for candidate in page_data["candidates"]
        if candidate["type"] == "annotation"
    ]
    assert annotations

    output = tmp_path / "clean.pdf"
    run_tool("watermark-remove", [source], output, {"confirm_authorized": True}, ctx)
    cleaned = fitz.open(output)
    try:
        assert not list(cleaned[0].annots() or [])
    finally:
        cleaned.close()
    assert xxhash.xxh3_64(source.read_bytes()).hexdigest() == before


def test_encrypted_pdf_is_rejected(tmp_path: Path) -> None:
    source = _pdf(tmp_path / "a.pdf")
    encrypted = tmp_path / "locked.pdf"
    document = fitz.open(source)
    document.save(encrypted, encryption=fitz.PDF_ENCRYPT_AES_256, user_pw="secret")
    document.close()
    with pytest.raises(ToolValidationError) as error:
        run_tool("extract-text", [encrypted], tmp_path / "out.zip", {}, _context(tmp_path))
    assert error.value.code == "encrypted_pdf"
