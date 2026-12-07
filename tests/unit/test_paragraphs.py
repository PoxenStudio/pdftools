from ocr_to_epub.postprocess.paragraphs import compact_blank_lines, merge_paragraphs


def test_merge_chinese_lines_without_sentence_end() -> None:
    text = "这是第一行\n这是第二行。\n\n下一段"
    merged = merge_paragraphs(text)
    assert "这是第一行这是第二行。" in merged
    assert "\n\n下一段" in merged


def test_merge_english_hyphen() -> None:
    merged = merge_paragraphs("inter-\nnational standard")
    assert "international standard" in merged


def test_heading_is_not_merged() -> None:
    merged = merge_paragraphs("# 第一章\n正文开始")
    assert "# 第一章\n正文开始" in merged


def test_sentence_end_breaks_paragraph() -> None:
    merged = merge_paragraphs("第一段结束。\n第二段开始。")
    assert "第一段结束。\n第二段开始。" in merged


def test_compact_blank_lines() -> None:
    assert compact_blank_lines("a\n\n\n\nb") == "a\n\nb"
