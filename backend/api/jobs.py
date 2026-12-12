import asyncio
import json
import logging
import os
import re
import secrets
import shutil
import sys
import time
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Callable
from urllib.parse import quote

import fitz
import nh3
from fastapi import APIRouter, File, Query, Request, UploadFile
from fastapi.responses import FileResponse, PlainTextResponse, Response
from markdown_it import MarkdownIt
from pydantic import BaseModel, Field
from starlette.datastructures import UploadFile as StarletteUploadFile

from backend.api.settings import ENGINES, SettingsManager
from backend.api.store import ApiError, DataStore, SCHEMA_VERSION, now_iso, parse_iso, safe_join
from backend.config import (
    DEFAULT_MAX_PAGES,
    DEFAULT_MAX_UPLOAD_MB,
    DEFAULT_QUEUE_SIZE,
    DEFAULT_SESSION_MAX_MB,
    DEFAULT_UPLOAD_TTL_HOURS,
)
from backend.detect import (
    configured_model_dir,
    engine_availability,
    formula_model_installed,
    local_engine_ready,
    models_installed,
    paddleocr_formula_installed,
)
from backend.pdf.loader import PdfLoader, parse_page_selection

LOGGER = logging.getLogger("api.jobs")
STATUSES = {"queued", "running", "canceling", "succeeded", "partial", "failed", "canceled"}
TERMINAL = {"succeeded", "partial", "failed", "canceled"}
MAX_JOBS_PER_SESSION = 10
ASSET_TAGS = {
    "a", "blockquote", "br", "code", "col", "colgroup", "div", "em", "h1", "h2", "h3",
    "h4", "h5", "h6", "hr", "img", "li", "ol", "p", "pre", "s", "span", "strong",
    "table", "tbody", "td", "tfoot", "th", "thead", "tr", "ul",
}
ASSET_ATTRIBUTES = {
    "a": {"href", "title"},
    "img": {"src", "alt", "title", "width", "height"},
    "td": {"colspan", "rowspan"},
    "th": {"colspan", "rowspan"},
    "col": {"span"},
    "colgroup": {"span"},
}


def new_id() -> str:
    return f"{datetime.now().strftime('%Y%m%d%H%M%S')}-{secrets.token_hex(3)}"


def seconds_until_hour(hour: int, now: datetime | None = None) -> float:
    current = now or datetime.now()
    target = current.replace(hour=hour, minute=0, second=0, microsecond=0)
    if target <= current:
        target += timedelta(days=1)
    return (target - current).total_seconds()


def sanitize_filename(name: str) -> str:
    base = Path(name or "download.pdf").name
    cleaned = re.sub(r"[\x00-\x1f\x7f/\\:*?\"<>|]", "", base).strip()
    return cleaned or "download.pdf"


def inspect_pdf(path: Path) -> dict[str, Any]:
    try:
        document = fitz.open(path)
    except Exception as exc:
        raise ApiError(400, "invalid_pdf", f"无法打开 PDF: {exc}") from exc
    try:
        pages = document.page_count
        encrypted = bool(document.needs_pass)
    finally:
        document.close()
    if pages <= 0:
        raise ApiError(400, "invalid_pdf", "PDF 没有页面")
    if pages > DEFAULT_MAX_PAGES:
        raise ApiError(400, "too_many_pages", f"页数超过 {DEFAULT_MAX_PAGES} 页")
    return {"pages": pages, "encrypted": encrypted}


class MetadataIn(BaseModel):
    title: str = ""
    author: str = ""
    publisher: str = ""
    date: str = ""
    description: str = ""


class JobOptionsIn(BaseModel):
    engine: str = "auto"
    dpi: int = 250
    lang: str = "zh"
    toc_depth: int = 2
    allow_remote: bool = False
    max_pages: int = 0
    no_images: bool = False
    no_tables: bool = False
    formula: bool = False
    chapter_split: str = "auto"
    fixed_chapter_pages: int = 20
    page_header_footer: str = "auto"
    skip_pages: str = ""
    drop_pages: str = ""


class JobCreateIn(BaseModel):
    upload_id: str | None = None
    file_index: int = 0
    options: JobOptionsIn = Field(default_factory=JobOptionsIn)
    metadata: MetadataIn = Field(default_factory=MetadataIn)


class RetryIn(BaseModel):
    skip_pages: str | None = None
    drop_pages: str | None = None
    max_pages: int | None = None
    formula: bool | None = None


def _pdf_needs_ocr(source: Path, max_pages: int) -> bool:
    try:
        with PdfLoader(source) as loader:
            return any(plan.needs_ocr for plan in loader.plan(max_pages))
    except Exception:
        return True


def _remote_ocr_ready(options: dict[str, Any], settings: SettingsManager) -> bool:
    return bool(options["allow_remote"]) and (
        settings.remote_configured("openai") or settings.remote_configured("deepseek-ocr")
    )


