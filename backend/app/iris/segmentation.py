"""Pupil and iris boundary localisation.

Pupil: dark, round connected component found over several intensity thresholds, scored by
circularity, darkness, contrast with its surroundings and closeness to the frame centre, then
refined with a circular integro-differential operator (Daugman).
Iris (limbic) boundary: integro-differential operator over candidate centres/radii, evaluated on
the left/right arcs only so that eyelids do not dominate the edge response.

The red channel is used: it gives the best pupil/iris contrast for visible-light webcams.
"""
from dataclasses import dataclass

import cv2
import numpy as np
from scipy.ndimage import gaussian_filter1d, map_coordinates

WORK_SHORT_SIDE = 384
MIN_IRIS_RADIUS_PX = 38  # in working-image pixels
Circle = tuple[float, float, float]  # x, y, r


class SegmentationError(Exception):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code
        self.message = message


@dataclass
class Segmentation:
    work: np.ndarray  # uint8 working image (red channel)
    pupil: Circle
    iris: Circle
    edge_contrast: float

    @property
    def ratio(self) -> float:
        return self.pupil[2] / self.iris[2]


def prepare(bgr: np.ndarray) -> np.ndarray:
    red = bgr[:, :, 2] if bgr.ndim == 3 else bgr
    h, w = red.shape
    scale = WORK_SHORT_SIDE / min(h, w)
    scale = min(scale, 768 / max(h, w))
    if abs(scale - 1) > 0.02:
        interp = cv2.INTER_AREA if scale < 1 else cv2.INTER_CUBIC
        red = cv2.resize(red, (int(round(w * scale)), int(round(h * scale))), interpolation=interp)
    return np.ascontiguousarray(red)


def _arc_means(img: np.ndarray, cx: float, cy: float, radii: np.ndarray, angles: np.ndarray) -> np.ndarray:
    xs = cx + np.outer(radii, np.cos(angles))
    ys = cy + np.outer(radii, np.sin(angles))
    vals = map_coordinates(img, [ys, xs], order=1, mode="nearest")
    return vals.mean(axis=1)


def _find_pupil_seed(blur: np.ndarray) -> tuple[float, float, float] | None:
    h, w = blur.shape
    s = min(h, w)
    cx, cy = w / 2, h / 2
    amin, amax = np.pi * (0.03 * s) ** 2, np.pi * (0.20 * s) ** 2
    k = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (5, 5))
    best, best_score = None, 0.0
    for pct in (3, 6, 10, 15, 22):
        thr = np.percentile(blur, pct)
        binary = (blur <= thr).astype(np.uint8) * 255
        binary = cv2.morphologyEx(binary, cv2.MORPH_CLOSE, k)
        binary = cv2.morphologyEx(binary, cv2.MORPH_OPEN, k)
        contours, _ = cv2.findContours(binary, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)
        for c in contours:
            area = cv2.contourArea(c)
            if not (amin <= area <= amax):
                continue
            per = cv2.arcLength(c, True)
            if per <= 0:
                continue
            circ = 4 * np.pi * area / per**2
            (_, _), r_enc = cv2.minEnclosingCircle(c)
            fill = area / (np.pi * r_enc**2)
            if circ < 0.6 or fill < 0.6:
                continue
            m = cv2.moments(c)
            if m["m00"] == 0:
                continue
            mx, my = m["m10"] / m["m00"], m["m01"] / m["m00"]
            r = float(np.sqrt(area / np.pi))
            # darkness and contrast against a ring around the candidate
            yy, xx = np.ogrid[:h, :w]
            d2 = (xx - mx) ** 2 + (yy - my) ** 2
            inner = blur[d2 <= r**2].mean()
            ring = blur[(d2 >= (1.3 * r) ** 2) & (d2 <= (1.9 * r) ** 2)]
            if ring.size == 0:
                continue
            contrast = float(ring.mean() - inner)
            if contrast < 12:
                continue
            dist = np.hypot(mx - cx, my - cy) / s
            score = circ * fill * (1 - inner / 255.0) * min(1.0, contrast / 40.0) * max(0.05, 1 - 1.5 * dist)
            if score > best_score:
                best, best_score = (float(mx), float(my), r), score
    return best


