"""High-level iris operations used by the API: challenge creation, enrolment, verification."""
import secrets
from collections import Counter
from collections.abc import Iterable
from dataclasses import dataclass, field

import cv2
import numpy as np

from ..config import Settings
from . import liveness
from .encoding import IrisCode, encode
from .matching import best_distance, hamming
from .segmentation import Segmentation, SegmentationError, segment

MIN_USABLE_FRACTION = 0.40
MIN_SHARPNESS = 3.0

USER_MESSAGES = {
    "no_eye_detected": "We could not see your eye clearly. Hold the camera closer and keep your eye open inside the frame.",
    "eye_too_far": "Move your eye closer to the camera.",
    "eye_not_centered": "Centre your eye inside the frame.",
    "too_dark": "The image is too dark. Move to a brighter place.",
    "overexposed": "The image is overexposed. Reduce direct light.",
    "poor_quality": "Image quality was too low. Hold still, keep your eye wide open and try again.",
    "iris_boundary_unclear": "The iris could not be located. Remove glasses/reflections and try again.",
    "implausible_geometry": "The eye could not be measured reliably. Try again in even lighting.",
    "liveness_failed": "Liveness check failed. Look at the screen, keep your eye open and do not use photos or videos.",
    "no_match": "Iris did not match the enrolled record.",
    "inconsistent_capture": "The captures were inconsistent. Keep your eye steady and try again.",
    "duplicate_iris": "This iris is already registered to another account. Contact the election office.",
}


@dataclass
class FrameAnalysis:
    ok: bool  # usable for encoding
    code: IrisCode | None
    reason: str | None
    trace: liveness.FrameTrace
    work: np.ndarray | None = None


@dataclass
class Decision:
    ok: bool
    reason: str | None = None
    detail: dict = field(default_factory=dict)
    codes: list[IrisCode] = field(default_factory=list)


def new_stimulus(settings: Settings) -> list[int]:
    """Random dark -> bright -> dark schedule; onset and duration are unpredictable.

    The light-off edge is kept >= 5 frames before the end so re-dilation can be observed.
    """
    n = settings.challenge_frames
    onset = 3 + secrets.randbelow(8)  # 3..10
    duration = 3 + secrets.randbelow(min(6, n - 6 - onset - 2))  # 3..8, light-off <= n-6
    s = [0] * n
    for i in range(onset, min(n - 6, onset + duration)):
        s[i] = 1
    return s


def _thumb(bgr: np.ndarray) -> np.ndarray:
    red = bgr[:, :, 2] if bgr.ndim == 3 else bgr
    return cv2.resize(red, (64, 64), interpolation=cv2.INTER_AREA).astype(np.float32)


def analyze_frame(bgr: np.ndarray) -> FrameAnalysis:
    small = _thumb(bgr)
    try:
        seg: Segmentation = segment(bgr)
    except SegmentationError as e:
        return FrameAnalysis(False, None, e.code, liveness.FrameTrace(False, small=small))
    trace = liveness.FrameTrace(True, seg.ratio, seg.iris[2], small)
    code = encode(seg)
    if code.usable_fraction < MIN_USABLE_FRACTION or code.sharpness < MIN_SHARPNESS:
        return FrameAnalysis(False, None, "poor_quality", trace, seg.work)
    return FrameAnalysis(True, code, None, trace, seg.work)


def analyze_frames(frames: list[np.ndarray]) -> list[FrameAnalysis]:
    return [analyze_frame(f) for f in frames]


def _failure_reason(analyses: list[FrameAnalysis]) -> str:
    reasons = [a.reason for a in analyses if a.reason]
    return Counter(reasons).most_common(1)[0][0] if reasons else "poor_quality"


def _run_liveness(analyses: list[FrameAnalysis], stimulus: list[int], settings: Settings) -> liveness.LivenessResult:
    valid = [a for a in analyses if a.ok]
    best = max(valid, key=lambda a: a.code.quality) if valid else None
    return liveness.evaluate(
        [a.trace for a in analyses],
        stimulus,
        require_plr=settings.liveness_require_plr,
        min_constriction=settings.liveness_min_constriction,
        min_fit=settings.liveness_min_fit,
        best_gray=best.work if best else None,
    )


def enroll(frames: list[np.ndarray], stimulus: list[int], settings: Settings) -> Decision:
    analyses = analyze_frames(frames)
    valid = [a for a in analyses if a.ok]
    if len(valid) < settings.iris_min_valid_frames:
        return Decision(False, _failure_reason(analyses), {"valid_frames": len(valid)})
    live = _run_liveness(analyses, stimulus, settings)
    if not live.passed:
        return Decision(False, "liveness_failed", {"liveness": live.reasons, "metrics": live.metrics})

    ranked = sorted(valid, key=lambda a: a.code.quality, reverse=True)
    anchor = ranked[0].code
    chosen = [anchor]
    for a in ranked[1:]:
        if len(chosen) >= settings.iris_template_codes:
            break
        if hamming(anchor, a.code, settings.iris_max_shift) <= settings.iris_enroll_consistency:
            chosen.append(a.code)
    if len(chosen) < 3:
        return Decision(False, "inconsistent_capture", {"consistent_codes": len(chosen)})
    return Decision(True, None, {"valid_frames": len(valid), "metrics": live.metrics}, codes=chosen)


def verify(
    frames: list[np.ndarray], stimulus: list[int], template: list[IrisCode], settings: Settings
) -> Decision:
    analyses = analyze_frames(frames)
    valid = [a for a in analyses if a.ok]
    if len(valid) < settings.iris_min_valid_frames:
        return Decision(False, _failure_reason(analyses), {"valid_frames": len(valid)})
    live = _run_liveness(analyses, stimulus, settings)
    if not live.passed:
        return Decision(False, "liveness_failed", {"liveness": live.reasons, "metrics": live.metrics})
    best = sorted(valid, key=lambda a: a.code.quality, reverse=True)[:6]
    dists = [best_distance(a.code, template, settings.iris_max_shift) for a in best]
    score = float(np.median(dists))
    detail = {"hd_median": round(score, 4), "frames_used": len(best), "metrics": live.metrics}
    if score <= settings.iris_match_threshold:
        return Decision(True, None, detail)
    return Decision(False, "no_match", detail)


def find_duplicate(
    probe: list[IrisCode],
    others: Iterable[tuple[str, list[IrisCode]]],
    settings: Settings,
) -> str | None:
    """1:N check run at enrolment: is this iris already enrolled under another account?

    Linear scan - fine for thousands of voters; use an indexed/approximate search at national scale.
    """
    anchor = probe[0]
    for user_id, template in others:
        if best_distance(anchor, template, settings.iris_max_shift) <= settings.iris_dedup_threshold:
            return user_id
    return None
