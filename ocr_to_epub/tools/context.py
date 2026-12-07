from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from ocr_to_epub.tools.spec import ToolCanceled


@dataclass
class RunContext:
    task_dir: Path
    progress: Callable[[int, int, str | None], None]
    is_canceled: Callable[[], bool]

    def check(self) -> None:
        if self.is_canceled():
            raise ToolCanceled("任务已取消")

    def report(self, done: int, total: int, note: str | None = None) -> None:
        self.check()
        self.progress(done, total, note)
