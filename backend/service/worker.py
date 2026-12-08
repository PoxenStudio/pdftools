import argparse
import json
import logging
import os
import sys
from pathlib import Path
from typing import Any

from backend.errors import AppError
from backend.log import setup_logging
from backend.service.options import ConvertOptions
from backend.service.pipeline import convert

LOGGER = logging.getLogger("worker")


class EventWriter:
    def __init__(self, path: Path) -> None:
        self.path = path
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.stream = self.path.open("a", encoding="utf-8")

    def emit(self, event: dict[str, Any]) -> None:
        self.stream.write(json.dumps(event, ensure_ascii=False) + "\n")
        self.stream.flush()

    def close(self) -> None:
        self.stream.close()


def _build_options(spec: dict[str, Any], job_dir: Path) -> ConvertOptions:
    metadata = spec.get("metadata") or {}
    return ConvertOptions(
        input_path=job_dir / spec.get("input", "input.pdf"),
        output_path=job_dir / spec.get("output", "output.epub"),
        engine=spec.get("engine", "auto"),
        fallback=bool(spec.get("fallback", False)),
        allow_remote=bool(spec.get("allow_remote", False)),
        dpi=int(spec.get("dpi", 250)),
        lang=spec.get("lang", "zh"),
        toc_depth=int(spec.get("toc_depth", 2)),
        title=metadata.get("title") or None,
        author=metadata.get("author") or None,
        publisher=metadata.get("publisher") or None,
        date=metadata.get("date") or None,
        description=metadata.get("description") or None,
        model_dir=Path(spec.get("model_dir", "/models")),
        auto_download_models=bool(spec.get("auto_download_models", True)),
        model_mirror=spec.get("model_mirror", "auto"),
        model_mirror_url=spec.get("model_mirror_url", ""),
        workdir=job_dir / spec.get("workdir", "workdir"),
        keep_workdir=True,
        resume=bool(spec.get("resume", True)),
        report_path=job_dir / spec.get("report", "output.report.json"),
        max_pages=int(spec.get("max_pages", 0)),
        no_images=bool(spec.get("no_images", False)),
        no_tables=bool(spec.get("no_tables", False)),
        formula=bool(spec.get("formula", False)),
        chapter_split=spec.get("chapter_split", "auto"),
        fixed_chapter_pages=int(spec.get("fixed_chapter_pages", 20)),
        page_header_footer=spec.get("page_header_footer", "auto"),
        skip_pages=spec.get("skip_pages", ""),
        drop_pages=spec.get("drop_pages", ""),
        log_level=spec.get("log_level", "INFO"),
    )


def run(job_dir: Path) -> int:
    spec_path = job_dir / "worker.json"
    spec = json.loads(spec_path.read_text(encoding="utf-8"))
    setup_logging(spec.get("log_level", "INFO"), log_dir=job_dir, name="app", console=False, rotate=False)
    events = EventWriter(job_dir / "events.jsonl")
    options = _build_options(spec, job_dir)
    os.environ["OCR_MODEL_DIR"] = str(options.model_dir)
    LOGGER.info(
        "worker_start engine=%s dpi=%s lang=%s allow_remote=%s",
        options.engine,
        options.dpi,
        options.lang,
        options.allow_remote,
    )

    def progress(index: int, total: int, record) -> None:
        events.emit(
            {
                "type": "progress",
                "done": index,
                "total": total,
                "page": record.page,
                "engine": record.engine,
                "status": record.status,
                "chars": record.chars,
                "tables": record.tables,
                "images": record.images,
                "sec": round(record.sec, 3),
                "error": record.error,
            }
        )

    try:
        result = convert(options, progress)
    except AppError as exc:
        LOGGER.error("worker_failed reason=%s exit=%s", exc, exc.exit_code)
        events.emit({"type": "error", "message": str(exc), "exit_code": exc.exit_code})
        events.close()
        return exc.exit_code
    except Exception as exc:
        LOGGER.exception("worker_crashed")
        events.emit({"type": "error", "message": str(exc), "exit_code": 1})
        events.close()
        return 1

    report = result.report
    events.emit(
        {
            "type": "done",
            "pages": report.pages,
            "ok_pages": report.ok_pages,
            "failed_pages": report.failed_pages,
            "chars": report.chars,
            "tables": report.tables,
            "images": report.images,
            "elapsed_sec": round(report.elapsed_sec, 1),
        }
    )
    events.close()
    LOGGER.info(
        "worker_done pages=%s ok=%s failed=%s elapsed=%.1fs",
        report.pages,
        report.ok_pages,
        len(report.failed_pages),
        report.elapsed_sec,
    )
    return 6 if report.failed_pages else 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="pdftools-worker")
    parser.add_argument("--job-dir", type=Path, required=True)
    args = parser.parse_args(list(sys.argv[1:] if argv is None else argv))
    return run(args.job_dir.expanduser().resolve())


if __name__ == "__main__":
    raise SystemExit(main())
