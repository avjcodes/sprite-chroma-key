"""Chroma-key a sprite sheet whose background color drifts between frames.

Fixed-color keys assume the background is the color you asked for. Video
generation models rarely keep it. A bright magenta start frame can come back
as noisy crimson with a pink rim glow on the subject, and a fixed hue range
then misses background pixels and leaves fringe on the edges.

This tool measures the actual background per frame instead. For each cell in
the sheet it samples a ring around the border, computes the dominant
background hue, removes pixels near that hue at high saturation, desaturates
surviving rim glow (spill), then erodes the alpha edge.

Works for green and magenta screens, or any strongly colored background.

Usage:
    python key_sheet.py in_sheet.png out_sheet.png --frame-size 1264x720

Omit --frame-size to treat the whole image as a single frame.
"""
import argparse
import sys

import numpy as np
from PIL import Image

Image.MAX_IMAGE_PIXELS = None


def rgb_to_hsv_arrays(a):
    """Vectorized RGB (0..1 float array) to hue (degrees), sat, value."""
    mx = a.max(2)
    mn = a.min(2)
    d = mx - mn + 1e-9
    h = np.zeros_like(mx)
    r, g, b = a[..., 0], a[..., 1], a[..., 2]
    m = mx == r
    h[m] = (60 * ((g - b) / d) % 360)[m]
    m = mx == g
    h[m] = (60 * ((b - r) / d) + 120)[m]
    m = mx == b
    h[m] = (60 * ((r - g) / d) + 240)[m]
    return h, d / (mx + 1e-9), mx


def key_frame(frame, cfg):
    """Key one frame. Returns (RGBA image, measured bg hue or None).

    Returns the frame unchanged (hue None) when the border ring has too few
    saturated pixels to measure a background, which usually means an empty
    cell or a frame that was never on a colored screen.
    """
    a = np.asarray(frame.convert("RGB")).astype(np.float32) / 255.0
    h, s, v = rgb_to_hsv_arrays(a)

    bp = cfg.border
    ring_h = np.concatenate([h[:bp].ravel(), h[-bp:].ravel(),
                             h[:, :bp].ravel(), h[:, -bp:].ravel()])
    ring_s = np.concatenate([s[:bp].ravel(), s[-bp:].ravel(),
                             s[:, :bp].ravel(), s[:, -bp:].ravel()])
    # circular-safe hue mean of the saturated ring pixels
    sat_ring = ring_h[ring_s > 0.3]
    if sat_ring.size < cfg.min_ring_pixels:
        return frame.convert("RGBA"), None
    rad = np.deg2rad(sat_ring)
    bg_hue = np.rad2deg(np.arctan2(np.sin(rad).mean(), np.cos(rad).mean())) % 360

    hue_dist = np.minimum(np.abs(h - bg_hue), 360 - np.abs(h - bg_hue))
    kill = ((hue_dist < cfg.kill_hue_dist) & (s > cfg.kill_sat)) | \
           ((hue_dist < cfg.kill_hue_tight) & (s > cfg.kill_sat_tight))
    alpha = np.where(kill, 0.0, 1.0)

    # despill: pull leftover rim-glow pixels toward their luminance
    spill = (~kill) & (hue_dist < cfg.spill_hue_dist) & (s > cfg.spill_sat)
    lum = 0.299 * a[..., 0] + 0.587 * a[..., 1] + 0.114 * a[..., 2]
    out = a.copy()
    for c in range(3):
        out[..., c] = np.where(
            spill,
            lum * cfg.spill_strength + out[..., c] * (1 - cfg.spill_strength),
            out[..., c])

    for _ in range(cfg.erode):
        nb = alpha.copy()
        nb[1:, :] = np.minimum(nb[1:, :], alpha[:-1, :])
        nb[:-1, :] = np.minimum(nb[:-1, :], alpha[1:, :])
        nb[:, 1:] = np.minimum(nb[:, 1:], alpha[:, :-1])
        nb[:, :-1] = np.minimum(nb[:, :-1], alpha[:, 1:])
        alpha = nb

    rgba = np.dstack([out, alpha])
    return Image.fromarray((rgba * 255).astype(np.uint8), "RGBA"), bg_hue


def parse_frame_size(text):
    try:
        w, h = text.lower().split("x")
        return int(w), int(h)
    except ValueError:
        raise argparse.ArgumentTypeError(
            "frame size must look like 1264x720") from None


def build_parser():
    p = argparse.ArgumentParser(
        description="Chroma-key a sprite sheet, measuring the background "
                    "color per frame instead of assuming it.")
    p.add_argument("in_path", help="input sheet (PNG or anything PIL reads)")
    p.add_argument("out_path", help="output RGBA PNG")
    p.add_argument("--frame-size", type=parse_frame_size, default=None,
                   metavar="WxH",
                   help="cell size of the sheet grid, e.g. 1264x720. "
                        "Default: whole image is one frame.")
    p.add_argument("--border", type=int, default=30,
                   help="thickness in px of the ring used to sample the "
                        "background (default 30)")
    p.add_argument("--erode", type=int, default=2,
                   help="pixels of alpha erosion at the edge (default 2)")
    p.add_argument("--kill-hue-dist", type=float, default=14,
                   help="degrees from the measured bg hue that get removed "
                        "at high saturation (default 14)")
    p.add_argument("--kill-sat", type=float, default=0.45,
                   help="saturation above which near-hue pixels are removed "
                        "(default 0.45)")
    p.add_argument("--kill-hue-tight", type=float, default=8,
                   help="tighter hue window that keys at lower saturation, "
                        "for background noise (default 8)")
    p.add_argument("--kill-sat-tight", type=float, default=0.30,
                   help="saturation floor for the tight hue window "
                        "(default 0.30)")
    p.add_argument("--spill-hue-dist", type=float, default=25,
                   help="hue window for rim-glow despill (default 25)")
    p.add_argument("--spill-sat", type=float, default=0.12,
                   help="saturation floor for despill (default 0.12)")
    p.add_argument("--spill-strength", type=float, default=0.85,
                   help="0..1, how far spill pixels are pulled toward "
                        "luminance (default 0.85)")
    p.add_argument("--min-ring-pixels", type=int, default=100,
                   help="minimum saturated ring pixels needed to trust the "
                        "measurement; below this the frame is left alone "
                        "(default 100)")
    return p


def main(argv=None):
    cfg = build_parser().parse_args(argv)
    sheet = Image.open(cfg.in_path)
    fw, fh = cfg.frame_size or (sheet.width, sheet.height)
    cols, rows = sheet.width // fw, sheet.height // fh
    if cols == 0 or rows == 0:
        sys.exit("frame size %dx%d is larger than the image (%dx%d)"
                 % (fw, fh, sheet.width, sheet.height))

    out_sheet = Image.new("RGBA", sheet.size, (0, 0, 0, 0))
    keyed = 0
    for r in range(rows):
        for c in range(cols):
            box = (c * fw, r * fh, (c + 1) * fw, (r + 1) * fh)
            res, bg_hue = key_frame(sheet.crop(box), cfg)
            out_sheet.paste(res, box)
            if bg_hue is not None:
                keyed += 1
    out_sheet.save(cfg.out_path)
    print("keyed %d/%d cells -> %s" % (keyed, cols * rows, cfg.out_path))


if __name__ == "__main__":
    main()
