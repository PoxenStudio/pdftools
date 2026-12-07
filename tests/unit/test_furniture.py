from ocr_to_epub.postprocess.furniture import strip_furniture


def test_strip_furniture_removes_marked_blocks() -> None:
    page = "<!-- furniture: header -->页眉文字<!-- /furniture -->\n正文一\n<!-- furniture: footer -->页脚<!-- /furniture -->"
    cleaned = strip_furniture([page], "auto")
    assert "页眉文字" not in cleaned[0]
    assert "页脚" not in cleaned[0]
    assert "正文一" in cleaned[0]


def test_strip_furniture_removes_page_numbers_and_repeated_header() -> None:
    pages = [
        "MyBooks 读书\n第一章 开始\n正文一\n1",
        "MyBooks 读书\n正文二继续\n2",
        "MyBooks 读书\n正文三继续\n3",
    ]
    cleaned = strip_furniture(pages, "auto")
    assert all("MyBooks 读书" not in page for page in cleaned)
    assert all(page.strip() not in {"1", "2", "3"} for page in cleaned)
    assert "正文一" in cleaned[0]


def test_strip_furniture_keep_mode_changes_nothing() -> None:
    pages = ["页眉\n正文\n1"]
    assert strip_furniture(pages, "keep") == pages
