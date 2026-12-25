#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
# Copyright (C) 2026 ClockworkIdiot
"""v29d = release candidate for Pseudo-Halation (doc 113): v29c with gains Light x0.3, Medium x0.5, Heavy x0.75,
X-Heavy x1.1 (307 / 512 / 768 / 1126 of 1024; user 2026-12-11 15:34-15:35) and the warm-chroma test removed (Cr gain 0:
camera showed no warmth, only a ~1-level Cr drop). Data only: same code as v29c (combiner-12 Cr fields still written,
with gain 0 the blur's chroma contributes nothing). Threshold 165.
"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import gen_caves_v29c as C   # noqa: E402

C.GAINS = (307, 512, 768, 1126)
C.CGAINS = (0, 0, 0, 0)

if __name__ == "__main__":
    C.Bm.main("caves_epl8_v29d.json", "v29d-rc")
