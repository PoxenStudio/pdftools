import json
from pathlib import Path

import fitz
import httpx
import pytest
from PIL import Image

from ocr_to_epub.engines import build_engine_chain
from ocr_to_epub.engines.base import PageArtifact, PageInput
from ocr_to_epub.engines.deepseek_ocr_engine import DeepSeekConfig, DeepSeekOCREngine
from ocr_to_epub.engines.openai_engine import OpenAIConfig, OpenAIEngine
from ocr_to_epub.errors import AllPagesFailed, EngineUnavailable
from ocr_to_epub.service import pipeline
from ocr_to_epub.service.options import ConvertOptions
from ocr_to_epub.service.pipeline import convert


def _page_input(tmp_path: Path) -> PageInput:
    image_path = tmp_path / "page.png"
    image = Image.new("RGB", (200, 300), "white")
    image.paste((0, 0, 0), (10, 10, 60, 60))
    image.save(image_path)
    assets = tmp_path / "assets"
    assets.mkdir()
    return PageInput(page_number=1, image_path=image_path, assets_dir=assets, lang="zh")


def _openai_config() -> OpenAIConfig:
    return OpenAIConfig(base_url="https://example.test/v1", model="vision-test", api_key="sk-test")


def test_openai_engine_parses_json_and_crops_figures(tmp_path: Path) -> None:
    content = json.dumps(
        {
            "markdown": "# 第一章\n\n正文内容\n\n<table><tr><td>1</td></tr></table>",
            "figures": [{"bbox": [10, 10, 60, 60]}],
        }
    )

    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/v1/chat/completions"
        return httpx.Response(200, json={"choices": [{"message": {"content": content}}]})

    engine = OpenAIEngine(config=_openai_config(), transport=httpx.MockTransport(handler))
    artifact = engine.convert(_page_input(tmp_path))

    assert artifact.engine == "openai"
    assert artifact.headings == 1
    assert artifact.tables == 1
    assert artifact.images == 1
    assert artifact.assets[0].exists()
    assert "![](assets/" in artifact.markdown
    assert "正文内容" in artifact.markdown


def test_openai_engine_falls_back_to_plain_markdown(tmp_path: Path) -> None:
    def handler(_: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"choices": [{"message": {"content": "纯文本正文"}}]})

    engine = OpenAIEngine(config=_openai_config(), transport=httpx.MockTransport(handler))
    artifact = engine.convert(_page_input(tmp_path))

    assert artifact.markdown == "纯文本正文"
    assert artifact.images == 0


def test_openai_engine_requires_configuration(tmp_path: Path) -> None:
    engine = OpenAIEngine(config=OpenAIConfig(base_url="", model="", api_key=""))
    assert engine.is_available() is False
    with pytest.raises(EngineUnavailable):
        engine.convert(_page_input(tmp_path))


def test_deepseek_engine_joins_page_text(tmp_path: Path) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/v1/tools/ocr"
        return httpx.Response(
            200,
            json={"pages": [{"text": "# 标题\n\n正文"}, {"text": "<table></table>"}]},
        )

    engine = DeepSeekOCREngine(
        config=DeepSeekConfig(api_key="ds-test"), transport=httpx.MockTransport(handler)
    )
    artifact = engine.convert(_page_input(tmp_path))

    assert artifact.engine == "deepseek-ocr"
    assert artifact.headings == 1
    assert artifact.tables == 1
    assert "正文" in artifact.markdown


def test_build_engine_chain_explicit_remote_needs_permission() -> None:
    with pytest.raises(EngineUnavailable):
        build_engine_chain("openai", allow_remote=False, fallback=False)


def test_build_engine_chain_auto_with_fallback(monkeypatch: pytest.MonkeyPatch) -> None:
    from ocr_to_epub.engines.deepseek_ocr_engine import DeepSeekOCREngine
    from ocr_to_epub.engines.docling_engine import DoclingEngine
    from ocr_to_epub.engines.mineru_engine import MinerUEngine
    from ocr_to_epub.engines.openai_engine import OpenAIEngine

    monkeypatch.setattr(DoclingEngine, "is_available", lambda self: True)
    monkeypatch.setattr(MinerUEngine, "is_available", lambda self: False)
    monkeypatch.setattr(OpenAIEngine, "is_available", lambda self: True)
    monkeypatch.setattr(DeepSeekOCREngine, "is_available", lambda self: False)

    chain = build_engine_chain("auto", allow_remote=True, fallback=True)
    assert [engine.name for engine in chain] == ["docling", "openai"]


class _FailingEngine:
    name = "docling"
    version = "test"

    def is_available(self) -> bool:
        return True

    def convert(self, page: PageInput) -> PageArtifact:
        raise RuntimeError("boom")


class _GoodEngine:
    name = "mineru"
    version = "test"

    def is_available(self) -> bool:
        return True

    def convert(self, page: PageInput) -> PageArtifact:
        return PageArtifact(markdown="# 标题\n\n备用引擎正文", engine=self.name, seconds=0.01)


def _scan_pdf(path: Path) -> None:
    document = fitz.open()
    page = document.new_page()
    page.draw_rect(fitz.Rect(50, 50, 200, 200), color=(1, 0, 0), fill=(1, 0, 0))
    document.save(path)
    document.close()


def test_pipeline_falls_back_to_next_engine(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        pipeline, "build_engine_chain", lambda *args, **kwargs: [_FailingEngine(), _GoodEngine()]
    )
    source = tmp_path / "scan.pdf"
    _scan_pdf(source)

    result = convert(
        ConvertOptions(
            input_path=source,
            output_path=tmp_path / "out.epub",
            workdir=tmp_path / "work",
            fallback=True,
        )
    )

    assert result.report.per_page[0].engine == "mineru"
    assert "备用引擎正文" in result.content


def test_pipeline_without_fallback_records_failure(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(pipeline, "build_engine_chain", lambda *args, **kwargs: [_FailingEngine()])
    source = tmp_path / "scan.pdf"
    _scan_pdf(source)

    with pytest.raises(AllPagesFailed):
        convert(
            ConvertOptions(
                input_path=source,
                output_path=tmp_path / "out.epub",
                workdir=tmp_path / "work",
                fallback=False,
            )
        )
