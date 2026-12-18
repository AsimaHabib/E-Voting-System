"""Safe decoding of untrusted images (size checks happen BEFORE decoding)."""
import cv2
import numpy as np


class ImageRejected(ValueError):
    pass


_SOF = {0xC0, 0xC1, 0xC2, 0xC3, 0xC5, 0xC6, 0xC7, 0xC9, 0xCA, 0xCB, 0xCD, 0xCE, 0xCF}


def _jpeg_size(data: bytes) -> tuple[int, int]:
    i = 2
    n = len(data)
    while i + 9 < n:
        if data[i] != 0xFF:
            i += 1
            continue
        marker = data[i + 1]
        if marker == 0xFF:
            i += 1
            continue
        if marker in _SOF:
            h = int.from_bytes(data[i + 5 : i + 7], "big")
            w = int.from_bytes(data[i + 7 : i + 9], "big")
            return w, h
        if marker == 0x01 or 0xD0 <= marker <= 0xD9:
            i += 2
            continue
        i += 2 + int.from_bytes(data[i + 2 : i + 4], "big")
    raise ImageRejected("Corrupt JPEG")


def _png_size(data: bytes) -> tuple[int, int]:
    if len(data) < 24:
        raise ImageRejected("Corrupt PNG")
    return int.from_bytes(data[16:20], "big"), int.from_bytes(data[20:24], "big")


def decode_image(data: bytes, max_bytes: int, max_dim: int = 2600) -> np.ndarray:
    """Return a BGR uint8 image or raise ImageRejected. Only JPEG and PNG are accepted."""
    if len(data) > max_bytes:
        raise ImageRejected("Image too large")
    if data[:3] == b"\xff\xd8\xff":
        w, h = _jpeg_size(data)
    elif data[:8] == b"\x89PNG\r\n\x1a\n":
        w, h = _png_size(data)
    else:
        raise ImageRejected("Unsupported image type (JPEG or PNG only)")
    if not (64 <= w <= max_dim and 64 <= h <= max_dim):
        raise ImageRejected("Image dimensions out of range")
    img = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR)
    if img is None:
        raise ImageRejected("Image could not be decoded")
    return img
