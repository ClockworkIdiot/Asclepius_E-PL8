#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
# Copyright (C) 2026 ClockworkIdiot
"""v28a = v27e + HALATION test build (doc 104; build-time level per picture mode, no menu row yet).

Route (the E-M5 II Caduceus port's camera-tested bloom / red halation, mapped to the E-PL8 here and in doc 104):
- A still of a picture mode with a halation level is promoted into the art pipeline exactly like a grain still (GA), and
  its job flag word (job+16) gets bit 0x80, the Soft Focus art filter's own flag (art dispatch key 1, 0x7ddbf3f6). The
  stock thumbnail guard (0x7ddbf47c) still clears it on small jobs. With 0x80 set, the composable work-list section
  (0x7ddc2cc6) queues the stock Soft Focus stages (0x7ddc7026 / 0x7ddc7096 / 0x7ddc720d, or 0x7ddc727e / 0x7ddc73f5),
  which make the blurred copy and a blend request with REQ+576 = 1026 (kind 3); the selector's stage table
  (0x7df45a6c, key - 259) maps 1026 -> combiner 11 and 1027 -> combiner 12. Nothing in that path reads the picture-mode
  word, so the blur runs unchanged for a plain picture mode (the E-M5 II port relies on the same for Color Creator).
- Combiner setup (site G, hook GG): for ids 11 / 12 on a plain picture mode (ctx+48 < 256) with a halation level, our
  block HALC writes the stock Soft Focus control words (0x0eee2001; 0x002a0000 at +64 / +108, exactly as stock combiner
  11 / 12 at 0x7dddc83a / 0x7dddc87b) and OUR weights instead of stock 600 / 424: Y sharp w, blur 1024 - w; chroma
  weighted towards the blur with the E-M5 II port's red tint (Cb x 0.5, Cr x 3.5, capped at 1024): B_c = min(k_c * b / 8,
  1024), A_c = 1024 - B_c. Combiner 11 = port A sharp, port B blur; combiner 12 = the ports swapped (as stock: 600/424
  on 11, 424/600 on 12). The real Soft Focus art filter (mode word >= 256) is untouched.
- Grain and halation compose: a halation-only still also takes the grain pass, but with gain 0 (new combiner id 0x70:
  Y = A + 0, Cb = A, Cr = A = the picture unchanged), so the grain hooks C, D, E stay exactly as released (they route
  every promoted job to the Grainy Film branch). The grain selector GF now returns 0x70 when the grain level is 0
  (released v27e: 0x71 = Light). Cost: the grain pass time on halation-only stills.
- Pool (GH): a picture mode with grain OR halation gets pool 1, as before for grain.
- If the level reads 0 when the still is combined (mode changed while it was processing; review v28a #1), HALC uses a
  neutral row (sharp 1024, blur 0), not the stock Soft Focus weights.
- HLEVEL(d0 = job mode word) -> 0..4: the same rule as the grain LEVEL (current mode only; GUI value = 28 + slot for a
  look, else RAW2GUI[raw]), reading the build-time table HTAB (48 bytes, one per GUI picture-mode value). v28b replaces
  HTAB with a per-mode store block and the Halation row.

Test levels (the look set of the time; by GUI value): Vivid Heavy, slot 2 (B&W) Medium, slot 7 Medium, slot 13
X-Heavy, slot 15 Light. Weights w (of 1024): Light 942, Medium 870, Heavy 790, X-Heavy 700 (E-M5 II
strengths 1..5 = 942 .. 666).

Everything else is v27e unchanged (LUI keeps its v27e bytes; the halation code and tables are appended after them).
"""
import json, os, struct, sys

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(HERE, "tools"))
import gen_caves_v27e as V   # noqa: E402  (Asm, ui_code, stock_p0, string_sha and every v27e constant)

B, OFF, LIMIT = V.B, V.OFF, V.LIMIT
Asm, D2, D3, A2, A3 = V.Asm, V.D2, V.D3, V.A2, V.A3

