import gc
import importlib.util
import logging
import os
import time
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path
from typing import Any

from backend.config import DEFAULT_MODEL_DIR
from backend.engines.base import (
    PageArtifact,
    PageInput,
    activate_engine_venv,
    count_markdown,
)
from backend.errors import EngineUnavailable, FormulaRecognitionFailed

LOGGER = logging.getLogger(__name__)

VENV_ENV = "PADDLEOCR_VENV"
VENV_DEFAULT = "/opt/venv/paddleocr"
MODEL_ROOT = "paddleocr"
REQUIRED_FILES = ("inference.json", "inference.pdiparams", "inference.yml")

TEXT_MODELS = ("PP-OCRv5_mobile_det", "PP-OCRv5_mobile_rec")
STRUCTURE_MODELS = (
    "PP-DocLayout_plus-L",
    "PP-DocBlockLayout",
    "PP-OCRv5_server_det",
    "PP-OCRv5_server_rec",
    "PP-LCNet_x1_0_textline_ori",
    "PP-LCNet_x1_0_table_cls",
    "SLANeXt_wired",
    "SLANet_plus",
    "RT-DETR-L_wired_table_cell_det",
    "RT-DETR-L_wireless_table_cell_det",
    "PP-LCNet_x1_0_doc_ori",
)
FORMULA_MODEL = "PP-FormulaNet_plus-L"


def _package_version() -> str:
    try:
        return version("paddleocr")
    except PackageNotFoundError:
        return "unknown"


def _model_root() -> Path:
    return Path(os.environ.get("OCR_MODEL_DIR", str(DEFAULT_MODEL_DIR))).expanduser() / MODEL_ROOT


def _model_ready(path: Path) -> bool:
    return path.is_dir() and all((path / name).is_file() for name in REQUIRED_FILES)


def _poly_bounds(poly: Any) -> tuple[float, float, float, float] | None:
    try:
        points = [(float(point[0]), float(point[1])) for point in poly]
    except (TypeError, ValueError, IndexError):
        return None
    if not points:
        return None
    xs = [point[0] for point in points]
    ys = [point[1] for point in points]
    return min(xs), min(ys), max(xs), max(ys)


def _join_lines(left: str, right: str) -> str:
    if not left:
        return right
    if not right:
        return left
    if (
        left[-1].isascii()
        and left[-1].isalnum()
        and right[0].isascii()
        and right[0].isalnum()
    ):
        return f"{left} {right}"
    return left + right


def lines_to_markdown(texts: list[str], polys: list[Any] | None) -> str:
    boxes = polys if polys is not None else []
    lines: list[tuple[str, tuple[float, float, float, float] | None]] = []
    for index, raw in enumerate(texts):
        text = str(raw or "").strip()
        if not text:
            continue
        box = _poly_bounds(boxes[index]) if index < len(boxes) else None
        lines.append((text, box))
    if not lines:
        return ""
    paragraph = lines[0][0]
    previous = lines[0][1]
    output: list[str] = []
    for text, box in lines[1:]:
        gap = None
        if previous is not None and box is not None:
            previous_height = max(previous[3] - previous[1], 1.0)
            current_height = max(box[3] - box[1], 1.0)
            gap = box[1] - previous[3]
            limit = max(previous_height, current_height) * 0.6
        else:
            limit = 0
        if gap is None or gap > limit:
            output.append(paragraph)
            paragraph = text
        else:
            paragraph = _join_lines(paragraph, text)
        if box is not None:
            previous = box
    output.append(paragraph)
    return "\n\n".join(output)


