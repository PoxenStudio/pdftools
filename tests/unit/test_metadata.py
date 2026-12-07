from pathlib import Path

import fitz

from ocr_to_epub.epub.metadata import normalize_date, resolve_metadata
from ocr_to_epub.pdf.loader import PdfLoader
from ocr_to_epub.service.options import ConvertOptions


def _pdf_with_metadata(path: Path) -> None:
    document = fitz.open()
    document.new_page()
    document.set_metadata(
        {
            "title": "PDF 标题",
            "author": "PDF 作者",
            "subject": "PDF 简介",
            "creationDate": "D:20240102120000+08'00'",
        }
    )
    document.save(path)
    document.close()


def test_resolve_metadata_reads_pdf_info(tmp_path: Path) -> None:
    source = tmp_path / "book.pdf"
    _pdf_with_metadata(source)
    options = ConvertOptions(input_path=source, output_path=tmp_path / "book.epub")
    with PdfLoader(source) as loader:
        metadata = resolve_metadata(options, loader)
    assert metadata.title == "PDF 标题"
    assert metadata.author == "PDF 作者"
    assert metadata.publisher == ""
    assert metadata.date == "2024-01-02"
    assert metadata.description == "PDF 简介"
    assert metadata.source == "https://mybooks.top"


def test_resolve_metadata_explicit_values_win(tmp_path: Path) -> None:
    source = tmp_path / "book.pdf"
    _pdf_with_metadata(source)
    options = ConvertOptions(
        input_path=source,
        output_path=tmp_path / "book.epub",
        title="显式标题",
        author="显式作者",
        publisher="显式出版社",
    )
    with PdfLoader(source) as loader:
        metadata = resolve_metadata(options, loader)
    assert metadata.title == "显式标题"
    assert metadata.author == "显式作者"
    assert metadata.publisher == "显式出版社"


def test_normalize_date() -> None:
    assert normalize_date("D:20240102120000+08'00'") == "2024-01-02"
    assert normalize_date("2024-01-02T10:00:00") == "2024-01-02"
    assert normalize_date("") == ""
