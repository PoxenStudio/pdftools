import re
from dataclasses import dataclass
from typing import Any

PAGE_ALL = "all"
POSITIONS = (
    "center",
    "top-left",
    "top-center",
    "top-right",
    "bottom-left",
    "bottom-center",
    "bottom-right",
)
PAGE_PART = re.compile(r"^\s*(\d+)\s*(?:-\s*(\d*))?\s*$")
WATERMARK_KEYWORDS = (
    "草稿",
    "内部资料",
    "机密",
    "样本",
    "仅供",
    "COPY",
    "DRAFT",
    "CONFIDENTIAL",
    "WATERMARK",
)


class ToolValidationError(ValueError):
    def __init__(self, message: str, code: str = "invalid_options") -> None:
        super().__init__(message)
        self.code = code


class ToolExecutionError(RuntimeError):
    pass


class ToolCanceled(RuntimeError):
    pass


@dataclass(frozen=True)
class FieldSpec:
    name: str
    type: str
    label: str
    default: Any = None
    required: bool = False
    values: tuple[str, ...] = ()
    minimum: float | None = None
    maximum: float | None = None
    hint: str = ""

    def to_dict(self) -> dict[str, Any]:
        data: dict[str, Any] = {
            "name": self.name,
            "type": self.type,
            "label": self.label,
            "required": self.required,
        }
        if self.default is not None:
            data["default"] = self.default
        if self.values:
            data["values"] = list(self.values)
        if self.minimum is not None:
            data["min"] = self.minimum
        if self.maximum is not None:
            data["max"] = self.maximum
        if self.hint:
            data["hint"] = self.hint
        return data


@dataclass(frozen=True)
class ToolSpec:
    id: str
    name: str
    description: str
    category: str
    icon: str
    engine: str
    fields: tuple[FieldSpec, ...] = ()
    input_kind: str = "pdf"
    min_inputs: int = 1
    max_inputs: int = 1
    output_kind: str = "pdf"
    note: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "name": self.name,
            "description": self.description,
            "category": self.category,
            "icon": self.icon,
            "engine": self.engine,
            "input": {
                "kind": self.input_kind,
                "min": self.min_inputs,
                "max": self.max_inputs,
            },
            "output_kind": self.output_kind,
            "fields": [field.to_dict() for field in self.fields],
            "note": self.note,
        }


def _page_field(default: str = PAGE_ALL) -> FieldSpec:
    return FieldSpec("pages", "page_range", "页码范围", default=default, hint="如 1-3,5；留空或 all 表示全部")


