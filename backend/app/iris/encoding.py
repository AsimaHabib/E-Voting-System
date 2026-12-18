"""Daugman rubber-sheet normalisation and multi-scale 1-D log-Gabor phase encoding."""
import io
from dataclasses import dataclass

import cv2
import numpy as np

from .segmentation import Segmentation

RADIAL = 32
ANGULAR = 256
WAVELENGTHS = (12.0, 24.0)  # in normalised-image columns
SIGMA_ON_F = 0.5
CODE_VERSION = 1


@dataclass
class IrisCode:
    bits: np.ndarray  # (P, R, A) uint8 0/1, P = 2 * len(WAVELENGTHS)
    mask: np.ndarray  # (P, R, A) uint8 0/1, 1 = usable bit
    quality: float
    usable_fraction: float
    sharpness: float


def normalize(seg: Segmentation) -> tuple[np.ndarray, np.ndarray]:
    """Unwrap the iris annulus to a fixed-size strip and build an occlusion mask."""
    work = seg.work
    (xp, yp, rp), (xi, yi, ri) = seg.pupil, seg.iris
    th = np.linspace(0, 2 * np.pi, ANGULAR, endpoint=False)
    p_x, p_y = xp + rp * np.cos(th), yp + rp * np.sin(th)
    i_x, i_y = xi + ri * np.cos(th), yi + ri * np.sin(th)
    r = np.linspace(0.12, 0.90, RADIAL)[:, None]
    map_x = ((1 - r) * p_x[None, :] + r * i_x[None, :]).astype(np.float32)
    map_y = ((1 - r) * p_y[None, :] + r * i_y[None, :]).astype(np.float32)
    strip = cv2.remap(work, map_x, map_y, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE).astype(np.float32)

    valid = np.ones_like(strip, dtype=bool)
    # specular highlights (dilated) from the working image
    spec = cv2.dilate((work >= 240).astype(np.uint8), np.ones((5, 5), np.uint8))
    spec_n = cv2.remap(spec, map_x, map_y, cv2.INTER_NEAREST, borderMode=cv2.BORDER_REPLICATE) > 0
    valid &= ~spec_n
    # eyelashes / shadows: very dark outliers relative to the iris texture
    med = float(np.median(strip))
    valid &= strip > 0.35 * med
    # eyelid wedges (top and bottom): fixed angular sectors
    top = np.abs(((th - 1.5 * np.pi) + np.pi) % (2 * np.pi) - np.pi) <= np.deg2rad(50)
    bottom = np.abs(((th - 0.5 * np.pi) + np.pi) % (2 * np.pi) - np.pi) <= np.deg2rad(35)
    valid[:, top | bottom] = False
    # grow the invalid area a little so filter support does not leak occluded pixels
    invalid = cv2.dilate((~valid).astype(np.uint8), cv2.getStructuringElement(cv2.MORPH_RECT, (9, 3)))
    return strip, invalid == 0


def _log_gabor(wavelength: float) -> np.ndarray:
    f = np.fft.fftfreq(ANGULAR)
    g = np.zeros(ANGULAR)
    pos = f > 0
    f0 = 1.0 / wavelength
    g[pos] = np.exp(-(np.log(f[pos] / f0) ** 2) / (2 * np.log(SIGMA_ON_F) ** 2))
    return g


_FILTERS = [_log_gabor(w) for w in WAVELENGTHS]


def encode(seg: Segmentation) -> IrisCode:
    strip, valid = normalize(seg)
    usable = float(valid.mean())

    # per-row contrast normalisation using valid pixels only
    norm = np.zeros_like(strip)
    for i in range(strip.shape[0]):
        v = valid[i]
        if v.sum() < 8:
            continue
        mu, sd = strip[i, v].mean(), strip[i, v].std()
        norm[i, v] = (strip[i, v] - mu) / max(sd, 2.0)

    lap = cv2.Laplacian(strip, cv2.CV_32F)
    sharp = float(lap[valid].var()) if valid.sum() > 100 else 0.0
    contrast = float(strip[valid].std()) if valid.sum() > 100 else 0.0

    spectrum = np.fft.fft(norm, axis=1)
    bits, masks = [], []
    for g in _FILTERS:
        resp = np.fft.ifft(spectrum * g[None, :], axis=1)
        amp = np.abs(resp)
        thr = 0.15 * np.median(amp[valid]) if valid.any() else 0.0
        m = (valid & (amp > thr)).astype(np.uint8)
        bits += [(resp.real >= 0).astype(np.uint8), (resp.imag >= 0).astype(np.uint8)]
        masks += [m, m]

    quality = (
        0.5 * min(1.0, usable / 0.5)
        + 0.3 * min(1.0, sharp / 40.0)
        + 0.2 * min(1.0, contrast / 25.0)
    )
    return IrisCode(np.stack(bits), np.stack(masks), float(quality), usable, sharp)


# ------------------------------------------------------------ serialisation
def codes_to_bytes(user_id: str, codes: list[IrisCode]) -> bytes:
    buf = io.BytesIO()
    arrays = {
        "version": np.array(CODE_VERSION),
        "user_id": np.array(user_id),
        "n": np.array(len(codes)),
    }
    for i, c in enumerate(codes):
        arrays[f"bits{i}"] = np.packbits(c.bits)
        arrays[f"mask{i}"] = np.packbits(c.mask)
        arrays[f"shape{i}"] = np.array(c.bits.shape)
        arrays[f"q{i}"] = np.array([c.quality, c.usable_fraction, c.sharpness])
    np.savez_compressed(buf, **arrays)
    return buf.getvalue()


def codes_from_bytes(data: bytes, expected_user_id: str) -> list[IrisCode]:
    with np.load(io.BytesIO(data), allow_pickle=False) as z:
        if str(z["user_id"]) != expected_user_id:
            raise ValueError("Template does not belong to this user")
        if int(z["version"]) != CODE_VERSION:
            raise ValueError("Unsupported template version")
        out = []
        for i in range(int(z["n"])):
            shape = tuple(int(x) for x in z[f"shape{i}"])
            count = int(np.prod(shape))
            bits = np.unpackbits(z[f"bits{i}"])[:count].reshape(shape)
            mask = np.unpackbits(z[f"mask{i}"])[:count].reshape(shape)
            q = z[f"q{i}"]
            out.append(IrisCode(bits, mask, float(q[0]), float(q[1]), float(q[2])))
    return out
