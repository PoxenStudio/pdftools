import asyncio
import logging
import os
import secrets
import shutil
import time
from datetime import datetime
from pathlib import Path
from typing import Any, Callable, Iterable
from urllib.parse import urlparse

import httpx

from backend.api.settings import SettingsManager
from backend.api.store import ApiError, DataStore
from backend.models.manifest import (
    MODEL_MIRRORS,
    MODELS,
    ModelEntry,
    build_url,
    entry_root,
    installed,
    resolve_mirrors,
)

LOGGER = logging.getLogger("models.download")
CHUNK_SIZE = 1024 * 1024
SPACE_FACTOR = 1.2
MAX_RECORDS = 20


def _now() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


def _new_id() -> str:
    return datetime.now().strftime("%Y%m%d%H%M%S") + "-" + secrets.token_hex(3)


class DownloadManager:
    def __init__(
        self,
        settings: SettingsManager,
        store: DataStore,
        entries: Iterable[ModelEntry] = MODELS,
        model_dir: Path | None = None,
        transport: httpx.AsyncBaseTransport | None = None,
        is_conversion_running: Callable[[], bool] | None = None,
    ) -> None:
        self.settings = settings
        self.store = store
        self.entries = {entry.id: entry for entry in entries}
        self._model_dir = model_dir
        self._transport = transport
        self._is_conversion_running = is_conversion_running or (lambda: False)
        self._records: dict[str, dict[str, Any]] = {}
        self._task: asyncio.Task[None] | None = None
        self._current: dict[str, Any] | None = None
        self._cancel = asyncio.Event()

    @property
    def model_dir(self) -> Path:
        if self._model_dir is not None:
            return self._model_dir
        value = self.settings.data.get("model_dir") or os.environ.get("OCR_MODEL_DIR", "/models")
        return Path(str(value)).expanduser()

    @property
    def running(self) -> bool:
        return self._current is not None and self._current["status"] == "running"

    def list_items(self) -> list[dict[str, Any]]:
        root = self.model_dir
        items = []
        for entry in self.entries.values():
            item = entry.to_dict()
            item["installed"] = installed(root, entry)
            items.append(item)
        return items

    def latest(self) -> dict[str, Any] | None:
        if self._current is not None:
            return dict(self._current)
        if not self._records:
            return None
        return dict(next(reversed(self._records.values())))

    def start(self, models: Any, mirror: str, mirror_url: str) -> dict[str, Any]:
        selected = self._validate_models(models)
        if self.running:
            raise ApiError(409, "download_busy", "已有模型下载任务在进行")
        if self._is_conversion_running():
            raise ApiError(409, "job_running", "转换任务运行中，暂不能下载模型")
        if mirror not in MODEL_MIRRORS:
            raise ApiError(400, "invalid_mirror", "镜像源不在允许范围内")
        if mirror == "custom":
            parsed = urlparse(mirror_url)
            if parsed.scheme != "https" or not parsed.hostname:
                raise ApiError(400, "invalid_mirror_url", "自定义镜像必须使用 HTTPS 地址")

        root = self.model_dir
        try:
            root.mkdir(parents=True, exist_ok=True)
        except OSError as exc:
            raise ApiError(500, "model_dir_unwritable", f"无法创建模型目录: {exc}") from exc
        total = sum(entry.size for entry in selected)
        required = int(total * SPACE_FACTOR)
        try:
            free = shutil.disk_usage(root).free
        except OSError as exc:
            raise ApiError(500, "disk_check_failed", f"无法读取磁盘空间: {exc}") from exc
        if free < required:
            raise ApiError(507, "insufficient_storage", f"磁盘空间不足，至少需要 {required} 字节")

        download_id = _new_id()
        record = {
            "id": download_id,
            "status": "running",
            "models": [entry.id for entry in selected],
            "mirror": mirror,
            "files_total": sum(len(entry.files) for entry in selected),
            "files_done": 0,
            "done_bytes": 0,
            "total_bytes": total,
            "percent": 0.0,
            "speed_bytes": 0.0,
            "current_model": None,
            "current_file": None,
            "error": None,
            "started_at": _now(),
            "finished_at": None,
        }
        self._records[download_id] = record
        self._current = record
        self._cancel.clear()
        self._task = asyncio.create_task(self._run(selected, mirror, mirror_url, record))
        LOGGER.info(
            "model_download_started id=%s models=%s mirror=%s total=%s",
            download_id,
            ",".join(record["models"]),
            mirror,
            total,
        )
        return dict(record)

    async def wait(self, download_id: str) -> dict[str, Any]:
        if self._task is not None:
            await self._task
        return self.status(download_id)

    def status(self, download_id: str) -> dict[str, Any]:
        record = self._records.get(download_id)
        if record is None:
            raise ApiError(404, "not_found", "下载任务不存在")
        return dict(record)

    def cancel(self, download_id: str) -> dict[str, Any]:
        record = self._records.get(download_id)
        if record is None:
            raise ApiError(404, "not_found", "下载任务不存在")
        if record["status"] != "running":
            raise ApiError(409, "not_running", "下载任务不在运行中")
        record["status"] = "canceled"
        record["finished_at"] = _now()
        self._cancel.set()
        if self._task is not None:
            self._task.cancel()
        LOGGER.info("model_download_canceled id=%s", download_id)
        return dict(record)

    def _validate_models(self, models: Any) -> list[ModelEntry]:
        if not isinstance(models, list) or not models:
            raise ApiError(400, "invalid_models", "models 必须是非空数组")
        selected: list[ModelEntry] = []
        seen: set[str] = set()
        for raw in models:
            model_id = str(raw)
            entry = self.entries.get(model_id)
            if entry is None:
                raise ApiError(400, "unknown_model", f"未知模型: {model_id}")
            if model_id in seen:
                continue
            seen.add(model_id)
            selected.append(entry)
        return selected

    async def _run(
        self,
        selected: list[ModelEntry],
        mirror: str,
        mirror_url: str,
        record: dict[str, Any],
    ) -> None:
        started = time.monotonic()
        done_base = 0
        try:
            async with httpx.AsyncClient(
                follow_redirects=True,
                timeout=httpx.Timeout(120.0, connect=15.0, write=30.0),
                transport=self._transport,
            ) as client:
                for entry in selected:
                    if installed(self.model_dir, entry):
                        done_base += entry.size
                        record["files_done"] += len(entry.files)
                        self._update_progress(record, done_base, started)
                        continue
                    record["current_model"] = entry.id
                    for item in entry.files:
                        file_done = await self._download_file(
                            client, entry, item, mirror, mirror_url, done_base, record, started
                        )
                        done_base += file_done
                        record["files_done"] += 1
                        self._update_progress(record, done_base, started)
                    self._cleanup_empty(entry.root or entry.id)
            record["status"] = "completed"
            record["percent"] = 100.0
            record["finished_at"] = _now()
            LOGGER.info("model_download_completed id=%s", record["id"])
        except asyncio.CancelledError:
            record["status"] = "canceled"
            record["finished_at"] = _now()
            if record["current_model"]:
                shutil.rmtree(self.model_dir / ".download" / record["current_model"], ignore_errors=True)
            LOGGER.info("model_download_stopped id=%s", record["id"])
        except Exception as exc:
            record["status"] = "failed"
            record["error"] = str(exc)
            record["finished_at"] = _now()
            LOGGER.error("model_download_failed id=%s reason=%s", record["id"], exc)
        finally:
            self._current = None
            self._trim_records()

    async def _download_file(
        self,
        client: httpx.AsyncClient,
        entry: ModelEntry,
        item: Any,
        mirror: str,
        mirror_url: str,
        done_base: int,
        record: dict[str, Any],
        started: float,
    ) -> int:
        target = entry_root(self.model_dir, entry) / item.path
        tmp = self.model_dir / ".download" / (entry.root or entry.id) / f"{item.path}.part"
        tmp.parent.mkdir(parents=True, exist_ok=True)
        if target.is_file() and target.stat().st_size == item.size:
            self._update_progress(record, done_base + item.size, started)
            return item.size

        last_error: Exception | None = None
        written = 0
        for source in resolve_mirrors(mirror):
            record["current_file"] = f"{entry.id}/{item.path}"
            try:
                written = await self._stream_file(
                    client, item, source, mirror_url, tmp, done_base, record, started
                )
                break
            except asyncio.CancelledError:
                raise
            except Exception as exc:
                last_error = exc
                written = 0
                tmp.unlink(missing_ok=True)
                LOGGER.warning(
                    "model_download_source_failed id=%s model=%s file=%s source=%s reason=%s",
                    record["id"],
                    entry.id,
                    item.path,
                    source,
                    exc,
                )
        else:
            raise RuntimeError(f"{entry.id}/{item.path} 下载失败: {last_error}")
        if item.size and written != item.size:
            tmp.unlink(missing_ok=True)
            raise RuntimeError(f"{entry.id}/{item.path} 大小校验失败: {written} != {item.size}")
        target.parent.mkdir(parents=True, exist_ok=True)
        os.replace(tmp, target)
        return written

    async def _stream_file(
        self,
        client: httpx.AsyncClient,
        item: Any,
        source: str,
        mirror_url: str,
        tmp: Path,
        done_base: int,
        record: dict[str, Any],
        started: float,
    ) -> int:
        url = build_url(item, source, mirror_url)
        last_error: Exception | None = None
        for attempt in range(3):
            resume = tmp.stat().st_size if tmp.exists() else 0
            headers = {"Range": f"bytes={resume}-"} if resume else {}
            try:
                async with client.stream("GET", url, headers=headers) as response:
                    if response.status_code == 416 and resume:
                        return resume
                    if response.status_code == 404:
                        raise FileNotFoundError(f"镜像缺少文件: {url}")
                    if response.status_code >= 400:
                        raise RuntimeError(f"镜像返回 {response.status_code}: {url}")
                    mode = "ab" if resume and response.status_code == 206 else "wb"
                    written = 0 if mode == "wb" else resume
                    with tmp.open(mode) as stream:
                        async for chunk in response.aiter_bytes(CHUNK_SIZE):
                            if self._cancel.is_set():
                                raise asyncio.CancelledError()
                            stream.write(chunk)
                            written += len(chunk)
                            self._update_progress(record, done_base + written, started)
                    return written
            except FileNotFoundError:
                raise
            except (httpx.HTTPError, RuntimeError) as exc:
                last_error = exc
                if attempt == 2:
                    break
                delay = 0.5 * (2**attempt)
                LOGGER.warning(
                    "model_download_retry file=%s attempt=%s delay=%.1fs reason=%s",
                    item.path,
                    attempt + 1,
                    delay,
                    exc,
                )
                await asyncio.sleep(delay)
        raise RuntimeError(f"下载 {url} 失败: {last_error}")

    def _update_progress(self, record: dict[str, Any], done: int, started: float) -> None:
        record["done_bytes"] = done
        total = record["total_bytes"]
        record["percent"] = round(min(100.0, done / total * 100), 1) if total else 0.0
        elapsed = max(time.monotonic() - started, 0.001)
        record["speed_bytes"] = round(done / elapsed, 1)

    def _cleanup_empty(self, model_id: str) -> None:
        shutil.rmtree(self.model_dir / ".download" / model_id, ignore_errors=True)
        try:
            (self.model_dir / ".download").rmdir()
        except OSError:
            pass

    def _trim_records(self) -> None:
        while len(self._records) > MAX_RECORDS:
            oldest = next(iter(self._records))
            self._records.pop(oldest, None)