def _validate_options(
    options: dict[str, Any],
    settings: SettingsManager,
    source: Path | None = None,
    page_count: int = 0,
) -> str:
    engine = options["engine"]
    if engine not in ENGINES:
        raise ApiError(400, "invalid_engine", "引擎不在允许范围内")
    if not 72 <= options["dpi"] <= 600:
        raise ApiError(400, "invalid_dpi", "DPI 必须在 72~600 之间")
    if options["lang"] not in {"zh", "en"}:
        raise ApiError(400, "invalid_lang", "语言只支持 zh / en")
    if not 1 <= options["toc_depth"] <= 3:
        raise ApiError(400, "invalid_toc_depth", "目录层级必须在 1~3 之间")
    if options["max_pages"] < 0:
        raise ApiError(400, "invalid_max_pages", "只处理前 N 页必须为正整数")
    if options["chapter_split"] not in {"auto", "heading", "regex", "fixed"}:
        raise ApiError(400, "invalid_chapter_split", "章节切分方式不在允许范围内")
    if not 1 <= options["fixed_chapter_pages"] <= 100:
        raise ApiError(400, "invalid_fixed_chapter_pages", "每章页数必须在 1~100 之间")
    if options["page_header_footer"] not in {"auto", "strip", "keep"}:
        raise ApiError(400, "invalid_header_footer", "页眉页脚选项不在允许范围内")
    if page_count > 0:
        try:
            parse_page_selection(options.get("skip_pages", ""), page_count)
            dropped = parse_page_selection(options.get("drop_pages", ""), page_count)
        except ValueError as exc:
            raise ApiError(400, "invalid_page_selection", str(exc)) from exc
        if len(dropped) >= page_count:
            raise ApiError(400, "all_pages_dropped", "不能删除全部页面")

    effective = engine if engine != "auto" else settings.data.get("default_engine", "auto")
    if effective in {"openai", "deepseek-ocr"}:
        if not options["allow_remote"]:
            raise ApiError(400, "remote_not_allowed", "该引擎会把页面图发送到远程接口，请先开启隐私开关")
        if not settings.remote_configured(effective):
            raise ApiError(400, "remote_not_configured", f"引擎 {effective} 尚未配置接口")
    elif effective in {"docling", "mineru", "paddleocr", "paddleocr-structure"}:
        if not engine_availability(settings).get(effective, False):
            raise ApiError(400, "engine_not_installed", f"引擎 {effective} 未安装")
        if not models_installed(settings, effective):
            raise ApiError(
                400,
                "models_not_installed",
                f"引擎 {effective} 的模型尚未下载，请先在系统页下载模型或改用其他引擎",
            )
    elif effective == "auto":
        needs_ocr = True if source is None else _pdf_needs_ocr(source, options["max_pages"])
        if needs_ocr and not _remote_ocr_ready(options, settings):
            if not any(local_engine_ready(settings, name) for name in ("docling", "mineru", "paddleocr")):
                raise ApiError(
                    400,
                    "no_engine_available",
                    "未检测到可用的 OCR 模型，且未配置 OpenAI/DeepSeek OCR。"
                    "请先在系统页下载模型，或配置远程 OCR 后再提交任务",
                )
    if options.get("formula"):
        if effective not in {"docling", "auto", "paddleocr-structure"}:
            raise ApiError(
                400,
                "formula_not_supported",
                "公式识别只支持 Docling 与 PaddleOCR 结构解析引擎",
            )
        model_dir = configured_model_dir(settings)
        if effective == "paddleocr-structure":
            if not paddleocr_formula_installed(model_dir):
                raise ApiError(
                    400,
                    "formula_model_missing",
                    "公式识别需要先下载 PaddleOCR 公式识别模型，请先在系统页下载后再提交",
                )
        elif not formula_model_installed(model_dir):
            raise ApiError(
                400,
                "formula_model_missing",
                "公式识别需要先下载 Docling 公式识别模型，请先在系统页下载后再提交",
            )
    return effective


