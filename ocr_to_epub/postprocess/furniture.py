import math
import re

FURNITURE_BLOCK = re.compile(
    r"<!--\s*furniture:\s*(?:header|footer)\s*-->.*?<!--\s*/furniture\s*-->",
    re.DOTALL | re.IGNORECASE,
)
PAGE_NUMBER_PATTERNS = (
    re.compile(r"^\d{1,4}$"),
    re.compile(r"^[ivxlcdmIVXLCDM]+$"),
    re.compile(r"^第\s*\d+\s*页$"),
)
SKIP_PREFIXES = ("#", "!", "<", "|", "-", "*", ">")


def _page_number(line: str) -> bool:
    stripped = line.strip()
    return any(pattern.match(stripped) for pattern in PAGE_NUMBER_PATTERNS)


def _candidate(line: str) -> bool:
    stripped = line.strip()
    if not stripped or len(stripped) > 40:
        return False
    if stripped.startswith(SKIP_PREFIXES):
        return False
    return not _page_number(stripped)


def _repeated_lines(pages: list[str]) -> set[str]:
    if len(pages) < 2:
        return set()
    counter: dict[str, int] = {}
    for page in pages:
        lines = [line.strip() for line in page.splitlines() if line.strip()]
        edges = lines[:3] + lines[-3:]
        for line in set(edges):
            if _candidate(line):
                counter[line] = counter.get(line, 0) + 1
    threshold = max(2, math.ceil(len(pages) * 0.5))
    return {line for line, count in counter.items() if count >= threshold}


def _strip_page_numbers(page: str) -> str:
    lines = page.splitlines()
    for index in range(len(lines)):
        if lines[index].strip():
            if _page_number(lines[index]):
                lines[index] = ""
            break
    for index in range(len(lines) - 1, -1, -1):
        if lines[index].strip():
            if _page_number(lines[index]):
                lines[index] = ""
            break
    return "\n".join(lines)


def strip_furniture(pages: list[str], mode: str = "auto") -> list[str]:
    if mode == "keep":
        return pages
    repeated = _repeated_lines(pages)
    cleaned = []
    for page in pages:
        text = FURNITURE_BLOCK.sub("", page)
        text = _strip_page_numbers(text)
        if mode == "auto":
            text = "\n".join(
                line for line in text.splitlines() if line.strip() not in repeated
            )
        cleaned.append(text)
    return cleaned