GAIN = (0, 256, 384, 512, 768)    # id 0x70 = gain 0 (halation-only stills), 0x71..0x74 as released
HW = (942, 870, 790, 700)         # halation sharp weight w per level 1..4 (blur b = 1024 - w)
TINT = (4, 28)                    # E-M5 II port red halation (Cb, Cr) factors in eighths
COMB_SF_CTRL = 0x0eee2001         # stock combiner 11 / 12 control word (0x7dddc848 / 0x7dddc889)
SF_IDS = (11, 12)                 # stock Soft Focus blend combiners (stage keys 1026 / 1027)
# Build-time test table: GUI picture-mode value -> level 1..4 (Vivid 0; looks 28 + slot)
TEST_HLEVELS = {0: 3, 28 + 2: 2, 28 + 7: 2, 28 + 13: 4, 28 + 15: 1}


def hal_rows():
    """Row 0 = neutral (sharp 1024 on every channel, blur 0: a plain-mode still whose level reads 0 by the time it is
    combined, e.g. the mode was changed while it was processing, keeps its picture instead of getting stock Soft Focus);
    rows 1..4 per level: sharp_YC (A: Y w | Cb A_Cb << 16), sharp_Cr (A_Cr), blur_YC (B: Y b | B_Cb << 16), blur_Cr."""
    rows = [(1024 | 1024 << 16, 1024, 0, 0)]
    for w in HW:
        b = 1024 - w
        bcb = min(TINT[0] * b >> 3, 1024)
        bcr = min(TINT[1] * b >> 3, 1024)
        rows.append((w | (1024 - bcb) << 16, 1024 - bcr, b | bcb << 16, bcr))
    return rows