TOOL_SPECS: dict[str, ToolSpec] = {
    "merge": ToolSpec(
        id="merge",
        name="合并",
        description="按上传顺序合并多个 PDF，保留原有页面与书签。",
        category="organize",
        icon="mdi-set-center",
        engine="pdfcpu",
        min_inputs=2,
        max_inputs=10,
    ),
    "split": ToolSpec(
        id="split",
        name="拆分/抽取",
        description="按页码抽取页面，输出一个 PDF。",
        category="organize",
        icon="mdi-content-cut",
        engine="pdfcpu",
        fields=(
            FieldSpec("pages", "page_range", "页码范围", default="1-3", required=True, hint="如 1-3,5"),
        ),
    ),
    "rotate": ToolSpec(
        id="rotate",
        name="旋转",
        description="按页或全部旋转页面方向。",
        category="organize",
        icon="mdi-rotate-right",
        engine="pdfcpu",
        fields=(
            _page_field(),
            FieldSpec("angle", "enum", "旋转角度", default="90", required=True, values=("90", "180", "270")),
        ),
    ),
    "compress": ToolSpec(
        id="compress",
        name="压缩",
        description="优化 PDF 文件结构与图像，减小体积。",
        category="organize",
        icon="mdi-archive-arrow-down-outline",
        engine="pdfcpu",
        fields=(
            FieldSpec(
                "mode",
                "enum",
                "优化方式",
                default="default",
                values=("default", "image", "pdf"),
                hint="image 只优化图片，pdf 只优化结构",
            ),
        ),
    ),
    "encrypt": ToolSpec(
        id="encrypt",
        name="加密",
        description="为 PDF 设置打开密码与权限密码。",
        category="secure",
        icon="mdi-lock-outline",
        engine="pdfcpu",
        fields=(
            FieldSpec("user_password", "string", "打开密码", required=True),
            FieldSpec("owner_password", "string", "权限密码", hint="留空时与打开密码相同"),
        ),
    ),
    "decrypt": ToolSpec(
        id="decrypt",
        name="解密",
        description="移除已知密码的 PDF 保护。",
        category="secure",
        icon="mdi-lock-open-outline",
        engine="pdfcpu",
        fields=(FieldSpec("password", "string", "打开密码", required=True),),
    ),
    "watermark-add": ToolSpec(
        id="watermark-add",
        name="加水印",
        description="添加文字或图片水印，支持位置、透明度与旋转。",
        category="watermark",
        icon="mdi-watermark",
        engine="pdfcpu",
        fields=(
            FieldSpec("text", "string", "水印文字", hint="文字水印与图片二选一"),
            FieldSpec("image", "file", "水印图片", hint="PNG/JPEG，上传后作为图片水印"),
            _page_field(),
            FieldSpec(
                "position",
                "enum",
                "位置",
                default="center",
                values=POSITIONS,
            ),
            FieldSpec("opacity", "float", "透明度", default=0.5, minimum=0.05, maximum=1.0),
            FieldSpec("rotation", "float", "旋转角度", default=45, minimum=-180, maximum=180),
            FieldSpec("font_size", "int", "字号", default=48, minimum=8, maximum=200),
        ),
        note="文字水印由 pdfcpu 生成，图片水印通过额外上传的图片文件生成。",
    ),
    "watermark-analyze": ToolSpec(
        id="watermark-analyze",
        name="去水印分析",
        description="分析注记、图层、重复文字与常见水印关键词，返回候选供确认。",
        category="watermark",
        icon="mdi-magnify-scan",
        engine="pymupdf",
        output_kind="analysis",
        fields=(_page_field(),),
        note="分析只给出候选，不会修改原文件。",
    ),
    "watermark-remove": ToolSpec(
        id="watermark-remove",
        name="去水印",
        description="删除注记、隐藏图层并按关键词或区域擦除水印，尽力而为。",
        category="watermark",
        icon="mdi-eraser-variant",
        engine="mixed",
        fields=(
            FieldSpec(
                "mode",
                "enum",
                "处理方式",
                default="auto",
                values=("auto", "layer", "keyword", "region"),
            ),
            _page_field(),
            FieldSpec("keywords", "string[]", "关键词", hint="每行一个关键词"),
            FieldSpec("rects", "rect[]", "擦除区域", hint="PDF 坐标 [x0,y0,x1,y1]"),
            FieldSpec("remove_annotations", "bool", "删除注记/印章", default=True),
            FieldSpec("remove_ocgs", "bool", "隐藏可选图层", default=True),
            FieldSpec(
                "confirm_authorized",
                "bool",
                "确认有权处理",
                required=True,
                hint="必须确认对文档拥有处理权限",
            ),
        ),
        note="扫描件与拍平水印只能区域擦除，可能出现色块，不做 AI 修补。",
    ),
    "page-numbers": ToolSpec(
        id="page-numbers",
        name="页码",
        description="在指定位置添加页码文本。",
        category="organize",
        icon="mdi-numeric",
        engine="pdfcpu",
        fields=(
            FieldSpec("template", "string", "页码模板", default="第 %d 页", hint="%d 表示当前页码"),
            _page_field(),
            FieldSpec("position", "enum", "位置", default="bottom-center", values=POSITIONS),
            FieldSpec("font_size", "int", "字号", default=12, minimum=6, maximum=48),
        ),
    ),
    "metadata": ToolSpec(
        id="metadata",
        name="元数据",
        description="读取或修改标题、作者、出版社、日期与简介。",
        category="organize",
        icon="mdi-tag-outline",
        engine="pymupdf",
        output_kind="pdf",
        fields=(
            FieldSpec("action", "enum", "操作", default="update", values=("read", "update")),
            FieldSpec("title", "string", "标题"),
            FieldSpec("author", "string", "作者"),
            FieldSpec("publisher", "string", "出版社"),
            FieldSpec("date", "string", "日期"),
            FieldSpec("description", "string", "简介"),
        ),
        note="action=read 时输出 JSON，action=update 时输出新的 PDF。",
    ),
    "extract-text": ToolSpec(
        id="extract-text",
        name="文本提取",
        description="抽取 PDF 文字层，按页导出为 ZIP。",
        category="convert",
        icon="mdi-text-box-outline",
        engine="pymupdf",
        output_kind="zip",
        fields=(_page_field(),),
    ),
    "extract-images": ToolSpec(
        id="extract-images",
        name="图片提取",
        description="导出 PDF 内嵌图像，按页与顺序命名。",
        category="convert",
        icon="mdi-image-multiple-outline",
        engine="pymupdf",
        output_kind="zip",
        fields=(
            _page_field(),
            FieldSpec("min_size", "int", "最小边长", default=64, minimum=16, maximum=4096),
        ),
    ),
    "pdf-to-images": ToolSpec(
        id="pdf-to-images",
        name="PDF 转图片",
        description="把页面渲染成 PNG/JPEG 并打包为 ZIP。",
        category="convert",
        icon="mdi-image-outline",
        engine="pymupdf",
        output_kind="zip",
        fields=(
            _page_field(),
            FieldSpec("format", "enum", "格式", default="png", values=("png", "jpeg")),
            FieldSpec("dpi", "int", "DPI", default=150, minimum=72, maximum=600),
        ),
    ),
    "images-to-pdf": ToolSpec(
        id="images-to-pdf",
        name="图片转 PDF",
        description="把多张图片按顺序合并成一个 PDF。",
        category="convert",
        icon="mdi-file-image-outline",
        engine="pymupdf",
        input_kind="image",
        max_inputs=50,
        fields=(FieldSpec("page_size", "enum", "页面尺寸", default="auto", values=("auto", "a4")),),
    ),
    "info": ToolSpec(
        id="info",
        name="PDF 信息",
        description="读取页数、版本、加密状态与元数据。",
        category="organize",
        icon="mdi-information-outline",
        engine="pymupdf",
        output_kind="json",
        fields=(),
    ),
}


