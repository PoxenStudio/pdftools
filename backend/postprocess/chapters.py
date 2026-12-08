import re
from dataclasses import dataclass

HEADING = re.compile(r"^(#{1,6})\s+(.+?)\s*$")
CHAPTER_PATTERN = re.compile(
    r"^(第[一二三四五六七八九十百千0-9]+[章节卷篇]|Chapter\s+\d+)\s*[:：.、]?\s*(.*)$",
    re.IGNORECASE,
)
PAGE_MARK = re.compile(r"^<!--\s*page:\s*(\d+)\s*-->\s*$")
CJK_GAP = re.compile(r"(?<=[\u4e00-\u9fff])\s+(?=[\u4e00-\u9fff])")
CHAPTER_NO = re.compile(r"^第([一二三四五六七八九十百千0-9]+)([章节卷篇])")
CHAPTER_BLANK = re.compile(r"^第([章节卷篇])[^\u4e00-\u9fff]*$")
CHAPTER_NO_UNIT = re.compile(r"^第([一二三四五六七八九十百千0-9]+)[^\u4e00-\u9fff]*$")
CN_DIGITS = "零一二三四五六七八九"
CN_UNITS = {"十": 10, "百": 100, "千": 1000}


@dataclass
class Chapter:
    title: str
    level: int
    markdown: str
    page_start: int = 0


def _cn_to_int(text: str) -> int | None:
    if text.isdigit():
        return int(text)
    total = 0
    number = 0
    for char in text:
        if char in CN_DIGITS:
            number = CN_DIGITS.index(char)
        elif char in CN_UNITS:
            total += (number or 1) * CN_UNITS[char]
            number = 0
        else:
            return None
    return total + number


def _int_to_cn(value: int) -> str:
    if value < 10:
        return CN_DIGITS[value]
    if value < 20:
        return "十" + (CN_DIGITS[value - 10] if value > 10 else "")
    if value < 100:
        tens, ones = divmod(value, 10)
        return CN_DIGITS[tens] + "十" + (CN_DIGITS[ones] if ones else "")
    return str(value)


def repair_chapter_headings(content: str) -> str:
    index = 0
    lines: list[str] = []
    for line in content.splitlines():
        match = HEADING.match(line)
        if not match:
            lines.append(line)
            continue
        hashes, text = match.group(1), CJK_GAP.sub("", match.group(2))
        explicit = CHAPTER_NO.match(text)
        if explicit:
            value = _cn_to_int(explicit.group(1))
            if value:
                index = value
        else:
            blank = CHAPTER_BLANK.match(text)
            if blank:
                index += 1
                text = f"第{_int_to_cn(index)}{blank.group(1)}"
            else:
                no_unit = CHAPTER_NO_UNIT.match(text)
                if no_unit:
                    value = _cn_to_int(no_unit.group(1))
                    if value:
                        index = value
                        text = f"第{_int_to_cn(value)}章"
        lines.append(f"{hashes} {text}")
    return "\n".join(lines)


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