def hal_code(va0, raw2gui, htab, hrows):
    """HLEVEL (call HLEVEL,[d2],8; d0 = mode word -> 0..4) and HALC (combiner 11 / 12 setup, jmp from GG)."""
    a = Asm(va0)
    def get(idv):
        a.imm(0xcc, idv); a.e(0x90, 0x00); a.e(0x04)
        a.call(V.GETTER, D2 | D3, 12)
    # ---- HLEVEL: the grain LEVEL's rule, table HTAB ----
    a.L("HLEVEL")
    a.e(0x82)                                     # mov d0,d2   (job mode word)
    get(V.ID_MODE); a.e(0xa8); a.br(0xc9, "hl_z") # cmp d2,d0 ; bne zero   (not the current mode)
    get(V.ID_SLOT)
    a.e(0x28, 0xff); a.e(0xa0, 17); a.br(0xc5, "hl_raw")   # add -1 ; cmp 17 ; bhi -> stock mode
    a.e(0x28, 29); a.br(0xca, "hl_idx")           # add 29,d0 -> 28 + slot ; bra
    a.L("hl_raw")
    a.e(0xaa, 0x05); a.br(0xc5, "hl_z")           # cmp 5,d2 ; bhi zero
    a.imm(0xdc, raw2gui); a.e(0x88); a.e(0xf1, 0x60); a.e(0xf0, 0x40)   # mov RAW2GUI,a0 ; mov d2,d0 ; add d0,a0 ; movbu (a0),d0
    a.e(0xa0, V.NIDX - 1); a.br(0xc5, "hl_z")     # cmp 47,d0 ; bhi zero
    a.L("hl_idx")
    a.imm(0xdc, htab); a.e(0xf1, 0x60); a.e(0xf0, 0x40)   # mov HTAB,a0 ; add d0,a0 ; movbu (a0),d0
    a.e(0xa0, len(HW)); a.br(0xc5, "hl_z")        # cmp 4,d0 ; bhi zero
    a.e(0xdf, 0x80, 0x08)                         # ret [d2],8
    a.L("hl_z"); a.e(0x00); a.e(0xdf, 0x80, 0x08) # clr d0 ; ret [d2],8
    # ---- HALC: d0 = combiner id 11 or 12 (byte, extended), a3 = ctx, d3 = 1024; frame [d2,d3,a2,a3],20 ----
    a.L("HALC")
    a.e(0x82)                                     # mov d0,d2   (id)
    a.e(0xf8, 0x03, 0x30)                         # mov (48,a3),d0   (ctx mode word)
    a.e(0xfa, 0xc8, 0x00, 0x01); a.br(0xc6, "hc_s")      # cmp 256,d0 ; bcc stock   (art filters, incl. Soft Focus)
    a.calll("HLEVEL", D2, 8)                      # d0 = level 0..4 (d2, d3, a2, a3 kept)
    a.e(0xf8, 0xc0, 0x04)                         # asl 4,d0   (row 0 = neutral: level read 0 now, review v28a #1)
    a.imm(0xdc, hrows); a.e(0xf1, 0x60)           # mov HROWS,a0 ; add d0,a0
    a.e(0xf1, 0xd3)                               # mov a0,d3   (row; COMB_INIT keeps d2, d3, a0)
    a.e(0xf8, 0x03, 0x08); a.e(0x26, 0xa8, 0x17); a.e(0xf1, 0x62)   # mov (8,a3),d0 ; mov 6056,a2 ; add d0,a2
    a.e(0x98); a.call(V.COMB_INIT, D2 | D3, 8)    # mov a2,a0 ; call init,[d2,d3],8
    a.imm(0xcc, COMB_SF_CTRL); a.e(0xf8, 0x12, 0x04)                         # (4)   as stock 11 / 12
    a.imm(0xcc, 0x002a0000); a.e(0xf8, 0x12, 0x40); a.e(0xf8, 0x12, 0x6c)   # (64), (108)  as stock
    a.e(0xf1, 0xec)                               # mov d3,a0   (row)
    a.e(0xaa, 12); a.br(0xc8, "hc_12")            # cmp 12,d2 ; beq combiner 12
    a.e(0x70); a.e(0xf8, 0x12, 0x44)              # (68)  A = sharp Y/Cb
    a.e(0xf8, 0x00, 0x04); a.e(0xf8, 0x12, 0x48)  # (72)  A = sharp Cr
    a.e(0xf8, 0x00, 0x08); a.e(0xf8, 0x12, 0x70)  # (112) B = blur Y/Cb
    a.e(0xf8, 0x00, 0x0c); a.e(0xf8, 0x12, 0x74)  # (116) B = blur Cr
    a.e(0xdf, 0xf0, 0x14)                         # ret [d2,d3,a2,a3],20
    a.L("hc_12")
    a.e(0xf8, 0x00, 0x08); a.e(0xf8, 0x12, 0x44)  # (68)  A = blur Y/Cb
    a.e(0xf8, 0x00, 0x0c); a.e(0xf8, 0x12, 0x48)  # (72)  A = blur Cr
    a.e(0x70); a.e(0xf8, 0x12, 0x70)              # (112) B = sharp Y/Cb
    a.e(0xf8, 0x00, 0x04); a.e(0xf8, 0x12, 0x74)  # (116) B = sharp Cr
    a.e(0xdf, 0xf0, 0x14)
    a.L("hc_s")
    a.e(0x88)                                     # mov d2,d0   (id back; d3 still 1024)
    a.jmp(V.G_RANGE)                              # stock dispatch (ids 11 / 12 are in range)
    a.align()
    return a.done(), {k: va0 + a.lab[k] for k in ("HLEVEL", "HALC")}


