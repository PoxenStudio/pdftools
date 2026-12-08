import asyncio
import json
import logging
import os
import secrets
import shutil
import sys
import time
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Awaitable, Callable
from urllib.parse import quote

import fitz
from fastapi import APIRouter, Query, Request
from fastapi.responses import FileResponse, PlainTextResponse
from pydantic import BaseModel, Field
from starlette.datastructures import UploadFile as StarletteUploadFile

from backend.api.store import ApiError, DataStore, SCHEMA_VERSION, now_iso, parse_iso, safe_join
from backend.config import DEFAULT_MAX_PAGES, DEFAULT_MAX_UPLOAD_MB, DEFAULT_SESSION_MAX_MB
from backend.tools.pdfcpu import Pdfcpu
from backend.tools.runner import media_type, output_name
from backend.tools.spec import (
    TOOL_SPECS,
    WATERMARK_KEYWORDS,
    ToolValidationError,
    get_tool_spec,
    parse_page_range,
    validate_options,
)

LOGGER = logging.getLogger("api.tools")
TERMINAL = {"succeeded", "failed", "canceled"}
IMAGE_SUFFIXES = {".png", ".jpg", ".jpeg", ".webp", ".tif", ".tiff", ".bmp"}
SECRET_FIELDS = ("password", "user_password", "owner_password")
TOOL_TIMEOUT_SECONDS = 300
TOOL_QUEUE_SIZE = 3
LOW_SPACE_BYTES = 100 * 1024 * 1024
DOWNLOAD_NAMES = {
    "merge": "merged.pdf",
    "compress": "compressed.pdf",
    "split": "extracted.pdf",
    "rotate": "rotated.pdf",
    "encrypt": "encrypted.pdf",
    "decrypt": "decrypted.pdf",
    "watermark-add": "watermarked.pdf",
    "watermark-remove": "cleaned.pdf",
    "page-numbers": "numbered.pdf",
    "metadata": "metadata.pdf",
    "extract-text": "text.zip",
    "extract-images": "images.zip",
    "pdf-to-images": "images.zip",
    "images-to-pdf": "images.pdf",
    "info": "info.json",
    "watermark-analyze": "analysis.json",
}


def new_task_id() -> str:
    return f"{datetime.now().strftime('%Y%m%d%H%M%S')}-{secrets.token_hex(3)}"


def sanitize_filename(name: str, default: str = "file.pdf") -> str:
    base = Path(name or default).name
    cleaned = "".join(ch for ch in base if ch.isprintable() and ch not in '/\\:*?"<>|').strip()
    return cleaned or default


class ToolCreateIn(BaseModel):
    upload_id: str | None = None
    file_index: int = 0
    options: dict[str, Any] = Field(default_factory=dict)


def _validate(spec, options: dict[str, Any], total: int = 0) -> dict[str, Any]:
    try:
        normalized = validate_options(spec, options)
        if "pages" in normalized:
            parse_page_range(str(normalized["pages"]), total)
        return normalized
    except ToolValidationError as exc:
        raise _api_error(exc) from exc


def _api_error(exc: ToolValidationError) -> ApiError:
    status = 422 if exc.code == "authorization_required" else 400
    return ApiError(status, exc.code, str(exc))


