"""Liveness / presentation-attack detection.

Primary signal: the pupillary light reflex (PLR). The server issues a random, single-use
light stimulus schedule (dark -> bright -> dark, random onset/duration). The browser shows that
schedule on screen while filming the eye. A live pupil constricts shortly after the bright
phase begins; a printed photo, a frozen image or a replayed recording does not react to a
schedule that did not exist when it was made.

Supporting checks: frame-to-frame variation (frozen/duplicated frames), geometric stability
(head/eye held steady) and a screen-replay (moire/pixel-grid) heuristic.

LIMITS (be honest in deployment): this reduces, it does not eliminate, spoofing. It is not an
ISO/IEC 30107-3 certified PAD, and it cannot stop attacks that inject synthetic frames directly
into the camera pipeline of a compromised device.
"""
from dataclasses import dataclass, field

import numpy as np


@dataclass
class FrameTrace:
    ok: bool
    ratio: float | None = None  # pupil radius / iris radius
    iris_radius: float | None = None
    small: np.ndarray | None = None  # 64x64 float gray thumbnail for temporal analysis


@dataclass
class LivenessResult:
    passed: bool
    reasons: list[str] = field(default_factory=list)
    metrics: dict = field(default_factory=dict)


def _interp_nan(x: np.ndarray) -> np.ndarray:
    idx = np.arange(len(x))
    good = ~np.isnan(x)
    return np.interp(idx, idx[good], x[good])


def _median3(x: np.ndarray) -> np.ndarray:
    p = np.pad(x, 1, mode="edge")
    return np.median(np.stack([p[:-2], p[1:-1], p[2:]]), axis=0)


def expected_response(stimulus: np.ndarray, latency: int, up: float = 0.6, down: float = 0.3) -> np.ndarray:
    """Idealised constriction level (0..1) for a light schedule: delayed, fast attack, slower release."""
    h, out = 0.0, []
    for t in range(len(stimulus)):
        lit = t >= latency and stimulus[t - latency] == 1
        target = 1.0 if lit else 0.0
        h += (up if target > h else down) * (target - h)
        out.append(h)
    return np.array(out)


def moire_peak_ratio(gray: np.ndarray) -> float:
    """Strength of the strongest narrow high-frequency spectral peak (screen pixel grid)."""
    h, w = gray.shape
    s = min(h, w, 128)
    y0, x0 = (h - s) // 2, (w - s) // 2
    patch = gray[y0 : y0 + s, x0 : x0 + s].astype(np.float32)
    patch = patch - patch.mean()
    patch *= np.outer(np.hanning(s), np.hanning(s))
    mag = np.abs(np.fft.fftshift(np.fft.fft2(patch)))
    yy, xx = np.indices(mag.shape)
    rad = np.hypot(yy - s / 2, xx - s / 2) / s
    band = mag[(rad >= 0.25) & (rad <= 0.5)]
    if band.size == 0:
        return 0.0
    return float(band.max() / (np.median(band) + 1e-6))


def evaluate(
    traces: list[FrameTrace],
    stimulus: list[int],
    *,
    require_plr: bool,
    min_constriction: float,
    min_fit: float = 0.85,
    best_gray: np.ndarray | None = None,
) -> LivenessResult:
    n = len(traces)
    res = LivenessResult(passed=True)
    m = res.metrics

    def fail(reason: str):
        res.passed = False
        res.reasons.append(reason)

    if n != len(stimulus):
        fail("frame_count_mismatch")
        return res

    # 1. frozen / duplicated frames -------------------------------------------------
    smalls = [t.small for t in traces if t.small is not None]
    if len(smalls) >= 2:
        diffs = np.array([np.abs(a - b).mean() for a, b in zip(smalls[:-1], smalls[1:])])
        m["identical_frame_fraction"] = float((diffs < 0.05).mean())
        if m["identical_frame_fraction"] > 0.3:
            fail("static_input")

    # 2. geometric stability ----------------------------------------------------------
    radii = np.array([t.iris_radius for t in traces if t.ok and t.iris_radius], dtype=float)
    if len(radii) >= 3:
        m["iris_radius_cv"] = float(radii.std() / radii.mean())
        if m["iris_radius_cv"] > 0.07:
            fail("unstable_capture")

    # 3. screen replay heuristic -------------------------------------------------------
    if best_gray is not None:
        m["moire_peak_ratio"] = moire_peak_ratio(best_gray)
        if m["moire_peak_ratio"] > 40:
            fail("screen_replay_suspected")

    # 4. pupillary light reflex ----------------------------------------------------------
    s = np.array(stimulus, dtype=int)
    ratios = np.array([t.ratio if (t.ok and t.ratio is not None) else np.nan for t in traces], dtype=float)
    valid_frac = float(np.mean(~np.isnan(ratios)))
    m["valid_pupil_fraction"] = valid_frac
    if require_plr:
        if s.sum() == 0 or valid_frac < 0.7:
            fail("plr_not_measurable")
            return res
        onset = int(np.argmax(s == 1))
        after = np.where(s[onset:] == 0)[0]
        off = onset + int(after[0]) if len(after) else n
        r = _median3(_interp_nan(ratios))
        base = r[: max(onset, 0)]
        if len(base) < 3:
            fail("plr_not_measurable")
            return res
        base_med = float(np.median(base))
        noise = float(1.4826 * np.median(np.abs(base - base_med)))
        window = r[onset + 1 : min(n, off + 3)]
        if len(window) < 2:
            fail("plr_not_measurable")
            return res
        drop = base_med - float(window.min())
        constriction = drop / base_med
        z = drop / max(noise, 0.01 * base_med)
        m.update(plr_baseline=base_med, plr_constriction=constriction, plr_z=z, plr_onset=onset, plr_off=off)
        if constriction < min_constriction or z < 3.0:
            fail("no_pupil_response")
        else:
            # Timing must be tied to THIS schedule (defeats replayed recordings): the whole pupil
            # curve must correlate with the expected response to the issued light pattern, for some
            # physiologically plausible latency (1..4 frames).
            fit, lat = 0.0, -1
            for L in range(1, 5):
                h = expected_response(s, L)
                if h.std() < 1e-6 or r.std() < 1e-9:
                    continue
                c = -float(np.corrcoef(h, r)[0, 1])
                if c > fit:
                    fit, lat = c, L
            m["plr_fit"], m["plr_latency_frames"] = fit, lat
            if fit < min_fit:
                fail("response_not_aligned")
    res.passed = not res.reasons
    return res