class JobManager:
    def __init__(
        self,
        store: DataStore,
        settings: SettingsManager,
        queue_size: int = DEFAULT_QUEUE_SIZE,
        max_upload_mb: int = DEFAULT_MAX_UPLOAD_MB,
        retention_days: int = 7,
        upload_ttl_hours: int = DEFAULT_UPLOAD_TTL_HOURS,
    ) -> None:
        self.store = store
        self.settings = settings
        self.queue_size = max(1, queue_size)
        self.max_upload_mb = max_upload_mb
        self.retention_days = retention_days
        self.upload_ttl_hours = upload_ttl_hours
        self.jobs: dict[str, dict[str, Any]] = {}
        self.pending: list[str] = []
        self._wake = asyncio.Event()
        self._stopping = False
        self._runner: asyncio.Task[None] | None = None
        self._current: asyncio.subprocess.Process | None = None
        self._current_job: str | None = None
        self._cancel_deadline: float | None = None
        self._idempotency: dict[str, tuple[str, datetime]] = {}
        self.downloads: Any = None
        self.gate: asyncio.Lock | None = None
        self.on_cleanup: Callable[[], None] | None = None
        self._cleanup_wake = asyncio.Event()
        self._cleanup_runner: asyncio.Task[None] | None = None
        self.project_root = Path(__file__).resolve().parents[2]

    async def start(self) -> None:
        self.store.ensure()
        self.settings.load()
        self.store.cleanup(self.retention_days, self.upload_ttl_hours)
        self._restore()
        self._runner = asyncio.create_task(self._run_loop())
        self._cleanup_runner = asyncio.create_task(self._cleanup_loop())
        LOGGER.info("job_manager_started pending=%s queue_limit=%s", len(self.pending), self.queue_size)

    async def stop(self) -> None:
        self._stopping = True
        self._wake.set()
        self._cleanup_wake.set()
        if self._current is not None and self._current.returncode is None:
            self._current.terminate()
            try:
                await asyncio.wait_for(self._current.wait(), timeout=5)
            except asyncio.TimeoutError:
                self._current.kill()
        if self._cleanup_runner is not None:
            self._cleanup_runner.cancel()
            try:
                await self._cleanup_runner
            except asyncio.CancelledError:
                pass
        if self._runner is not None:
            self._runner.cancel()
            try:
                await self._runner
            except asyncio.CancelledError:
                pass
        LOGGER.info("job_manager_stopped")

    def reschedule_cleanup(self) -> None:
        self._cleanup_wake.set()

    def cleanup_now(self) -> dict[str, int]:
        result = self.store.cleanup(self.retention_days, self.upload_ttl_hours)
        for job_id in list(self.jobs):
            if not self.store.job_path(job_id).exists():
                self.jobs.pop(job_id, None)
                if job_id in self.pending:
                    self.pending.remove(job_id)
        if self.on_cleanup is not None:
            self.on_cleanup()
        return result

    async def _cleanup_loop(self) -> None:
        while not self._stopping:
            try:
                hour = int(self.settings.data.get("cleanup_hour", 0) or 0)
            except (TypeError, ValueError):
                hour = 0
            if not 0 <= hour <= 23:
                hour = 0
            try:
                await asyncio.wait_for(self._cleanup_wake.wait(), timeout=seconds_until_hour(hour))
                self._cleanup_wake.clear()
                continue
            except asyncio.TimeoutError:
                pass
            try:
                result = self.cleanup_now()
                LOGGER.info(
                    "scheduled_cleanup jobs=%s uploads=%s tools=%s",
                    result["jobs"],
                    result["uploads"],
                    result["tools"],
                )
            except Exception:
                LOGGER.exception("scheduled_cleanup_failed")

    def _restore(self) -> None:
        restored = 0
        for job in self.store.list_jobs():
            job_id = job.get("id")
            if not job_id:
                continue
            if job.get("schema_version") != SCHEMA_VERSION:
                job["status"] = "failed"
                job["error"] = "任务文件版本不受支持，请删除后重新创建"
                job["finished_at"] = now_iso()
                self.store.save_job(job)
                self.jobs[job_id] = job
                continue
            if job.get("status") in {"running", "canceling"}:
                job["status"] = "failed"
                job["error"] = "服务重启中断"
                job["finished_at"] = now_iso()
                self.store.save_job(job)
            self.jobs[job_id] = job
            if job.get("status") == "queued":
                self.pending.append(job_id)
                restored += 1
        self.pending.sort(key=lambda jid: self.jobs[jid].get("created_at", ""))
        if restored:
            self._wake.set()

    def summary(self) -> dict[str, Any]:
        running = next((jid for jid, job in self.jobs.items() if job.get("status") == "running"), None)
        return {
            "pending": len(self.pending),
            "running": running,
            "limit": self.queue_size,
            "total": len(self.jobs),
        }

    def get(self, job_id: str) -> dict[str, Any]:
        job = self.jobs.get(job_id)
        if job is None:
            raise ApiError(404, "not_found", "任务不存在")
        return job

    def _enqueue(self, job_id: str) -> None:
        if len(self.pending) >= self.queue_size:
            raise ApiError(409, "queue_full", "队列已满，请等待现有任务完成")
        self.pending.append(job_id)
        self._wake.set()

    def _job_dir(self, job: dict[str, Any]) -> Path:
        return self.store.job_dir(job["id"])

    def _write_worker_spec(self, job: dict[str, Any]) -> None:
        options = job["options"]
        spec = {
            "input": "input.pdf",
            "output": "output.epub",
            "report": "output.report.json",
            "workdir": "workdir",
            "engine": job["engine"],
            "allow_remote": options["allow_remote"],
            "dpi": options["dpi"],
            "lang": options["lang"],
            "toc_depth": options["toc_depth"],
            "metadata": job["metadata"],
            "chapter_split": options["chapter_split"],
            "fixed_chapter_pages": options["fixed_chapter_pages"],
            "page_header_footer": options["page_header_footer"],
            "skip_pages": options["skip_pages"],
            "drop_pages": options["drop_pages"],
            "max_pages": options["max_pages"],
            "no_images": options["no_images"],
            "no_tables": options["no_tables"],
            "formula": options.get("formula", False),
            "resume": True,
            "log_level": "INFO",
            "model_dir": str(self.settings.data.get("model_dir") or os.environ.get("OCR_MODEL_DIR", "/models")),
            "auto_download_models": bool(self.settings.data.get("auto_download", True)),
            "model_mirror": self.settings.data.get("mirror", "auto"),
            "model_mirror_url": self.settings.data.get("mirror_url", ""),
        }
        (self._job_dir(job) / "worker.json").write_text(
            json.dumps(spec, ensure_ascii=False, indent=2), encoding="utf-8"
        )

    def _new_job(
        self,
        file_name: str,
        file_size: int,
        pages: int,
        engine: str,
        options: dict[str, Any],
        metadata: dict[str, str],
        job_id: str | None = None,
    ) -> dict[str, Any]:
        job_id = job_id or new_id()
        return {
            "schema_version": SCHEMA_VERSION,
            "id": job_id,
            "file_name": file_name,
            "file_size": file_size,
            "status": "queued",
            "engine": engine,
            "options": {
                "dpi": options["dpi"],
                "lang": options["lang"],
                "toc_depth": options["toc_depth"],
                "allow_remote": options["allow_remote"],
                "chapter_split": options["chapter_split"],
                "fixed_chapter_pages": options["fixed_chapter_pages"],
                "page_header_footer": options["page_header_footer"],
                "skip_pages": options["skip_pages"],
                "drop_pages": options["drop_pages"],
                "max_pages": options["max_pages"],
                "no_images": options["no_images"],
                "no_tables": options["no_tables"],
                "formula": options.get("formula", False),
            },
            "metadata": metadata,
            "progress": {"total": pages, "done": 0, "percent": 0.0},
            "stats": {"chars": 0, "tables": 0, "images": 0, "failed": 0},
            "failed_pages": [],
            "fallback_pages": [],
            "warnings": [],
            "error": None,
            "created_at": now_iso(),
            "started_at": None,
            "finished_at": None,
            "result": {"epub": None, "report": None},
        }

    async def create_from_upload(
        self, payload: JobCreateIn, idempotency_key: str | None
    ) -> dict[str, Any]:
        existing = self._check_idempotency(idempotency_key)
        if existing is not None:
            return existing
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
        if not 0 <= payload.file_index < len(files):
            raise ApiError(400, "invalid_file_index", "文件序号超出范围")
        info = files[payload.file_index]
        options = payload.options.model_dump()
        source = self.store.upload_dir(payload.upload_id) / f"{payload.file_index + 1:04d}.pdf"
        engine = _validate_options(options, self.settings, source, int(info["pages"]))
        metadata = payload.metadata.model_dump()

        job = self._new_job(
            info["name"], int(info["size"]), int(info["pages"]), engine, options, metadata
        )
        job_dir = self.store.job_dir(job["id"])
        job_dir.mkdir(parents=True, exist_ok=True)
        try:
            shutil.move(str(source), str(job_dir / "input.pdf"))
        except OSError as exc:
            shutil.rmtree(job_dir, ignore_errors=True)
            raise ApiError(500, "upload_move_failed", f"无法移动上传文件: {exc}") from exc
        self.store.delete_upload(payload.upload_id)
        (job_dir / "workdir").mkdir(parents=True, exist_ok=True)
        self.store.save_job(job)
        self._write_worker_spec(job)
        self.jobs[job["id"]] = job
        try:
            self._enqueue(job["id"])
        except ApiError:
            self.jobs.pop(job["id"], None)
            self.store.delete_job(job["id"])
            raise
        self._remember_idempotency(idempotency_key, job["id"])
        LOGGER.info("job_created id=%s engine=%s pages=%s", job["id"], engine, job["progress"]["total"])
        return job

    async def create_from_files(
        self,
        upload: UploadFile,
        payload: JobCreateIn,
        idempotency_key: str | None,
    ) -> dict[str, Any]:
        existing = self._check_idempotency(idempotency_key)
        if existing is not None:
            return existing
        name = sanitize_filename(upload.filename or "book.pdf")
        if not name.lower().endswith(".pdf"):
            raise ApiError(415, "unsupported_media_type", "只接受 PDF 文件")
        job_id = new_id()
        job_dir = self.store.job_dir(job_id)
        job_dir.mkdir(parents=True, exist_ok=True)
        target = job_dir / "input.pdf"
        size = 0
        limit = self.max_upload_mb * 1024 * 1024
        try:
            with target.open("wb") as stream:
                while True:
                    chunk = await upload.read(1024 * 1024)
                    if not chunk:
                        break
                    size += len(chunk)
                    if size > limit:
                        raise ApiError(413, "file_too_large", f"单文件不能超过 {self.max_upload_mb}MB")
                    stream.write(chunk)
            info = inspect_pdf(target)
            if info["encrypted"]:
                raise ApiError(400, "encrypted_pdf", "加密 PDF 暂不支持转换")
            options = payload.options.model_dump()
            engine = _validate_options(options, self.settings, target, info["pages"])
            metadata = payload.metadata.model_dump()
            job = self._new_job(name, size, info["pages"], engine, options, metadata, job_id=job_id)
            (job_dir / "workdir").mkdir(parents=True, exist_ok=True)
            self.store.save_job(job)
            self._write_worker_spec(job)
            self.jobs[job["id"]] = job
            try:
                self._enqueue(job["id"])
            except ApiError:
                self.jobs.pop(job["id"], None)
                self.store.delete_job(job["id"])
                raise
            self._remember_idempotency(idempotency_key, job["id"])
            return job
        except ApiError:
            shutil.rmtree(job_dir, ignore_errors=True)
            raise
        except Exception as exc:
            shutil.rmtree(job_dir, ignore_errors=True)
            raise ApiError(500, "upload_failed", f"保存上传文件失败: {exc}") from exc

    def _check_idempotency(self, key: str | None) -> dict[str, Any] | None:
        if not key:
            return None
        entry = self._idempotency.get(key)
        if entry is None:
            return None
        job_id, created = entry
        if datetime.now().astimezone() - created > timedelta(hours=24):
            self._idempotency.pop(key, None)
            return None
        return self.jobs.get(job_id)

    def _remember_idempotency(self, key: str | None, job_id: str) -> None:
        if not key:
            return
        self._idempotency[key] = (job_id, datetime.now().astimezone())

    async def cancel(self, job_id: str) -> dict[str, Any]:
        job = self.get(job_id)
        status = job["status"]
        if status == "queued":
            if job_id in self.pending:
                self.pending.remove(job_id)
            self._finish(job, "canceled")
            return job
        if status == "running":
            job["status"] = "canceling"
            self.store.save_job(job)
            proc = self._current
            if proc is not None and self._current_job == job_id and proc.returncode is None:
                self._cancel_deadline = time.monotonic() + 10
                try:
                    proc.terminate()
                except ProcessLookupError:
                    pass
                LOGGER.info("job_cancel_signaled id=%s", job_id)
            return job
        raise ApiError(409, "invalid_state", "当前状态不能取消")

    async def retry(
        self, job_id: str, updates: dict[str, str] | None = None
    ) -> dict[str, Any]:
        job = self.get(job_id)
        if job["status"] not in TERMINAL:
            raise ApiError(409, "invalid_state", "任务尚未结束，不能重试")
        if len(self.pending) >= self.queue_size:
            raise ApiError(409, "queue_full", "队列已满，请等待现有任务完成")
        pdf_path = self._job_dir(job) / "input.pdf"
        if not pdf_path.exists():
            raise ApiError(409, "input_missing", "原始 PDF 已删除，无法重试")
        if updates:
            page_count = inspect_pdf(pdf_path)["pages"]
            try:
                parse_page_selection(
                    updates.get("skip_pages", job["options"].get("skip_pages", "")),
                    page_count,
                )
                dropped = parse_page_selection(
                    updates.get("drop_pages", job["options"].get("drop_pages", "")),
                    page_count,
                )
            except ValueError as exc:
                raise ApiError(400, "invalid_page_selection", str(exc)) from exc
            if len(dropped) >= page_count:
                raise ApiError(400, "all_pages_dropped", "不能删除全部页面")
            max_pages = updates.get("max_pages")
            if max_pages is not None and max_pages < 0:
                raise ApiError(400, "invalid_max_pages", "只处理前 N 页必须为正整数")
            if updates.get("formula"):
                if job["engine"] not in {"docling", "auto", "paddleocr-structure"}:
                    raise ApiError(
                        400,
                        "formula_not_supported",
                        "公式识别只支持 Docling 与 PaddleOCR 结构解析引擎",
                    )
                model_dir = configured_model_dir(self.settings)
                if job["engine"] == "paddleocr-structure":
                    if not paddleocr_formula_installed(model_dir):
                        raise ApiError(
                            400,
                            "formula_model_missing",
                            "公式识别需要先下载 PaddleOCR 公式识别模型，请先在系统页下载后再重试",
                        )
                elif not formula_model_installed(model_dir):
                    raise ApiError(
                        400,
                        "formula_model_missing",
                        "公式识别需要先下载 Docling 公式识别模型，请先在系统页下载后再重试",
                    )
            for key in ("skip_pages", "drop_pages", "max_pages", "formula"):
                if updates.get(key) is not None:
                    job["options"][key] = updates[key]
            self._write_worker_spec(job)
        job["status"] = "queued"
        job["error"] = None
        job["failed_pages"] = []
        job["fallback_pages"] = []
        job["warnings"] = []
        job["stats"] = {"chars": 0, "tables": 0, "images": 0, "failed": 0}
        job["progress"]["done"] = 0
        job["progress"]["percent"] = 0.0
        job["result"] = {"epub": None, "report": None}
        job["started_at"] = None
        job["finished_at"] = None
        self.store.save_job(job)
        self._enqueue(job_id)
        LOGGER.info("job_retried id=%s", job_id)
        return job

    def delete(self, job_id: str) -> None:
        job = self.get(job_id)
        if job["status"] not in TERMINAL:
            raise ApiError(409, "invalid_state", "任务仍在运行，不能删除")
        self.jobs.pop(job_id, None)
        self.store.delete_job(job_id)
        for key, (jid, _) in list(self._idempotency.items()):
            if jid == job_id:
                self._idempotency.pop(key, None)
        LOGGER.info("job_deleted id=%s", job_id)

    def _finish(self, job: dict[str, Any], status: str, error: str | None = None) -> None:
        job["status"] = status
        job["error"] = error
        job["finished_at"] = now_iso()
        self.store.save_job(job)

    async def _run_loop(self) -> None:
        while not self._stopping:
            if not self.pending:
                self._wake.clear()
                await self._wake.wait()
                continue
            job_id = self.pending.pop(0)
            job = self.jobs.get(job_id)
            if job is None or job.get("status") != "queued":
                continue
            try:
                await self._run_job(job)
            except asyncio.CancelledError:
                raise
            except Exception:
                LOGGER.exception("job_runner_error id=%s", job_id)
                self._finish(job, "failed", "任务执行器异常")

    async def _run_job(self, job: dict[str, Any]) -> None:
        if self.gate is None:
            await self._execute_job(job)
            return
        async with self.gate:
            if job.get("status") != "queued":
                return
            await self._execute_job(job)

    async def _execute_job(self, job: dict[str, Any]) -> None:
        while self.downloads is not None and self.downloads.running:
            await asyncio.sleep(0.5)
        job_id = job["id"]
        job_dir = self._job_dir(job)
        events_path = job_dir / "events.jsonl"
        events_path.unlink(missing_ok=True)
        job["status"] = "running"
        job["started_at"] = now_iso()
        job["finished_at"] = None
        job["error"] = None
        job["failed_pages"] = []
        job["fallback_pages"] = []
        job["warnings"] = []
        job["stats"] = {"chars": 0, "tables": 0, "images": 0, "failed": 0}
        job["progress"]["done"] = 0
        job["progress"]["percent"] = 0.0
        job["result"] = {"epub": None, "report": None}
        if not (job_dir / "worker.json").exists():
            self._write_worker_spec(job)
        self.store.save_job(job)
        self._current_job = job_id
        self._cancel_deadline = None
        env = os.environ.copy()
        env["PYTHONPATH"] = str(self.project_root) + os.pathsep + env.get("PYTHONPATH", "")
        openai_section = self.settings.data.get("openai", {})
        deepseek_section = self.settings.data.get("deepseek_ocr", {})
        env.update(
            {
                "OPENAI_BASE_URL": openai_section.get("base_url", ""),
                "OPENAI_MODEL": openai_section.get("model", ""),
                "OPENAI_API_KEY": openai_section.get("api_key", ""),
                "DEEPSEEK_BASE_URL": deepseek_section.get("base_url", ""),
                "DEEPSEEK_API_KEY": deepseek_section.get("api_key", ""),
                "DEEPSEEK_OCR_PURPOSE": deepseek_section.get("purpose", "text_recognition"),
            }
        )
        try:
            proc = await asyncio.create_subprocess_exec(
                sys.executable,
                "-m",
                "backend.service.worker",
                "--job-dir",
                str(job_dir),
                cwd=str(self.project_root),
                env=env,
                stdout=asyncio.subprocess.DEVNULL,
                stderr=asyncio.subprocess.DEVNULL,
            )
        except OSError as exc:
            self._current = None
            self._current_job = None
            self._finish(job, "failed", f"无法启动转换进程: {exc}")
            return
        self._current = proc
        LOGGER.info("job_started id=%s pid=%s", job_id, proc.pid)
        state = {"offset": 0, "done": 0, "total": job["progress"].get("total", 0)}
        while True:
            try:
                exit_code = await asyncio.wait_for(proc.wait(), timeout=0.5)
                break
            except asyncio.TimeoutError:
                self._apply_events(job, events_path, state)
                if job["status"] == "canceling":
                    deadline = self._cancel_deadline or (time.monotonic() + 10)
                    self._cancel_deadline = deadline
                    if time.monotonic() > deadline and proc.returncode is None:
                        proc.kill()
        self._apply_events(job, events_path, state)
        self._finalize(job, exit_code)
        self._current = None
        self._current_job = None
        self._cancel_deadline = None

    def _apply_events(self, job: dict[str, Any], path: Path, state: dict[str, Any]) -> None:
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
                total = int(event.get("total") or state["total"] or 0)
                done = int(event.get("done") or 0)
                state["done"] = done
                job["progress"]["total"] = total
                job["progress"]["done"] = done
                job["progress"]["percent"] = round(done * 100 / total, 1) if total else 0.0
                job["stats"]["chars"] += int(event.get("chars") or 0)
                job["stats"]["tables"] += int(event.get("tables") or 0)
                job["stats"]["images"] += int(event.get("images") or 0)
                if event.get("status") == "failed":
                    page = int(event.get("page") or 0)
                    if page and page not in job["failed_pages"]:
                        job["failed_pages"].append(page)
                        job["stats"]["failed"] = len(job["failed_pages"])
                elif event.get("status") == "fallback":
                    page = int(event.get("page") or 0)
                    pages = job.setdefault("fallback_pages", [])
                    if page and page not in pages:
                        pages.append(page)
                changed = True
            elif kind == "error":
                job["error"] = str(event.get("message") or "转换失败")
                changed = True
        if changed:
            self.store.save_job(job)

    def _finalize(self, job: dict[str, Any], exit_code: int) -> None:
        job_dir = self._job_dir(job)
        report_path = job_dir / "output.report.json"
        epub_path = job_dir / "output.epub"
        report = None
        if report_path.exists():
            try:
                report = json.loads(report_path.read_text(encoding="utf-8"))
            except ValueError:
                report = None
        if report:
            job["stats"]["chars"] = int(report.get("chars", 0))
            job["stats"]["tables"] = int(report.get("tables", 0))
            job["stats"]["images"] = int(report.get("images", 0))
            job["failed_pages"] = list(report.get("failed_pages", []))
            job["fallback_pages"] = list(report.get("fallback_pages", []))
            job["stats"]["failed"] = len(job["failed_pages"])
            job["progress"]["total"] = int(report.get("pages", job["progress"].get("total", 0)))
        if job["status"] == "canceling":
            self._finish(job, "canceled")
            return
        has_epub = epub_path.exists() and epub_path.stat().st_size > 0
        if has_epub:
            job["result"] = {"epub": "output.epub", "report": "output.report.json"}
        if exit_code in {0, 6} and has_epub:
            status = (
                "partial"
                if job["failed_pages"] or job.get("fallback_pages") or exit_code == 6
                else "succeeded"
            )
            self._finish(job, status)
        else:
            error = job.get("error") or self._error_message(job_dir, exit_code)
            self._finish(job, "failed", error)
        LOGGER.info(
            "job_finished id=%s status=%s exit=%s failed_pages=%s",
            job["id"],
            job["status"],
            exit_code,
            len(job["failed_pages"]),
        )

    def _error_message(self, job_dir: Path, exit_code: int) -> str:
        mapping = {
            3: "引擎不可用，请检查模型或远程接口配置",
            4: "所有页面处理失败",
            5: "EPUB 生成或校验失败",
            130: "转换被中断",
            -15: "转换进程被终止",
            -9: "内存不足，转换进程被系统终止，请降低 DPI 或提升运行环境内存",
        }
        message = mapping.get(exit_code, f"转换失败（退出码 {exit_code}）")
        log_path = job_dir / "app.log"
        if log_path.exists():
            try:
                tail = log_path.read_text(encoding="utf-8", errors="replace").splitlines()[-40:]
            except OSError:
                tail = []
            for line in reversed(tail):
                if " ERROR " in line or "CRITICAL" in line or "Traceback" in line:
                    detail = line.split(" ERROR ", 1)[-1].split(" CRITICAL ", 1)[-1].strip()
                    if detail:
                        message = f"{message}: {detail[:300]}"
                    break
        return message


