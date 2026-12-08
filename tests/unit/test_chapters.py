from backend.postprocess.chapters import repair_chapter_headings, split_chapters


def test_repair_chapter_headings() -> None:
    content = (
        "# 前言\n\n## 第 章\n\n正文\n\n## 第 四 章\n\n正文\n\n## 第 五\n\n正文"
        "\n\n## 第 章 t\n\n正文"
    )
    repaired = repair_chapter_headings(content)
    assert "## 第一章" in repaired
    assert "## 第四章" in repaired
    assert "## 第五章" in repaired
    assert "## 第六章" in repaired
    assert "# 前言" in repaired


def test_repair_chapter_headings_keeps_plain_heading() -> None:
    content = "## 外婆\n\n正文"
    assert repair_chapter_headings(content) == content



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