def get_tool_spec(tool_id: str) -> ToolSpec:
    spec = TOOL_SPECS.get(tool_id)
    if spec is None:
        raise ToolValidationError(f"未知工具: {tool_id}", "unknown_tool")
    return spec


def parse_page_range(value: str, total: int) -> list[int]:
    text = str(value or "").strip().lower()
    if text in {"", PAGE_ALL, "*"}:
        return list(range(1, total + 1))
    pages: list[int] = []
    for part in text.split(","):
        match = PAGE_PART.match(part)
        if match is None:
            raise ToolValidationError(f"页码格式不合法: {part}", "invalid_page_range")
        start = int(match.group(1))
        if match.group(2) is None:
            end = start
        else:
            end = int(match.group(2) or total or start)
        if start < 1 or end < start:
            raise ToolValidationError(f"页码范围不合法: {part}", "invalid_page_range")
        if total and end > total:
            raise ToolValidationError(f"页码超出总页数 {total}: {part}", "invalid_page_range")
        pages.extend(range(start, end + 1))
    return sorted(set(pages))


def page_selection(value: str, total: int) -> str | None:
    pages = parse_page_range(value, total)
    if len(pages) == total and pages and pages[0] == 1:
        return None
    ranges: list[str] = []
    start = previous = pages[0]
    for page in pages[1:]:
        if page == previous + 1:
            previous = page
            continue
        ranges.append(str(start) if start == previous else f"{start}-{previous}")
        start = previous = page
    ranges.append(str(start) if start == previous else f"{start}-{previous}")
    return ",".join(ranges)


