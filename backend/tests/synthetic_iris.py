"""Synthetic eye-image generator for TESTING the iris pipeline mechanics.

Each ``IrisIdentity`` owns a random radial/angular texture (a stand-in for a person's iris
pattern). ``render`` draws pupil, iris, sclera, eyelids, lashes and a specular glint with
per-capture variation (shift, rotation, pupil size, blur, noise, exposure, eyelid position).

IMPORTANT: results on this data prove the code paths work end-to-end (enrol -> match ->
reject impostor -> reject spoof). They say NOTHING about accuracy on real eyes. Use
``scripts/evaluate_iris.py`` with a real iris dataset to measure FAR/FRR and calibrate.
"""
import cv2
import numpy as np

H_T, W_T = 64, 720


def _wrap_blur(img: np.ndarray, sx: float, sy: float) -> np.ndarray:
    pad = int(6 * sx) + 2
    p = np.pad(img, ((0, 0), (pad, pad)), mode="wrap")
    p = cv2.GaussianBlur(p, (0, 0), sigmaX=sx, sigmaY=sy, borderType=cv2.BORDER_REFLECT)
    return p[:, pad:-pad]


class IrisIdentity:
    def __init__(self, seed: int, color: str = "brown"):
        rng = np.random.default_rng(seed)
        tex = np.zeros((H_T, W_T), np.float32)
        for sig_t, sig_u, amp in [(1.2, 6.0, 1.0), (2.5, 3.0, 0.8), (4.0, 1.5, 0.6)]:
            n = rng.standard_normal((H_T, W_T)).astype(np.float32)
            n = _wrap_blur(n, sig_t, sig_u)
            tex += amp * n / (n.std() + 1e-6)
        self.tex = tex / tex.std()
        self.base = {"brown": (38, 78, 128), "blue": (150, 112, 72), "green": (70, 120, 95)}[color]


def render(
    ident: IrisIdentity,
    rng: np.random.Generator,
    *,
    size: int = 480,
    iris_r: float = 125,
    pupil_ratio: float = 0.42,
    center_jitter: float = 6,
    rot_deg: float | None = None,
    gain: float | None = None,
    blur: float | None = None,
    noise: float = 3.0,
    lid_top: float | None = None,
    lid_bot: float | None = None,
    grid_overlay: float = 0.0,
) -> np.ndarray:
    cx = size / 2 + rng.uniform(-center_jitter, center_jitter)
    cy = size / 2 + rng.uniform(-center_jitter, center_jitter)
    rot = np.deg2rad(rng.uniform(-4, 4) if rot_deg is None else rot_deg)
    gain = rng.uniform(0.85, 1.15) if gain is None else gain
    blur = rng.uniform(0.6, 1.3) if blur is None else blur
    lid_top = rng.uniform(0.04, 0.14) if lid_top is None else lid_top
    lid_bot = rng.uniform(0.02, 0.07) if lid_bot is None else lid_bot
    ri = iris_r * rng.uniform(0.97, 1.03)
    rp = ri * pupil_ratio

    yy, xx = np.mgrid[0:size, 0:size].astype(np.float32)
    dx, dy = xx - cx, yy - cy
    rad = np.hypot(dx, dy)
    theta = (np.arctan2(dy, dx) + rot) % (2 * np.pi)
    u = (rad - rp) / (ri - rp)

    map_x = (theta / (2 * np.pi) * (W_T - 1)).astype(np.float32)
    map_y = np.clip(u * (H_T - 1), 0, H_T - 1).astype(np.float32)
    t = cv2.remap(ident.tex, map_x, map_y, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT)

    base = np.array(ident.base, np.float32)
    iris_px = base[None, None, :] * (1 + 0.30 * t[:, :, None])
    limbal = np.clip((u - 0.82) / 0.18, 0, 1) ** 2
    iris_px *= (1 - 0.30 * limbal)[:, :, None]

    img = np.empty((size, size, 3), np.float32)
    sclera = np.array([205, 213, 226], np.float32)
    skin = np.array([135, 162, 205], np.float32)
    img[:] = skin
    # eye opening: ellipse intersected with eyelid bounds
    top_y = cy - ri * (1 - 2 * lid_top) + 0.0012 * dx**2 / (ri / 125)
    bot_y = cy + ri * (1 - 2 * lid_bot) - 0.0008 * dx**2 / (ri / 125)
    opening = ((dx / (2.2 * ri)) ** 2 + (dy / (1.15 * ri)) ** 2 <= 1) & (yy > top_y) & (yy < bot_y)
    img[opening] = sclera
    in_iris = (rad <= ri) & opening
    img[in_iris] = iris_px[in_iris]
    pupil = (rad < rp) & opening
    img[pupil] = (10, 10, 12)
    # eyelashes
    for _ in range(14):
        x0 = cx + rng.uniform(-1.6, 1.6) * ri
        y0 = float(top_y.flat[int(np.clip(cy, 0, size - 1)) * size + int(np.clip(x0, 0, size - 1))])
        L = rng.uniform(10, 22)
        ang = rng.uniform(-0.5, 0.5)
        cv2.line(img, (int(x0), int(y0)), (int(x0 + L * np.sin(ang)), int(y0 + L * np.cos(ang))), (18, 18, 20), 2)
    # specular glint
    gx, gy = int(cx - 0.35 * ri), int(cy - 0.20 * ri)
    cv2.circle(img, (gx, gy), 6, (255, 255, 255), -1)

    img = img * gain
    img = cv2.GaussianBlur(img, (0, 0), blur)
    if grid_overlay:
        img += grid_overlay * np.sin(2 * np.pi * xx / 3.0)[:, :, None] * np.sin(2 * np.pi * yy / 3.0)[:, :, None]
    img += rng.normal(0, noise, img.shape).astype(np.float32)
    return np.clip(img, 0, 255).astype(np.uint8)