md = MarkdownIt("commonmark", {"html": True}).enable("table")


def render_page_html(job_id: str, markdown: str) -> str:
    html = md.render(markdown)
    html = re.sub(r'src="assets/', f'src="/api/jobs/{job_id}/assets/', html)
    return nh3.clean(
        html,
        tags=ASSET_TAGS,
        attributes=ASSET_ATTRIBUTES,
        url_schemes={"http", "https"},
        url_relative="pass_through",
        link_rel="noopener noreferrer",
    )


def create_jobs_router(manager: JobManager) -> APIRouter:
    router = APIRouter()

    @router.get("/health")
    async def health() -> dict[str, str]:
        return {"status": "ok"}

    @router.post("/uploads")
    async def create_upload(files: list[UploadFile] = File(...)) -> dict[str, Any]:
        if not 1 <= len(files) <= MAX_JOBS_PER_SESSION:
            raise ApiError(400, "invalid_file_count", f"一次最多上传 {MAX_JOBS_PER_SESSION} 个文件")
        upload_id = new_id()
        upload_dir = manager.store.upload_dir(upload_id)
        upload_dir.mkdir(parents=True, exist_ok=True)
        total_limit = DEFAULT_SESSION_MAX_MB * 1024 * 1024
        per_file_limit = manager.max_upload_mb * 1024 * 1024
        entries: list[dict[str, Any]] = []
        total = 0
        try:
            for index, upload in enumerate(files, start=1):
                name = sanitize_filename(upload.filename or f"file-{index}.pdf")
                if not name.lower().endswith(".pdf"):
                    raise ApiError(415, "unsupported_media_type", f"{name} 不是 PDF 文件")
                target = upload_dir / f"{index:04d}.pdf"
                size = 0
                with target.open("wb") as stream:
                    while True:
                        chunk = await upload.read(1024 * 1024)
                        if not chunk:
                            break
                        size += len(chunk)
                        total += len(chunk)
                        if size > per_file_limit:
                            raise ApiError(413, "file_too_large", f"{name} 超过单文件上限")
                        if total > total_limit:
                            raise ApiError(413, "file_too_large", "上传会话总大小超过 500MB")
                        stream.write(chunk)
                info = inspect_pdf(target)
                entries.append(
                    {"name": name, "size": size, "pages": info["pages"], "encrypted": info["encrypted"]}
                )
            created = now_iso()
            session = {
                "schema_version": SCHEMA_VERSION,
                "id": upload_id,
                "status": "uploaded",
                "created_at": created,
                "expires_at": (
                    datetime.now().astimezone() + timedelta(hours=manager.upload_ttl_hours)
                ).isoformat(timespec="seconds"),
                "files": entries,
            }
            manager.store.save_upload(session)
            LOGGER.info("upload_created id=%s files=%s", upload_id, len(entries))
            return session
        except ApiError:
            shutil.rmtree(upload_dir, ignore_errors=True)
            raise
        except Exception as exc:
            shutil.rmtree(upload_dir, ignore_errors=True)
            raise ApiError(500, "upload_failed", f"上传失败: {exc}") from exc

    @router.get("/uploads/{upload_id}")
    async def get_upload(upload_id: str) -> dict[str, Any]:
        session = manager.store.read_upload(upload_id)
        if session is None:
            raise ApiError(404, "not_found", "上传会话不存在")
        return session

    @router.delete("/uploads/{upload_id}")
    async def delete_upload(upload_id: str) -> dict[str, str]:
        session = manager.store.read_upload(upload_id)
        if session is None:
            raise ApiError(404, "not_found", "上传会话不存在")
        if session.get("status") != "uploaded":
            raise ApiError(409, "upload_consumed", "上传会话已消费")
        manager.store.delete_upload(upload_id)
        return {"status": "deleted"}

    @router.post("/jobs")
    async def create_job(request: Request, response: Response) -> dict[str, Any]:
        idempotency_key = request.headers.get("Idempotency-Key")
        content_type = request.headers.get("content-type", "")
        if "multipart/form-data" in content_type:
            form = await request.form()
            upload = form.get("file")
            if not isinstance(upload, StarletteUploadFile):
                raise ApiError(400, "missing_file", "缺少上传文件")
            options = JobOptionsIn(
                engine=str(form.get("engine") or "auto"),
                dpi=int(form.get("dpi") or 250),
                lang=str(form.get("lang") or "zh"),
                toc_depth=int(form.get("toc_depth") or 2),
                allow_remote=str(form.get("allow_remote") or "false").lower() == "true",
                max_pages=int(form.get("max_pages") or 0),
                no_images=str(form.get("no_images") or "false").lower() == "true",
                no_tables=str(form.get("no_tables") or "false").lower() == "true",
                formula=str(form.get("formula") or "false").lower() == "true",
                chapter_split=str(form.get("chapter_split") or "auto"),
                fixed_chapter_pages=int(form.get("fixed_chapter_pages") or 20),
                page_header_footer=str(form.get("page_header_footer") or "auto"),
                skip_pages=str(form.get("skip_pages") or ""),
                drop_pages=str(form.get("drop_pages") or ""),
            )
            metadata = MetadataIn(
                title=str(form.get("title") or ""),
                author=str(form.get("author") or ""),
                publisher=str(form.get("publisher") or ""),
                date=str(form.get("date") or ""),
                description=str(form.get("description") or ""),
            )
            payload = JobCreateIn(options=options, metadata=metadata)
            job = await manager.create_from_files(upload, payload, idempotency_key)
        else:
            try:
                body = await request.json()
            except ValueError as exc:
                raise ApiError(400, "invalid_json", "请求体必须是 JSON") from exc
            try:
                payload = JobCreateIn.model_validate(body)
            except ValueError as exc:
                raise ApiError(400, "invalid_payload", str(exc)) from exc
            job = await manager.create_from_upload(payload, idempotency_key)
        response.status_code = 201
        return job

    @router.get("/jobs")
    async def list_jobs(
        status: str | None = Query(default=None),
        q: str | None = Query(default=None),
        page: int = Query(default=1, ge=1),
        page_size: int = Query(default=20, ge=1, le=100),
    ) -> dict[str, Any]:
        if status and status not in STATUSES and status != "all":
            raise ApiError(400, "invalid_status", "状态筛选值非法")
        items = sorted(manager.jobs.values(), key=lambda item: item.get("created_at", ""), reverse=True)
        if status and status != "all":
            items = [item for item in items if item.get("status") == status]
        if q:
            keyword = q.strip().lower()
            items = [item for item in items if keyword in str(item.get("file_name", "")).lower()]
        total = len(items)
        start = (page - 1) * page_size
        return {
            "items": items[start : start + page_size],
            "total": total,
            "page": page,
            "page_size": page_size,
        }

    @router.get("/jobs/{job_id}")
    async def get_job(job_id: str) -> dict[str, Any]:
        return manager.get(job_id)

    @router.post("/jobs/{job_id}/cancel")
    async def cancel_job(job_id: str) -> dict[str, Any]:
        return await manager.cancel(job_id)

    @router.post("/jobs/{job_id}/retry")
    async def retry_job(job_id: str, payload: RetryIn | None = None) -> dict[str, Any]:
        updates = payload.model_dump(exclude_none=True) if payload else {}
        return await manager.retry(job_id, updates or None)

    @router.delete("/jobs/{job_id}")
    async def delete_job(job_id: str) -> dict[str, str]:
        manager.delete(job_id)
        return {"status": "deleted"}

    @router.get("/jobs/{job_id}/pages/{page_number}")
    async def get_page(job_id: str, page_number: int) -> dict[str, Any]:
        job = manager.get(job_id)
        run_dir = _run_dir(manager, job)
        if run_dir is None:
            raise ApiError(409, "page_not_ready", "该页尚未完成")
        page_path = run_dir / "pages" / f"{page_number:04d}.md"
        if not page_path.exists():
            raise ApiError(409, "page_not_ready", "该页尚未完成")
        text = page_path.read_text(encoding="utf-8")
        text = re.sub(r"^<!-- page: \d+ -->\s*", "", text)
        record = _page_record(manager, job, page_number)
        payload = {
            "page": page_number,
            "status": (record or {}).get("status", "ok"),
            "engine": (record or {}).get("engine", job.get("engine")),
            "html": render_page_html(job_id, text),
            "image_url": f"/api/jobs/{job_id}/pages/{page_number}/image",
        }
        return payload

    @router.get("/jobs/{job_id}/pages/{page_number}/image")
    async def get_page_image(job_id: str, page_number: int) -> FileResponse:
        job = manager.get(job_id)
        run_dir = _run_dir(manager, job)
        if run_dir is None:
            raise ApiError(404, "not_found", "该页图片不存在")
        image = run_dir / "pages" / f"{page_number:04d}.png"
        if not image.exists():
            raise ApiError(404, "not_found", "该页图片不存在")
        return FileResponse(image, media_type="image/png")

    @router.get("/jobs/{job_id}/assets/{asset_path:path}")
    async def get_asset(job_id: str, asset_path: str) -> FileResponse:
        job = manager.get(job_id)
        run_dir = _run_dir(manager, job)
        if run_dir is None:
            raise ApiError(404, "not_found", "资源不存在")
        target = safe_join(run_dir / "assets", asset_path)
        if not target.is_file():
            raise ApiError(404, "not_found", "资源不存在")
        return FileResponse(target)

    @router.get("/jobs/{job_id}/report")
    async def get_report(job_id: str) -> dict[str, Any]:
        job = manager.get(job_id)
        path = manager.store.job_dir(job["id"]) / "output.report.json"
        if not path.exists():
            raise ApiError(404, "not_found", "报告尚未生成")
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except ValueError as exc:
            raise ApiError(500, "invalid_report", "报告文件损坏") from exc

    @router.get("/jobs/{job_id}/log")
    async def get_log(job_id: str, tail: int = Query(default=200, ge=1, le=2000)) -> PlainTextResponse:
        job = manager.get(job_id)
        path = manager.store.job_dir(job["id"]) / "app.log"
        if not path.exists():
            return PlainTextResponse("")
        try:
            lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
        except OSError as exc:
            raise ApiError(500, "log_read_failed", f"读取日志失败: {exc}") from exc
        return PlainTextResponse("\n".join(lines[-tail:]))

    @router.get("/jobs/{job_id}/download")
    async def download_job(job_id: str) -> FileResponse:
        job = manager.get(job_id)
        path = manager.store.job_dir(job["id"]) / "output.epub"
        if not path.exists() or path.stat().st_size == 0:
            raise ApiError(409, "no_output", "暂无可下载的 EPUB")
        stem = sanitize_filename(job.get("file_name", "book.pdf"))
        stem = str(Path(stem).with_suffix(".epub"))
        disposition = f"attachment; filename=\"epub.epub\"; filename*=UTF-8''{quote(stem)}"
        return FileResponse(path, media_type="application/epub+zip", headers={"Content-Disposition": disposition})

    return router


def _run_dir(manager: JobManager, job: dict[str, Any]) -> Path | None:
    root = manager.store.job_dir(job["id"]) / "workdir"
    if not root.exists():
        return None
    for candidate in sorted(root.iterdir()):
        if candidate.is_dir() and (candidate / "pages").is_dir():
            return candidate
    return None


def _page_record(manager: JobManager, job: dict[str, Any], page_number: int) -> dict[str, Any] | None:
    path = manager.store.job_dir(job["id"]) / "output.report.json"
    if not path.exists():
        return None
    try:
        report = json.loads(path.read_text(encoding="utf-8"))
    except ValueError:
        return None
    for record in report.get("per_page", []):
        if int(record.get("page", 0)) == page_number:
            return record
    return None