class ToolManager:
    def __init__(
        self,
        store: DataStore,
        gate: asyncio.Lock | None = None,
        queue_size: int = TOOL_QUEUE_SIZE,
        max_upload_mb: int = DEFAULT_MAX_UPLOAD_MB,
        timeout_sec: int = TOOL_TIMEOUT_SECONDS,
        retention_days: int = 7,
        upload_ttl_hours: int = 24,
    ) -> None:
        self.store = store
        self.gate = gate
        self.queue_size = max(1, queue_size)
        self.max_upload_mb = max_upload_mb
        self.timeout_sec = timeout_sec
        self.retention_days = retention_days
        self.upload_ttl_hours = upload_ttl_hours
        self.tasks: dict[str, dict[str, Any]] = {}
        self.pending: list[str] = []
        self._secrets: dict[str, dict[str, str]] = {}
        self._wake = asyncio.Event()
        self._stopping = False
        self._runner: asyncio.Task[None] | None = None
        self._current: asyncio.subprocess.Process | None = None
        self._current_task: str | None = None
        self._cancel_deadline: float | None = None
        self.project_root = Path(__file__).resolve().parents[2]

    async def start(self) -> None:
        self.store.ensure()
        self.store.cleanup(self.retention_days, self.upload_ttl_hours)
        self._restore()
        self._runner = asyncio.create_task(self._run_loop())
        LOGGER.info("tool_manager_started pending=%s queue_limit=%s", len(self.pending), self.queue_size)

    async def stop(self) -> None:
        self._stopping = True
        self._wake.set()
        if self._current is not None and self._current.returncode is None:
            self._current.terminate()
            try:
                await asyncio.wait_for(self._current.wait(), timeout=5)
            except asyncio.TimeoutError:
                self._current.kill()
        if self._runner is not None:
            self._runner.cancel()
            try:
                await self._runner
            except asyncio.CancelledError:
                pass
        LOGGER.info("tool_manager_stopped")

    def _restore(self) -> None:
        restored = 0
        for task in self.store.list_tool_tasks():
            task_id = task.get("id")
            if not task_id:
                continue
            if task.get("status") in {"running", "canceling"}:
                task["status"] = "failed"
                task["error"] = "服务重启中断"
                task["finished_at"] = now_iso()
                self.store.save_tool_task(task)
            self.tasks[task_id] = task
            if task.get("status") == "queued":
                self.pending.append(task_id)
                restored += 1
        self.pending.sort(key=lambda tid: self.tasks[tid].get("created_at", ""))
        if restored:
            self._wake.set()

    def prune_removed(self) -> None:
        for task_id in list(self.tasks):
            if not self.store.tool_task_path(task_id).exists():
                self.tasks.pop(task_id, None)
                if task_id in self.pending:
                    self.pending.remove(task_id)

    def summary(self) -> dict[str, Any]:
        running = next(
            (tid for tid, task in self.tasks.items() if task.get("status") == "running"), None
        )
        return {
            "pending": len(self.pending),
            "running": running,
            "limit": self.queue_size,
            "total": len(self.tasks),
        }

    def get(self, task_id: str) -> dict[str, Any]:
        task = self.tasks.get(task_id)
        if task is None:
            raise ApiError(404, "not_found", "工具任务不存在")
        return task

    def definitions(self) -> dict[str, Any]:
        client = Pdfcpu()
        return {
            "items": [spec.to_dict() for spec in TOOL_SPECS.values()],
            "pdfcpu": {"available": client.available, "binary": client.binary or ""},
            "watermark_keywords": list(WATERMARK_KEYWORDS),
            "limits": {
                "max_upload_mb": self.max_upload_mb,
                "queue_size": self.queue_size,
                "timeout_sec": self.timeout_sec,
            },
        }

    async def create_from_upload(self, tool: str, payload: ToolCreateIn) -> dict[str, Any]:
        spec = get_tool_spec(tool)
        if spec.input_kind != "pdf":
            raise ApiError(400, "upload_required", "该工具需要直接上传图片文件")
        if not payload.upload_id:
            raise ApiError(400, "missing_upload", "缺少 upload_id")
        session = self.store.read_upload(payload.upload_id)
        if session is None:
            raise ApiError(404, "not_found", "上传会话不存在")
        if session.get("status") != "uploaded":
            raise ApiError(409, "upload_consumed", "上传会话已消费")
        expires = parse_iso(session.get("expires_at"))
        if expires and datetime.now().astimezone() > expires:
            self.store.delete_upload(payload.upload_id)
            raise ApiError(404, "not_found", "上传会话已过期")
        files = session.get("files") or []
        if not files:
            raise ApiError(400, "missing_input", "上传会话中没有文件")
        indexes = list(range(len(files))) if tool == "merge" else [payload.file_index]
        if not all(0 <= index < len(files) for index in indexes):
            raise ApiError(400, "invalid_file_index", "文件序号超出范围")
        if not spec.min_inputs <= len(indexes) <= spec.max_inputs:
            raise ApiError(400, "invalid_input_count", f"{spec.name}需要 {spec.min_inputs}~{spec.max_inputs} 个文件")
        entries = [files[index] for index in indexes]
        self._ensure_capacity()
        self._ensure_disk()
        options = _validate(spec, payload.options, int(entries[0].get("pages") or 0))
        sources = [
            (self.store.upload_dir(payload.upload_id) / f"{index + 1:04d}.pdf", entries[position])
            for position, index in enumerate(indexes)
        ]
        for source, entry in sources:
            self._inspect(source, tool, options, entry)
        task_dir = self.store.tool_task_dir(new_task_id())
        inputs_dir = task_dir / "inputs"
        inputs_dir.mkdir(parents=True, exist_ok=True)
        keep_upload = tool == "watermark-analyze"
        try:
            stored = []
            for sequence, (source, entry) in enumerate(sources, start=1):
                target = inputs_dir / f"{sequence:04d}.pdf"
                if keep_upload:
                    shutil.copy2(source, target)
                else:
                    shutil.move(str(source), str(target))
                stored.append({**entry, "stored": target.name})
            if not keep_upload:
                self.store.delete_upload(payload.upload_id)
            return self._finalize(
                tool,
                task_dir,
                stored,
                options,
                source_upload_id=payload.upload_id if keep_upload else None,
            )
        except Exception:
            shutil.rmtree(task_dir, ignore_errors=True)
            raise

    async def create_from_files(
        self, tool: str, form: Any, options_raw: dict[str, Any]
    ) -> dict[str, Any]:
        spec = get_tool_spec(tool)
        uploads = [item for item in form.getlist("files") if isinstance(item, StarletteUploadFile)]
        single = form.get("file")
        if isinstance(single, StarletteUploadFile):
            uploads.append(single)
        image_item = form.get("image")
        image = image_item if isinstance(image_item, StarletteUploadFile) else None
        if not uploads:
            raise ApiError(400, "missing_file", "缺少上传文件")
        if not spec.min_inputs <= len(uploads) <= spec.max_inputs:
            raise ApiError(400, "invalid_input_count", f"{spec.name}需要 {spec.min_inputs}~{spec.max_inputs} 个文件")
        self._ensure_capacity()
        self._ensure_disk()
        task_dir = self.store.tool_task_dir(new_task_id())
        inputs_dir = task_dir / "inputs"
        inputs_dir.mkdir(parents=True, exist_ok=True)
        try:
            entries = []
            total_size = 0
            limit = self.max_upload_mb * 1024 * 1024
            session_limit = DEFAULT_SESSION_MAX_MB * 1024 * 1024
            for sequence, upload in enumerate(uploads, start=1):
                name = sanitize_filename(upload.filename or f"file-{sequence}", f"file-{sequence}")
                suffix = Path(name).suffix.lower()
                allowed = IMAGE_SUFFIXES if spec.input_kind == "image" else {".pdf"}
                if suffix not in allowed:
                    raise ApiError(415, "unsupported_media_type", f"{name} 类型不支持")
                target = inputs_dir / f"{sequence:04d}{suffix}"
                size = 0
                with target.open("wb") as stream:
                    while True:
                        chunk = await upload.read(1024 * 1024)
                        if not chunk:
                            break
                        size += len(chunk)
                        total_size += len(chunk)
                        if size > limit or total_size > session_limit:
                            raise ApiError(413, "file_too_large", "上传文件超过大小限制")
                        stream.write(chunk)
                entries.append({"name": name, "size": size, "pages": 1, "encrypted": False, "stored": target.name})
            pages = 0
            if spec.input_kind == "pdf":
                for entry in entries:
                    pages = self._inspect(inputs_dir / entry["stored"], tool, options_raw, entry)
            options = _validate(spec, options_raw, pages)
            if tool == "watermark-add" and image is not None:
                if Path(image.filename or "").suffix.lower() not in IMAGE_SUFFIXES:
                    raise ApiError(415, "unsupported_media_type", "水印图片格式不支持")
                image_target = inputs_dir / f"watermark{Path(image.filename or '').suffix.lower()}"
                image_target.write_bytes(await image.read())
                entries[0]["image"] = image_target.name
            return self._finalize(tool, task_dir, entries, options)
        except Exception:
            shutil.rmtree(task_dir, ignore_errors=True)
            raise

    def _inspect(self, path: Path, tool: str, options: dict[str, Any], entry: dict[str, Any]) -> int:
        try:
            document = fitz.open(path)
        except Exception as exc:
            raise ApiError(400, "invalid_pdf", f"{entry.get('name', path.name)} 无法打开: {exc}") from exc
        try:
            if document.needs_pass:
                if tool != "decrypt":
                    raise ApiError(400, "encrypted_pdf", "PDF 已加密，请先使用解密工具")
                password = str(options.get("password") or "")
                if not password or not document.authenticate(password):
                    raise ApiError(400, "invalid_password", "PDF 密码不正确")
            pages = document.page_count
        finally:
            document.close()
        if pages <= 0:
            raise ApiError(400, "invalid_pdf", "PDF 没有页面")
        if pages > DEFAULT_MAX_PAGES:
            raise ApiError(400, "too_many_pages", f"页数超过 {DEFAULT_MAX_PAGES} 页")
        entry["pages"] = pages
        entry["encrypted"] = False
        return pages

    def _ensure_capacity(self) -> None:
        if len(self.pending) >= self.queue_size:
            raise ApiError(409, "queue_full", "工具队列已满，请等待现有任务完成")

    def _ensure_disk(self) -> None:
        try:
            free = shutil.disk_usage(self.store.root).free
        except OSError:
            return
        if free < LOW_SPACE_BYTES:
            raise ApiError(507, "insufficient_storage", "数据目录可用空间不足")

    def _finalize(
        self,
        tool: str,
        task_dir: Path,
        entries: list[dict[str, Any]],
        options: dict[str, Any],
        source_upload_id: str | None = None,
    ) -> dict[str, Any]:
        spec = get_tool_spec(tool)
        task_id = task_dir.name
        secret_values = {key: str(options[key]) for key in SECRET_FIELDS if options.get(key)}
        stored_options = {key: value for key, value in options.items() if key not in SECRET_FIELDS}
        if tool == "metadata" and stored_options.get("action") == "read":
            output = "output.json"
        else:
            output = output_name(tool, stored_options)
        image_file = entries[0].get("image") if tool == "watermark-add" else None
        spec_path = task_dir / "task-spec.json"
        spec_path.write_text(
            json.dumps(
                {
                    "tool": tool,
                    "inputs": [f"inputs/{entry['stored']}" for entry in entries],
                    "image": f"inputs/{image_file}" if image_file else None,
                    "output": output,
                    "options": stored_options,
                    "log_level": "INFO",
                },
                ensure_ascii=False,
                indent=2,
            ),
            encoding="utf-8",
        )
        first_name = entries[0]["name"]
        task = {
            "schema_version": SCHEMA_VERSION,
            "id": task_id,
            "tool": tool,
            "name": spec.name,
            "status": "queued",
            "input": {
                "files": [
                    {
                        "name": entry["name"],
                        "size": int(entry["size"]),
                        "pages": int(entry.get("pages") or 1),
                        "encrypted": bool(entry.get("encrypted", False)),
                    }
                    for entry in entries
                ]
            },
            "options": stored_options,
            "has_password": bool(secret_values),
            "progress": {"done": 0, "total": 0, "percent": 0.0},
            "result": None,
            "analysis": None,
            "error": None,
            "created_at": now_iso(),
            "started_at": None,
            "finished_at": None,
            "timeout_sec": self.timeout_sec,
            "download_name": self._download_name(tool, first_name, stored_options),
            "source_upload_id": source_upload_id,
        }
        if secret_values:
            self._secrets[task_id] = secret_values
        self.store.save_tool_task(task)
        self.tasks[task_id] = task
        try:
            self._enqueue(task_id)
        except ApiError:
            self.tasks.pop(task_id, None)
            self.store.delete_tool_task(task_id)
            raise
        LOGGER.info("tool_task_created id=%s tool=%s files=%s", task_id, tool, len(entries))
        return task

    def _download_name(self, tool: str, first_name: str, options: dict[str, Any]) -> str:
        if tool == "merge":
            return DOWNLOAD_NAMES[tool]
        stem = Path(first_name).stem or "document"
        if tool == "metadata" and options.get("action") == "read":
            return f"{stem}-metadata.json"
        default = DOWNLOAD_NAMES.get(tool, "output.pdf")
        return f"{stem}-{default}"

    def _enqueue(self, task_id: str) -> None:
        if len(self.pending) >= self.queue_size:
            raise ApiError(409, "queue_full", "工具队列已满，请等待现有任务完成")
        self.pending.append(task_id)
        self._wake.set()

    async def cancel(self, task_id: str) -> dict[str, Any]:
        task = self.get(task_id)
        status = task["status"]
        if status == "queued":
            if task_id in self.pending:
                self.pending.remove(task_id)
            self._finish(task, "canceled")
            return task
        if status == "running":
            task["status"] = "canceling"
            self.store.save_tool_task(task)
            (self.store.tool_task_dir(task_id) / "cancel.flag").touch()
            if self._current_task == task_id and self._current is not None:
                self._cancel_deadline = time.monotonic() + 5
            return task
        raise ApiError(409, "invalid_state", "当前状态不能取消")

    async def retry(self, task_id: str) -> dict[str, Any]:
        task = self.get(task_id)
        if task["status"] not in TERMINAL:
            raise ApiError(409, "invalid_state", "任务尚未结束，不能重试")
        secrets_value = self._secrets.get(task_id)
        if task.get("has_password") and secrets_value is None:
            raise ApiError(409, "password_missing", "密码仅在创建时保留，请重新创建任务")
        source_dir = self.store.tool_task_dir(task_id)
        spec_path = source_dir / "task-spec.json"
        inputs_dir = source_dir / "inputs"
        if not spec_path.exists() or not inputs_dir.is_dir():
            raise ApiError(409, "input_missing", "任务输入已删除，无法重试")
        self._ensure_capacity()
        new_id = new_task_id()
        task_dir = self.store.tool_task_dir(new_id)
        shutil.copytree(inputs_dir, task_dir / "inputs")
        shutil.copy2(spec_path, task_dir / "task-spec.json")
        copied = {
            **task,
            "id": new_id,
            "status": "queued",
            "progress": {"done": 0, "total": 0, "percent": 0.0},
            "result": None,
            "analysis": None,
            "error": None,
            "created_at": now_iso(),
            "started_at": None,
            "finished_at": None,
        }
        if secrets_value:
            self._secrets[new_id] = dict(secrets_value)
        self.store.save_tool_task(copied)
        self.tasks[new_id] = copied
        self._enqueue(new_id)
        LOGGER.info("tool_task_retried source=%s id=%s", task_id, new_id)
        return copied

    def delete(self, task_id: str) -> None:
        task = self.get(task_id)
        if task["status"] not in TERMINAL:
            raise ApiError(409, "invalid_state", "任务仍在运行，不能删除")
        self.tasks.pop(task_id, None)
        self._secrets.pop(task_id, None)
        self.store.delete_tool_task(task_id)
        LOGGER.info("tool_task_deleted id=%s", task_id)

    def _finish(self, task: dict[str, Any], status: str, error: str | None = None) -> None:
        task["status"] = status
        task["error"] = error
        task["finished_at"] = now_iso()
        self.store.save_tool_task(task)

    async def _run_loop(self) -> None:
        while not self._stopping:
            if not self.pending:
                self._wake.clear()
                await self._wake.wait()
                continue
            task_id = self.pending.pop(0)
            task = self.tasks.get(task_id)
            if task is None or task.get("status") != "queued":
                continue
            try:
                await self._run_task(task)
            except asyncio.CancelledError:
                raise
            except Exception:
                LOGGER.exception("tool_runner_error id=%s", task_id)
                self._finish(task, "failed", "工具任务执行器异常")

    async def _run_task(self, task: dict[str, Any]) -> None:
        if self.gate is None:
            await self._execute(task)
            return
        async with self.gate:
            if task.get("status") != "queued":
                return
            await self._execute(task)

    async def _execute(self, task: dict[str, Any]) -> None:
        task_id = task["id"]
        task_dir = self.store.tool_task_dir(task_id)
        events_path = task_dir / "events.jsonl"
        events_path.unlink(missing_ok=True)
        (task_dir / "cancel.flag").unlink(missing_ok=True)
        task["status"] = "running"
        task["started_at"] = now_iso()
        task["finished_at"] = None
        task["error"] = None
        task["progress"] = {"done": 0, "total": 0, "percent": 0.0}
        self.store.save_tool_task(task)
        self._current_task = task_id
        self._cancel_deadline = None
        env = os.environ.copy()
        env["PYTHONPATH"] = str(self.project_root) + os.pathsep + env.get("PYTHONPATH", "")
        secrets = self._secrets.get(task_id)
        if secrets:
            env["TOOL_SECRETS"] = json.dumps(secrets)
        try:
            process = await asyncio.create_subprocess_exec(
                sys.executable,
                "-m",
                "backend.tools.worker",
                "--task-dir",
                str(task_dir),
                cwd=str(self.project_root),
                env=env,
                stdout=asyncio.subprocess.DEVNULL,
                stderr=asyncio.subprocess.DEVNULL,
            )
        except OSError as exc:
            self._current_task = None
            self._finish(task, "failed", f"无法启动工具进程: {exc}")
            return
        self._current = process
        started = time.monotonic()
        state = {"offset": 0}
        timed_out = False
        while True:
            try:
                exit_code = await asyncio.wait_for(process.wait(), timeout=0.3)
                break
            except asyncio.TimeoutError:
                self._apply_events(task, events_path, state)
                elapsed = time.monotonic() - started
                if task["status"] == "canceling":
                    deadline = self._cancel_deadline or (time.monotonic() + 5)
                    self._cancel_deadline = deadline
                    if time.monotonic() > deadline:
                        await self._terminate(process)
                elif elapsed > self.timeout_sec:
                    timed_out = True
                    task["error"] = f"处理超过 {self.timeout_sec} 秒，已终止"
                    await self._terminate(process)
        self._apply_events(task, events_path, state)
        self._finalize_run(task, exit_code, timed_out)
        self._current = None
        self._current_task = None
        self._cancel_deadline = None

    async def _terminate(self, process: asyncio.subprocess.Process) -> None:
        if process.returncode is not None:
            return
        process.terminate()
        try:
            await asyncio.wait_for(process.wait(), timeout=3)
        except asyncio.TimeoutError:
            process.kill()
            await process.wait()

    def _apply_events(self, task: dict[str, Any], path: Path, state: dict[str, int]) -> None:
        if not path.exists():
            return
        try:
            with path.open("r", encoding="utf-8") as stream:
                stream.seek(state["offset"])
                lines = stream.readlines()
                state["offset"] = stream.tell()
        except OSError:
            return
        changed = False
        for line in lines:
            line = line.strip()
            if not line:
                continue
            try:
                event = json.loads(line)
            except ValueError:
                continue
            kind = event.get("type")
            if kind == "progress":
                total = int(event.get("total") or 0)
                done = int(event.get("done") or 0)
                task["progress"] = {
                    "done": done,
                    "total": total,
                    "percent": round(done * 100 / total, 1) if total else 0.0,
                }
                changed = True
            elif kind == "error":
                task["error"] = str(event.get("message") or "工具处理失败")
                changed = True
        if changed:
            self.store.save_tool_task(task)

    def _finalize_run(self, task: dict[str, Any], exit_code: int, timed_out: bool) -> None:
        task_dir = self.store.tool_task_dir(task["id"])
        if task["status"] == "canceling":
            self._remove_output(task)
            self._finish(task, "canceled", "任务已取消")
            return
        output = task_dir / output_name(task["tool"], task["options"])
        if exit_code == 0 and output.exists() and output.stat().st_size > 0:
            task["result"] = {
                "file": output.name,
                "size": output.stat().st_size,
                "download_name": task.get("download_name", output.name),
            }
            task["progress"]["percent"] = 100.0
            analysis_path = task_dir / "analysis.json"
            if task["tool"] == "watermark-analyze" and analysis_path.exists():
                try:
                    task["analysis"] = json.loads(analysis_path.read_text(encoding="utf-8"))
                except ValueError:
                    task["analysis"] = None
            self._finish(task, "succeeded")
        else:
            self._remove_output(task)
            error = task.get("error") or "工具处理失败"
            if timed_out:
                error = task.get("error") or "处理超时"
            self._finish(task, "failed", error)
        LOGGER.info("tool_task_finished id=%s status=%s exit=%s", task["id"], task["status"], exit_code)

    def _remove_output(self, task: dict[str, Any]) -> None:
        task_dir = self.store.tool_task_dir(task["id"])
        for name in {output_name(task["tool"], task["options"]), "pdfcpu-clean.pdf"}:
            (task_dir / name).unlink(missing_ok=True)


