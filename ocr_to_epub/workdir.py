import json
from pathlib import Path
from typing import Any

import xxhash


def file_hash(path: Path) -> str:
    digest = xxhash.xxh64()
    with Path(path).open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def build_run_key(input_path: Path, params: dict[str, Any]) -> str:
    payload = json.dumps(params, ensure_ascii=False, sort_keys=True, default=str)
    digest = xxhash.xxh64()
    digest.update(file_hash(input_path).encode())
    digest.update(payload.encode())
    return digest.hexdigest()


class Workdir:
    def __init__(self, root: Path, run_key: str) -> None:
        self.root = Path(root).expanduser()
        self.run_key = run_key
        self.path = self.root / run_key
        self.pages_dir = self.path / "pages"
        self.assets_dir = self.path / "assets"

    def prepare(self) -> "Workdir":
        self.path.mkdir(parents=True, exist_ok=True)
        self.pages_dir.mkdir(parents=True, exist_ok=True)
        self.assets_dir.mkdir(parents=True, exist_ok=True)
        return self

    @property
    def job_path(self) -> Path:
        return self.path / "job.json"

    @property
    def pages_index_path(self) -> Path:
        return self.path / "pages.jsonl"

    @property
    def content_path(self) -> Path:
        return self.path / "content.md"

    def write_job(self, data: dict[str, Any]) -> None:
        self.job_path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")

    def page_path(self, page_number: int) -> Path:
        return self.pages_dir / f"{page_number:04d}.md"

    def page_image_path(self, page_number: int) -> Path:
        return self.pages_dir / f"{page_number:04d}.png"

    def write_page(self, page_number: int, markdown: str) -> None:
        self.page_path(page_number).write_text(f"<!-- page: {page_number} -->\n{markdown}", encoding="utf-8")

    def read_page(self, page_number: int) -> str:
        return self.page_path(page_number).read_text(encoding="utf-8")

    def append_record(self, record: dict[str, Any]) -> None:
        with self.pages_index_path.open("a", encoding="utf-8") as stream:
            stream.write(json.dumps(record, ensure_ascii=False) + "\n")

    def read_records(self) -> list[dict[str, Any]]:
        if not self.pages_index_path.exists():
            return []
        records = []
        for line in self.pages_index_path.read_text(encoding="utf-8").splitlines():
            if line.strip():
                records.append(json.loads(line))
        return records

    def completed_pages(self) -> set[int]:
        return {
            int(record["page"])
            for record in self.read_records()
            if record.get("status") == "ok" and self.page_path(int(record["page"])).exists()
        }

    def merge_pages(self, page_numbers: list[int]) -> str:
        parts = []
        for page_number in page_numbers:
            if self.page_path(page_number).exists():
                parts.append(self.read_page(page_number).strip())
        content = "\n\n".join(parts)
        self.content_path.write_text(content, encoding="utf-8")
        return content
