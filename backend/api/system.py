import base64
import io
import logging
import time
from pathlib import Path
from typing import Any

import fitz
import httpx
from fastapi import APIRouter, Request

from backend import __version__
from backend.api.jobs import JobManager
from backend.api.settings import MIRRORS, SettingsManager
from backend.api.store import ApiError, DataStore
from backend.detect import (
    configured_model_dir,
    disk_usage,
    engine_availability,
    hardware_info,
    model_dir_status,
)
from backend.models.downloader import DownloadManager

LOGGER = logging.getLogger("api.system")
LOW_SPACE_BYTES = 2 * 1024 * 1024 * 1024


def create_system_router(
    store: DataStore,
    settings: SettingsManager,
    manager: JobManager,
    downloads: DownloadManager,
) -> APIRouter:
    router = APIRouter()

    def model_dir() -> Path:
        return configured_model_dir(settings)

    @router.get("/system/capabilities")
    async def capabilities() -> dict[str, Any]:
        disk = disk_usage(store.root)
        engines = engine_availability(settings)
        data = {
            "version": __version__,
            "platform": hardware_info(),
            "engines": engines,
            "model_dir": model_dir_status(model_dir()),
            "data_dir": {"path": str(store.root), "disk": disk, "low_space": disk["free"] < LOW_SPACE_BYTES},
            "queue": manager.summary(),
            "remote": {
                "openai_configured": settings.remote_configured("openai"),
                "deepseek_ocr_configured": settings.remote_configured("deepseek-ocr"),
            },
        }
        return data

    @router.get("/system/settings")
    async def get_settings() -> dict[str, Any]:
        return settings.public()

    @router.put("/system/settings")
    async def put_settings(request: Request) -> dict[str, Any]:
        if downloads.running:
            raise ApiError(409, "download_busy", "模型下载进行中，暂不能修改设置")
        try:
            payload = await request.json()
        except ValueError as exc:
            raise ApiError(400, "invalid_json", "请求体必须是 JSON") from exc
        status = engine_availability(settings)
        updated = settings.update(payload, engine_available=lambda name: status.get(name, False))
        manager.reschedule_cleanup()
        LOGGER.info("settings_updated default_engine=%s allow_remote=%s", updated.get("default_engine"), updated.get("allow_remote"))
        return updated

    @router.post("/system/cleanup")
    async def cleanup_now() -> dict[str, int]:
        result = manager.cleanup_now()
        LOGGER.info(
            "manual_cleanup jobs=%s uploads=%s tools=%s",
            result["jobs"],
            result["uploads"],
            result["tools"],
        )
        return result

    @router.get("/system/models")
    async def list_models() -> dict[str, Any]:
        return {
            "items": downloads.list_items(),
            "mirrors": list(MIRRORS),
            "mirror": settings.data.get("mirror", "auto"),
            "auto_download": bool(settings.data.get("auto_download", True)),
            "available": True,
            "download": downloads.latest(),
        }

    @router.post("/system/models/download")
    async def download_models(request: Request) -> dict[str, Any]:
        try:
            payload = await request.json()
        except ValueError as exc:
            raise ApiError(400, "invalid_json", "请求体必须是 JSON") from exc
        if not isinstance(payload, dict):
            raise ApiError(400, "invalid_json", "请求体必须是对象")
        mirror = str(payload.get("mirror") or settings.data.get("mirror", "auto"))
        mirror_url = str(payload.get("mirror_url") or settings.data.get("mirror_url", ""))
        record = downloads.start(payload.get("models"), mirror, mirror_url)
        LOGGER.info("model_download_requested id=%s models=%s", record["id"], record["models"])
        return record

    @router.get("/system/models/download/{download_id}")
    async def download_status(download_id: str) -> dict[str, Any]:
        return downloads.status(download_id)

    @router.post("/system/models/download/{download_id}/cancel")
    async def cancel_download(download_id: str) -> dict[str, Any]:
        return downloads.cancel(download_id)

    @router.post("/system/remote-test")
    async def remote_test(request: Request) -> dict[str, Any]:
        try:
            payload = await request.json()
        except ValueError as exc:
            raise ApiError(400, "invalid_json", "请求体必须是 JSON") from exc
        provider = str(payload.get("provider") or "")
        if provider == "openai":
            return await _test_openai(settings)
        if provider == "deepseek-ocr":
            return await _test_deepseek(settings)
        raise ApiError(400, "invalid_provider", "provider 只支持 openai 或 deepseek-ocr")

    return router


