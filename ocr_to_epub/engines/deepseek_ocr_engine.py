import logging
import os
import time
from dataclasses import dataclass
from typing import Any

import httpx

from ocr_to_epub.engines.base import PageArtifact, PageInput, count_markdown
from ocr_to_epub.errors import EngineUnavailable

LOGGER = logging.getLogger(__name__)


@dataclass(frozen=True)
class DeepSeekConfig:
    base_url: str = "https://api.deepseek.com"
    api_key: str = ""
    purpose: str = "text_recognition"
    timeout_sec: float = 180.0
    retries: int = 2

    @classmethod
    def from_env(cls) -> "DeepSeekConfig":
        try:
            timeout = float(os.environ.get("DEEPSEEK_TIMEOUT_SEC", "180"))
        except ValueError:
            timeout = 180.0
        purpose = os.environ.get("DEEPSEEK_OCR_PURPOSE", "text_recognition")
        return cls(
            base_url=os.environ.get("DEEPSEEK_BASE_URL", "https://api.deepseek.com").strip()
            or "https://api.deepseek.com",
            api_key=os.environ.get("DEEPSEEK_API_KEY", "").strip(),
            purpose=purpose if purpose in {"text_recognition", "rich_layout_recognition"} else "text_recognition",
            timeout_sec=timeout,
        )

    def ready(self) -> bool:
        return bool(self.api_key)


class DeepSeekOCREngine:
    name = "deepseek-ocr"

    def __init__(
        self,
        config: DeepSeekConfig | None = None,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        self.config = config or DeepSeekConfig.from_env()
        self._transport = transport

    @property
    def version(self) -> str:
        return "v1"

    def is_available(self) -> bool:
        return self.config.ready()

    def convert(self, page: PageInput) -> PageArtifact:
        if not self.is_available():
            raise EngineUnavailable("DeepSeek OCR 接口尚未配置")
        started = time.monotonic()
        markdown = self._recognize(page)
        headings, tables = count_markdown(markdown)
        return PageArtifact(
            markdown=markdown,
            engine=self.name,
            seconds=time.monotonic() - started,
            headings=headings,
            tables=tables,
        )

    def _recognize(self, page: PageInput) -> str:
        url = self.config.base_url.rstrip("/") + "/v1/tools/ocr"
        headers = {"Authorization": f"Bearer {self.config.api_key}"}
        files = {"file": (page.image_path.name, page.image_path.read_bytes(), "image/png")}
        data = {"purpose": self.config.purpose}
        last_error: Exception | None = None
        for attempt in range(self.config.retries + 1):
            try:
                with httpx.Client(timeout=self.config.timeout_sec, transport=self._transport) as client:
                    response = client.post(url, headers=headers, data=data, files=files)
            except httpx.HTTPError as exc:
                last_error = exc
            else:
                if response.status_code >= 400:
                    raise RuntimeError(
                        f"DeepSeek OCR 返回 {response.status_code}: {response.text[:200]}"
                    )
                try:
                    payload = response.json()
                except ValueError as exc:
                    raise RuntimeError("DeepSeek OCR 返回内容不是 JSON") from exc
                return _extract_text(payload)
            if attempt < self.config.retries:
                delay = 0.5 * (2**attempt)
                LOGGER.warning(
                    "deepseek_retry page=%s attempt=%s delay=%.1fs reason=%s",
                    page.page_number,
                    attempt + 1,
                    delay,
                    last_error,
                )
                time.sleep(delay)
        raise RuntimeError(f"DeepSeek OCR 调用失败: {last_error}")


def _extract_text(payload: dict[str, Any]) -> str:
    pages = payload.get("pages")
    if isinstance(pages, list):
        chunks = []
        for item in pages:
            if not isinstance(item, dict):
                continue
            text = item.get("text") or item.get("markdown") or ""
            if text:
                chunks.append(str(text).strip())
        if chunks:
            return "\n\n".join(chunks)
    text = payload.get("text") or payload.get("markdown") or ""
    return str(text).strip()
