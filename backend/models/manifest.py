from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterable

MODEL_MIRRORS = ("auto", "modelscope", "hf-mirror", "huggingface", "custom")
MIRROR_ORDER = ("modelscope", "hf-mirror", "huggingface")

MIRROR_BASES = {
    "modelscope": "https://modelscope.cn/models",
    "hf-mirror": "https://hf-mirror.com",
    "huggingface": "https://huggingface.co",
}


@dataclass(frozen=True)
class ModelFile:
    name: str
    size: int
    repo: str
    source: str
    path: str

    def to_dict(self) -> dict[str, Any]:
        return {"name": self.name, "size": self.size, "path": self.path}


@dataclass(frozen=True)
class ModelEntry:
    id: str
    engine: str
    label: str
    license: str
    files: tuple[ModelFile, ...]

    @property
    def size(self) -> int:
        return sum(item.size for item in self.files)

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "engine": self.engine,
            "label": self.label,
            "license": self.license,
            "size": self.size,
            "files": [item.to_dict() for item in self.files],
        }


MODELS: tuple[ModelEntry, ...] = (
    ModelEntry(
        id="docling-layout",
        engine="docling",
        label="Docling 版面模型",
        license="MIT",
        files=(
            ModelFile(
                name="layout.safetensors",
                size=386_000_000,
                repo="ds4sd/docling-models",
                source="model_artifacts/layout/model.safetensors",
                path="layout/model.safetensors",
            ),
            ModelFile(
                name="layout-config.json",
                size=2_000,
                repo="ds4sd/docling-models",
                source="model_artifacts/layout/config.json",
                path="layout/config.json",
            ),
        ),
    ),
    ModelEntry(
        id="docling-tableformer",
        engine="docling",
        label="Docling TableFormer 表格模型",
        license="MIT",
        files=(
            ModelFile(
                name="tableformer_accurate.safetensors",
                size=178_000_000,
                repo="ds4sd/docling-models",
                source="model_artifacts/tableformer/accurate/tableformer_accurate.safetensors",
                path="tableformer/accurate.safetensors",
            ),
        ),
    ),
    ModelEntry(
        id="rapidocr-onnx",
        engine="docling",
        label="RapidOCR ONNX 识别模型",
        license="Apache-2.0",
        files=(
            ModelFile(
                name="ch_PP-OCRv4_det_infer.onnx",
                size=4_700_000,
                repo="SWHL/RapidOCR",
                source="onnx/PP-OCRv4/ch_PP-OCRv4_det_infer.onnx",
                path="onnx/det.onnx",
            ),
            ModelFile(
                name="ch_PP-OCRv4_rec_infer.onnx",
                size=10_400_000,
                repo="SWHL/RapidOCR",
                source="onnx/PP-OCRv4/ch_PP-OCRv4_rec_infer.onnx",
                path="onnx/rec.onnx",
            ),
        ),
    ),
    ModelEntry(
        id="mineru-pipeline",
        engine="mineru",
        label="MinerU pipeline 模型",
        license="AGPL-3.0",
        files=(
            ModelFile(
                name="doclayout_yolo.pt",
                size=39_772_550,
                repo="opendatalab/PDF-Extract-Kit-1.0",
                source="models/Layout/YOLO/doclayout_yolo_docstructbench_imgsz1280_2501.pt",
                path="models/Layout/YOLO/doclayout_yolo_docstructbench_imgsz1280_2501.pt",
            ),
            ModelFile(
                name="yolo_v8_ft.pt",
                size=349_867_002,
                repo="opendatalab/PDF-Extract-Kit-1.0",
                source="models/MFD/YOLO/yolo_v8_ft.pt",
                path="models/MFD/YOLO/yolo_v8_ft.pt",
            ),
            ModelFile(
                name="unimernet_config.json",
                size=5_094,
                repo="opendatalab/PDF-Extract-Kit-1.0",
                source="models/MFR/unimernet_hf_small_2503/config.json",
                path="models/MFR/unimernet_hf_small_2503/config.json",
            ),
            ModelFile(
                name="unimernet_generation_config.json",
                size=191,
                repo="opendatalab/PDF-Extract-Kit-1.0",
                source="models/MFR/unimernet_hf_small_2503/generation_config.json",
                path="models/MFR/unimernet_hf_small_2503/generation_config.json",
            ),
            ModelFile(
                name="unimernet_model.safetensors",
                size=810_036_696,
                repo="opendatalab/PDF-Extract-Kit-1.0",
                source="models/MFR/unimernet_hf_small_2503/model.safetensors",
                path="models/MFR/unimernet_hf_small_2503/model.safetensors",
            ),
            ModelFile(
                name="unimernet_special_tokens_map.json",
                size=552,
                repo="opendatalab/PDF-Extract-Kit-1.0",
                source="models/MFR/unimernet_hf_small_2503/special_tokens_map.json",
                path="models/MFR/unimernet_hf_small_2503/special_tokens_map.json",
            ),
            ModelFile(
                name="unimernet_tokenizer.json",
                size=3_581_950,
                repo="opendatalab/PDF-Extract-Kit-1.0",
                source="models/MFR/unimernet_hf_small_2503/tokenizer.json",
                path="models/MFR/unimernet_hf_small_2503/tokenizer.json",
            ),
            ModelFile(
                name="unimernet_tokenizer_config.json",
                size=4_522,
                repo="opendatalab/PDF-Extract-Kit-1.0",
                source="models/MFR/unimernet_hf_small_2503/tokenizer_config.json",
                path="models/MFR/unimernet_hf_small_2503/tokenizer_config.json",
            ),
            ModelFile(
                name="pp_formulanet_plus_m.pth",
                size=617_338_934,
                repo="opendatalab/PDF-Extract-Kit-1.0",
                source="models/MFR/pp_formulanet_plus_m/PP-FormulaNet_plus-M.pth",
                path="models/MFR/pp_formulanet_plus_m/PP-FormulaNet_plus-M.pth",
            ),
            ModelFile(
                name="pp_formulanet_plus_m.yml",
                size=2_244_564,
                repo="opendatalab/PDF-Extract-Kit-1.0",
                source="models/MFR/pp_formulanet_plus_m/PP-FormulaNet_plus-M_inference.yml",
                path="models/MFR/pp_formulanet_plus_m/PP-FormulaNet_plus-M_inference.yml",
            ),
            ModelFile(
                name="ocr_det_ch.pth",
                size=14_506_268,
                repo="opendatalab/PDF-Extract-Kit-1.0",
                source="models/OCR/paddleocr_torch/ch_PP-OCRv5_det_infer.pth",
                path="models/OCR/paddleocr_torch/ch_PP-OCRv5_det_infer.pth",
            ),
            ModelFile(
                name="ocr_rec_ch.pth",
                size=32_611_609,
                repo="opendatalab/PDF-Extract-Kit-1.0",
                source="models/OCR/paddleocr_torch/ch_PP-OCRv5_rec_infer.pth",
                path="models/OCR/paddleocr_torch/ch_PP-OCRv5_rec_infer.pth",
            ),
            ModelFile(
                name="ocr_rec_en.pth",
                size=23_929_399,
                repo="opendatalab/PDF-Extract-Kit-1.0",
                source="models/OCR/paddleocr_torch/en_PP-OCRv5_rec_infer.pth",
                path="models/OCR/paddleocr_torch/en_PP-OCRv5_rec_infer.pth",
            ),
            ModelFile(
                name="layout_reader_config.json",
                size=24_118,
                repo="opendatalab/PDF-Extract-Kit-1.0",
                source="models/ReadingOrder/layout_reader/config.json",
                path="models/ReadingOrder/layout_reader/config.json",
            ),
            ModelFile(
                name="layout_reader_model.safetensors",
                size=713_217_212,
                repo="opendatalab/PDF-Extract-Kit-1.0",
                source="models/ReadingOrder/layout_reader/model.safetensors",
                path="models/ReadingOrder/layout_reader/model.safetensors",
            ),
            ModelFile(
                name="slanet_plus.onnx",
                size=7_758_305,
                repo="opendatalab/PDF-Extract-Kit-1.0",
                source="models/TabRec/SlanetPlus/slanet-plus.onnx",
                path="models/TabRec/SlanetPlus/slanet-plus.onnx",
            ),
            ModelFile(
                name="unet_structure.onnx",
                size=8_335_007,
                repo="opendatalab/PDF-Extract-Kit-1.0",
                source="models/TabRec/UnetStructure/unet.onnx",
                path="models/TabRec/UnetStructure/unet.onnx",
            ),
            ModelFile(
                name="table_cls.onnx",
                size=6_776_877,
                repo="opendatalab/PDF-Extract-Kit-1.0",
                source="models/TabCls/paddle_table_cls/PP-LCNet_x1_0_table_cls.onnx",
                path="models/TabCls/paddle_table_cls/PP-LCNet_x1_0_table_cls.onnx",
            ),
            ModelFile(
                name="orientation_cls.onnx",
                size=6_787_127,
                repo="opendatalab/PDF-Extract-Kit-1.0",
                source="models/OriCls/paddle_orientation_classification/PP-LCNet_x1_0_doc_ori.onnx",
                path="models/OriCls/paddle_orientation_classification/PP-LCNet_x1_0_doc_ori.onnx",
            ),
        ),
    ),
)


