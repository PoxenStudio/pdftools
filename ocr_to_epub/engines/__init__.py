from ocr_to_epub.engines.base import Engine
from ocr_to_epub.engines.docling_engine import DoclingEngine
from ocr_to_epub.errors import EngineUnavailable

SUPPORTED_ENGINES = ("auto", "docling", "mineru", "openai", "deepseek-ocr")


def create_engine(name: str) -> Engine:
    if name == "docling":
        return DoclingEngine()
    if name in {"mineru", "openai", "deepseek-ocr"}:
        raise EngineUnavailable(f"engine is not implemented yet: {name}")
    raise EngineUnavailable(f"unknown engine: {name}")


def select_default_engine(allow_remote: bool = False) -> Engine:
    docling = DoclingEngine()
    if docling.is_available():
        return docling
    if allow_remote:
        raise EngineUnavailable("docling is unavailable and remote engine is not implemented yet")
    raise EngineUnavailable("no local engine available; install docling or enable remote engine")
