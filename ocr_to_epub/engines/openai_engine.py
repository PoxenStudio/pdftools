import base64
import json
import logging
import os
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import httpx
from PIL import Image

from ocr_to_epub.engines.base import PageArtifact, PageInput, count_markdown
from ocr_to_epub.errors import EngineUnavailable

LOGGER = logging.getLogger(__name__)

PROMPT = (
    "你是文档 OCR 助手。请按人类阅读顺序识别这一页，只输出 JSON 对象，格式为 "
    '{"markdown": "...", "figures": [{"bbox": [x0, y0, x1, y1]}]}。'
    "标题使用 # 或 ##；表格使用 HTML <table> 并保留 colspan/rowspan；"
    "插图不要在 markdown 中输出，只在 figures 中给出页面像素坐标 bbox；没有插图时 figures 为空数组。"
)


@dataclass(frozen=True)
class OpenAIConfig:
    base_url: str
    model: str
    api_key: str
    timeout_sec: float = 120.0
    retries: int = 2

    @classmethod
    def from_env(cls) -> "OpenAIConfig":
        try:
            timeout = float(os.environ.get("OPENAI_TIMEOUT_SEC", "120"))
        except ValueError:
            timeout = 120.0
        return cls(
            base_url=os.environ.get("OPENAI_BASE_URL", "").strip(),
            model=os.environ.get("OPENAI_MODEL", "").strip(),
            api_key=os.environ.get("OPENAI_API_KEY", "").strip(),
            timeout_sec=timeout,
        )

    def ready(self) -> bool:
        return bool(self.base_url and self.model and self.api_key)


class OpenAIEngine:
    name = "openai"

    def __init__(
        self,
        config: OpenAIConfig | None = None,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        self.config = config or OpenAIConfig.from_env()
        self._transport = transport

    @property
    def version(self) -> str:
        return self.config.model or "unconfigured"

    def is_available(self) -> bool:
        return self.config.ready()

    def convert(self, page: PageInput) -> PageArtifact:
        if not self.is_available():
            raise EngineUnavailable("OpenAI 兼容接口尚未配置")
        started = time.monotonic()
        payload = self._request(page)
        markdown, figures = _parse_payload(payload)
        assets, references = self._crop_figures(page, figures)
        if references:
            markdown = f"{markdown.rstrip()}\n\n{references}"
        headings, tables = count_markdown(markdown)
        return PageArtifact(
            markdown=markdown.strip(),
            engine=self.name,
            seconds=time.monotonic() - started,
            headings=headings,
            tables=tables,
            images=len(assets),
            assets=assets,
        )

    def _request(self, page: PageInput) -> dict[str, Any]:
        image = base64.b64encode(page.image_path.read_bytes()).decode()
        body = {
            "model": self.config.model,
            "temperature": 0,
            "messages": [
                {
                    "role": "user",
                    "content": [
                        {"type": "text", "text": PROMPT},
                        {
                            "type": "image_url",
                            "image_url": {"url": f"data:image/png;base64,{image}"},
                        },
                    ],
                }
            ],
        }
        url = self.config.base_url.rstrip("/") + "/chat/completions"
        headers = {"Authorization": f"Bearer {self.config.api_key}"}
        last_error: Exception | None = None
        for attempt in range(self.config.retries + 1):
            try:
                with httpx.Client(timeout=self.config.timeout_sec, transport=self._transport) as client:
                    response = client.post(url, json=body, headers=headers)
            except httpx.HTTPError as exc:
                last_error = exc
            else:
                if response.status_code >= 400:
                    raise RuntimeError(
                        f"OpenAI 兼容接口返回 {response.status_code}: {response.text[:200]}"
                    )
                try:
                    return response.json()
                except ValueError as exc:
                    raise RuntimeError("OpenAI 兼容接口返回内容不是 JSON") from exc
            if attempt < self.config.retries:
                delay = 0.5 * (2**attempt)
                LOGGER.warning(
                    "openai_retry page=%s attempt=%s delay=%.1fs reason=%s",
                    page.page_number,
                    attempt + 1,
                    delay,
                    last_error,
                )
                time.sleep(delay)
        raise RuntimeError(f"OpenAI 兼容接口调用失败: {last_error}")

    def _crop_figures(self, page: PageInput, figures: list[Any]) -> tuple[list[Path], str]:
        if not figures:
            return [], ""
        assets: list[Path] = []
        references: list[str] = []
        with Image.open(page.image_path) as image:
            width, height = image.size
            for index, item in enumerate(figures, start=1):
                bbox = _as_bbox(item, width, height)
                if bbox is None:
                    continue
                left, top, right, bottom = bbox
                if right - left < 16 or bottom - top < 16:
                    continue
                target = page.assets_dir / f"img_{page.page_number:04d}_{index:02d}.png"
                image.crop(bbox).save(target, format="PNG")
                assets.append(target)
                references.append(f"![](assets/{target.name})")
        return assets, "\n\n".join(references)


def _as_bbox(item: Any, width: int, height: int) -> tuple[int, int, int, int] | None:
    if not isinstance(item, dict):
        return None
    raw = item.get("bbox")
    if not isinstance(raw, (list, tuple)) or len(raw) != 4:
        return None
    try:
        values = [float(value) for value in raw]
    except (TypeError, ValueError):
        return None
    if max(values) <= 1.0:
        values = [values[0] * width, values[1] * height, values[2] * width, values[3] * height]
    left, top, right, bottom = (int(round(value)) for value in values)
    left = max(0, min(left, width - 1))
    top = max(0, min(top, height - 1))
    right = max(left + 1, min(right, width))
    bottom = max(top + 1, min(bottom, height))
    return left, top, right, bottom


def _parse_payload(payload: dict[str, Any]) -> tuple[str, list[Any]]:
    content = _message_content(payload)
    data = _loads_object(content)
    if data is None:
        return content.strip(), []
    markdown = str(data.get("markdown") or "").strip()
    figures = data.get("figures")
    return markdown, figures if isinstance(figures, list) else []


def _message_content(payload: dict[str, Any]) -> str:
    choices = payload.get("choices")
    if not isinstance(choices, list) or not choices:
        raise RuntimeError("OpenAI 兼容接口响应缺少 choices")
    message = choices[0].get("message") if isinstance(choices[0], dict) else None
    content = message.get("content") if isinstance(message, dict) else None
    if isinstance(content, list):
        return "\n".join(
            str(part.get("text", "")) for part in content if isinstance(part, dict)
        ).strip()
    return str(content or "").strip()


def _loads_object(content: str) -> dict[str, Any] | None:
    text = content.strip()
    if text.startswith("```"):
        text = text.strip("`")
        if text.startswith("json"):
            text = text[4:]
        text = text.strip()
    if not text.startswith("{"):
        return None
    try:
        data = json.loads(text)
    except ValueError:
        return None
    return data if isinstance(data, dict) else None
