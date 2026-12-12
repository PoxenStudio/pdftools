from pathlib import Path

import pytest
from PIL import Image

from backend.engines import build_engine_chain
from backend.engines.base import PageInput
from backend.engines.paddleocr_engine import (
    REQUIRED_FILES,
    STRUCTURE_MODELS,
    PaddleOCRStructureEngine,
    PaddleOCRTextEngine,
    lines_to_markdown,
)
from backend.errors import FormulaRecognitionFailed


def _page(tmp_path: Path) -> PageInput:
    image_path = tmp_path / "page.png"
    Image.new("RGB", (200, 300), "white").save(image_path)
    assets = tmp_path / "assets"
    assets.mkdir()
    return PageInput(page_number=1, image_path=image_path, assets_dir=assets, lang="zh")


def _box(top: float, bottom: float, width: float = 100.0) -> list[list[float]]:
    return [[0.0, top], [width, top], [width, bottom], [0.0, bottom]]


def test_lines_to_markdown_merges_nearby_lines() -> None:
    markdown = lines_to_markdown(
        ["第一行", "第二行", "新段落"],
        [_box(0, 20), _box(22, 42), _box(120, 140)],
    )

    assert markdown == "第一行第二行\n\n新段落"


def test_lines_to_markdown_without_boxes_keeps_lines() -> None:
    markdown = lines_to_markdown(["alpha", "beta"], None)

    assert markdown == "alpha\n\nbeta"


def test_text_engine_uses_rec_texts(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    class FakePipeline:
        def predict(self, _image: str, **_kwargs):
            return [
                {
                    "rec_texts": ["扫描正文", "第二行"],
                    "rec_polys": [_box(0, 20), _box(22, 42)],
                }
            ]

    engine = PaddleOCRTextEngine()
    monkeypatch.setattr(PaddleOCRTextEngine, "is_available", lambda self: True)
    monkeypatch.setattr(engine, "_pipeline", lambda formula: FakePipeline())

    artifact = engine.convert(_page(tmp_path))

    assert artifact.engine == "paddleocr"
    assert artifact.markdown == "扫描正文第二行"


def test_structure_engine_saves_markdown_images(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    class FakeResult(dict):
        @property
        def markdown(self):
            return {
                "markdown_texts": "![](imgs/block.jpg)\n\n# 标题",
                "markdown_images": {"imgs/block.jpg": Image.new("RGB", (4, 4), "white")},
            }

    class FakePipeline:
        def predict(self, _image: str, **kwargs):
            assert kwargs["use_table_recognition"] is True
            assert kwargs["use_formula_recognition"] is False
            return [FakeResult()]

    engine = PaddleOCRStructureEngine()
    monkeypatch.setattr(PaddleOCRStructureEngine, "is_available", lambda self: True)
    monkeypatch.setattr(engine, "_pipeline", lambda formula: FakePipeline())

    page = _page(tmp_path)
    artifact = engine.convert(page)

    assert artifact.engine == "paddleocr-structure"
    assert artifact.images == 1
    assert "assets/img_0001_paddle_01.jpg" in artifact.markdown
    assert artifact.assets[0].exists()


def test_structure_engine_requires_formula_model(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    model_dir = tmp_path / "models"
    for name in STRUCTURE_MODELS:
        target = model_dir / "paddleocr" / name
        target.mkdir(parents=True)
        for item in REQUIRED_FILES:
            (target / item).write_text("x", encoding="utf-8")
    monkeypatch.setenv("OCR_MODEL_DIR", str(model_dir))

    engine = PaddleOCRStructureEngine()
    with pytest.raises(FormulaRecognitionFailed):
        engine._require_models(formula=True)


def test_auto_chain_puts_paddleocr_after_mineru(monkeypatch: pytest.MonkeyPatch) -> None:
    from backend.engines.docling_engine import DoclingEngine
    from backend.engines.mineru_engine import MinerUEngine
    from backend.engines.openai_engine import OpenAIEngine

    monkeypatch.setattr(DoclingEngine, "is_available", lambda self: False)
    monkeypatch.setattr(MinerUEngine, "is_available", lambda self: True)
    monkeypatch.setattr(PaddleOCRTextEngine, "is_available", lambda self: True)
    monkeypatch.setattr(OpenAIEngine, "is_available", lambda self: False)

    chain = build_engine_chain("auto", allow_remote=False, fallback=True)

    assert [engine.name for engine in chain] == ["mineru", "paddleocr"]