def create_tools_router(manager: ToolManager) -> APIRouter:
    router = APIRouter()

    @router.get("/tools")
    async def list_tools() -> dict[str, Any]:
        return manager.definitions()

    @router.get("/tools/tasks")
    async def list_tasks(
        status: str | None = Query(default=None),
        page: int = Query(default=1, ge=1),
        page_size: int = Query(default=20, ge=1, le=100),
    ) -> dict[str, Any]:
        items = sorted(manager.tasks.values(), key=lambda item: item.get("created_at", ""), reverse=True)
        if status and status != "all":
            items = [item for item in items if item.get("status") == status]
        total = len(items)
        start = (page - 1) * page_size
        return {"items": items[start : start + page_size], "total": total, "page": page, "page_size": page_size}

    @router.get("/tools/tasks/{task_id}")
    async def get_task(task_id: str) -> dict[str, Any]:
        return manager.get(task_id)

    @router.post("/tools/tasks/{task_id}/cancel")
    async def cancel_task(task_id: str) -> dict[str, Any]:
        return await manager.cancel(task_id)

    @router.post("/tools/tasks/{task_id}/retry")
    async def retry_task(task_id: str) -> dict[str, Any]:
        return await manager.retry(task_id)

    @router.delete("/tools/tasks/{task_id}")
    async def delete_task(task_id: str) -> dict[str, str]:
        manager.delete(task_id)
        return {"status": "deleted"}

    @router.get("/tools/tasks/{task_id}/download")
    async def download_task(task_id: str) -> FileResponse:
        task = manager.get(task_id)
        result = task.get("result") or {}
        if task.get("status") != "succeeded" or not result.get("file"):
            raise ApiError(409, "no_output", "暂无可下载的结果")
        task_dir = manager.store.tool_task_dir(task_id)
        target = safe_join(task_dir, str(result["file"]))
        if not target.is_file():
            raise ApiError(404, "not_found", "结果文件不存在")
        name = sanitize_filename(str(result.get("download_name") or target.name), target.name)
        disposition = f"attachment; filename=\"output{target.suffix}\"; filename*=UTF-8''{quote(name)}"
        return FileResponse(target, media_type=media_type(target), headers={"Content-Disposition": disposition})

    @router.get("/tools/tasks/{task_id}/preview/{page_number}")
    async def preview_page(task_id: str, page_number: int) -> FileResponse:
        manager.get(task_id)
        if not 1 <= page_number <= 5000:
            raise ApiError(404, "not_found", "预览页不存在")
        target = safe_join(
            manager.store.tool_task_dir(task_id), f"preview/{page_number:04d}.png"
        )
        if not target.is_file():
            raise ApiError(404, "not_found", "预览页不存在")
        return FileResponse(target, media_type="image/png")

    @router.get("/tools/tasks/{task_id}/log")
    async def task_log(task_id: str, tail: int = Query(default=200, ge=1, le=2000)) -> PlainTextResponse:
        manager.get(task_id)
        path = manager.store.tool_task_dir(task_id) / "app.log"
        if not path.exists():
            return PlainTextResponse("")
        lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
        return PlainTextResponse("\n".join(lines[-tail:]))

    @router.post("/tools/watermark/analyze")
    async def analyze_watermark(request: Request) -> dict[str, Any]:
        body = await _json_body(request)
        try:
            payload = ToolCreateIn.model_validate(body)
        except ValueError as exc:
            raise ApiError(400, "invalid_payload", str(exc)) from exc
        return await manager.create_from_upload("watermark-analyze", payload)

    @router.post("/tools/watermark/remove")
    async def remove_watermark(request: Request) -> dict[str, Any]:
        body = await _json_body(request)
        options = body.get("options") if isinstance(body.get("options"), dict) else {}
        if body.get("confirm_authorized") is not True and options.get("confirm_authorized") is not True:
            raise ApiError(422, "authorization_required", "必须先确认有权处理该文档")
        merged = {**options, **{key: value for key, value in body.items() if key not in {"upload_id", "file_index", "options"}}}
        try:
            payload = ToolCreateIn(
                upload_id=body.get("upload_id"),
                file_index=int(body.get("file_index") or 0),
                options=merged,
            )
        except ValueError as exc:
            raise ApiError(400, "invalid_payload", str(exc)) from exc
        return await manager.create_from_upload("watermark-remove", payload)

    @router.post("/tools/{tool}")
    async def create_task(tool: str, request: Request) -> dict[str, Any]:
        try:
            get_tool_spec(tool)
        except ToolValidationError as exc:
            raise _api_error(exc) from exc
        content_type = request.headers.get("content-type", "")
        if "multipart/form-data" in content_type:
            form = await request.form()
            raw = form.get("options")
            try:
                options = json.loads(raw) if isinstance(raw, str) and raw.strip() else {}
            except ValueError as exc:
                raise ApiError(400, "invalid_json", "options 必须是 JSON 字符串") from exc
            if not isinstance(options, dict):
                raise ApiError(400, "invalid_json", "options 必须是对象")
            return await manager.create_from_files(tool, form, options)
        body = await _json_body(request)
        try:
            payload = ToolCreateIn.model_validate(body)
        except ValueError as exc:
            raise ApiError(400, "invalid_payload", str(exc)) from exc
        return await manager.create_from_upload(tool, payload)

    return router


async def _json_body(request: Request) -> dict[str, Any]:
    try:
        body = await request.json()
    except ValueError as exc:
        raise ApiError(400, "invalid_json", "请求体必须是 JSON") from exc
    if not isinstance(body, dict):
        raise ApiError(400, "invalid_json", "请求体必须是对象")
    return body
