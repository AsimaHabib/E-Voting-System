"""Masked fractional Hamming distance with circular shifts (rotation compensation)."""
import numpy as np

from .encoding import IrisCode

MIN_OVERLAP_FRACTION = 0.25  # fraction of all bits that must be comparable


def hamming(a: IrisCode, b: IrisCode, max_shift: int = 12) -> float:
    """Minimum masked fractional Hamming distance over +-max_shift column shifts.

    Returns 1.0 when too few bits are jointly usable to make a decision.
    """
    total = a.bits.size
    best = 1.0
    for s in range(-max_shift, max_shift + 1):
        bb = np.roll(b.bits, s, axis=-1)
        mb = np.roll(b.mask, s, axis=-1)
        inter = a.mask & mb
        n = int(inter.sum())
        if n < MIN_OVERLAP_FRACTION * total:
            continue
        d = int(((a.bits ^ bb) & inter).sum())
        best = min(best, d / n)
    return best


def best_distance(probe: IrisCode, template: list[IrisCode], max_shift: int = 12) -> float:
    return min(hamming(probe, t, max_shift) for t in template)
