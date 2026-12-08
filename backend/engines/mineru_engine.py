import importlib.util
import json
import logging
import os
import re
import shutil
import subprocess
import tempfile
import time
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path
from typing import Any

from backend.config import DEFAULT_MODEL_DIR
from backend.engines.base import (
    PageArtifact,
    PageInput,
    activate_engine_venv,
    count_markdown,
)
from backend.errors import EngineUnavailable

LOGGER = logging.getLogger(__name__)
IMAGE_REF = re.compile(r"!\[([^\]]*)\]\(([^)]+)\)")
LANG_MAP = {"zh": "ch", "en": "en"}


def _package_version() -> str:
    for name in ("mineru", "magic-pdf"):
        try:
            return version(name)
        except PackageNotFoundError:
            continue
    return "unknown"


class MinerUEngine:
    name = "mineru"

    @property
    def version(self) -> str:
        return _package_version()

    def is_available(self) -> bool:
        activate_engine_venv("MINERU_VENV", "/opt/venv/mineru")
        return importlib.util.find_spec("mineru") is not None or shutil.which("mineru") is not None

    def convert(self, page: PageInput) -> PageArtifact:
        activate_engine_venv("MINERU_VENV", "/opt/venv/mineru")
        if not self.is_available():
            raise EngineUnavailable("mineru is not installed")
        started = time.monotonic()
        with tempfile.TemporaryDirectory(prefix="mineru-") as raw:
            output_dir = Path(raw)
            self._run_cli(page, output_dir)
            markdown = self._read_markdown(output_dir)
            if markdown is None:
                markdown = self._read_content_list(output_dir)
            if markdown is None:
                raise RuntimeError("MinerU 未产出可读的 Markdown")
            markdown, assets = self._collect_images(markdown, output_dir, page)
        headings, tables = count_markdown(markdown)
        return PageArtifact(
            markdown=markdown.strip(),
            engine=self.name,
            seconds=time.monotonic() - started,
            headings=headings,
            tables=tables,
            images=len(assets),
            assets=assets,
        )

    def _local_model_env(self) -> dict[str, str] | None:
        root = Path(os.environ.get("OCR_MODEL_DIR", str(DEFAULT_MODEL_DIR))).expanduser()
        pipeline = root / "mineru-pipeline"
        if not (pipeline / "models").is_dir():
            return None
        config = Path(tempfile.gettempdir()) / f"pdftools-mineru-{os.getpid()}.json"
        try:
            config.write_text(
                json.dumps({"models-dir": {"pipeline": str(pipeline)}}, ensure_ascii=False),
                encoding="utf-8",
            )
        except OSError:
            return None
        env = os.environ.copy()
        env["MINERU_MODEL_SOURCE"] = "local"
        env["MINERU_TOOLS_CONFIG_JSON"] = str(config)
        return env

    def _run_cli(self, page: PageInput, output_dir: Path) -> None:
        executable = shutil.which("mineru")
        if executable is None:
            raise RuntimeError("未找到 mineru 命令行入口")
        command = [
            executable,
            "-p",
            str(page.image_path),
            "-o",
            str(output_dir),
            "-b",
            "pipeline",
            "-l",
            LANG_MAP.get(page.lang, "ch"),
        ]
        completed = subprocess.run(
            command,
            capture_output=True,
            check=False,
            timeout=900,
            env=self._local_model_env(),
        )
        if completed.returncode != 0:
            tail = completed.stderr.decode("utf-8", errors="ignore")[-400:]
            raise RuntimeError(f"MinerU 退出码 {completed.returncode}: {tail}")

    def _read_markdown(self, output_dir: Path) -> str | None:
        candidates = sorted(output_dir.rglob("*.md"), key=lambda path: ("auto" not in path.parts, str(path)))
        for path in candidates:
            text = path.read_text(encoding="utf-8", errors="ignore").strip()
            if text:
                return text
        return None

    def _read_content_list(self, output_dir: Path) -> str | None:
        candidates = sorted(output_dir.rglob("content_list.json"))
        for path in candidates:
            try:
                items = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                continue
            if isinstance(items, list):
                text = _content_list_to_markdown(items)
                if text:
                    return text
        return None

    def _collect_images(
        self, markdown: str, output_dir: Path, page: PageInput
    ) -> tuple[str, list[Path]]:
        assets: list[Path] = []
        for index, match in enumerate(IMAGE_REF.finditer(markdown), start=1):
            source = match.group(2).strip()
            if source.startswith(("http://", "https://", "data:")):
                continue
            candidate = next(
                (path for path in output_dir.rglob(Path(source).name) if path.is_file()), None
            )
            if candidate is None:
                continue
            target = page.assets_dir / f"img_{page.page_number:04d}_mineru_{index:02d}{candidate.suffix}"
            shutil.copyfile(candidate, target)
            assets.append(target)
            markdown = markdown.replace(source, f"assets/{target.name}")
        return markdown, assets


def _content_list_to_markdown(items: list[Any]) -> str:
    lines: list[str] = []
    for item in items:
        if not isinstance(item, dict):
            continue
        kind = item.get("type")
        text = str(item.get("text") or item.get("table_body") or "").strip()
        if not text:
            continue
        if kind == "title":
            level = item.get("text_level")
            level = level if isinstance(level, int) and 1 <= level <= 6 else 1
            lines.append(f"{'#' * level} {text}")
        else:
            lines.append(text)
    return "\n\n".join(lines)
