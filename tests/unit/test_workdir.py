from pathlib import Path

from ocr_to_epub.workdir import Workdir, build_run_key


def test_run_key_is_stable_for_same_input(tmp_path: Path) -> None:
    source = tmp_path / "book.pdf"
    source.write_bytes(b"%PDF-1.4 sample")
    first = build_run_key(source, {"dpi": 250, "engine": "docling"})
    second = build_run_key(source, {"engine": "docling", "dpi": 250})
    assert first == second


def test_run_key_changes_with_parameters(tmp_path: Path) -> None:
    source = tmp_path / "book.pdf"
    source.write_bytes(b"%PDF-1.4 sample")
    first = build_run_key(source, {"dpi": 250})
    second = build_run_key(source, {"dpi": 150})
    assert first != second


def test_workdir_roundtrip(tmp_path: Path) -> None:
    workdir = Workdir(tmp_path, "abc").prepare()
    workdir.write_page(1, "第一页正文")
    workdir.append_record({"page": 1, "status": "ok"})
    assert workdir.read_page(1).startswith("<!-- page: 1 -->")
    assert workdir.completed_pages() == {1}
    assert workdir.merge_pages([1]).startswith("<!-- page: 1 -->")
