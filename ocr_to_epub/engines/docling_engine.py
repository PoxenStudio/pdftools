import importlib.util
import time
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path

from ocr_to_epub.engines.base import (
    PageArtifact,
    PageInput,
    activate_engine_venv,
    count_markdown,
)
from ocr_to_epub.errors import EngineUnavailable


def _package_version() -> str:
    try:
        return version("docling")
    except PackageNotFoundError:
        return "unknown"


class DoclingEngine:
    name = "docling"

    @property
    def version(self) -> str:
        return _package_version()

    def is_available(self) -> bool:
        activate_engine_venv("DOCLING_VENV", "/opt/venv/docling")
        return importlib.util.find_spec("docling") is not None

    def _build_converter(self):
        activate_engine_venv("DOCLING_VENV", "/opt/venv/docling")
        from docling.datamodel.base_models import InputFormat
        from docling.datamodel.pipeline_options import PdfPipelineOptions, TableFormerMode
        from docling.document_converter import DocumentConverter, PdfFormatOption

        pipeline_options = PdfPipelineOptions()
        pipeline_options.do_ocr = True
        pipeline_options.do_table_structure = True
        pipeline_options.table_structure_options.mode = TableFormerMode.ACCURATE
        pipeline_options.generate_picture_images = True
        return DocumentConverter(
            format_options={InputFormat.PDF: PdfFormatOption(pipeline_options=pipeline_options)}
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

    def convert(self, page: PageInput) -> PageArtifact:
        if not self.is_available():
            raise EngineUnavailable("docling is not installed")
        started = time.monotonic()
        converter = self._build_converter()
        result = converter.convert(str(page.image_path))
        document = result.document
        markdown = document.export_to_markdown()
        saved = self._save_pictures(document, page)
        if saved:
            references = "\n\n".join(
                f"![](assets/{path.name})" for path in saved
            )
            markdown = f"{markdown.rstrip()}\n\n{references}"
        headings, tables = count_markdown(markdown)
        return PageArtifact(
            markdown=markdown.strip(),
            engine=self.name,
            seconds=time.monotonic() - started,
            headings=headings,
            tables=tables,
            images=len(saved),
            assets=saved,
        )