def _refine_pupil(blur: np.ndarray, seed: tuple[float, float, float]) -> Circle:
    x0, y0, r0 = seed
    angles = np.linspace(0, 2 * np.pi, 72, endpoint=False)
    radii = np.arange(max(4.0, 0.6 * r0), 1.5 * r0, 0.5)
    offs = np.linspace(-0.25 * r0, 0.25 * r0, 5)
    best, best_val = (x0, y0, r0), -1e9
    for dy in offs:
        for dx in offs:
            means = _arc_means(blur, x0 + dx, y0 + dy, radii, angles)
            d = gaussian_filter1d(means, sigma=2.0, order=1, mode="nearest")
            i = int(np.argmax(d))
            if d[i] > best_val:
                best_val, best = d[i], (x0 + dx, y0 + dy, float(radii[i]))
    return best


def _find_iris(blur: np.ndarray, pupil: Circle) -> tuple[Circle, float]:
    h, w = blur.shape
    px, py, pr = pupil
    r_min = 1.6 * pr
    r_max = min(6.5 * pr, 0.62 * min(h, w))
    if r_max <= r_min + 4:
        raise SegmentationError("iris_boundary_unclear", "Could not locate the iris boundary")
    radii = np.arange(r_min, r_max, 1.0)
    # left and right arcs only (+-40 degrees): avoids eyelid occlusion
    a = np.deg2rad(40)
    angles = np.concatenate([np.linspace(-a, a, 40), np.linspace(np.pi - a, np.pi + a, 40)])
    offs = np.linspace(-0.3 * pr, 0.3 * pr, 5)
    best_val, best, best_means = -1e9, None, None
    for dy in offs:
        for dx in offs:
            means = _arc_means(blur, px + dx, py + dy, radii, angles)
            d = gaussian_filter1d(means, sigma=2.0, order=1, mode="nearest")
            i = int(np.argmax(d))
            if d[i] > best_val:
                best_val, best, best_means = d[i], (px + dx, py + dy, float(radii[i]), i), means
    cx, cy, r, i = best
    inside = best_means[max(0, i - 5) : max(1, i - 1)].mean()
    outside = best_means[min(len(best_means) - 1, i + 2) : i + 6].mean()
    contrast = float(outside - inside)
    if contrast < 10:
        raise SegmentationError("iris_boundary_unclear", "Could not locate the iris boundary")
    return (cx, cy, r), contrast


def segment(bgr: np.ndarray) -> Segmentation:
    work = prepare(bgr)
    if work.mean() < 25:
        raise SegmentationError("too_dark", "Image is too dark")
    if work.mean() > 245:
        raise SegmentationError("overexposed", "Image is overexposed")
    blur = cv2.GaussianBlur(work, (0, 0), 2.0).astype(np.float32)
    seed = _find_pupil_seed(blur)
    if seed is None:
        raise SegmentationError("no_eye_detected", "No eye/pupil detected")
    pupil = _refine_pupil(blur, seed)
    blur_iris = cv2.GaussianBlur(work, (0, 0), 2.5).astype(np.float32)
    iris, contrast = _find_iris(blur_iris, pupil)
    h, w = work.shape
    if iris[2] < MIN_IRIS_RADIUS_PX:
        raise SegmentationError("eye_too_far", "Move your eye closer to the camera")
    if iris[0] - iris[2] < -0.1 * w or iris[0] + iris[2] > 1.1 * w or iris[1] - iris[2] < -0.1 * h or iris[1] + iris[2] > 1.1 * h:
        raise SegmentationError("eye_not_centered", "Centre your eye inside the frame")
    ratio = pupil[2] / iris[2]
    if not (0.12 <= ratio <= 0.85):
        raise SegmentationError("implausible_geometry", "Pupil/iris geometry is implausible")
    # pupil must lie (roughly) inside the iris
    if np.hypot(pupil[0] - iris[0], pupil[1] - iris[1]) > 0.5 * iris[2]:
        raise SegmentationError("implausible_geometry", "Pupil/iris geometry is implausible")
    return Segmentation(work=work, pupil=pupil, iris=iris, edge_contrast=contrast)
