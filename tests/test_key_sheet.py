"""Tests using synthetic sheets so no fixture images are needed.

Run with:  python -m pytest        (or)  python tests/test_key_sheet.py
"""
import os
import sys

import numpy as np
from PIL import Image

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from key_sheet import build_parser, key_frame  # noqa: E402


def make_frame(bg_rgb, size=96, subject=32):
    """A solid colored background with a neutral gray square in the middle."""
    a = np.zeros((size, size, 3), dtype=np.uint8)
    a[:, :] = bg_rgb
    lo, hi = (size - subject) // 2, (size + subject) // 2
    a[lo:hi, lo:hi] = (120, 120, 120)
    return Image.fromarray(a, "RGB")


def cfg(**over):
    args = ["in.png", "out.png", "--border", "8"]
    ns = build_parser().parse_args(args)
    for k, v in over.items():
        setattr(ns, k, v)
    return ns


def test_green_background_removed():
    frame = make_frame((0, 255, 0))
    out, hue = key_frame(frame, cfg())
    assert hue is not None and abs(hue - 120) < 5
    alpha = np.asarray(out)[..., 3]
    assert alpha[0, 0] == 0            # corner keyed out
    assert alpha[48, 48] == 255        # subject kept


def test_drifted_magenta_background_removed():
    # magenta that drifted toward crimson, the case fixed keys miss
    frame = make_frame((190, 25, 80))
    out, hue = key_frame(frame, cfg())
    assert hue is not None
    alpha = np.asarray(out)[..., 3]
    assert alpha[0, 0] == 0
    assert alpha[48, 48] == 255


def test_uncolored_frame_left_alone():
    frame = make_frame((40, 40, 40))   # gray bg: nothing to measure
    out, hue = key_frame(frame, cfg())
    assert hue is None
    assert np.asarray(out)[..., 3].min() == 255


if __name__ == "__main__":
    test_green_background_removed()
    test_drifted_magenta_background_removed()
    test_uncolored_frame_left_alone()
    print("all tests passed")
