#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
# Copyright (C) 2026 ClockworkIdiot
"""v29a = v28c + a PROBE of highlights-only (thresholded, additive) Pseudo-Halation (doc 113).

v28c mixes the Soft Focus blur into the whole picture (softens it slightly, glows every bright area). v29a tries what real
halation does: only the brightest areas glow, the picture stays sharp. On combiner 11 (stage 1026: port A sharp, port B
blur) it sets the camera-proven grain combiner arrangement instead of the blend:
    Y  = sharp + gain * max(blur - T, 0)        Cb = sharp, Cr = sharp      (glow is neutral, no tint)
    control 0x00022011, (68) 0x04000400, (72) 1024, (100) B pre-offset -T (low half), (124) min 0 on Y / -128 chroma,
    (112) gain on Y, (116) 0.
Combiner 12 (the other Soft Focus stage set; which one full stills use is part of what this probe finds out) keeps the
v28c blend rows, so a v28c-looking glow means stills went through combiner 12.

Probe levels (the Halation row's values are reused to try thresholds; gain 1024 = x1.0):
    Light T = 232, Medium T = 208, Heavy T = 184, X-Heavy T = 160      (if the data are 8-bit, 0..255)
Expected if the clamp works as assumed: only lamps / glints / very bright edges glow, more of them from Light to X-Heavy,
mid-tones and shadows unchanged and sharp. If pictures go darker overall, the min clamp does not apply to port B (stop).
If nearly everything glows hard, the data are 10-bit (thresholds 4x too low).
Rows are 32 bytes: v28c's 4 blend words + pre-offset word + gain word + 2 spare. Row 0 (level 0 at combine time) is
neutral in both arrangements (blend sharp 1024 / gain 0).
"""
import os, struct, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import gen_caves_v27e as V   # noqa: E402
import gen_caves_v28a as W   # noqa: E402
import gen_caves_v28b as Bm  # noqa: E402

W.HW = Bm.HW = (967, 916, 860, 700)          # v28c blend weights (combiner 12 path)
THRESH = (232, 208, 184, 160)
GAIN = 1024
ADD_CTRL = 0x00022011                         # the grain arrangement (stock combiner 29's operation): Y = A + B, Cb = A, Cr = A

_blend_rows = W.hal_rows


def rows():
    out = []
    for i, r in enumerate(_blend_rows()):
        pre, g = (0, 0) if i == 0 else ((-THRESH[i - 1]) & 0xffff, GAIN)
        out.append(tuple(r) + (pre, g, 0, 0))
    return out


def hal_code_probe(va0, hlevel_va, hrows):
    Asm, D2, D3 = V.Asm, V.D2, V.D3
    a = Asm(va0)
    a.L("HALC")
    a.e(0x82)                                     # mov d0,d2   (id 11 / 12)
    a.e(0xf8, 0x03, 0x30)                         # mov (48,a3),d0   (mode word)
    a.e(0xfa, 0xc8, 0x00, 0x01); a.br(0xc4, "hc_go")  # mode word < 256 -> ours (bcs)
    a.e(0x88); a.jmp(V.G_RANGE)                   # art filters (real Soft Focus): mov d2,d0 ; stock
    a.L("hc_go")
    a.call(hlevel_va, D2, 8)                      # level 0..4
    a.e(0xf8, 0xc0, 0x05)                         # asl 5,d0   (32-byte rows)
    a.imm(0xdc, hrows); a.e(0xf1, 0x60)
    a.e(0xf1, 0xd3)                               # mov a0,d3   (row)
    a.e(0xf8, 0x03, 0x08); a.e(0x26, 0xa8, 0x17); a.e(0xf1, 0x62)   # a2 = ctx->(8) + 6056
    a.e(0x98); a.call(V.COMB_INIT, D2 | D3, 8)
    a.imm(0xcc, 0x002a0000); a.e(0xf8, 0x12, 0x40); a.e(0xf8, 0x12, 0x6c)   # (64), (108) as stock
    a.e(0xf1, 0xec)                               # mov d3,a0   (row)
    a.e(0xaa, 12); a.br(0xc8, "hc_12")            # combiner 12 -> v28c blend
    # ---- combiner 11: Y = sharp + gain * max(blur - T, 0); chroma = sharp ----
    a.imm(0xcc, ADD_CTRL); a.e(0xf8, 0x12, 0x04)              # (4)
    a.imm(0xcc, 0x04000400); a.e(0xf8, 0x12, 0x44)            # (68)  A: Y 1024, Cb 1024
    a.imm(0xcc, 1024); a.e(0xf8, 0x12, 0x48)                  # (72)  A: Cr 1024
    a.e(0xf8, 0x00, 0x10); a.e(0xf8, 0x12, 0x64)              # (100) B: Y pre-offset -T
    a.imm(0xcc, 0xff800000); a.e(0xf8, 0x12, 0x7c)            # (124) B: Y min 0, chroma min -128
    a.e(0xf8, 0x00, 0x14); a.e(0xf8, 0x12, 0x70)              # (112) B: Y gain, Cb 0
    a.e(0x00); a.e(0xf8, 0x12, 0x74)                          # (116) B: Cr 0
    a.e(0xdf, 0xf0, 0x14)
    # ---- combiner 12: v28c blend (A blur, B sharp) ----
    a.L("hc_12")
    a.imm(0xcc, W.COMB_SF_CTRL); a.e(0xf8, 0x12, 0x04)
    a.e(0xf8, 0x00, 0x08); a.e(0xf8, 0x12, 0x44)
    a.e(0xf8, 0x00, 0x0c); a.e(0xf8, 0x12, 0x48)
    a.e(0x70); a.e(0xf8, 0x12, 0x70)
    a.e(0xf8, 0x00, 0x04); a.e(0xf8, 0x12, 0x74)
    a.e(0xdf, 0xf0, 0x14)
    a.align()
    return a.done(), {"HALC": va0}


W.hal_rows = rows
Bm.HAL_CODE = hal_code_probe

if __name__ == "__main__":
    Bm.main("caves_epl8_v29a.json", "v29a-probe")
