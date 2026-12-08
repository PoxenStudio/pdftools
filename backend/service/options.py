from dataclasses import dataclass
from pathlib import Path

from backend.config import DEFAULT_DPI, DEFAULT_MODEL_DIR


@dataclass(frozen=True)
class ConvertOptions:
    input_path: Path
    output_path: Path
    engine: str = "auto"
    fallback: bool = False
    allow_remote: bool = False
    dpi: int = DEFAULT_DPI
    lang: str = "zh"
    toc_depth: int = 2
    title: str | None = None
    author: str | None = None
    publisher: str | None = None
    date: str | None = None
    description: str | None = None
    cover: Path | None = None
    jobs: int = 1
    model_dir: Path = DEFAULT_MODEL_DIR
    auto_download_models: bool = True
    model_mirror: str = "auto"
    model_mirror_url: str = ""
    workdir: Path | None = None
    keep_workdir: bool = False
    resume: bool = True
    report_path: Path | None = None
    max_pages: int = 0
    no_images: bool = False
    no_tables: bool = False
    formula: bool = False
    chapter_split: str = "auto"
    fixed_chapter_pages: int = 20
    page_header_footer: str = "auto"
    skip_pages: str = ""
    drop_pages: str = ""
    log_level: str = "INFO"
