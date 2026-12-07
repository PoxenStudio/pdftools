from ocr_to_epub.postprocess.chapters import split_chapters


def test_split_by_heading() -> None:
    content = "# 第一章\n\n内容一\n\n## 第一节\n\n内容二\n\n# 第二章\n\n内容三"
    chapters = split_chapters(content, "heading")
    assert [chapter.title for chapter in chapters] == ["第一章", "第一节", "第二章"]
    assert chapters[0].level == 1


def test_split_by_regex_when_no_heading() -> None:
    content = "前言内容\n\n第一章 开始\n\n内容一\n\n第二章 继续\n\n内容二"
    chapters = split_chapters(content, "auto")
    assert [chapter.title for chapter in chapters] == ["前言", "第一章 开始", "第二章 继续"]


def test_split_fixed_pages() -> None:
    content = "<!-- page: 1 -->\n第一页\n<!-- page: 2 -->\n第二页\n<!-- page: 3 -->\n第三页"
    chapters = split_chapters(content, "fixed", fixed_pages=2)
    assert len(chapters) == 2
    assert "第一页" in chapters[0].markdown
    assert "第三页" in chapters[1].markdown
