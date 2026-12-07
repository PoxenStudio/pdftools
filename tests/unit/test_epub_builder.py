from pathlib import Path

from ebooklib import epub
from PIL import Image

from ocr_to_epub.epub.builder import build_epub
from ocr_to_epub.epub.metadata import EpubMetadata
from ocr_to_epub.postprocess.chapters import Chapter


def test_build_epub_with_chapter_and_image(tmp_path: Path) -> None:
    assets = tmp_path / "assets"
    assets.mkdir()
    Image.new("RGB", (20, 20), "white").save(assets / "img_0001_01.png")
    chapters = [
        Chapter(title="第一章", level=1, markdown="# 第一章\n\n正文\n\n![](assets/img_0001_01.png)"),
        Chapter(title="第二章", level=1, markdown="# 第二章\n\n更多正文"),
    ]
    output = tmp_path / "book.epub"
    result = build_epub(
        chapters=chapters,
        assets_dir=assets,
        output_path=output,
        metadata=EpubMetadata(title="测试书名", author="作者", publisher="出版社"),
    )
    assert result.chapters == 2
    assert result.images == 1
    book = epub.read_epub(str(output))
    assert book.get_metadata("DC", "title")[0][0] == "测试书名"
    assert book.get_metadata("DC", "creator")[0][0] == "作者"
    assert book.get_metadata("DC", "publisher")[0][0] == "出版社"
    assert book.get_metadata("DC", "source")[0][0] == "https://mybooks.top"
    assert book.get_metadata("DC", "contributor")[0][0] == "PoxenStudio"
    documents = [item.file_name for item in book.get_items() if item.get_type() == 9]
    assert "chap_001.xhtml" in documents
    images = [item.file_name for item in book.get_items() if item.file_name.startswith("images/")]
    assert "images/img_0001_01.png" in images
