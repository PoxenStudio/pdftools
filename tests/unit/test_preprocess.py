from PIL import Image

from ocr_to_epub.pdf.preprocess import PreprocessOptions, preprocess_image


def test_preprocess_keeps_rgb_by_default() -> None:
    image = Image.new("RGB", (40, 20), "white")
    result = preprocess_image(image, PreprocessOptions())
    assert result.mode == "RGB"
    assert result.size == (40, 20)


def test_preprocess_converts_to_grayscale() -> None:
    image = Image.new("RGB", (20, 20), "white")
    result = preprocess_image(image, PreprocessOptions(grayscale=True))
    assert result.mode == "L"


def test_preprocess_binary_returns_single_bit() -> None:
    image = Image.new("RGB", (20, 20), "white")
    result = preprocess_image(image, PreprocessOptions(binary=True))
    assert result.mode in {"1", "L"}