def to_jpeg(img: np.ndarray, quality: int = 90) -> bytes:
    ok, buf = cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, quality])
    assert ok
    return buf.tobytes()


def pupil_trace(stimulus: list[int], base: float = 0.42, constriction: float = 0.28, latency: int = 2, seed: int = 0, up: float = 0.6, down: float = 0.3):
    rng = np.random.default_rng(seed)
    r, out = base, []
    for t in range(len(stimulus)):
        lit = t >= latency and stimulus[t - latency] == 1
        target = base * (1 - constriction) if lit else base
        r += (up if target < r else down) * (target - r)
        out.append(r + rng.normal(0, 0.003))
    return out


def burst(ident: IrisIdentity, stimulus: list[int], seed: int, kind: str = "live", recorded_stimulus=None) -> list[np.ndarray]:
    """Return one image per stimulus frame.

    kind: live | static_photo | frozen | replay (live recording made against a different
    stimulus schedule) | screen (static photo shown on a screen: pixel-grid moire)
    """
    rng = np.random.default_rng(seed)
    n = len(stimulus)
    shared = dict(
        gain=rng.uniform(0.9, 1.1), blur=rng.uniform(0.7, 1.1), lid_top=rng.uniform(0.05, 0.12), lid_bot=rng.uniform(0.02, 0.06)
    )
    if kind == "live":
        ratios = pupil_trace(stimulus, seed=seed)
        return [render(ident, rng, pupil_ratio=ratios[i], **shared) for i in range(n)]
    if kind == "replay":
        rec = recorded_stimulus or [0] * n
        ratios = pupil_trace(rec, seed=seed)
        return [render(ident, rng, pupil_ratio=ratios[i], **shared) for i in range(n)]
    if kind == "frozen":
        f = render(ident, rng, pupil_ratio=0.42, **shared)
        return [f.copy() for _ in range(n)]
    if kind in ("static_photo", "screen"):
        ov = 22.0 if kind == "screen" else 0.0
        base_kw = dict(center_jitter=0, rot_deg=0.0, **shared)
        f = render(ident, np.random.default_rng(seed), pupil_ratio=0.42, noise=0.0, grid_overlay=ov, **base_kw)
        noise_rng = np.random.default_rng(seed + 1)
        return [np.clip(f.astype(np.float32) + noise_rng.normal(0, 3.0, f.shape), 0, 255).astype(np.uint8) for _ in range(n)]
    raise ValueError(kind)