def build(va0, level_va, hlevel_va, halc_va):
    a = Asm(va0)
    a.L("GAIN"); a.e(*b"".join(struct.pack("<H", g) for g in GAIN))

    # ---- GA (job ctor). a2 = job+12, a3 = job, d3 = job+20 (type), (16,sp) = &job[11952] (mode word) ----
    a.L("GA")
    a.e(0xf0, 0x42); a.e(0xa0, 0x01); a.br(0xc9, "ga_1")   # movbu (a2),d0 ; cmp 1,d0 ; bne
    a.jmp(V.A_ART)                                         # stock art job
    a.L("ga_1")
    a.e(0x5c, 0x10); a.e(0x70)                        # mov (16,sp),a0 ; mov (a0),d0   (mode word)
    a.e(0xfa, 0xc8, 0x00, 0x01); a.br(0xc6, "ga_skip")      # cmp 256,d0 ; bcc skip   (plain picture modes only)
    a.e(0xfc, 0xad, *struct.pack("<I", V.POOL_MODE))       # movhu (POOL_MODE),d1
    a.e(0xa5, 0x01); a.br(0xc9, "ga_skip")                 # cmp 1,d1 ; bne skip   (fail-safe)
    a.e(0xf1, 0xec); a.e(0xf0, 0x64); a.e(0xf1, 0xe5)      # mov d3,a0 ; movhu (a0),d1 ; mov d1,a1   (job type)
    a.e(0xf8, 0xe1, 0xf0); a.br(0xc9, "ga_skip")           # and 240,d1 ; bne skip   (live view / small)
    a.e(0xf1, 0xd5); a.e(0xfa, 0xe1, 0x00, 0x0f)           # mov a1,d1 ; and 3840,d1
    a.e(0xfa, 0xc9, 0x00, 0x01); a.br(0xc8, "ga_skip")     # cmp 256,d1 ; beq skip   (thumbnail)
    # (0,sp) is the return-address slot of our own calls (call stores PC there), so locals live at (4,sp) / (8,sp)
    a.e(0xf8, 0xfe, 0xf4); a.e(0x42, 0x08)            # add -12,sp ; mov d0,(8,sp)   (mode word)
    a.call(hlevel_va, D2, 8)                          # d0 = halation level
    a.e(0x42, 0x04); a.e(0x58, 0x08)                  # mov d0,(4,sp) ; mov (8,sp),d0
    a.call(level_va, D2, 8)                           # d0 = grain level
    a.e(0x59, 0x04); a.e(0xf8, 0xfe, 0x0c)            # mov (4,sp),d1 ; add 12,sp   (d1 = halation level)
    a.e(0xa0, 0x00); a.br(0xc9, "ga_p")               # grain -> promote
    a.e(0xa5, 0x00); a.br(0xc8, "ga_skip")            # neither -> stock
    a.L("ga_p")
    a.e(0x80, 0x01); a.e(0xf0, 0x52)                  # mov 1,d0 ; movbu d0,(a2)   job[12] = 1
    a.e(0x9a, 0x10); a.e(0xf1, 0x7e)                  # mov 16,a2 ; add a3,a2      a2 = job+16 (the guard expects it)
    a.e(0x72); a.imm(0xe0, ~(0x40000 | 0x20000 | 0x80))     # mov (a2),d0 ; and ~0x60080,d0
    a.e(0xa5, 0x00); a.br(0xc8, "ga_w")               # cmp 0,d1 ; beq   (no halation)
    a.e(0xf8, 0xe4, 0x80)                             # or 128,d0   (Soft Focus flag: blur + combiner 11 / 12)
    a.L("ga_w")
    a.e(0x62)                                         # mov d0,(a2)
    a.jmp(V.A_GUARD)                                  # stock thumbnail guard (a2 = job+16, d3 = job+20)
    a.L("ga_skip"); a.jmp(V.A_SKIP)

    # ---- GB (request mode copy). a3 = job+12, a1 = REQ ----   (v27e unchanged)
    a.L("GB")
    a.e(0xf0, 0x63); a.e(0xa0, 0x01); a.br(0xc9, "gb_1")
    a.e(0x00)
    a.L("gb_1")
    a.e(0x9a, 0x08); a.e(0xf1, 0x76); a.e(0xf0, 0x72)
    a.jmp(V.B_RESUME)

    # ---- GC (tile alloc). d0 = mode word, (4,sp) = job ----   (v27e unchanged)
    a.L("GC")
    a.imm(0xc8, V.GF1); a.br(0xc8, "gc_hit")
    a.e(0x5c, 0x04); a.e(0xf8, 0x64, 0x0c)
    a.e(0xa5, 0x01); a.br(0xc9, "gc_next")
    a.L("gc_hit"); a.jmp(V.C_HIT)
    a.L("gc_next"); a.jmp(V.C_NEXT)

    # ---- GD / GE (work-lists). d1 = mode word, a0 = job ----   (v27e unchanged)
    for n, (hsh, grn, dfl) in (("GD", (V.D_HASH, V.D_GRAIN, V.D_DEF)), ("GE", (V.E_HASH, V.E_GRAIN, V.E_DEF))):
        a.L(n)
        a.imm(0xc9, V.GF1); a.br(0xc6, n + "_h")
        a.e(0xf8, 0x60, 0x0c); a.e(0xa0, 0x01); a.br(0xc9, n + "_d")
        a.jmp(grn)
        a.L(n + "_h"); a.jmp(hsh)
        a.L(n + "_d"); a.jmp(dfl)

    # ---- GF (combiner selector). a0 = ctx, d0 = ctx mode word, a2 = ctx+4 (-> REQ) ----
    a.L("GF")
    a.imm(0xc8, V.GF1); a.br(0xc8, "gf_gf")
    a.e(0xfa, 0xc8, 0x00, 0x01); a.br(0xc6, "gf_next")     # cmp 256,d0 ; bcc next   (art / other)
    a.e(0xf0, 0x06); a.e(0xf8, 0x65, 0x0c)                 # mov (a2),a1 ; movhu (12,a1),d1   (stage)
    a.e(0xfa, 0xc9, 0x00, 0x01); a.br(0xc9, "gf_next")     # cmp 256,d1 ; bne next   (only the grain pass)
    a.e(0xf8, 0x45, 0x10); a.e(0xa5, 0x00); a.br(0xc9, "gf_2")
    a.e(0xfa, 0x45, 0x22, 0x04); a.e(0xa5, 0x02); a.br(0xc9, "gf_2")
    a.jmp(V.F_ZERO)
    a.L("gf_2")
    a.call(level_va, D2, 8)                           # grain level 0..4; 0 (halation-only, or mode changed) -> 0x70
    a.e(0x28, V.ID0); a.e(0xdf, 0x20, 0x08)           # add 0x70,d0 ; ret [a2],8
    a.L("gf_gf"); a.jmp(V.F_GF)
    a.L("gf_next"); a.jmp(V.F_NEXT)

    # ---- GG (combiner setup). d0 = id (byte), a3 = ctx, d3 = 1024; frame [d2,d3,a2,a3],20 ----
    a.L("GG")
    a.e(0x14)                                         # extbu d0
    a.e(0xa0, SF_IDS[0]); a.br(0xc8, "gg_h")          # cmp 11,d0 ; beq halation
    a.e(0xa0, SF_IDS[1]); a.br(0xc8, "gg_h")          # cmp 12,d0 ; beq halation
    a.e(0xa0, V.ID0); a.br(0xc4, "gg_s")              # cmp 0x70,d0 ; bcs stock
    a.e(0xa0, V.ID0 + len(GAIN) - 1); a.br(0xc5, "gg_s")   # cmp 0x74,d0 ; bhi stock
    a.e(0x82)                                         # mov d0,d2   (id)
    a.e(0xf8, 0x03, 0x08); a.e(0x26, 0xa8, 0x17); a.e(0xf1, 0x62)   # mov (8,a3),d0 ; mov 6056,a2 ; add d0,a2
    a.e(0x98); a.call(V.COMB_INIT, D2 | D3, 8)        # mov a2,a0 ; call init,[d2,d3],8
    a.imm(0xcc, 0x00022011); a.e(0xf8, 0x12, 0x04)            # (4)   Y = A + B, Cb = A, Cr = A
    a.imm(0xcc, 0x002a0000); a.e(0xf8, 0x12, 0x40); a.e(0xf8, 0x12, 0x6c)   # (64), (108)
    a.imm(0xcc, 0x04000400); a.e(0xf8, 0x12, 0x44)            # (68)  A: Y 1024, Cb 1024
    a.e(0xf8, 0x1e, 0x48)                                     # (72)  A: Cr 1024 (d3)
    a.imm(0xcc, 0x0000ffe6); a.e(0xf8, 0x12, 0x64)            # (100) B: minus the grain mean (-26)
    a.imm(0xcc, 0xff80ffe6); a.e(0xf8, 0x12, 0x7c)            # (124)
    a.e(0x88); a.e(0x28, (-V.ID0) & 0xff); a.e(0xe0)          # mov d2,d0 ; add -0x70,d0 ; add d0,d0
    a.imm(0xdc, a.addr("GAIN")); a.e(0xf1, 0x60); a.e(0xf0, 0x60)   # mov GAIN,a0 ; add d0,a0 ; movhu (a0),d0
    a.e(0xf8, 0x12, 0x70)                                     # (112) B: Y gain, Cb gain 0
    a.e(0x00); a.e(0xf8, 0x12, 0x74)                          # (116) B: Cr gain 0
    a.e(0xdf, 0xf0, 0x14)                                     # ret [d2,d3,a2,a3],20
    a.L("gg_h"); a.jmp(halc_va)                       # d0 = 11 / 12 (extended), a3, d3 as entered
    a.L("gg_s")
    a.e(0xa0, 0x01); a.br(0xc2, "gg_r")               # cmp 1,d0 ; bge range
    a.jmp(V.G_DEFAULT)
    a.L("gg_r"); a.jmp(V.G_RANGE)

    # ---- GH (pool choice). a2 = get(38017); d0, d2, a3 and the stack must survive ----
    a.L("GH")
    a.e(0xba, 0x08); a.br(0xc8, "gh_p1")              # cmp 8,a2 ; beq pool 1   (stock: i-Enhance)
    a.e(0xf8, 0xfe, 0xf8); a.e(0x42, 0x04)            # add -8,sp ; mov d0,(4,sp)
    a.e(0xf1, 0xd8)                                   # mov a2,d0
    a.call(level_va, D2, 8)                           # grain level (a2 kept)
    a.e(0xa0, 0x00); a.br(0xc9, "gh_y")               # grain -> pool 1
    a.e(0xf1, 0xd8)                                   # mov a2,d0
    a.call(hlevel_va, D2, 8)                          # halation level
    a.L("gh_y")
    a.e(0x81); a.e(0x58, 0x04); a.e(0xf8, 0xfe, 0x08) # mov d0,d1 ; mov (4,sp),d0 ; add 8,sp
    a.e(0xa5, 0x00); a.br(0xc9, "gh_p1")              # grain or halation -> pool 1
    a.e(0x59, 0x04); a.jmp(V.H_NEXT)                  # stock: mov (4,sp),d1 ; continue
    a.L("gh_p1"); a.jmp(V.H_POOL1)
    code = a.done()
    return code, {k: va0 + a.lab[k] for k in ("GAIN", "GA", "GB", "GC", "GD", "GE", "GF", "GG", "GH")}


