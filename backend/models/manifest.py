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
    revision: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {"name": self.name, "size": self.size, "path": self.path}


@dataclass(frozen=True)
class ModelEntry:
    id: str
    engine: str
    label: str
    license: str
    files: tuple[ModelFile, ...]
    root: str = ""
    optional: bool = False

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


def _paddle_entry(
    entry_id: str,
    engine: str,
    model: str,
    label: str,
    files: tuple[tuple[str, int], ...],
    optional: bool = False,
) -> ModelEntry:
    return ModelEntry(
        id=entry_id,
        engine=engine,
        label=label,
        license="Apache-2.0",
        root="paddleocr",
        optional=optional,
        files=tuple(
            ModelFile(
                name=name,
                size=size,
                repo=f"PaddlePaddle/{model}",
                source=name,
                path=f"{model}/{name}",
            )
            for name, size in files
        ),
    )


MODELS: tuple[ModelEntry, ...] = (
    ModelEntry(
        id="docling-layout",
        engine="docling",
        label="Docling 版面模型",
        license="MIT",
        root="docling",
        files=(
            ModelFile(
                name="layout.safetensors",
                size=171_658_996,
                repo="docling-project/docling-layout-heron",
                source="model.safetensors",
                path="docling-project--docling-layout-heron/model.safetensors",
            ),
            ModelFile(
                name="layout-config.json",
                size=3_268,
                repo="docling-project/docling-layout-heron",
                source="config.json",
                path="docling-project--docling-layout-heron/config.json",
            ),
            ModelFile(
                name="layout-preprocessor-config.json",
                size=444,
                repo="docling-project/docling-layout-heron",
                source="preprocessor_config.json",
                path="docling-project--docling-layout-heron/preprocessor_config.json",
            ),
        ),
    ),
    ModelEntry(
        id="docling-tableformer",
        engine="docling",
        label="Docling TableFormer 表格模型",
        license="MIT",
        root="docling",
        files=(
            ModelFile(
                name="tableformer_accurate.safetensors",
                size=212_758_388,
                repo="docling-project/docling-models",
                source="model_artifacts/tableformer/accurate/tableformer_accurate.safetensors",
                path="docling-project--docling-models/model_artifacts/tableformer/accurate/tableformer_accurate.safetensors",
            ),
            ModelFile(
                name="tableformer_config.json",
                size=7_060,
                repo="docling-project/docling-models",
                source="model_artifacts/tableformer/accurate/tm_config.json",
                path="docling-project--docling-models/model_artifacts/tableformer/accurate/tm_config.json",
            ),
        ),
    ),
    ModelEntry(
        id="rapidocr-onnx",
        engine="docling",
        label="RapidOCR ONNX 识别模型",
        license="Apache-2.0",
        root="docling",
        files=(
            ModelFile(
                name="PP-OCRv6_det_small.onnx",
                size=9_929_594,
                repo="RapidAI/RapidOCR",
                source="onnx/PP-OCRv6/det/PP-OCRv6_det_small.onnx",
                path="RapidOcr/PP-OCRv6_det_small.onnx",
                revision="v3.10.0",
            ),
            ModelFile(
                name="ch_ppocr_mobile_v2.0_cls_mobile.onnx",
                size=585_532,
                repo="RapidAI/RapidOCR",
                source="onnx/PP-OCRv4/cls/ch_ppocr_mobile_v2.0_cls_mobile.onnx",
                path="RapidOcr/ch_ppocr_mobile_v2.0_cls_mobile.onnx",
                revision="v3.10.0",
            ),
            ModelFile(
                name="PP-OCRv6_rec_small.onnx",
                size=21_234_383,
                repo="RapidAI/RapidOCR",
                source="onnx/PP-OCRv6/rec/PP-OCRv6_rec_small.onnx",
                path="RapidOcr/PP-OCRv6_rec_small.onnx",
                revision="v3.10.0",
            ),
        ),
    ),
    ModelEntry(
        id="docling-formula",
        engine="docling",
        label="Docling 公式识别模型（可选，开启公式识别时使用）",
        license="CDLA-Permissive-2.0",
        root="docling",
        optional=True,
        files=(
            ModelFile(
                name="formula_model.safetensors",
                size=630_993_616,
                repo="docling-project/CodeFormulaV2",
                source="model.safetensors",
                path="docling-project--CodeFormulaV2/model.safetensors",
            ),
            ModelFile(
                name="formula_config.json",
                size=2_638,
                repo="docling-project/CodeFormulaV2",
                source="config.json",
                path="docling-project--CodeFormulaV2/config.json",
            ),
            ModelFile(
                name="formula_generation_config.json",
                size=169,
                repo="docling-project/CodeFormulaV2",
                source="generation_config.json",
                path="docling-project--CodeFormulaV2/generation_config.json",
            ),
            ModelFile(
                name="formula_preprocessor_config.json",
                size=486,
                repo="docling-project/CodeFormulaV2",
                source="preprocessor_config.json",
                path="docling-project--CodeFormulaV2/preprocessor_config.json",
            ),
            ModelFile(
                name="formula_processor_config.json",
                size=68,
                repo="docling-project/CodeFormulaV2",
                source="processor_config.json",
                path="docling-project--CodeFormulaV2/processor_config.json",
            ),
            ModelFile(
                name="formula_special_tokens_map.json",
                size=1_071,
                repo="docling-project/CodeFormulaV2",
                source="special_tokens_map.json",
                path="docling-project--CodeFormulaV2/special_tokens_map.json",
            ),
            ModelFile(
                name="formula_tokenizer.json",
                size=7_160_031,
                repo="docling-project/CodeFormulaV2",
                source="tokenizer.json",
                path="docling-project--CodeFormulaV2/tokenizer.json",
            ),
            ModelFile(
                name="formula_tokenizer_config.json",
                size=24_952,
                repo="docling-project/CodeFormulaV2",
                source="tokenizer_config.json",
                path="docling-project--CodeFormulaV2/tokenizer_config.json",
            ),
            ModelFile(
                name="formula_vocab.json",
                size=1_612_747,
                repo="docling-project/CodeFormulaV2",
                source="vocab.json",
                path="docling-project--CodeFormulaV2/vocab.json",
            ),
            ModelFile(
                name="formula_added_tokens.json",
                size=975,
                repo="docling-project/CodeFormulaV2",
                source="added_tokens.json",
                path="docling-project--CodeFormulaV2/added_tokens.json",
            ),
            ModelFile(
                name="formula_chat_template.json",
                size=422,
                repo="docling-project/CodeFormulaV2",
                source="chat_template.json",
                path="docling-project--CodeFormulaV2/chat_template.json",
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
    _paddle_entry(
        "paddleocr-det-mobile",
        "paddleocr",
        "PP-OCRv5_mobile_det",
        "PaddleOCR 文字检测（移动版）",
        (
            ("config.json", 2_871),
            ("inference.json", 229_777),
            ("inference.pdiparams", 4_692_937),
            ("inference.yml", 903),
        ),
    ),
    _paddle_entry(
        "paddleocr-rec-mobile",
        "paddleocr",
        "PP-OCRv5_mobile_rec",
        "PaddleOCR 文字识别（移动版）",
        (
            ("config.json", 352_253),
            ("inference.json", 217_724),
            ("inference.pdiparams", 16_458_665),
            ("inference.yml", 148_345),
        ),
    ),
    _paddle_entry(
        "paddleocr-layout",
        "paddleocr-structure",
        "PP-DocLayout_plus-L",
        "PaddleOCR 版面检测模型",
        (
            ("config.json", 6_074),
            ("inference.json", 1_081_621),
            ("inference.pdiparams", 129_307_978),
            ("inference.yml", 1_838),
        ),
    ),
    _paddle_entry(
        "paddleocr-region",
        "paddleocr-structure",
        "PP-DocBlockLayout",
        "PaddleOCR 区域检测模型",
        (
            ("config.json", 5_684),
            ("inference.json", 1_081_363),
            ("inference.pdiparams", 128_841_073),
            ("inference.yml", 1_619),
        ),
    ),
    _paddle_entry(
        "paddleocr-det-server",
        "paddleocr-structure",
        "PP-OCRv5_server_det",
        "PaddleOCR 文字检测（服务版）",
        (
            ("config.json", 2_871),
            ("inference.json", 402_480),
            ("inference.pdiparams", 87_932_887),
            ("inference.yml", 903),
        ),
    ),
    _paddle_entry(
        "paddleocr-rec-server",
        "paddleocr-structure",
        "PP-OCRv5_server_rec",
        "PaddleOCR 文字识别（服务版）",
        (
            ("config.json", 352_253),
            ("inference.json", 325_204),
            ("inference.pdiparams", 84_390_117),
            ("inference.yml", 148_345),
        ),
    ),
    _paddle_entry(
        "paddleocr-textline-ori",
        "paddleocr-structure",
        "PP-LCNet_x1_0_textline_ori",
        "PaddleOCR 文本行方向分类模型",
        (
            ("config.json", 2_487),
            ("configuration.json", 71),
            ("inference.json", 104_399),
            ("inference.pdiparams", 6_743_918),
            ("inference.yml", 735),
        ),
    ),
    _paddle_entry(
        "paddleocr-table-cls",
        "paddleocr-structure",
        "PP-LCNet_x1_0_table_cls",
        "PaddleOCR 表格分类模型",
        (
            ("config.json", 2_539),
            ("inference.json", 104_441),
            ("inference.pdiparams", 6_743_918),
            ("inference.yml", 762),
        ),
    ),
    _paddle_entry(
        "paddleocr-table-wired",
        "paddleocr-structure",
        "SLANeXt_wired",
        "PaddleOCR 有线表格结构模型",
        (
            ("config.json", 4_948),
            ("inference.json", 959_302),
            ("inference.pdiparams", 364_771_513),
            ("inference.yml", 2_066),
        ),
    ),
    _paddle_entry(
        "paddleocr-table-wireless",
        "paddleocr-structure",
        "SLANet_plus",
        "PaddleOCR 无线表格结构模型",
        (
            ("config.json", 4_897),
            ("inference.json", 315_660),
            ("inference.pdiparams", 7_666_515),
            ("inference.yml", 2_035),
        ),
    ),
    _paddle_entry(
        "paddleocr-table-cells-wired",
        "paddleocr-structure",
        "RT-DETR-L_wired_table_cell_det",
        "PaddleOCR 有线表格单元格检测模型",
        (
            ("config.json", 5_695),
            ("inference.json", 1_081_363),
            ("inference.pdiparams", 128_841_073),
            ("inference.yml", 1_630),
        ),
    ),
    _paddle_entry(
        "paddleocr-table-cells-wireless",
        "paddleocr-structure",
        "RT-DETR-L_wireless_table_cell_det",
        "PaddleOCR 无线表格单元格检测模型",
        (
            ("config.json", 5_698),
            ("inference.json", 1_081_363),
            ("inference.pdiparams", 128_841_073),
            ("inference.yml", 1_633),
        ),
    ),
    _paddle_entry(
        "paddleocr-table-ori",
        "paddleocr-structure",
        "PP-LCNet_x1_0_doc_ori",
        "PaddleOCR 文档方向分类模型",
        (
            ("config.json", 2_561),
            ("inference.json", 104_441),
            ("inference.pdiparams", 6_754_166),
            ("inference.yml", 766),
        ),
    ),
    _paddle_entry(
        "paddleocr-formula",
        "paddleocr-structure",
        "PP-FormulaNet_plus-L",
        "PaddleOCR 公式识别模型（可选，开启公式识别时使用）",
        (
            ("config.json", 3_951_676),
            ("inference.json", 1_650_354),
            ("inference.pdiparams", 727_598_255),
            ("inference.yml", 2_244_564),
        ),
        optional=True,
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
    branch = file.revision or ("master" if mirror == "modelscope" else "main")
    return f"{base}/{file.repo}/resolve/{branch}/{file.source}"


def entry_root(base: Path, entry: ModelEntry) -> Path:
    return base / (entry.root or entry.id)


def installed(model_dir: Path, entry: ModelEntry, preseed_dir: Path = Path("/opt/models")) -> bool:
    for base in (model_dir, preseed_dir):
        root = entry_root(base, entry)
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
