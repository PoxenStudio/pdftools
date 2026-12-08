"""分析单页图片在 Docling/RapidOCR 各阶段的输入尺寸和 OCR 原始结果。

用法：
    python tests/analyze_ocr.py page.png
    python tests/analyze_ocr.py page.png --keyword 章 --crop-out /tmp/head.png
    python tests/analyze_ocr.py page.png --det-model /tmp/det.onnx --rec-model /tmp/rec.onnx --scale 4.5
"""

import argparse
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from backend.engines.base import activate_engine_venv


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="分析单页图片进入各模型时的尺寸和 OCR 结果")
    parser.add_argument("image", type=Path, help="页面图片路径")
    parser.add_argument("--keyword", default="章", help="命中关键词的 OCR 区域打印原始行并保存裁剪图")
    parser.add_argument("--crop-out", type=Path, default=None, help="保存命中区域的裁剪图")
    parser.add_argument("--det-model", default="", help="覆盖检测模型 onnx 路径")
    parser.add_argument("--rec-model", default="", help="覆盖识别模型 onnx 路径")
    parser.add_argument("--model-size", default="small", choices=("tiny", "small", "medium"))
    parser.add_argument("--scale", type=float, default=None, help="覆盖 OCR 区域放大倍数")
    parser.add_argument("--model-dir", default=None, help="模型目录，默认读 OCR_MODEL_DIR 或 /models")
    return parser.parse_args()


def build_converter(args: argparse.Namespace):
    activate_engine_venv("DOCLING_VENV", "/opt/venv/docling")
    from docling.datamodel.base_models import InputFormat
    from docling.datamodel.pipeline_options import PdfPipelineOptions, RapidOcrOptions
    from docling.document_converter import DocumentConverter, ImageFormatOption

    options = PdfPipelineOptions()
    options.do_ocr = True
    options.do_table_structure = False
    options.generate_picture_images = False
    root = Path(args.model_dir or os.environ.get("OCR_MODEL_DIR", "/models")).expanduser()
    if (root / "docling").is_dir():
        root = root / "docling"
    if root.is_dir():
        options.artifacts_path = root

    ocr = RapidOcrOptions(backend="onnxruntime", lang=["ch"], model_size=args.model_size)
    if args.scale is not None:
        ocr.scale = args.scale
    if args.det_model:
        ocr.det_model_path = args.det_model
    if args.rec_model:
        ocr.rec_model_path = args.rec_model
    options.ocr_options = ocr

    return DocumentConverter(
        format_options={InputFormat.IMAGE: ImageFormatOption(pipeline_options=options)}
    )


def instrument(keyword: str, crop_out: Path | None) -> None:
    import docling.backend.image_backend as image_backend
    from docling.models.stages.ocr.rapid_ocr_model import RapidOcrModel

    page_backend = getattr(image_backend, "_ImagePageBackend", None)
    if page_backend is None:
        print("警告：当前 Docling 版本没有 _ImagePageBackend，跳过页面图像尺寸监控")
    else:
        original_page_image = page_backend.get_page_image

        def page_image(self, scale: float = 1, cropbox=None):
            image = original_page_image(self, scale=scale, cropbox=cropbox)
            print(f"页面图像 scale={scale} size={image.size}", flush=True)
            return image

        page_backend.get_page_image = page_image

    saved = {"done": False}
    original_read = RapidOcrModel._read

    def read(self, image):
        result = original_read(self, image)
        print(f"OCR 输入 size={image.size} 行数={len(result or [])}", flush=True)
        if not result:
            return result
        text = "".join(line[1] for line in result)
        print(f"  文本：{text}", flush=True)
        if keyword and keyword in text:
            for line in result:
                box = [list(map(int, point)) for point in line[0]]
                print(
                    f"  行 {line[1]!r} 置信度={float(line[2]):.3f} 框={box}",
                    flush=True,
                )
            if crop_out is not None and not saved["done"]:
                crop_out.parent.mkdir(parents=True, exist_ok=True)
                image.save(crop_out)
                saved["done"] = True
                print(f"  已保存裁剪图 {crop_out}", flush=True)
        return result

    RapidOcrModel._read = read


def main() -> int:
    args = parse_args()
    if not args.image.exists():
        print(f"图片不存在：{args.image}")
        return 1
    print(f"页面图片：{args.image}")
    converter = build_converter(args)
    instrument(args.keyword, args.crop_out)
    document = converter.convert(str(args.image)).document
    markdown = document.export_to_markdown()
    headings = [line for line in markdown.splitlines() if line.startswith("#")]
    print("标题：", headings[:10])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
