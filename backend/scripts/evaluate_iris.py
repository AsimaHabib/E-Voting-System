"""Measure iris matching error rates on a REAL dataset and suggest a threshold.

Dataset layout (e.g. exported from CASIA-Iris / IITD / UBIRIS, used under their licences):
    DATASET/<subject_id>/<any_image>.(jpg|png|bmp)      >= 2 images per subject

Run:   python -m scripts.evaluate_iris /path/to/DATASET
Prints genuine/impostor distance statistics, FRR at the configured threshold, FAR, EER and a
threshold table. IMPORTANT: webcam visible-light images behave very differently from NIR
dataset images; calibrate on data captured with your target devices before any real deployment.
"""
import itertools
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("SECRET_KEY", "x" * 40)
os.environ.setdefault("BIOMETRIC_ENCRYPTION_KEYS", "dummy-not-used")

import cv2  # noqa: E402
import numpy as np  # noqa: E402

from app.iris.encoding import encode  # noqa: E402
from app.iris.matching import hamming  # noqa: E402
from app.iris.segmentation import SegmentationError, segment  # noqa: E402


def main(root: str, threshold: float = 0.36) -> None:
    codes: dict[str, list] = {}
    total = rejected = 0
    for subj in sorted(os.listdir(root)):
        d = os.path.join(root, subj)
        if not os.path.isdir(d):
            continue
        for f in sorted(os.listdir(d)):
            img = cv2.imread(os.path.join(d, f), cv2.IMREAD_COLOR)
            if img is None:
                continue
            total += 1
            try:
                codes.setdefault(subj, []).append(encode(segment(img)))
            except SegmentationError:
                rejected += 1
    print(f"images: {total}, failed segmentation: {rejected} ({100 * rejected / max(total, 1):.1f}%)")
    gen, imp = [], []
    subs = [s for s in codes if len(codes[s]) >= 2]
    for s in subs:
        gen += [hamming(a, b) for a, b in itertools.combinations(codes[s], 2)]
    for s1, s2 in itertools.combinations(subs, 2):
        imp.append(hamming(codes[s1][0], codes[s2][0]))
    if not gen or not imp:
        sys.exit("Need >= 2 subjects with >= 2 usable images each")
    gen, imp = np.array(gen), np.array(imp)
    print(f"genuine  n={len(gen)} mean={gen.mean():.3f} std={gen.std():.3f}")
    print(f"impostor n={len(imp)} mean={imp.mean():.3f} std={imp.std():.3f}")
    print(f"{'thr':>5} {'FRR%':>7} {'FAR%':>8}")
    eer = (1, 0)
    for t in np.arange(0.20, 0.46, 0.02):
        frr, far = 100 * (gen > t).mean(), 100 * (imp <= t).mean()
        eer = min(eer, (abs(frr - far), t))
        print(f"{t:5.2f} {frr:7.2f} {far:8.3f}")
    print(f"configured threshold {threshold}: FRR={100 * (gen > threshold).mean():.2f}% FAR={100 * (imp <= threshold).mean():.3f}%")
    print(f"approximate EER threshold: {eer[1]:.2f}")


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    main(sys.argv[1])
