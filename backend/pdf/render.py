from pathlib import Path

import fitz
from PIL import Image


def render_page_image(page: fitz.Page, dpi: int) -> Image.Image:
    pixmap = page.get_pixmap(dpi=dpi, colorspace=fitz.csRGB, alpha=False)
    image = Image.frombytes("RGB", (pixmap.width, pixmap.height), pixmap.samples)
    return image


def save_page_png(page: fitz.Page, dpi: int, output_path: Path) -> Path:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    render_page_image(page, dpi).save(output_path, format="PNG", dpi=(dpi, dpi))
    return output_path
