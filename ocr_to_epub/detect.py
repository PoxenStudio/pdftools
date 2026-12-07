import platform
import shutil
from pathlib import Path
from typing import Any

import psutil

from ocr_to_epub.api.settings import SettingsManager
from ocr_to_epub.engines.docling_engine import DoclingEngine
from ocr_to_epub.engines.mineru_engine import MinerUEngine


def _gpu_available() -> bool:
    if Path("/dev/nvidia0").exists():
        return True
    try:
        import torch
    except ImportError:
        return False
    try:
        return bool(torch.cuda.is_available())
    except Exception:
        return False


def hardware_info() -> dict[str, Any]:
    memory = psutil.virtual_memory()
    return {
        "machine": platform.machine(),
        "system": platform.system(),
        "cpu_count": psutil.cpu_count(logical=True) or 1,
        "memory_total": memory.total,
        "memory_available": memory.available,
        "gpu": _gpu_available(),
    }


def engine_availability(settings: SettingsManager) -> dict[str, bool]:
    return {
        "docling": DoclingEngine().is_available(),
        "mineru": MinerUEngine().is_available(),
        "openai": settings.remote_configured("openai"),
        "deepseek-ocr": settings.remote_configured("deepseek-ocr"),
    }


def model_dir_status(model_dir: Path) -> dict[str, Any]:
    exists = model_dir.exists()
    writable = exists and model_dir.is_dir() and model_dir.stat().st_mode & 0o200 != 0
    return {"path": str(model_dir), "exists": exists, "writable": writable}


def disk_usage(path: Path) -> dict[str, Any]:
    try:
        usage = shutil.disk_usage(path)
    except OSError:
        return {"total": 0, "used": 0, "free": 0}
    return {"total": usage.total, "used": usage.used, "free": usage.free}


def engine_available(settings: SettingsManager, name: str) -> bool:
    status = engine_availability(settings)
    return bool(status.get(name, False))
