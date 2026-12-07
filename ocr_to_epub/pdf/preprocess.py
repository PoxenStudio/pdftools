from dataclasses import dataclass

from PIL import Image, ImageFilter

try:
    import cv2
    import numpy as np
except ImportError:
    cv2 = None
    np = None


@dataclass(frozen=True)
class PreprocessOptions:
    grayscale: bool = False
    denoise: int = 0
    deskew: bool = False
    binary: bool = False


def _deskew(image: Image.Image) -> Image.Image:
    if cv2 is None or np is None:
        return image
    array = np.array(image.convert("L"))
    inverted = cv2.bitwise_not(array)
    _, threshold = cv2.threshold(inverted, 0, 255, cv2.THRESH_BINARY | cv2.THRESH_OTSU)
    coords = np.column_stack(np.where(threshold > 0))
    if coords.size == 0:
        return image
    angle = cv2.minAreaRect(coords)[-1]
    if angle < -45:
        angle = 90 + angle
    if abs(angle) < 0.3 or abs(angle) > 10:
        return image
    return image.rotate(angle, expand=True, fillcolor="white")


def preprocess_image(image: Image.Image, options: PreprocessOptions) -> Image.Image:
    result = image
    if options.denoise > 0:
        if cv2 is not None and np is not None:
            array = np.array(result.convert("RGB"))
            result = Image.fromarray(cv2.fastNlMeansDenoisingColored(array, None, options.denoise, 7, 7, 21))
        else:
            result = result.filter(ImageFilter.MedianFilter(size=3))
    if options.grayscale:
        result = result.convert("L")
    if options.deskew:
        result = _deskew(result)
    if options.binary:
        if cv2 is not None and np is not None:
            array = np.array(result.convert("L"))
            _, binary = cv2.threshold(array, 0, 255, cv2.THRESH_BINARY | cv2.THRESH_OTSU)
            result = Image.fromarray(binary)
        else:
            result = result.convert("1")
    return result
