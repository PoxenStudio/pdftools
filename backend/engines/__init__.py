from backend.engines.base import Engine
from backend.engines.deepseek_ocr_engine import DeepSeekOCREngine
from backend.engines.docling_engine import DoclingEngine
from backend.engines.mineru_engine import MinerUEngine
from backend.engines.openai_engine import OpenAIEngine
from backend.engines.paddleocr_engine import PaddleOCRStructureEngine, PaddleOCRTextEngine
from backend.errors import EngineUnavailable

SUPPORTED_ENGINES = (
    "auto",
    "docling",
    "mineru",
    "paddleocr",
    "paddleocr-structure",
    "openai",
    "deepseek-ocr",
)
REMOTE_ENGINES = frozenset({"openai", "deepseek-ocr"})


def create_engine(name: str) -> Engine:
    if name == "docling":
        return DoclingEngine()
    if name == "mineru":
        return MinerUEngine()
    if name == "paddleocr":
        return PaddleOCRTextEngine()
    if name == "paddleocr-structure":
        return PaddleOCRStructureEngine()
    if name == "openai":
        return OpenAIEngine()
    if name == "deepseek-ocr":
        return DeepSeekOCREngine()
    raise EngineUnavailable(f"unknown engine: {name}")


def select_default_engine(allow_remote: bool = False) -> Engine:
    return build_engine_chain("auto", allow_remote=allow_remote, fallback=False)[0]


def build_engine_chain(engine: str, allow_remote: bool, fallback: bool) -> list[Engine]:
    if engine != "auto":
        if engine in REMOTE_ENGINES and not allow_remote:
            raise EngineUnavailable(f"引擎 {engine} 需要显式允许远程处理")
        primary = create_engine(engine)
        if not primary.is_available():
            raise EngineUnavailable(f"引擎 {engine} 不可用或未配置")
        return [primary]

    candidates: list[Engine] = [DoclingEngine(), MinerUEngine(), PaddleOCRTextEngine()]
    if allow_remote:
        candidates.extend([OpenAIEngine(), DeepSeekOCREngine()])
    available = [candidate for candidate in candidates if candidate.is_available()]
    if not available:
        raise EngineUnavailable("没有可用引擎；请安装本地模型或配置远程接口")
    if not fallback:
        return available[:1]
    return available