async def _test_openai(settings: SettingsManager) -> dict[str, Any]:
    section = settings.data.get("openai", {})
    if not settings.remote_configured("openai"):
        raise ApiError(400, "remote_not_configured", "OpenAI 兼容接口尚未配置")
    image = _probe_png()
    payload = {
        "model": section.get("model", ""),
        "max_tokens": 8,
        "messages": [
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": "回复 ok"},
                    {
                        "type": "image_url",
                        "image_url": {"url": f"data:image/png;base64,{base64.b64encode(image).decode()}"},
                    },
                ],
            }
        ],
    }
    started = time.monotonic()
    url = str(section.get("base_url", "")).rstrip("/") + "/chat/completions"
    try:
        async with httpx.AsyncClient(timeout=float(section.get("timeout_sec", 120))) as client:
            response = await client.post(
                url,
                json=payload,
                headers={"Authorization": f"Bearer {section.get('api_key', '')}"},
            )
    except httpx.HTTPError as exc:
        raise ApiError(502, "upstream_failed", f"连接失败: {exc}") from exc
    elapsed = int((time.monotonic() - started) * 1000)
    if response.status_code >= 400:
        LOGGER.warning("remote_test_failed provider=openai status=%s", response.status_code)
        raise ApiError(502, "upstream_failed", f"上游返回 {response.status_code}: {response.text[:200]}")
    LOGGER.info("remote_test_ok provider=openai elapsed_ms=%s", elapsed)
    return {"ok": True, "provider": "openai", "elapsed_ms": elapsed}


async def _test_deepseek(settings: SettingsManager) -> dict[str, Any]:
    section = settings.data.get("deepseek_ocr", {})
    if not settings.remote_configured("deepseek-ocr"):
        raise ApiError(400, "remote_not_configured", "DeepSeek OCR 接口尚未配置")
    pdf = _probe_pdf()
    started = time.monotonic()
    url = str(section.get("base_url", "https://api.deepseek.com")).rstrip("/") + "/v1/tools/ocr"
    try:
        async with httpx.AsyncClient(timeout=60.0) as client:
            response = await client.post(
                url,
                headers={"Authorization": f"Bearer {section.get('api_key', '')}"},
                data={"purpose": section.get("purpose", "text_recognition")},
                files={"file": ("probe.pdf", pdf, "application/pdf")},
            )
    except httpx.HTTPError as exc:
        raise ApiError(502, "upstream_failed", f"连接失败: {exc}") from exc
    elapsed = int((time.monotonic() - started) * 1000)
    if response.status_code >= 400:
        LOGGER.warning("remote_test_failed provider=deepseek status=%s", response.status_code)
        raise ApiError(502, "upstream_failed", f"上游返回 {response.status_code}: {response.text[:200]}")
    LOGGER.info("remote_test_ok provider=deepseek elapsed_ms=%s", elapsed)
    return {"ok": True, "provider": "deepseek-ocr", "elapsed_ms": elapsed}


def _probe_png() -> bytes:
    from PIL import Image

    image = Image.new("RGB", (64, 64), (255, 255, 255))
    buffer = io.BytesIO()
    image.save(buffer, format="PNG")
    return buffer.getvalue()


def _probe_pdf() -> bytes:
    document = fitz.open()
    page = document.new_page()
    page.insert_text((72, 72), "probe")
    data = document.tobytes()
    document.close()
    return data
