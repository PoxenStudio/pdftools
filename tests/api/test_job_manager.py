import asyncio
from pathlib import Path

import pytest

from ocr_to_epub.api.jobs import JobManager
from ocr_to_epub.api.settings import SettingsManager
from ocr_to_epub.api.store import ApiError, DataStore, safe_join


def _manager(tmp_path: Path, queue_size: int = 1) -> JobManager:
    store = DataStore(tmp_path / "data")
    store.ensure()
    settings = SettingsManager(store)
    settings.load()
    return JobManager(store, settings, queue_size=queue_size)


def test_queue_is_bounded(tmp_path: Path) -> None:
    manager = _manager(tmp_path, queue_size=1)
    manager.pending.append("job-a")
    with pytest.raises(ApiError) as error:
        manager._enqueue("job-b")
    assert error.value.status_code == 409
    assert error.value.code == "queue_full"


def test_cancel_queued_job(tmp_path: Path) -> None:
    manager = _manager(tmp_path)
    job = {
        "id": "job-a",
        "status": "queued",
        "created_at": "2026-12-07T00:00:00+08:00",
        "file_name": "book.pdf",
    }
    manager.jobs["job-a"] = job
    manager.pending.append("job-a")
    result = asyncio.run(manager.cancel("job-a"))
    assert result["status"] == "canceled"
    assert "job-a" not in manager.pending
    assert (tmp_path / "data" / "jobs" / "job-a" / "job.json").exists()


def test_retry_requires_terminal_state(tmp_path: Path) -> None:
    manager = _manager(tmp_path)
    job = {"id": "job-a", "status": "running", "options": {}}
    manager.jobs["job-a"] = job
    with pytest.raises(ApiError) as error:
        asyncio.run(manager.retry("job-a"))
    assert error.value.code == "invalid_state"


def test_safe_join_blocks_traversal(tmp_path: Path) -> None:
    base = tmp_path / "assets"
    base.mkdir()
    assert safe_join(base, "img_0001.png").parent == base
    with pytest.raises(ApiError) as error:
        safe_join(base, "../secret.txt")
    assert error.value.status_code == 404
