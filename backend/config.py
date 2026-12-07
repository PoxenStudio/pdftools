import os
from dataclasses import dataclass
from pathlib import Path

DEFAULT_DPI = 250
REMOTE_DPI = 150
DEFAULT_MODEL_DIR = Path("/models")
DEFAULT_LOG_LIMIT = 5 * 1024 * 1024
DEFAULT_LOG_BACKUPS = 7
DEFAULT_MAX_UPLOAD_MB = 500
DEFAULT_JOB_RETENTION_DAYS = 7
DEFAULT_QUEUE_SIZE = 3
DEFAULT_UPLOAD_TTL_HOURS = 24
DEFAULT_SESSION_MAX_MB = 500
DEFAULT_MAX_PAGES = 5000
DEFAULT_DEFAULT_ENGINE = "auto"


def env_str(name: str, default: str = "") -> str:
    return os.environ.get(name, default)


def env_bool(name: str, default: bool = False) -> bool:
    value = os.environ.get(name)
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


def env_int(name: str, default: int) -> int:
    value = os.environ.get(name)
    if value is None or not value.strip():
        return default
    return int(value)


def env_path(name: str, default: Path) -> Path:
    value = os.environ.get(name)
    return Path(value).expanduser() if value else default


@dataclass(frozen=True)
class RuntimeConfig:
    model_dir: Path
    auto_download: bool
    model_mirror: str
    model_mirror_url: str
    log_level: str
    log_dir: Path | None
    max_upload_mb: int
    job_retention_days: int
    queue_size: int


def load_runtime_config() -> RuntimeConfig:
    log_dir_value = os.environ.get("OCR_LOG_DIR")
    return RuntimeConfig(
        model_dir=env_path("OCR_MODEL_DIR", DEFAULT_MODEL_DIR),
        auto_download=env_bool("OCR_AUTO_DOWNLOAD", True),
        model_mirror=env_str("OCR_MODEL_MIRROR", "auto"),
        model_mirror_url=env_str("OCR_MODEL_MIRROR_URL", ""),
        log_level=env_str("OCR_LOG_LEVEL", "INFO").upper(),
        log_dir=Path(log_dir_value).expanduser() if log_dir_value else None,
        max_upload_mb=env_int("WEB_MAX_UPLOAD_MB", DEFAULT_MAX_UPLOAD_MB),
        job_retention_days=env_int("WEB_JOB_RETENTION_DAYS", DEFAULT_JOB_RETENTION_DAYS),
        queue_size=env_int("OCR_QUEUE_SIZE", DEFAULT_QUEUE_SIZE),
    )
