# SPDX-License-Identifier: GPL-3.0-only
# Copyright (C) 2026 ClockworkIdiot
"""matrix_range.py - does a look's colour matrix stay inside the range of the camera's colour stage?

The camera multiplies the look's matrix (nine numbers, 256 = 1.0) with its own colour matrix, evens the result out so that every row
adds up to 128, and hands the image processor twice those numbers. The processor's fields are signed 11 bits wide: from 1024 on they
wrap round and the colours break. worst() is the largest number that can come up, but for a few units of rounding (4 at most in the
tests); SPARE allows for them.

Written for this project from the stock routine at 0x7dde5145 (E-PL8 v1.1). MEASURED holds the matrices that an E-PL8 writes into its
photos (Olympus tag ImageProcessing 0x0200, halved), read from the project's own photos of 31 Dec 2026. The camera takes one of a few
fixed matrices, by the white balance. The lens changes a few numbers by 4 at most. ISO (100 to 25600) and picture mode change nothing.

MARGIN: one camera was measured, and not every lens. So each of the six numbers beside the diagonal may be off by MARGIN in either
direction, all at once, and the diagonal makes up for it (every row adds up to 128). 16 is four times the largest difference seen between lenses.
"""
from itertools import product

LIMIT = 1024
SPARE = 8            # for rounding
MARGIN = 16

MEASURED = (((174, -34, -12), (-40, 158, 10), (10, -102, 220)),     # Incandescent, 2000 to 3000 K
            ((185, -48, -9), (-32, 162, -2), (10, -70, 188)),       # 3500 K
            ((189, -52, -9), (-31, 164, -5), (9, -66, 185)),        # 4000 K
            ((194, -58, -8), (-28, 168, -12), (9, -60, 179)),       # 4600 and 5000 K
            ((200, -64, -8), (-26, 168, -14), (8, -56, 176)),       # Auto, Sunny, Underwater, WB Flash (Olympus 14-150 mm)
            ((200, -64, -8), (-26, 170, -16), (7, -52, 173)),       # Auto (Panasonic 14 mm)
            ((200, -64, -8), (-26, 170, -16), (8, -54, 174)),       # Auto (lens without electronics)
            ((206, -70, -8), (-25, 170, -17), (9, -52, 171)),       # Cloudy, 6000 K
            ((214, -78, -8), (-24, 176, -24), (8, -46, 166)),       # Shade, 7000 to 14000 K
            ((243, -112, -3), (-32, 154, 6), (11, -54, 171)))       # Fluorescent


def _rows(row, r):
    """The four extreme cases of one row: both numbers beside the diagonal moved by MARGIN, the diagonal following."""
    p, q = (v for i, v in enumerate(row) if i != r)
    for dp, dq in product((-MARGIN, MARGIN), repeat=2):
        side = [p + dp, q + dq]
        yield (*side[:r], 128 - sum(side), *side[r:])


CAMERA_MATRICES = tuple(m for camera in MEASURED for m in product(*(_rows(row, r) for r, row in enumerate(camera))))


def applied(look, camera):
    """The nine numbers the camera ends up with: look x camera, then the stock clean-up (some low bits cleared, the diagonal set last)."""
    (a, b, c), (d, e, f), (g, h, i) = (
        [sum(look[3 * row + k] * camera[k][col] for k in range(3)) >> 8 for col in range(3)] for row in range(3))
    b -= b & 1
    h -= h & 1
    if (d + f) & 1:
        d -= d & 1
        f -= f & 1
    return [128 - b - c, b, c, d, 128 - d - f, f, g, h, 128 - g - h]


def worst(look):
    return max(2 * abs(v) for camera in CAMERA_MATRICES for v in applied(look, camera))


def fits(look):
    return worst(look) < LIMIT - SPARE


LIGHTS = ("incandescent light", "warm light", "warm light", "neutral artificial light", "daylight", "daylight", "daylight", "cloudy weather", "shade", "fluorescent light")      # MEASURED, in words


def breaks(look):
    """None if the look fits. Otherwise where it goes wrong: (camera matrix, light in words, sure). sure: with a matrix as measured, daylight first;
    not sure: only with one that is off by MARGIN, as another camera or lens may have it"""
    if fits(look):
        return None
    over = [max(2 * abs(v) for v in applied(look, m)) for m in MEASURED]
    k = next((i for i, v in enumerate(over) if v >= LIMIT and LIGHTS[i] == "daylight"), max(range(len(over)), key=over.__getitem__))
    if over[k] >= LIMIT:
        return MEASURED[k], LIGHTS[k], True
    k = max(range(len(CAMERA_MATRICES)), key=lambda i: max(2 * abs(v) for v in applied(look, CAMERA_MATRICES[i])))
    return CAMERA_MATRICES[k], LIGHTS[k * len(MEASURED) // len(CAMERA_MATRICES)], False


def in_the_processor(look, camera):
    """the nine numbers as the image processor reads them: 11 bits with a sign, so a number that is too large comes back from the other end"""
    return [(2 * v + LIMIT) % (2 * LIMIT) - LIMIT for v in applied(look, camera)]
