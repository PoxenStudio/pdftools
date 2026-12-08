from dataclasses import dataclass
from pathlib import Path

import fitz

from backend.errors import UsageError

MIN_TEXT_CHARS = 50
MIN_PRINTABLE_RATIO = 0.6


@dataclass(frozen=True)
class PagePlan:
    page_number: int
    needs_ocr: bool
    text: str
    chars: int
    printable_ratio: float
    reason: str


def evaluate_text(text: str) -> tuple[int, float, str]:
    visible = [char for char in text if not char.isspace()]
    chars = len(visible)
    if chars == 0:
        return 0, 0.0, "empty"
    printable = sum(1 for char in visible if char.isprintable())
    ratio = printable / chars
    if "\ufffd" in text or "\x00" in text:
        return chars, ratio, "replacement"
    if chars < MIN_TEXT_CHARS:
        return chars, ratio, "too_short"
    if ratio < MIN_PRINTABLE_RATIO:
        return chars, ratio, "low_printable"
    return chars, ratio, "ok"


def plan_page(page: fitz.Page, page_number: int) -> PagePlan:
    text = page.get_text("text")
    chars, ratio, reason = evaluate_text(text)
    return PagePlan(
        page_number=page_number,
        needs_ocr=reason != "ok",
        text=text,
        chars=chars,
        printable_ratio=ratio,
        reason=reason,
    )


def parse_page_selection(spec: str, page_count: int) -> set[int]:
    text = (spec or "").strip()
    if not text:
        return set()
    pages: set[int] = set()
    for token in (item.strip() for item in text.split(",")):
        if not token:
            continue
        try:
            number = int(token)
        except ValueError as exc:
            raise ValueError(f"页码格式不正确：{token}") from exc
        if number == 0:
            raise ValueError("页码不能为 0")
        page = number if number > 0 else page_count + number + 1
        if not 1 <= page <= page_count:
            raise ValueError(f"页码超出范围：{token}（共 {page_count} 页）")
        pages.add(page)
    return pages


class PdfLoader:
    def __init__(self, path: Path) -> None:
        self.path = Path(path).expanduser()
        if not self.path.exists():
            raise UsageError(f"input not found: {self.path}")
        if self.path.suffix.lower() != ".pdf":
            raise UsageError(f"input is not a pdf: {self.path}")
        self._doc = fitz.open(self.path)
        if self._doc.needs_pass:
            self._doc.close()
            raise UsageError(f"encrypted pdf is not supported: {self.path}")

    @property
    def page_count(self) -> int:
        return self._doc.page_count

    def plan(self, max_pages: int = 0) -> list[PagePlan]:
        count = self.page_count if max_pages <= 0 else min(self.page_count, max_pages)
        plans = []
        for index in range(count):
            plans.append(plan_page(self._doc.load_page(index), index + 1))
        return plans

    def sample_text_ratio(self, sample_size: int = 10, stride: int = 20) -> float:
        if self.page_count == 0:
            return 0.0
        indexes = set(range(min(sample_size, self.page_count)))
        indexes.update(range(0, self.page_count, stride))
        healthy = 0
        for index in sorted(indexes):
            _, _, reason = evaluate_text(self._doc.load_page(index).get_text("text"))
            if reason == "ok":
                healthy += 1
        return healthy / len(indexes)

    def page(self, page_number: int) -> fitz.Page:
        return self._doc.load_page(page_number - 1)

    def metadata(self) -> dict[str, str]:
        return {key: value for key, value in self._doc.metadata.items() if value}

    def xmp_metadata(self) -> str:
        return self._doc.get_xml_metadata() or ""

    def close(self) -> None:
        self._doc.close()

    def __enter__(self) -> "PdfLoader":
        return self

    def __exit__(self, exc_type, exc, traceback) -> None:
        self.close()
