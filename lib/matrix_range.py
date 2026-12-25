# SPDX-License-Identifier: GPL-3.0-only
# Copyright (C) 2026 ClockworkIdiot
"""matrix_range.py - does a look's colour matrix stay inside the range of the camera's colour stage?

The camera multiplies the look's matrix (nine numbers, 256 = 1.0) with its own colour matrix, evens the result out so that every row
adds up to 128, and hands the image processor twice those numbers. The processor's fields are signed 11 bits wide: from 1024 on they
wrap round and the colours break. worst() is the largest number that can come up; it has to stay below LIMIT.

Written for this project from the stock routine at 0x7dde5145 (E-PL8 v1.1). Only the numbers in CAMERA are not ours: they were measured on an E-M10 and
published by Meghnus (om10mi-mods, Apache-2.0).
"""
from itertools import product

LIMIT = 1024
MARGIN = 64          # how far a row of the camera's matrix may be off its sum of 128 (safety margin, both ways)

# Two lens cases: the six numbers beside the diagonal, row by row. The diagonal varies between the two ends given for each row.
CAMERA = (((-90, -5), (-28, -18), (10, -52)),
          ((-90, -5), (-27, -19), (9, -48)))
DIAGONAL = ((194, 225), (172, 175), (167, 172))


def _camera_matrices():
    for sides in CAMERA:
        ends = [(128 - sum(side) - MARGIN, 128 - sum(side), 128 - sum(side) + MARGIN) for side in sides]
        for diagonal in [*product(*ends), *product(*DIAGONAL)]:
            yield tuple((*side[:r], d, *side[r:]) for r, (side, d) in enumerate(zip(sides, diagonal)))


CAMERA_MATRICES = tuple(_camera_matrices())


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
    return worst(look) < LIMIT
