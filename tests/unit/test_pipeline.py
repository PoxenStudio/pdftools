import zipfile
from pathlib import Path

import fitz

from backend.errors import UsageError
from backend.service.options import ConvertOptions
from backend.service.pipeline import convert


def _text_pdf(path: Path) -> None:
    document = fitz.open()
    page = document.new_page()
    text = "MyBooks PDF 转 EPUB 的文本层检测测试。" * 6
    page.insert_text((72, 72), text)
    document.save(path)
    document.close()


def _multipage_pdf(path: Path, pages: int = 3) -> None:
    document = fitz.open()
    for index in range(pages):
        page = document.new_page()
        text = f"PAGE{index + 1} " * 20
        page.insert_text((72, 72), text)
    document.save(path)
    document.close()


def test_drop_pages_removes_page_from_content(tmp_path: Path) -> None:
    source = tmp_path / "book.pdf"
    _multipage_pdf(source)
    result = convert(
        ConvertOptions(
            input_path=source,
            output_path=tmp_path / "book.epub",
            workdir=tmp_path / "work",
            drop_pages="2",
        )
    )
    assert result.report.pages == 2
    assert "PAGE2 " not in result.content
    assert "PAGE3 " in result.content


def test_skip_pages_writes_page_image(tmp_path: Path) -> None:
    source = tmp_path / "book.pdf"
    _multipage_pdf(source)
    result = convert(
        ConvertOptions(
            input_path=source,
            output_path=tmp_path / "book.epub",
            workdir=tmp_path / "work",
            skip_pages="2",
        )
    )
    record = result.report.per_page[1]
    assert record.page == 2
    assert record.engine == "image"
    assert "assets/page_0002.webp" in result.content
    with zipfile.ZipFile(result.epub.path) as archive:
        assert any(name.endswith("images/page_0002.webp") for name in archive.namelist())


def test_skip_pages_rejects_invalid_number(tmp_path: Path) -> None:
    source = tmp_path / "book.pdf"
    _multipage_pdf(source)
    try:
        convert(
            ConvertOptions(
                input_path=source,
                output_path=tmp_path / "book.epub",
                workdir=tmp_path / "work",
                skip_pages="9",
            )
        )
    except UsageError as exc:
        assert "页码超出范围" in str(exc)
    else:
        raise AssertionError("expected UsageError")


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
    assert result.epub.path.exists()
    assert result.epub.chapters == 1


def test_convert_resume_reuses_completed_pages(tmp_path: Path) -> None:
    source = tmp_path / "book.pdf"
    output = tmp_path / "book.epub"
    workdir = tmp_path / "work"
    _text_pdf(source)
    options = ConvertOptions(input_path=source, output_path=output, workdir=workdir)
    first = convert(options)
    second = convert(options)
    assert second.report.pages == 1
    assert second.report.ok_pages == 1
    assert second.report.per_page[0].page == 1
    assert second.epub.path.exists()
    assert first.workdir.run_key == second.workdir.run_key
