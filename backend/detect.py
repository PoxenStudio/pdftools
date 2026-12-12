import platform
import shutil
from pathlib import Path
from typing import Any

import psutil

from backend.api.settings import SettingsManager
from backend.config import load_runtime_config
from backend.engines.docling_engine import DoclingEngine
from backend.engines.mineru_engine import MinerUEngine
from backend.engines.paddleocr_engine import PaddleOCRStructureEngine, PaddleOCRTextEngine
from backend.models.manifest import MODELS, installed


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
        "paddleocr": PaddleOCRTextEngine().is_available(),
        "paddleocr-structure": PaddleOCRStructureEngine().is_available(),
        "openai": settings.remote_configured("openai"),
        "deepseek-ocr": settings.remote_configured("deepseek-ocr"),
    }


def configured_model_dir(settings: SettingsManager) -> Path:
    return Path(settings.data.get("model_dir") or load_runtime_config().model_dir).expanduser()


def models_installed(settings: SettingsManager, engine: str, model_dir: Path | None = None) -> bool:
    root = model_dir or configured_model_dir(settings)
    entries = [entry for entry in MODELS if entry.engine == engine and not entry.optional]
    return bool(entries) and all(installed(root, entry) for entry in entries)


def formula_model_installed(model_dir: Path) -> bool:
    entry = next((item for item in MODELS if item.id == "docling-formula"), None)
    return entry is not None and installed(model_dir, entry)


def paddleocr_formula_installed(model_dir: Path) -> bool:
    entry = next((item for item in MODELS if item.id == "paddleocr-formula"), None)
    return entry is not None and installed(model_dir, entry)


def local_engine_ready(settings: SettingsManager, engine: str) -> bool:
    return engine_availability(settings).get(engine, False) and models_installed(settings, engine)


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
