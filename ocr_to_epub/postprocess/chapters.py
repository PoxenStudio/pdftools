import re
from dataclasses import dataclass

HEADING = re.compile(r"^(#{1,6})\s+(.+?)\s*$")
CHAPTER_PATTERN = re.compile(
    r"^(第[一二三四五六七八九十百千0-9]+[章节卷篇]|Chapter\s+\d+)\s*[:：.、]?\s*(.*)$",
    re.IGNORECASE,
)
PAGE_MARK = re.compile(r"^<!--\s*page:\s*(\d+)\s*-->\s*$")


@dataclass
class Chapter:
    title: str
    level: int
    markdown: str
    page_start: int = 0


def _clean(markdown: str) -> str:
    lines = [line for line in markdown.splitlines() if not PAGE_MARK.match(line)]
    return "\n".join(lines).strip()


def _split_heading(content: str) -> list[Chapter]:
    chapters: list[Chapter] = []
    title = "前言"
    level = 1
    buffer: list[str] = []
    for line in content.splitlines():
        match = HEADING.match(line)
        if match and len(match.group(1)) <= 2:
            body = _clean("\n".join(buffer))
            if body:
                chapters.append(Chapter(title=title, level=level, markdown=body))
            title = match.group(2).strip()
            level = len(match.group(1))
            buffer = [line]
        else:
            buffer.append(line)
    body = _clean("\n".join(buffer))
    if body:
        chapters.append(Chapter(title=title, level=level, markdown=body))
    return chapters


def _split_regex(content: str) -> list[Chapter]:
    chapters: list[Chapter] = []
    title = "前言"
    buffer: list[str] = []
    for line in content.splitlines():
        match = CHAPTER_PATTERN.match(line.strip())
        if match:
            body = _clean("\n".join(buffer))
            if body:
                chapters.append(Chapter(title=title, level=1, markdown=body))
            title = line.strip()
            buffer = [line]
        else:
            buffer.append(line)
    body = _clean("\n".join(buffer))
    if body:
        chapters.append(Chapter(title=title, level=1, markdown=body))
    return chapters


def _split_fixed(content: str, pages_per_chapter: int) -> list[Chapter]:
    grouped: list[tuple[str, list[str]]] = []
    current_title = "正文"
    current: list[str] = []
    page_count = 0
    for line in content.splitlines():
        match = PAGE_MARK.match(line)
        if match:
            page_count += 1
            if current and page_count > 1 and (page_count - 1) % pages_per_chapter == 0:
                grouped.append((current_title, current))
                current = []
                current_title = f"第 {len(grouped) + 1} 部分"
            continue
        current.append(line)
    if current:
        grouped.append((current_title, current))
    if not grouped:
        return []
    if len(grouped) == 1:
        grouped[0] = ("正文", grouped[0][1])
    return [
        Chapter(title=title, level=1, markdown=_clean("\n".join(lines)))
        for title, lines in grouped
        if _clean("\n".join(lines))
    ]


def split_chapters(content: str, mode: str = "auto", fixed_pages: int = 20) -> list[Chapter]:
    if mode in {"auto", "heading"}:
        chapters = _split_heading(content)
        if chapters and (mode == "heading" or any(chapter.title != "前言" for chapter in chapters)):
            return chapters
    if mode in {"auto", "regex"}:
        chapters = _split_regex(content)
        if chapters and (mode == "regex" or len(chapters) > 1):
            return chapters
    if mode in {"auto", "fixed"}:
        return _split_fixed(content, max(1, fixed_pages))
    return [Chapter(title="正文", level=1, markdown=_clean(content))] if content.strip() else []
