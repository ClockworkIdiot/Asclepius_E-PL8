#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
# Copyright (C) 2026 ClockworkIdiot
"""v29c = v29b with stepped strength at a fixed threshold, plus a warm-chroma test on combiner 12 (doc 113).

v29b camera result (2026-12-11 15:10): colour stills now get the highlights-only glow (mean brightness unchanged, bright
bands +10 at X-Heavy, mid-tones within 2), but the four levels were uneven because each only moved the threshold
(Light almost invisible). v29c:
- Fixed threshold T = 165 on both combiners; gain per level Light x0.4, Medium x0.65, Heavy x0.9, X-Heavy x1.2
  (410 / 666 / 922 / 1229 of 1024).
- Warm-chroma test, combiner 12 (port A = blur, blend control, colour stills): the blur's red chroma above a threshold is
  added to the sharp picture's Cr: Cr = sharp_Cr + gc * max(blur_Cr - 16, 0), with (60) A Cr pre-offset -128 - 16,
  (84) A Cr min 0, (72) A Cr gain gc = 0.75 x the Y gain (307 / 500 / 692 / 922). Only strongly red/orange areas bleed
  (warm lights, red objects); white lights stay white (no op mixes Y into Cr, doc 104). Cb untouched.
- Combiner 11 (Monotone stills) as v29b with the new T / gains; its chroma is the sharp picture's.
Row words: 0-3 v28c blend (unused since v29b), 4 combiner-11 B pre-offset, 5 Y gain, 6 combiner-12 A pre (Y | Cb -128),
7 combiner-12 A Cr gain. Row 0 neutral (gains 0).
"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import gen_caves_v27e as V   # noqa: E402
import gen_caves_v28a as W   # noqa: E402
import gen_caves_v28b as Bm  # noqa: E402
import gen_caves_v29a as P   # noqa: E402

T = 165
GAINS = (410, 666, 922, 1229)
TC = 16
CGAINS = tuple(round(g * 0.75) for g in GAINS)


def rows():
    out = []
    for i, r in enumerate(P._blend_rows()):
        if i == 0:
            out.append(tuple(r) + (0, 0, 0xff800000, 0))
        else:
            out.append(tuple(r) + ((-T) & 0xffff, GAINS[i - 1], 0xff800000 | ((-T) & 0xffff), CGAINS[i - 1]))
    return out


def hal_code(va0, hlevel_va, hrows):
    Asm, D2, D3 = V.Asm, V.D2, V.D3
    a = Asm(va0)
    a.L("HALC")
    a.e(0x82)
    a.e(0xf8, 0x03, 0x30)
    a.e(0xfa, 0xc8, 0x00, 0x01); a.br(0xc4, "hc_go")
    a.e(0x88); a.jmp(V.G_RANGE)
    a.L("hc_go")
    a.call(hlevel_va, D2, 8)
    a.e(0xf8, 0xc0, 0x05)
    a.imm(0xdc, hrows); a.e(0xf1, 0x60)
    a.e(0xf1, 0xd3)
    a.e(0xf8, 0x03, 0x08); a.e(0x26, 0xa8, 0x17); a.e(0xf1, 0x62)
    a.e(0x98); a.call(V.COMB_INIT, D2 | D3, 8)
    a.imm(0xcc, 0x002a0000); a.e(0xf8, 0x12, 0x40); a.e(0xf8, 0x12, 0x6c)
    a.e(0xf1, 0xec)
    a.e(0xaa, 12); a.br(0xc8, "hc_12")
    # ---- combiner 11 (A sharp, B blur) ----
    a.imm(0xcc, P.ADD_CTRL); a.e(0xf8, 0x12, 0x04)
    a.imm(0xcc, 0x04000400); a.e(0xf8, 0x12, 0x44)
    a.imm(0xcc, 1024); a.e(0xf8, 0x12, 0x48)
    a.e(0xf8, 0x00, 0x10); a.e(0xf8, 0x12, 0x64)
    a.imm(0xcc, 0xff800000); a.e(0xf8, 0x12, 0x7c)
    a.e(0xf8, 0x00, 0x14); a.e(0xf8, 0x12, 0x70)
    a.e(0x00); a.e(0xf8, 0x12, 0x74)
    a.e(0xdf, 0xf0, 0x14)
    # ---- combiner 12 (A blur, B sharp): Y threshold glow + warm chroma ----
    a.L("hc_12")
    a.imm(0xcc, W.COMB_SF_CTRL); a.e(0xf8, 0x12, 0x04)        # (4)  blend
    a.e(0xf8, 0x00, 0x18); a.e(0xf8, 0x12, 0x38)              # (56) A pre: Y -T, Cb -128
    a.imm(0xcc, (-128 - TC) & 0xffffffff); a.e(0xf8, 0x12, 0x3c)   # (60) A Cr pre: -128 - Tc
    a.imm(0xcc, 0xff800000); a.e(0xf8, 0x12, 0x50)            # (80) A min: Y 0, Cb -128
    a.e(0x00); a.e(0xf8, 0x12, 0x54)                          # (84) A Cr min 0
    a.e(0xf8, 0x00, 0x14); a.e(0xf8, 0x12, 0x44)              # (68) A: Y gain, Cb 0
    a.e(0xf8, 0x00, 0x1c); a.e(0xf8, 0x12, 0x48)              # (72) A: Cr gain
    a.imm(0xcc, 0x04000400); a.e(0xf8, 0x12, 0x70)            # (112) B: Y 1024, Cb 1024
    a.imm(0xcc, 1024); a.e(0xf8, 0x12, 0x74)                  # (116) B: Cr 1024
    a.e(0xdf, 0xf0, 0x14)
    a.align()
    return a.done(), {"HALC": va0}


W.hal_rows = rows
Bm.HAL_CODE = hal_code

if __name__ == "__main__":
    Bm.main("caves_epl8_v29c.json", "v29c-probe")
