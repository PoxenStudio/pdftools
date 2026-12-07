import logging
import os
import shutil
import subprocess
from pathlib import Path

from ocr_to_epub.tools.spec import ToolExecutionError, ToolValidationError

LOGGER = logging.getLogger("tools.pdfcpu")
DEFAULT_TIMEOUT = 300.0
POSITION_ANCHORS = {
    "center": "c",
    "top-left": "tl",
    "top-center": "tc",
    "top-right": "tr",
    "bottom-left": "bl",
    "bottom-center": "bc",
    "bottom-right": "br",
}


def find_pdfcpu() -> str | None:
    configured = os.environ.get("PDFCPU_BIN", "")
    if configured:
        path = Path(configured).expanduser()
        return str(path) if path.exists() else None
    found = shutil.which("pdfcpu")
    if found:
        return found
    default = Path("/usr/local/bin/pdfcpu")
    return str(default) if default.exists() else None


class Pdfcpu:
    def __init__(self, binary: str | None = None, timeout: float = DEFAULT_TIMEOUT) -> None:
        self.binary = binary or find_pdfcpu()
        self.timeout = timeout

    @property
    def available(self) -> bool:
        return bool(self.binary and Path(self.binary).exists())

    def require(self) -> None:
        if not self.available:
            raise ToolValidationError(
                "pdfcpu 未安装，请设置 PDFCPU_BIN 或安装 pdfcpu 后重试",
                "pdfcpu_missing",
            )

    def run(self, args: list[str], timeout: float | None = None) -> subprocess.CompletedProcess[str]:
        self.require()
        try:
            completed = subprocess.run(
                [self.binary or "pdfcpu", *args],
                capture_output=True,
                text=True,
                timeout=timeout or self.timeout,
                check=False,
            )
        except subprocess.TimeoutExpired as exc:
            raise ToolExecutionError("pdfcpu 处理超时") from exc
        except OSError as exc:
            raise ToolExecutionError(f"无法执行 pdfcpu: {exc}") from exc
        if completed.returncode != 0:
            detail = (completed.stderr or completed.stdout or "").strip().splitlines()
            message = detail[-1][:300] if detail else f"退出码 {completed.returncode}"
            raise ToolExecutionError(f"pdfcpu 处理失败: {message}")
        return completed

    def validate(self, path: Path) -> None:
        if self.available:
            self.run(["validate", str(path)])

    def info(self, path: Path) -> str:
        return self.run(["info", str(path)]).stdout

    def merge(self, inputs: list[Path], output: Path) -> None:
        self.run(["merge", str(output), *(str(item) for item in inputs)])

    def collect(self, source: Path, output: Path, pages: str) -> None:
        self.run(["collect", "-p", pages, str(source), str(output)])

    def rotate(self, source: Path, output: Path, angle: str, pages: str | None) -> None:
        args = ["rotate"]
        if pages:
            args.extend(["-p", pages])
        self.run([*args, str(source), angle, str(output)])

    def optimize(self, source: Path, output: Path, mode: str) -> None:
        # pdfcpu 当前版本不区分优化模式，mode 仅作为任务参数记录
        self.run(["optimize", str(source), str(output)])

    def encrypt(self, source: Path, output: Path, user: str, owner: str) -> None:
        self.run(["encrypt", "--upw", user, "--opw", owner or user, str(source), str(output)])

    def decrypt(self, source: Path, output: Path, password: str) -> None:
        self.run(["decrypt", "--upw", password, str(source), str(output)])

    def add_text_watermark(
        self,
        source: Path,
        output: Path,
        text: str,
        pages: list[int] | None,
        total: int,
        workdir: Path,
        position: str,
        opacity: float,
        rotation: float,
        font_size: int,
    ) -> None:
        try:
            self._apply_watermark(
                source,
                output,
                text,
                pages,
                total,
                workdir,
                "text",
                position,
                opacity,
                rotation,
                font_size,
            )
        except ToolExecutionError as exc:
            raise ToolExecutionError(_redact_error(exc)) from exc

    def add_image_watermark(
        self,
        source: Path,
        output: Path,
        image: Path,
        pages: list[int] | None,
        total: int,
        workdir: Path,
        position: str,
        opacity: float,
        rotation: float,
    ) -> None:
        self._apply_watermark(
            source,
            output,
            str(image),
            pages,
            total,
            workdir,
            "image",
            position,
            opacity,
            rotation,
            12,
        )

    def remove_watermark(
        self,
        source: Path,
        output: Path,
        pages: list[int] | None,
        total: int,
        workdir: Path,
    ) -> None:
        if pages is None or len(pages) == total:
            self.run(["watermark", "remove", str(source), str(output)])
            return
        def clean(part: Path) -> Path:
            cleaned = part.with_name(f"{part.stem}-clean.pdf")
            self.run(["watermark", "remove", str(part), str(cleaned)])
            return cleaned

        self._apply_segments(source, output, pages, total, workdir, clean)

    def _apply_watermark(
        self,
        source: Path,
        output: Path,
        value: str,
        pages: list[int] | None,
        total: int,
        workdir: Path,
        mode: str,
        position: str,
        opacity: float,
        rotation: float,
        font_size: int,
    ) -> None:
        description = _watermark_description(position, opacity, rotation, font_size)
        if pages is None or len(pages) == total:
            self.run(
                [
                    "watermark",
                    "add",
                    "-m",
                    mode,
                    "--",
                    value,
                    description,
                    str(source),
                    str(output),
                ]
            )
            return

        def mark(part: Path) -> Path:
            marked = part.with_name(f"{part.stem}-marked.pdf")
            self.run(["watermark", "add", "-m", mode, "--", value, description, str(part), str(marked)])
            return marked

        self._apply_segments(source, output, pages, total, workdir, mark)

    def _apply_segments(
        self,
        source: Path,
        output: Path,
        pages: list[int],
        total: int,
        workdir: Path,
        transform,
    ) -> None:
        shutil.rmtree(workdir, ignore_errors=True)
        workdir.mkdir(parents=True, exist_ok=True)
        selected = set(pages)
        parts: list[tuple[int, int, bool]] = []
        start = 1
        active = 1 in selected
        for page in range(2, total + 1):
            flag = page in selected
            if flag != active:
                parts.append((start, page - 1, active))
                start = page
                active = flag
        parts.append((start, total, active))
        outputs: list[Path] = []
        for index, (first, last, flag) in enumerate(parts, start=1):
            part = workdir / f"segment-{index:02d}.pdf"
            self.collect(source, part, str(first) if first == last else f"{first}-{last}")
            outputs.append(transform(part) if flag else part)
        self.merge(outputs, output)


def _watermark_description(position: str, opacity: float, rotation: float, font_size: int) -> str:
    anchor = POSITION_ANCHORS.get(position, "c")
    return f"pos:{anchor}, op:{opacity:.2f}, rot:{rotation:g}, points:{font_size}"


def _redact_error(exc: Exception) -> str:
    message = str(exc)
    for marker in ("-upw", "-opw", "-pwd"):
        if marker in message:
            return "pdfcpu 处理失败（密码参数已隐藏）"
    return message
