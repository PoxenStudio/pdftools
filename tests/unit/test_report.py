from pathlib import Path

from ocr_to_epub.report import PageRecord, Report


def test_report_aggregates_records(tmp_path: Path) -> None:
    report = Report(input="book.pdf", engine="docling")
    report.add(PageRecord(page=1, engine="docling", sec=1.5, chars=100, tables=1, images=2, headings=1))
    report.add(PageRecord(page=2, engine="docling", sec=2.0, chars=0, tables=0, images=0, status="failed", error="boom"))
    payload = report.to_dict()
    assert payload["pages"] == 2
    assert payload["ok_pages"] == 1
    assert payload["failed_pages"] == [2]
    assert payload["chars"] == 100
    assert payload["tables"] == 1
    assert payload["images"] == 2
    assert payload["per_page"][1]["error"] == "boom"

    path = report.write(tmp_path / "report.json")
    assert path.exists()
    assert "book.pdf" in path.read_text(encoding="utf-8")