def main():
    va0 = B + OFF
    cv = json.load(open(os.path.join(HERE, "patch", "caves_epl8_v24a.json")))
    p0 = V.stock_p0()
    assert "GRAIN" not in cv["blocks"] and "LUI" not in cv["blocks"]
    for k, b in cv["blocks"].items():
        e = b["file_off"] + len(bytes.fromhex(b["hex"]))
        assert e <= OFF or b["file_off"] >= LIMIT, "overlaps base block %s" % k
        assert e <= V.UI_OFF or b["file_off"] >= V.UI_LIMIT, "base block %s in the UI run" % k
    ew = list(cv["extra_writes"])
    u32 = lambda v: struct.pack("<I", v).hex()
    VA_UI = B + V.UI_OFF
    blob = bytearray()
    def put(data, align=4):
        while len(blob) % align: blob.append(0)
        o = len(blob); blob.extend(data); return VA_UI + o
    # ---- LUI exactly as v27e (same order, same addresses) ----
    r2g = put(V.RAW2GUI)
    ucode, UL = V.ui_code(VA_UI + len(blob), r2g)
    assert put(ucode) == UL["LEVEL"]
    txt = [put(s.encode() + b"\0", 1) for s in V.LABELS]
    vlist = put(b"".join(struct.pack("<iII", v, 5, t) for v, t in enumerate(txt)))
    gval = put(struct.pack("<5h", 0, 1, 2, 3, 4), 2)
    page_writes = []
    for name, (cpe, vde, ile) in V.PAGES.items():
        c = struct.unpack_from("<9I", p0, cpe - B); v = struct.unpack_from("<5I", p0, vde - B); il = struct.unpack_from("<3I", p0, ile - B)
        assert c[1] == 3 and c[2] == il[0], name
        rows_old, nrow = v[1], v[2]; pops_old, npop = c[3], c[4]; items_old, nitem = il[1], il[2]
        items = list(struct.unpack_from("<%dH" % nitem, p0, items_old - B))
        rows = bytearray(p0[rows_old - B:rows_old - B + 36 * nrow])
        assert [struct.unpack_from("<I", rows, 36 * i)[0] for i in range(nrow)] == items, name
        g = bytearray(rows[36:72])
        struct.pack_into("<I", g, 0, V.GRAIN_ITEM); struct.pack_into("<HH", g, 4, 4, V.LABEL_ID)
        struct.pack_into("<II", g, 12, vlist, 5); struct.pack_into("<I", g, 20, 0)
        struct.pack_into("<II", g, 28, vlist, 5)
        rows_new = put(rows + g)
        pops_new = put(p0[pops_old - B:pops_old - B + 12 * npop] + struct.pack("<IHHI", 0, V.GRAIN_ITEM, 0, 0))
        items_new = put(struct.pack("<%dH" % (nitem + 1), *(items + [V.GRAIN_ITEM])), 2)
        page_writes.append({"va": vde + 4, "old": u32(rows_old) + u32(nrow), "new": u32(rows_new) + u32(nrow + 1), "what": "v27e: %s view rows + Grain" % name})
        page_writes.append({"va": cpe + 12, "old": u32(pops_old) + u32(npop), "new": u32(pops_new) + u32(npop + 1), "what": "v27e: %s popups + Grain" % name})
        page_writes.append({"va": ile + 4, "old": u32(items_old) + u32(nitem), "new": u32(items_new) + u32(nitem + 1), "what": "v27e: %s cursor items + Grain" % name})
    v27e_len = len(blob)
    ref = json.load(open(os.path.join(HERE, "patch", "caves_epl8_v27e.json")))
    assert bytes(blob) == bytes.fromhex(ref["blocks"]["LUI"]["hex"]), "LUI prefix differs from v27e"
    # ---- v28a halation: tables + code appended after the v27e bytes ----
    htab = put(bytes(TEST_HLEVELS.get(i, 0) for i in range(V.NIDX)))
    hrows = put(b"".join(struct.pack("<4I", *r) for r in hal_rows()))
    hva = VA_UI + ((len(blob) + 3) & ~3)
    hcode, HL = hal_code(hva, r2g, htab, hrows)
    assert put(hcode) == HL["HLEVEL"]
    code, L = build(va0, UL["LEVEL"], HL["HLEVEL"], HL["HALC"])
    assert OFF + len(code) <= LIMIT, len(code)
    cv["blocks"]["GRAIN"] = {"file_off": OFF, "hex": code.hex()}
    for k, (site, old) in V.SITES.items():
        n = len(bytes.fromhex(old))
        new = bytes([0xdc]) + struct.pack("<i", L["G" + k] - site) + b"\xcb" * (n - 5)
        ew.append({"va": site, "old": old, "new": new.hex(), "what": "v28a grain+halation: site %s -> G%s" % (k, k)})
    ew.extend(page_writes)
    assert V.UI_OFF + len(blob) <= V.UI_LIMIT and all(b == 0xff for b in p0[V.UI_OFF:V.UI_OFF + len(blob)])
    cv["blocks"]["LUI"] = {"file_off": V.UI_OFF, "hex": bytes(blob).hex()}
    # menu / store writes exactly as v27e
    assert p0[V.ATTR - B:V.ATTR - B + 20].hex() == "e1028000a8a7ca7d000000001e00020001040000"
    ew.append({"va": V.ATTR + 4, "old": u32(0x7dcaa7a8), "new": u32(gval), "what": "v27e: item 0x2e1 allowed values -> 0..4"})
    ew.append({"va": V.ATTR + 12, "old": "1e00", "new": "0a00", "what": "v27e: item 0x2e1 allowed-value byte count 30 -> 10"})
    r109, r27 = V.REC0 + 60 * V.REC_GRAIN, V.REC0 + 60 * V.REC_PM
    assert p0[r109 - B:r109 - B + 60] == struct.pack("<I", 0x2e1) + bytes(56)
    assert struct.unpack_from("<I", p0, r27 - B)[0] == V.ID_PM_ITEM and struct.unpack_from("<I", p0, r27 + 24 - B)[0] == V.PM_CB
    assert p0[V.PM_CB - B:V.PM_CB - B + 5].hex() == "f8fefc806f"
    ew.append({"va": r109 + 24, "old": u32(0), "new": u32(UL["SAVE"]), "what": "v27e: item 0x2e1 on-change -> SAVE"})
    vnew = bytes([0xdc]) + struct.pack("<i", UL["VIEWH"] - V.V_SITE) + b"\xcb" * 4
    assert p0[V.V_SITE - B:V.V_SITE - B + 9].hex() == V.V_OLD
    ew.append({"va": V.V_SITE, "old": V.V_OLD, "new": vnew.hex(), "what": "v27e: menu matcher -> VIEWH (Picture Mode list: row follows the opened page)"})
    ew.append({"va": r27 + 24, "old": u32(V.PM_CB), "new": u32(UL["LOADC"]), "what": "v27e: item 0x6f on-change -> LOADC (calls stock 0x7dbe6ffd first)"})
    # stock facts the halation code relies on
    sf = {0x7dddc848: COMB_SF_CTRL, 0x7dddc889: COMB_SF_CTRL}
    for va, val in sf.items():
        assert p0[va - B:va - B + 6] == bytes([0xfc, 0xcc]) + struct.pack("<I", val), hex(va)
    assert struct.unpack_from("<II", p0, 0x7df3e044 - B + 8 * 11) == (11, 0x7dddc83a)
    assert struct.unpack_from("<II", p0, 0x7df3e044 - B + 8 * 12) == (12, 0x7dddc87b)
    cv["extra_writes"] = ew
    cv["extra_strings"] = ref["extra_strings"]
    cv["film_grain"] = dict(ref["film_grain"], gain=GAIN,
                            labels=dict({k: hex(v) for k, v in L.items()}, **{k: hex(v) for k, v in UL.items()}))
    cv["halation"] = {"doc": "104", "test_levels_by_gui_value": {str(k): v for k, v in TEST_HLEVELS.items()},
                      "weights": HW, "tint_eighths_cb_cr": TINT, "rows": [[hex(x) for x in r] for r in hal_rows()],
                      "labels": dict({k: hex(v) for k, v in L.items()}, **{k: hex(v) for k, v in HL.items()},
                                     HTAB=hex(htab), HROWS=hex(hrows))}
    cv["edits"] = ref["edits"] + ["v28a halation (test, build-time levels): GRAIN block %d B; LUI %d B (v27e %d B + halation)" % (len(code), len(blob), v27e_len)]
    out = os.path.join(HERE, "dev", "caves", "caves_epl8_v28a.json")
    json.dump(cv, open(out, "w"), indent=1)
    print("wrote", out, "GRAIN", len(code), "LUI", len(blob), " ".join("%s=%s" % (k, hex(v)) for k, v in list(L.items()) + list(HL.items())),
          "HTAB=%s HROWS=%s" % (hex(htab), hex(hrows)))


if __name__ == "__main__":
    main()
