import asyncio
from pathlib import Path

import httpx
import pytest

from ocr_to_epub.api.settings import SettingsManager
from ocr_to_epub.api.store import ApiError, DataStore
from ocr_to_epub.models.downloader import DownloadManager
from ocr_to_epub.models.manifest import ModelEntry, ModelFile

FILES = {"a.bin": b"01234567", "b.bin": b"ABCDEF"}


def _entries() -> tuple[ModelEntry, ...]:
    return (
        ModelEntry(
            id="demo",
            engine="docling",
            label="Demo",
            license="MIT",
            files=(
                ModelFile("a.bin", 8, "repo/demo", "a.bin", "a.bin"),
                ModelFile("b.bin", 6, "repo/demo", "b.bin", "nested/b.bin"),
            ),
        ),
    )


def _handler(request: httpx.Request) -> httpx.Response:
    name = request.url.path.rsplit("/", 1)[-1]
    body = FILES[name]
    range_header = request.headers.get("range", "")
    start = int(range_header.split("=")[-1].split("-")[0]) if range_header else 0
    payload = body[start:]
    return httpx.Response(
        206 if start else 200,
        content=payload,
        headers={"content-length": str(len(payload))},
    )


def _manager(tmp_path: Path) -> DownloadManager:
    store = DataStore(tmp_path / "data")
    settings = SettingsManager(store)
    settings.load()
    return DownloadManager(
        settings,
        store,
        entries=_entries(),
        model_dir=tmp_path / "models",
        transport=httpx.MockTransport(_handler),
    )


def test_download_manager_completes_and_validates(tmp_path: Path) -> None:
    async def scenario() -> dict:
        manager = _manager(tmp_path)
        record = manager.start(["demo"], "custom", "https://mirror.test")
        with pytest.raises(ApiError) as exc:
            manager.start(["demo"], "custom", "https://mirror.test")
        assert exc.value.status_code == 409
        for _ in range(200):
            await asyncio.sleep(0.01)
            current = manager.status(record["id"])
            if current["status"] != "running":
                return current
        return manager.status(record["id"])

    result = asyncio.run(scenario())

    assert result["status"] == "completed"
    assert result["percent"] == 100.0
    assert result["files_done"] == 2
    assert (tmp_path / "models" / "demo" / "a.bin").read_bytes() == FILES["a.bin"]
    assert (tmp_path / "models" / "demo" / "nested" / "b.bin").read_bytes() == FILES["b.bin"]
    assert manager_items(tmp_path)[0]["installed"] is True


def manager_items(tmp_path: Path) -> list[dict]:
    async def scenario() -> list[dict]:
        return _manager(tmp_path).list_items()

    return asyncio.run(scenario())


def test_download_manager_cancel(tmp_path: Path) -> None:
    async def scenario() -> dict:
        manager = _manager(tmp_path)
        record = manager.start(["demo"], "custom", "https://mirror.test")
        manager.cancel(record["id"])
        await asyncio.sleep(0.05)
        return manager.status(record["id"])

    result = asyncio.run(scenario())
    assert result["status"] == "canceled"
    assert result["percent"] < 100.0


def test_download_manager_rejects_unknown_model(tmp_path: Path) -> None:
    async def scenario() -> None:
        manager = _manager(tmp_path)
        with pytest.raises(ApiError) as exc:
            manager.start(["missing"], "auto", "")
        assert exc.value.code == "unknown_model"

    asyncio.run(scenario())
