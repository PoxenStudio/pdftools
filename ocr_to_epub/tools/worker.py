import argparse
import json
import logging
import os
import sys
from pathlib import Path
from typing import Any

from ocr_to_epub.log import setup_logging
from ocr_to_epub.tools.context import RunContext
from ocr_to_epub.tools.runner import run_tool
from ocr_to_epub.tools.spec import ToolCanceled, ToolExecutionError, ToolValidationError

LOGGER = logging.getLogger("tools.worker")
EXIT_VALIDATION = 2
EXIT_EXECUTION = 3
EXIT_CANCELED = 4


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


def run(task_dir: Path) -> int:
    spec = json.loads((task_dir / "task-spec.json").read_text(encoding="utf-8"))
    setup_logging(spec.get("log_level", "INFO"), log_dir=task_dir, name="app", console=False, rotate=False)
    events = EventWriter(task_dir / "events.jsonl")
    inputs = [task_dir / item for item in spec.get("inputs", [])]
    image = task_dir / spec["image"] if spec.get("image") else None
    output = task_dir / spec.get("output", "output.pdf")
    ctx = RunContext(
        task_dir=task_dir,
        progress=lambda done, total, note: events.emit(
            {"type": "progress", "done": done, "total": total, "note": note}
        ),
        is_canceled=lambda: (task_dir / "cancel.flag").exists(),
    )
    tool = spec.get("tool", "")
    options = dict(spec.get("options") or {})
    secrets_raw = os.environ.get("TOOL_SECRETS", "")
    if secrets_raw:
        try:
            options.update(json.loads(secrets_raw))
        except ValueError:
            LOGGER.warning("tool_secrets_invalid")
    LOGGER.info("tool_worker_start tool=%s inputs=%s", tool, len(inputs))
    try:
        result = run_tool(tool, inputs, output, options, ctx, image=image)
    except ToolCanceled as exc:
        events.emit({"type": "canceled", "message": str(exc)})
        events.close()
        return EXIT_CANCELED
    except ToolValidationError as exc:
        LOGGER.warning("tool_worker_invalid reason=%s", exc)
        events.emit({"type": "error", "message": str(exc), "code": exc.code})
        events.close()
        return EXIT_VALIDATION
    except ToolExecutionError as exc:
        LOGGER.error("tool_worker_failed reason=%s", exc)
        events.emit({"type": "error", "message": str(exc), "code": "tool_failed"})
        events.close()
        return EXIT_EXECUTION
    except Exception as exc:
        LOGGER.exception("tool_worker_crashed")
        events.emit({"type": "error", "message": str(exc), "code": "internal_error"})
        events.close()
        return 1
    events.emit({"type": "done", "result": result})
    events.close()
    LOGGER.info("tool_worker_done tool=%s output=%s", tool, result.get("output"))
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="ocr-to-epub-tool-worker")
    parser.add_argument("--task-dir", type=Path, required=True)
    args = parser.parse_args(list(sys.argv[1:] if argv is None else argv))
    return run(args.task_dir.expanduser().resolve())


if __name__ == "__main__":
    raise SystemExit(main())