def list_models() -> tuple[ModelEntry, ...]:
    return MODELS


def get_model(model_id: str) -> ModelEntry | None:
    return next((entry for entry in MODELS if entry.id == model_id), None)


def resolve_mirrors(mirror: str) -> list[str]:
    if mirror == "auto":
        return list(MIRROR_ORDER)
    if mirror == "modelscope":
        return list(MIRROR_ORDER)
    if mirror in MIRROR_BASES:
        return [mirror]
    if mirror == "custom":
        return ["custom"]
    return []


def build_url(file: ModelFile, mirror: str, custom_url: str = "") -> str:
    if mirror == "custom":
        base = custom_url.rstrip("/")
        if not base:
            raise ValueError("custom 镜像缺少 mirror_url")
        return f"{base}/{file.repo}/{file.source}"
    base = MIRROR_BASES.get(mirror)
    if base is None:
        raise ValueError(f"未知镜像: {mirror}")
    branch = "master" if mirror == "modelscope" else "main"
    return f"{base}/{file.repo}/resolve/{branch}/{file.source}"


def installed(model_dir: Path, entry: ModelEntry, preseed_dir: Path = Path("/opt/models")) -> bool:
    for base in (model_dir, preseed_dir):
        root = base / entry.id
        if all((root / item.path).is_file() for item in entry.files):
            return True
    return False


def status_items(model_dir: Path, entries: Iterable[ModelEntry]) -> list[dict[str, Any]]:
    items = []
    for entry in entries:
        item = entry.to_dict()
        item["installed"] = installed(model_dir, entry)
        items.append(item)
    return items