def _validate_type(field: FieldSpec, value: Any) -> Any:
    if field.type in {"string", "enum"}:
        if not isinstance(value, str):
            raise ToolValidationError(f"{field.label}必须是字符串")
        if field.type == "enum" and value not in field.values:
            raise ToolValidationError(f"{field.label}不在允许范围内", "invalid_option_value")
        return value
    if field.type == "int":
        if isinstance(value, bool) or not isinstance(value, int):
            raise ToolValidationError(f"{field.label}必须是整数")
        if field.minimum is not None and value < field.minimum:
            raise ToolValidationError(f"{field.label}不能小于 {field.minimum}", "invalid_option_value")
        if field.maximum is not None and value > field.maximum:
            raise ToolValidationError(f"{field.label}不能大于 {field.maximum}", "invalid_option_value")
        return value
    if field.type == "float":
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise ToolValidationError(f"{field.label}必须是数字")
        if field.minimum is not None and value < field.minimum:
            raise ToolValidationError(f"{field.label}不能小于 {field.minimum}", "invalid_option_value")
        if field.maximum is not None and value > field.maximum:
            raise ToolValidationError(f"{field.label}不能大于 {field.maximum}", "invalid_option_value")
        return float(value)
    if field.type == "bool":
        if not isinstance(value, bool):
            raise ToolValidationError(f"{field.label}必须是布尔值")
        return value
    if field.type == "string[]":
        if not isinstance(value, list) or not all(isinstance(item, str) for item in value):
            raise ToolValidationError(f"{field.label}必须是字符串数组")
        return [item.strip() for item in value if item.strip()]
    if field.type == "rect[]":
        return _validate_rects(value)
    if field.type == "page_range":
        if not isinstance(value, str):
            raise ToolValidationError(f"{field.label}必须是字符串")
        parse_page_range(value, 0)
        return value.strip() or PAGE_ALL
    if field.type == "file":
        return value
    raise ToolValidationError(f"字段 {field.name} 类型不受支持")


def _validate_rects(value: Any) -> list[list[float]]:
    if not isinstance(value, list):
        raise ToolValidationError("擦除区域必须是数组")
    rects: list[list[float]] = []
    for item in value:
        if not isinstance(item, (list, tuple)) or len(item) != 4:
            raise ToolValidationError("擦除区域必须是 [x0,y0,x1,y1]", "invalid_rect")
        try:
            x0, y0, x1, y1 = (float(number) for number in item)
        except (TypeError, ValueError) as exc:
            raise ToolValidationError("擦除区域坐标必须是数字", "invalid_rect") from exc
        if min(x0, y0) < 0 or x1 <= x0 or y1 <= y0:
            raise ToolValidationError("擦除区域坐标顺序不合法", "invalid_rect")
        rects.append([x0, y0, x1, y1])
    return rects


def validate_options(spec: ToolSpec, options: dict[str, Any] | None) -> dict[str, Any]:
    raw = dict(options or {})
    known = {field.name for field in spec.fields}
    unknown = sorted(set(raw) - known)
    if unknown:
        raise ToolValidationError(f"未知参数: {', '.join(unknown)}", "unknown_option")
    result: dict[str, Any] = {}
    for field in spec.fields:
        value = raw.get(field.name, field.default)
        if value is None or (field.type == "string" and value == "" and field.required):
            if field.required:
                code = "authorization_required" if field.name == "confirm_authorized" else "missing_option"
                raise ToolValidationError(f"缺少必填参数: {field.label}", code)
            result[field.name] = [] if field.type in {"string[]", "rect[]"} else value
            continue
        if field.name == "confirm_authorized" and value is not True:
            raise ToolValidationError("必须先确认有权处理该文档", "authorization_required")
        result[field.name] = _validate_type(field, value)
    return result
