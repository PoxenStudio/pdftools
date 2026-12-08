import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any


@dataclass
class PageRecord:
    page: int
    engine: str
    sec: float
    chars: int
    tables: int
    images: int
    headings: int = 0
    status: str = "ok"
    error: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "page": self.page,
            "engine": self.engine,
            "sec": round(self.sec, 3),
            "chars": self.chars,
            "tables": self.tables,
            "images": self.images,
            "headings": self.headings,
            "status": self.status,
            "error": self.error,
        }


@dataclass
class Report:
    input: str
    engine: str
    pages: int = 0
    ok_pages: int = 0
    failed_pages: list[int] = field(default_factory=list)
    fallback_pages: list[int] = field(default_factory=list)
    chars: int = 0
    headings: int = 0
    tables: int = 0
    images: int = 0
    elapsed_sec: float = 0.0
    per_page: list[PageRecord] = field(default_factory=list)

    def add(self, record: PageRecord) -> None:
        self.per_page.append(record)
        self.pages += 1
        if record.status == "fallback":
            self.fallback_pages.append(record.page)
            self.ok_pages += 1
        elif record.status == "ok":
            self.ok_pages += 1
        else:
            self.failed_pages.append(record.page)
        self.chars += record.chars
        self.headings += record.headings
        self.tables += record.tables
        self.images += record.images

    def to_dict(self) -> dict[str, Any]:
        return {
            "input": self.input,
            "engine": self.engine,
            "pages": self.pages,
            "ok_pages": self.ok_pages,
            "failed_pages": self.failed_pages,
            "fallback_pages": self.fallback_pages,
            "chars": self.chars,
            "headings": self.headings,
            "tables": self.tables,
            "images": self.images,
            "elapsed_sec": round(self.elapsed_sec, 1),
            "per_page": [record.to_dict() for record in self.per_page],
        }

    def write(self, path: Path) -> Path:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(self.to_dict(), ensure_ascii=False, indent=2), encoding="utf-8")
        return path
