import os
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Protocol


def activate_engine_venv(env_var: str, default: str) -> None:
    root = Path(os.environ.get(env_var, default)).expanduser()
    if not root.is_dir():
        return
    for site in root.glob("lib/python*/site-packages"):
        if str(site) not in sys.path:
            sys.path.insert(0, str(site))
    bin_dir = str(root / "bin")
    if bin_dir not in os.environ.get("PATH", "").split(os.pathsep):
        os.environ["PATH"] = bin_dir + os.pathsep + os.environ.get("PATH", "")


def count_markdown(markdown: str) -> tuple[int, int]:
    headings = len(re.findall(r"^#{1,6}\s", markdown, flags=re.MULTILINE))
    tables = len(re.findall(r"<table\b", markdown, flags=re.IGNORECASE))
    return headings, tables


@dataclass(frozen=True)
class PageInput:
    page_number: int
    image_path: Path
    assets_dir: Path
    lang: str
    text: str = ""
    formula: bool = False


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
