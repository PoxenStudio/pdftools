from dataclasses import dataclass, field
from pathlib import Path
from typing import Protocol


@dataclass(frozen=True)
class PageInput:
    page_number: int
    image_path: Path
    assets_dir: Path
    lang: str
    text: str = ""


@dataclass
class PageArtifact:
    markdown: str
    engine: str
    seconds: float
    headings: int = 0
    tables: int = 0
    images: int = 0
    status: str = "ok"
    error: str = ""
    assets: list[Path] = field(default_factory=list)


class Engine(Protocol):
    name: str

    @property
    def version(self) -> str: ...

    def is_available(self) -> bool: ...

    def convert(self, page: PageInput) -> PageArtifact: ...
