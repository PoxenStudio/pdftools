from pathlib import Path

import fitz

from ocr_to_epub.pdf.loader import evaluate_text, plan_page


def test_evaluate_text_accepts_normal_chinese() -> None:
    text = "这是一段正常的中文正文，用于验证文字层质量判断是否可靠。" * 2
    chars, ratio, reason = evaluate_text(text)
    assert chars > 50
    assert ratio == 1.0
    assert reason == "ok"


def test_evaluate_text_rejects_short_text() -> None:
    chars, ratio, reason = evaluate_text("只有几个字")
    assert chars == 5
    assert reason == "too_short"


def test_evaluate_text_rejects_replacement_char() -> None:
    text = "正文中出现乱码\ufffd" * 30
    _, _, reason = evaluate_text(text)
    assert reason == "replacement"


def test_plan_page_detects_text_layer(tmp_path: Path) -> None:
    path = tmp_path / "text.pdf"
    document = fitz.open()
    page = document.new_page()
    page.insert_text((72, 72), "Normal text layer content " * 4)
    document.save(path)
    document.close()

    document = fitz.open(path)
    plan = plan_page(document.load_page(0), 1)
    document.close()
    assert plan.needs_ocr is False
    assert plan.reason == "ok"
    assert plan.chars > 50


def test_plan_page_marks_blank_page_for_ocr(tmp_path: Path) -> None:
    path = tmp_path / "blank.pdf"
    document = fitz.open()
    document.new_page()
    document.save(path)
    document.close()

    document = fitz.open(path)
    plan = plan_page(document.load_page(0), 1)
    document.close()
    assert plan.needs_ocr is True
    assert plan.reason == "empty"
