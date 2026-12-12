import copy
import os
from pathlib import Path
from typing import Any, Callable
from urllib.parse import urlparse

from backend.api.store import ApiError, SCHEMA_VERSION, DataStore
from backend.config import DEFAULT_DEFAULT_ENGINE

ENGINES = ("auto", "docling", "mineru", "paddleocr", "paddleocr-structure", "openai", "deepseek-ocr")
MIRRORS = ("auto", "modelscope", "hf-mirror", "huggingface", "custom")
PURPOSES = ("text_recognition", "rich_layout_recognition")

DEFAULT_SETTINGS: dict[str, Any] = {
    "schema_version": SCHEMA_VERSION,
    "default_engine": DEFAULT_DEFAULT_ENGINE,
    "allow_remote": False,
    "openai": {
        "base_url": "",
        "model": "",
        "api_key": "",
        "concurrency": 2,
        "timeout_sec": 120,
    },
    "deepseek_ocr": {
        "base_url": "https://api.deepseek.com",
        "api_key": "",
        "purpose": "text_recognition",
    },
    "mirror": "auto",
    "mirror_url": "",
    "auto_download": True,
    "cleanup_hour": 0,
}


def _env_bool(name: str, default: bool) -> bool:
    value = os.environ.get(name)
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


def _seed_from_env() -> dict[str, Any]:
    data = copy.deepcopy(DEFAULT_SETTINGS)
    data["default_engine"] = os.environ.get("OCR_DEFAULT_ENGINE", DEFAULT_DEFAULT_ENGINE)
    if data["default_engine"] not in ENGINES:
        data["default_engine"] = DEFAULT_DEFAULT_ENGINE
    data["allow_remote"] = _env_bool("OCR_ALLOW_REMOTE", False)
    data["mirror"] = os.environ.get("OCR_MODEL_MIRROR", "auto")
    if data["mirror"] not in MIRRORS:
        data["mirror"] = "auto"
    data["mirror_url"] = os.environ.get("OCR_MODEL_MIRROR_URL", "")
    data["auto_download"] = _env_bool("OCR_AUTO_DOWNLOAD", True)
    data["openai"]["base_url"] = os.environ.get("OPENAI_BASE_URL", "")
    data["openai"]["model"] = os.environ.get("OPENAI_MODEL", "")
    data["openai"]["api_key"] = os.environ.get("OPENAI_API_KEY", "")
    data["deepseek_ocr"]["base_url"] = os.environ.get("DEEPSEEK_BASE_URL", "https://api.deepseek.com")
    data["deepseek_ocr"]["api_key"] = os.environ.get("DEEPSEEK_API_KEY", "")
    return data


def _valid_url(value: str, field: str, https_only: bool = False) -> None:
    if not value:
        return
    parsed = urlparse(value)
    schemes = {"https"} if https_only else {"http", "https"}
    if parsed.scheme not in schemes or not parsed.hostname:
        raise ApiError(400, "invalid_url", f"{field} 必须是以 http(s) 开头的合法地址")
    if parsed.port is not None and not 0 < parsed.port < 65536:
        raise ApiError(400, "invalid_url", f"{field} 端口非法")


def _as_int(value: Any, field: str) -> int:
    try:
        return int(value)
    except (TypeError, ValueError) as exc:
        raise ApiError(400, "invalid_settings", f"{field} 必须是整数") from exc


def _require_object(value: Any, field: str) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise ApiError(400, "invalid_settings", f"{field} 必须是对象")
    return value


def _reject_unknown(data: dict[str, Any], allowed: set[str], field: str) -> None:
    unknown = set(data) - allowed
    if unknown:
        raise ApiError(400, "invalid_settings", f"{field} 包含未知字段: {','.join(sorted(unknown))}")


