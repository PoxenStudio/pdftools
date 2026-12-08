import re
import uuid
from dataclasses import dataclass
from pathlib import Path

from ebooklib import epub
from markdown_it import MarkdownIt

from backend.epub.metadata import EpubMetadata
from backend.errors import EpubBuildError
from backend.postprocess.chapters import Chapter

IMAGE_MARKDOWN = re.compile(r"!\[([^\]]*)\]\((assets/[^)\s]+)\)")
IMAGE_TAG = re.compile(r'(<img[^>]+src=")(assets/[^"]+)(")')
MEDIA_TYPES = {
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".gif": "image/gif",
    ".webp": "image/webp",
}


@dataclass
class EpubResult:
    path: Path
    chapters: int
    images: int


def _markdown_renderer() -> MarkdownIt:
    return MarkdownIt("commonmark", {"html": True}).enable("table")


def _rewrite_images(text: str, assets_dir: Path, used: dict[str, Path]) -> str:
    def replace_markdown(match: re.Match[str]) -> str:
        source = match.group(2)
        path = assets_dir / Path(source).name
        if not path.exists():
            return match.group(0)
        used.setdefault(path.name, path)
        return f"![{match.group(1)}](images/{path.name})"

    def replace_tag(match: re.Match[str]) -> str:
        source = match.group(2)
        path = assets_dir / Path(source).name
        if not path.exists():
            return match.group(0)
        used.setdefault(path.name, path)
        return f"{match.group(1)}images/{path.name}{match.group(3)}"

    return IMAGE_TAG.sub(replace_tag, IMAGE_MARKDOWN.sub(replace_markdown, text))


def _add_images(book: epub.EpubBook, used: dict[str, Path]) -> None:
    for name, path in used.items():
        media_type = MEDIA_TYPES.get(path.suffix.lower(), "application/octet-stream")
        item = epub.EpubItem(
            uid=f"img_{path.stem}",
            file_name=f"images/{name}",
            media_type=media_type,
            content=path.read_bytes(),
        )
        book.add_item(item)


def _add_metadata(book: epub.EpubBook, metadata: EpubMetadata) -> None:
    book.set_identifier(str(uuid.uuid4()))
    book.set_title(metadata.title)
    book.set_language(metadata.language)
    if metadata.author:
        book.add_metadata("DC", "creator", metadata.author)
    if metadata.publisher:
        book.add_metadata("DC", "publisher", metadata.publisher)
    if metadata.date:
        book.add_metadata("DC", "date", metadata.date)
    if metadata.description:
        book.add_metadata("DC", "description", metadata.description)
    book.add_metadata("DC", "source", metadata.source)
    book.add_metadata("DC", "contributor", metadata.contributor)
    book.add_metadata(None, "meta", metadata.collection, {"property": "belongs-to-collection"})


def _chapter_html(index: int, chapter: Chapter, body: str) -> epub.EpubHtml:
    item = epub.EpubHtml(
        uid=f"chap_{index:03d}",
        file_name=f"chap_{index:03d}.xhtml",
        title=chapter.title,
        lang=None,
    )
    item.content = (
        "<!DOCTYPE html><html><head><meta charset=\"utf-8\"/>"
        "<link rel=\"stylesheet\" type=\"text/css\" href=\"style.css\"/></head>"
        f"<body><section class=\"chapter\">{body}</section></body></html>"
    )
    return item


def build_epub(
    chapters: list[Chapter],
    assets_dir: Path,
    output_path: Path,
    metadata: EpubMetadata,
    toc_depth: int = 2,
    cover: Path | None = None,
) -> EpubResult:
    if not chapters:
        raise EpubBuildError("no chapters to write")
    renderer = _markdown_renderer()
    book = epub.EpubBook()
    _add_metadata(book, metadata)

    style = epub.EpubItem(
        uid="style",
        file_name="style.css",
        media_type="text/css",
        content=Path(__file__).with_name("style.css").read_bytes(),
    )
    book.add_item(style)

    used_images: dict[str, Path] = {}
    spine: list[str] = ["nav"]
    toc: list = []
    for index, chapter in enumerate(chapters, start=1):
        markdown = _rewrite_images(chapter.markdown, assets_dir, used_images)
        body = renderer.render(markdown)
        item = _chapter_html(index, chapter, body)
        book.add_item(item)
        spine.append(item.id)
        if chapter.level <= toc_depth:
            toc.append(epub.Link(item.file_name, chapter.title, item.id))

    cover_path = cover if cover and Path(cover).exists() else next(iter(used_images.values()), None)
    cover_name = Path(cover_path).name if cover_path else ""
    _add_images(book, {name: path for name, path in used_images.items() if name != cover_name})
    if cover_path:
        book.set_cover(f"images/{cover_name}", Path(cover_path).read_bytes())

    book.toc = toc
    book.add_item(epub.EpubNav())
    book.add_item(epub.EpubNcx())
    book.spine = spine

    output_path.parent.mkdir(parents=True, exist_ok=True)
    try:
        epub.write_epub(
            str(output_path),
            book,
            {"epub3_pages": False, "raise_exceptions": True},
        )
        epub.read_epub(str(output_path))
    except Exception as exc:
        raise EpubBuildError(f"epub self-check failed: {exc}") from exc
    return EpubResult(path=output_path, chapters=len(chapters), images=len(used_images))
