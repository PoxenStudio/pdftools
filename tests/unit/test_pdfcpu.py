import subprocess
import sys
from pathlib import Path

import pytest

from ocr_to_epub.tools.pdfcpu import Pdfcpu
from ocr_to_epub.tools.spec import ToolValidationError


def _client() -> Pdfcpu:
    return Pdfcpu(binary=sys.executable)


def test_missing_binary_is_reported(tmp_path: Path) -> None:
    client = Pdfcpu(binary=str(tmp_path / "missing"))
    assert not client.available
    with pytest.raises(ToolValidationError) as error:
        client.run(["info", str(tmp_path / "a.pdf")])
    assert error.value.code == "pdfcpu_missing"


def test_merge_builds_ordered_command(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    calls: list[list[str]] = []

    def fake_run(args, **kwargs):
        calls.append(args[1:])
        return subprocess.CompletedProcess(args, 0, "ok", "")

    monkeypatch.setattr(subprocess, "run", fake_run)
    client = _client()
    client.merge([tmp_path / "a.pdf", tmp_path / "b.pdf"], tmp_path / "out.pdf")
    assert calls == [["merge", str(tmp_path / "out.pdf"), str(tmp_path / "a.pdf"), str(tmp_path / "b.pdf")]]


def test_encrypt_uses_password_flags(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    calls: list[list[str]] = []

    def fake_run(args, **kwargs):
        calls.append(args[1:])
        return subprocess.CompletedProcess(args, 0, "", "")

    monkeypatch.setattr(subprocess, "run", fake_run)
    client = _client()
    client.encrypt(tmp_path / "in.pdf", tmp_path / "out.pdf", "user", "owner")
    assert calls[0][:5] == ["encrypt", "--upw", "user", "--opw", "owner"]


def test_watermark_description(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    calls: list[list[str]] = []

    def fake_run(args, **kwargs):
        calls.append(args[1:])
        return subprocess.CompletedProcess(args, 0, "", "")

    monkeypatch.setattr(subprocess, "run", fake_run)
    client = _client()
    client.add_text_watermark(
        tmp_path / "in.pdf",
        tmp_path / "out.pdf",
        "DRAFT",
        [1, 2],
        2,
        tmp_path,
        "bottom-center",
        0.4,
        30,
        24,
    )
    command = calls[0]
    assert command[:6] == ["watermark", "add", "-m", "text", "--", "DRAFT"]
    assert command[6] == "pos:bc, op:0.40, rot:30, points:24"


def test_watermark_partial_pages_uses_segments(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    calls: list[list[str]] = []

    def fake_run(args, **kwargs):
        calls.append(args[1:])
        return subprocess.CompletedProcess(args, 0, "", "")

    monkeypatch.setattr(subprocess, "run", fake_run)
    client = _client()
    client.add_text_watermark(
        tmp_path / "in.pdf",
        tmp_path / "out.pdf",
        "DRAFT",
        [2],
        3,
        tmp_path / "segments",
        "center",
        0.5,
        45,
        24,
    )
    assert calls[0][:3] == ["collect", "-p", "1"]
    assert calls[1][:3] == ["collect", "-p", "2"]
    assert calls[2][:2] == ["watermark", "add"]
    assert calls[3][:3] == ["collect", "-p", "3"]
    assert calls[4][0] == "merge"
    assert calls[4][1] == str(tmp_path / "out.pdf")


def test_nonzero_exit_raises(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    def fake_run(args, **kwargs):
        return subprocess.CompletedProcess(args, 1, "", "bad file")

    monkeypatch.setattr(subprocess, "run", fake_run)
    from ocr_to_epub.tools.spec import ToolExecutionError

    with pytest.raises(ToolExecutionError):
        _client().merge([tmp_path / "a.pdf"], tmp_path / "out.pdf")