class SettingsManager:
    def __init__(self, store: DataStore) -> None:
        self.store = store
        self.path = store.settings_path
        self._data: dict[str, Any] = {}

    def load(self) -> dict[str, Any]:
        existing = self.store.read_settings()
        if existing is not None:
            if existing.get("schema_version") != SCHEMA_VERSION:
                raise ApiError(500, "settings_schema", "settings.json 版本不受支持，请备份后删除")
            self._data = self._normalize(existing)
            return self._data
        seeded = self._normalize(_seed_from_env())
        self.store.write_settings(seeded)
        self._data = seeded
        return seeded

    def _normalize(self, data: dict[str, Any]) -> dict[str, Any]:
        merged = copy.deepcopy(DEFAULT_SETTINGS)
        for key, value in data.items():
            if key in {"openai", "deepseek_ocr"} and isinstance(value, dict):
                merged[key].update(value)
            elif key != "schema_version":
                merged[key] = value
        merged["schema_version"] = SCHEMA_VERSION
        return merged

    @property
    def data(self) -> dict[str, Any]:
        return self._data

    def public(self) -> dict[str, Any]:
        data = copy.deepcopy(self._data)
        for provider in ("openai", "deepseek_ocr"):
            section = data.get(provider, {})
            section["api_key_configured"] = bool(section.pop("api_key", ""))
        return data

    def remote_configured(self, provider: str) -> bool:
        if provider == "openai":
            section = self._data.get("openai", {})
            return bool(section.get("base_url")) and bool(section.get("model")) and bool(section.get("api_key"))
        if provider == "deepseek-ocr":
            return bool(self._data.get("deepseek_ocr", {}).get("api_key"))
        return False

    def update(
        self,
        payload: dict[str, Any],
        engine_available: Callable[[str], bool] | None = None,
    ) -> dict[str, Any]:
        if not isinstance(payload, dict):
            raise ApiError(400, "invalid_settings", "请求体必须是对象")
        _reject_unknown(
            payload,
            {
                "default_engine",
                "allow_remote",
                "openai",
                "deepseek_ocr",
                "mirror",
                "mirror_url",
                "auto_download",
                "cleanup_hour",
            },
            "settings",
        )
        candidate = copy.deepcopy(self._data)
        if "default_engine" in payload:
            engine = payload["default_engine"]
            if engine not in ENGINES:
                raise ApiError(400, "invalid_engine", "默认引擎不在允许范围内")
            candidate["default_engine"] = engine
        if "allow_remote" in payload:
            if not isinstance(payload["allow_remote"], bool):
                raise ApiError(400, "invalid_settings", "allow_remote 必须是布尔值")
            candidate["allow_remote"] = payload["allow_remote"]
        if "mirror" in payload:
            if payload["mirror"] not in MIRRORS:
                raise ApiError(400, "invalid_mirror", "镜像源不在允许范围内")
            candidate["mirror"] = payload["mirror"]
        if "mirror_url" in payload:
            mirror_url = str(payload["mirror_url"] or "")
            _valid_url(mirror_url, "mirror_url", https_only=True)
            candidate["mirror_url"] = mirror_url
        if "auto_download" in payload:
            if not isinstance(payload["auto_download"], bool):
                raise ApiError(400, "invalid_settings", "auto_download 必须是布尔值")
            candidate["auto_download"] = payload["auto_download"]
        if "cleanup_hour" in payload:
            hour = payload["cleanup_hour"]
            if isinstance(hour, bool) or not isinstance(hour, (int, float)) or int(hour) != hour:
                raise ApiError(400, "invalid_settings", "cleanup_hour 必须是 0~23 的整数")
            hour = int(hour)
            if not 0 <= hour <= 23:
                raise ApiError(400, "invalid_settings", "cleanup_hour 必须在 0~23 之间")
            candidate["cleanup_hour"] = hour

        if "openai" in payload:
            section = _require_object(payload["openai"], "openai")
            _reject_unknown(section, {"base_url", "model", "api_key", "clear_api_key", "concurrency", "timeout_sec"}, "openai")
            target = candidate["openai"]
            if "base_url" in section:
                base_url = str(section["base_url"] or "")
                _valid_url(base_url, "openai.base_url")
                target["base_url"] = base_url
            if "model" in section:
                target["model"] = str(section["model"] or "")
            if "api_key" in section:
                api_key = str(section["api_key"] or "")
                if api_key:
                    target["api_key"] = api_key
            if "clear_api_key" in section:
                if not isinstance(section["clear_api_key"], bool):
                    raise ApiError(400, "invalid_settings", "openai.clear_api_key 必须是布尔值")
                if section["clear_api_key"]:
                    target["api_key"] = ""
            if "concurrency" in section:
                concurrency = _as_int(section["concurrency"], "openai.concurrency")
                if not 2 <= concurrency <= 4:
                    raise ApiError(400, "invalid_settings", "并发数必须在 2~4 之间")
                target["concurrency"] = concurrency
            if "timeout_sec" in section:
                timeout = _as_int(section["timeout_sec"], "openai.timeout_sec")
                if not 10 <= timeout <= 600:
                    raise ApiError(400, "invalid_settings", "超时时间必须在 10~600 秒之间")
                target["timeout_sec"] = timeout

        if "deepseek_ocr" in payload:
            section = _require_object(payload["deepseek_ocr"], "deepseek_ocr")
            _reject_unknown(section, {"base_url", "api_key", "clear_api_key", "purpose"}, "deepseek_ocr")
            target = candidate["deepseek_ocr"]
            if "base_url" in section:
                base_url = str(section["base_url"] or "")
                _valid_url(base_url, "deepseek_ocr.base_url")
                target["base_url"] = base_url
            if "api_key" in section:
                api_key = str(section["api_key"] or "")
                if api_key:
                    target["api_key"] = api_key
            if "clear_api_key" in section:
                if not isinstance(section["clear_api_key"], bool):
                    raise ApiError(400, "invalid_settings", "deepseek_ocr.clear_api_key 必须是布尔值")
                if section["clear_api_key"]:
                    target["api_key"] = ""
            if "purpose" in section:
                if section["purpose"] not in PURPOSES:
                    raise ApiError(400, "invalid_settings", "purpose 不在允许范围内")
                target["purpose"] = section["purpose"]

        engine = candidate["default_engine"]
        if engine in {"openai", "deepseek-ocr"} and not self._remote_ready(candidate, engine):
            raise ApiError(400, "engine_not_configured", f"默认引擎 {engine} 未完成接口配置")
        if engine in {"docling", "mineru", "paddleocr", "paddleocr-structure"} and engine_available is not None and not engine_available(engine):
            raise ApiError(400, "engine_not_installed", f"引擎 {engine} 未安装或模型缺失")

        try:
            self.store.write_settings(candidate)
        except OSError as exc:
            raise ApiError(500, "settings_write_failed", f"写入 settings.json 失败: {exc}") from exc
        self._data = candidate
        return self.public()

    def _remote_ready(self, data: dict[str, Any], engine: str) -> bool:
        if engine == "openai":
            section = data["openai"]
            return bool(section.get("base_url")) and bool(section.get("model")) and bool(section.get("api_key"))
        return bool(data["deepseek_ocr"].get("api_key"))
