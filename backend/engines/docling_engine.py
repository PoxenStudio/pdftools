import gc
import importlib.util
import logging
import os
import time
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path

from backend.config import DEFAULT_MODEL_DIR
from backend.engines.base import (
    PageArtifact,
    PageInput,
    activate_engine_venv,
    count_markdown,
)
from backend.errors import EngineUnavailable, FormulaRecognitionFailed

LOGGER = logging.getLogger(__name__)


def _package_version() -> str:
    try:
        return version("docling")
    except PackageNotFoundError:
        return "unknown"


def _rss_kb() -> int | None:
    try:
        with open("/proc/self/status", encoding="utf-8") as stream:
            for line in stream:
                if line.startswith("VmRSS:"):
                    return int(line.split()[1])
    except OSError:
        return None
    return None


class DoclingEngine:
    name = "docling"

    def __init__(self) -> None:
        self._converters: dict[bool, object] = {}

    @property
    def version(self) -> str:
        return _package_version()

    def is_available(self) -> bool:
        activate_engine_venv("DOCLING_VENV", "/opt/venv/docling")
        return importlib.util.find_spec("docling") is not None

    def _artifacts_path(self) -> Path | None:
        root = Path(os.environ.get("OCR_MODEL_DIR", str(DEFAULT_MODEL_DIR))).expanduser() / "docling"
        required = (
            root / "docling-project--docling-layout-heron",
            root / "docling-project--docling-models",
            root / "RapidOcr",
        )
        return root if all(path.is_dir() for path in required) else None

    def _build_converter(self, formula: bool = False):
        activate_engine_venv("DOCLING_VENV", "/opt/venv/docling")
        from docling.datamodel.base_models import InputFormat
        from docling.datamodel.pipeline_options import (
            PdfPipelineOptions,
            RapidOcrOptions,
            TableFormerMode,
        )
        from docling.document_converter import (
            DocumentConverter,
            ImageFormatOption,
            PdfFormatOption,
        )

        pipeline_options = PdfPipelineOptions()
        pipeline_options.do_ocr = True
        pipeline_options.do_table_structure = True
        pipeline_options.do_formula_enrichment = formula
        pipeline_options.table_structure_options.mode = TableFormerMode.ACCURATE
        pipeline_options.generate_picture_images = True
        artifacts_path = self._artifacts_path()
        if artifacts_path is not None:
            pipeline_options.artifacts_path = artifacts_path
            pipeline_options.ocr_options = RapidOcrOptions(
                backend="onnxruntime",
                lang=["ch"],
                model_size="small",
            )
        return DocumentConverter(
            format_options={
                InputFormat.PDF: PdfFormatOption(pipeline_options=pipeline_options),
                InputFormat.IMAGE: ImageFormatOption(pipeline_options=pipeline_options),
            }
        )

    def _save_pictures(self, document, page: PageInput) -> list[Path]:
        saved: list[Path] = []
        pictures = getattr(document, "pictures", []) or []
        for index, picture in enumerate(pictures, start=1):
            image = None
            getter = getattr(picture, "get_image", None)
            if callable(getter):
                image = getter(document)
            if image is None:
                image = getattr(picture, "image", None)
            if image is None:
                continue
            target = page.assets_dir / f"img_{page.page_number:04d}_{index:02d}.png"
            image.save(target, format="PNG")
            saved.append(target)
        return saved

    def _formula_ready(self) -> bool:
        root = Path(os.environ.get("OCR_MODEL_DIR", str(DEFAULT_MODEL_DIR))).expanduser() / "docling"
        return (root / "docling-project--CodeFormulaV2").is_dir()

    def _converter_instance(self, formula: bool):
        if formula not in self._converters:
            LOGGER.info("docling_converter_init formula=%s", formula)
            self._converters[formula] = self._build_converter(formula)
        return self._converters[formula]

    def convert(self, page: PageInput) -> PageArtifact:
        if not self.is_available():
            raise EngineUnavailable("docling is not installed")
        started = time.monotonic()
        formula = page.formula
        if formula and not self._formula_ready():
            raise FormulaRecognitionFailed("公式识别模型未下载")
        converter = self._converter_instance(formula)
        result = None
        document = None
        try:
            try:
                result = converter.convert(str(page.image_path))
            except Exception as exc:
                if formula:
                    raise FormulaRecognitionFailed(str(exc)) from exc
                raise
            document = result.document
            markdown = document.export_to_markdown()
            if formula:
                undecoded = markdown.count("<!-- formula-not-decoded -->")
                if undecoded:
                    raise FormulaRecognitionFailed(f"{undecoded} 处公式区域未能解码")
            saved = self._save_pictures(document, page)
            if saved:
                references = "\n\n".join(
                    f"![](assets/{path.name})" for path in saved
                )
                markdown = f"{markdown.rstrip()}\n\n{references}"
            headings, tables = count_markdown(markdown)
            artifact = PageArtifact(
                markdown=markdown.strip(),
                engine=self.name,
                seconds=time.monotonic() - started,
                headings=headings,
                tables=tables,
                images=len(saved),
                assets=saved,
            )
        finally:
            del document, result
            gc.collect()
        LOGGER.debug("page_memory page=%s rss_kb=%s", page.page_number, _rss_kb())
        return artifact
