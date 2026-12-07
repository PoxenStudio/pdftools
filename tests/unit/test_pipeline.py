from pathlib import Path

import fitz

from ocr_to_epub.service.options import ConvertOptions
from ocr_to_epub.service.pipeline import convert


def _text_pdf(path: Path) -> None:
    document = fitz.open()
    page = document.new_page()
    text = "MyBooks PDF 转 EPUB 的文本层检测测试。" * 6
    page.insert_text((72, 72), text)
    document.save(path)
    document.close()


def test_convert_text_pdf_writes_content_and_report(tmp_path: Path) -> None:
    source = tmp_path / "book.pdf"
    output = tmp_path / "book.epub"
    workdir = tmp_path / "work"
    _text_pdf(source)

    result = convert(
        ConvertOptions(
            input_path=source,
            output_path=output,
            workdir=workdir,
            keep_workdir=True,
        )
    )

    assert result.report.pages == 1
    assert result.report.ok_pages == 1
    assert result.report.engine == "text"
    assert "MyBooks" in result.content
    assert result.workdir.content_path.exists()
    assert (workdir / result.workdir.run_key / "pages" / "0001.md").exists()
    assert result.report_path.exists()