class _PaddleOCREngineBase:
    name = "paddleocr"
    structured = False
    models = TEXT_MODELS

    def __init__(self) -> None:
        self._pipelines: dict[bool, Any] = {}

    @property
    def version(self) -> str:
        activate_engine_venv(VENV_ENV, VENV_DEFAULT)
        return _package_version()

    def is_available(self) -> bool:
        activate_engine_venv(VENV_ENV, VENV_DEFAULT)
        return importlib.util.find_spec("paddleocr") is not None

    def _model_dirs(self) -> dict[str, Path]:
        root = _model_root()
        return {name: root / name for name in self.models}

    def _require_models(self, formula: bool) -> dict[str, Path]:
        dirs = self._model_dirs()
        missing = [name for name, path in dirs.items() if not _model_ready(path)]
        if missing:
            raise EngineUnavailable(f"PaddleOCR 模型不完整，缺少 {', '.join(missing)}")
        if formula and not _model_ready(_model_root() / FORMULA_MODEL):
            raise FormulaRecognitionFailed("公式识别模型未下载")
        return dirs

    def _prepare_env(self) -> None:
        os.environ.setdefault("PADDLE_PDX_DISABLE_MODEL_SOURCE_CHECK", "True")
        cache = Path(os.environ.setdefault("PADDLE_PDX_CACHE_HOME", str(_model_root() / ".paddlex")))
        try:
            cache.mkdir(parents=True, exist_ok=True)
        except OSError:
            pass

    def _build_pipeline(self, formula: bool) -> Any:
        activate_engine_venv(VENV_ENV, VENV_DEFAULT)
        self._prepare_env()
        dirs = self._require_models(formula)
        if not self.structured:
            from paddleocr import PaddleOCR

            return PaddleOCR(
                text_detection_model_name="PP-OCRv5_mobile_det",
                text_detection_model_dir=str(dirs["PP-OCRv5_mobile_det"]),
                text_recognition_model_name="PP-OCRv5_mobile_rec",
                text_recognition_model_dir=str(dirs["PP-OCRv5_mobile_rec"]),
                use_doc_orientation_classify=False,
                use_doc_unwarping=False,
                use_textline_orientation=False,
                device="cpu",
            )
        from paddleocr import PPStructureV3

        formula_dir = _model_root() / FORMULA_MODEL
        return PPStructureV3(
            layout_detection_model_name="PP-DocLayout_plus-L",
            layout_detection_model_dir=str(dirs["PP-DocLayout_plus-L"]),
            region_detection_model_name="PP-DocBlockLayout",
            region_detection_model_dir=str(dirs["PP-DocBlockLayout"]),
            text_detection_model_name="PP-OCRv5_server_det",
            text_detection_model_dir=str(dirs["PP-OCRv5_server_det"]),
            text_recognition_model_name="PP-OCRv5_server_rec",
            text_recognition_model_dir=str(dirs["PP-OCRv5_server_rec"]),
            textline_orientation_model_name="PP-LCNet_x1_0_textline_ori",
            textline_orientation_model_dir=str(dirs["PP-LCNet_x1_0_textline_ori"]),
            table_classification_model_name="PP-LCNet_x1_0_table_cls",
            table_classification_model_dir=str(dirs["PP-LCNet_x1_0_table_cls"]),
            wired_table_structure_recognition_model_name="SLANeXt_wired",
            wired_table_structure_recognition_model_dir=str(dirs["SLANeXt_wired"]),
            wireless_table_structure_recognition_model_name="SLANet_plus",
            wireless_table_structure_recognition_model_dir=str(dirs["SLANet_plus"]),
            wired_table_cells_detection_model_name="RT-DETR-L_wired_table_cell_det",
            wired_table_cells_detection_model_dir=str(
                dirs["RT-DETR-L_wired_table_cell_det"]
            ),
            wireless_table_cells_detection_model_name="RT-DETR-L_wireless_table_cell_det",
            wireless_table_cells_detection_model_dir=str(
                dirs["RT-DETR-L_wireless_table_cell_det"]
            ),
            table_orientation_classify_model_name="PP-LCNet_x1_0_doc_ori",
            table_orientation_classify_model_dir=str(dirs["PP-LCNet_x1_0_doc_ori"]),
            formula_recognition_model_name=FORMULA_MODEL if formula else None,
            formula_recognition_model_dir=str(formula_dir) if formula else None,
            use_doc_orientation_classify=False,
            use_doc_unwarping=False,
            use_textline_orientation=True,
            use_seal_recognition=False,
            use_table_recognition=True,
            use_formula_recognition=formula,
            use_chart_recognition=False,
            use_region_detection=True,
            format_block_content=False,
            device="cpu",
        )

    def _pipeline(self, formula: bool) -> Any:
        key = bool(formula and self.structured)
        if key not in self._pipelines:
            LOGGER.info("paddleocr_pipeline_init engine=%s formula=%s", self.name, key)
            self._pipelines[key] = self._build_pipeline(key)
        return self._pipelines[key]

    def _predict(self, pipeline: Any, page: PageInput) -> list[Any]:
        if not self.structured:
            return pipeline.predict(
                str(page.image_path),
                use_doc_orientation_classify=False,
                use_doc_unwarping=False,
                use_textline_orientation=False,
            )
        return pipeline.predict(
            str(page.image_path),
            use_doc_orientation_classify=False,
            use_doc_unwarping=False,
            use_textline_orientation=True,
            use_seal_recognition=False,
            use_chart_recognition=False,
            use_table_recognition=True,
            use_formula_recognition=page.formula,
            use_region_detection=True,
            format_block_content=False,
        )

    def _text_markdown(self, result: Any) -> str:
        texts = list(result.get("rec_texts") or [])
        polys = result.get("rec_polys")
        if polys is None:
            polys = result.get("dt_polys")
        return lines_to_markdown(texts, list(polys) if polys is not None else None)

    def _structured_markdown(self, result: Any, page: PageInput) -> tuple[str, list[Path]]:
        data = getattr(result, "markdown", None)
        if not isinstance(data, dict):
            data = {}
        markdown = str(data.get("markdown_texts") or result.get("markdown_texts") or "")
        assets: list[Path] = []
        images = data.get("markdown_images") or {}
        for index, (source, image) in enumerate(images.items(), start=1):
            if image is None:
                continue
            suffix = Path(str(source)).suffix or ".jpg"
            target = page.assets_dir / f"img_{page.page_number:04d}_paddle_{index:02d}{suffix}"
            image.save(target)
            markdown = markdown.replace(str(source), f"assets/{target.name}")
            assets.append(target)
        return markdown, assets

    def convert(self, page: PageInput) -> PageArtifact:
        if not self.is_available():
            raise EngineUnavailable("paddleocr is not installed")
        started = time.monotonic()
        pipeline = self._pipeline(page.formula)
        results = None
        try:
            results = self._predict(pipeline, page)
            if not results:
                raise RuntimeError("PaddleOCR 未返回识别结果")
            result = results[0]
            if self.structured:
                markdown, assets = self._structured_markdown(result, page)
            else:
                markdown, assets = self._text_markdown(result), []
            if not markdown.strip():
                raise RuntimeError("PaddleOCR 识别结果为空")
            headings, tables = count_markdown(markdown)
            artifact = PageArtifact(
                markdown=markdown.strip(),
                engine=self.name,
                seconds=time.monotonic() - started,
                headings=headings,
                tables=tables,
                images=len(assets),
                assets=assets,
            )
        finally:
            del results
            gc.collect()
        LOGGER.debug(
            "paddleocr_page engine=%s page=%s chars=%s tables=%s",
            self.name,
            page.page_number,
            len(artifact.markdown),
            artifact.tables,
        )
        return artifact


class PaddleOCRTextEngine(_PaddleOCREngineBase):
    name = "paddleocr"


class PaddleOCRStructureEngine(_PaddleOCREngineBase):
    name = "paddleocr-structure"
    structured = True
    models = STRUCTURE_MODELS
