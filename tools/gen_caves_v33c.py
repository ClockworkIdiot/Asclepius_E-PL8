#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
# Copyright (C) 2026 ClockworkIdiot
"""v33c = v33b with a different coarse grain pattern on every photo, and Medium x2 (doc 116).

v33b flat-target measurement (user, 2026-12-21 14:16; Off / Fine / Medium / Coarse / X-Coarse / X-Coarse, camera fixed):
grain energy (photo minus Off) Fine 15.9 (finest band), Medium 2.1 (peak 4-8 px), Coarse 2.2 (peak 8-16 px), X-Coarse
2.4 (peak 8-16 px and above): the steps are real. But the two X-Coarse photos have the SAME coarse pattern (difference
in the 2-16 px bands ~0): D holds the same noise on every still and the CPU fill always copied its first pixels.
v33c: the fill starts at a pseudo-random word offset into D on every still: counter CNT (0xbda61384, uncached gap RAM
next to BOOST; random at power-on) += 1, offset = ((CNT * 0x9E3779B1) >> 9) & 0xFFFFFC bytes (<= 16.7 MB; the fill
reads <= 6.6 MB at x2 and D is 31.85 MB). Verbose tag 0x811f = offset. User (14:11): the Fine -> Medium jump feels a bit
large; Medium's energy is far below Fine's, so it is the clump size: Medium x2 (k 128) instead of x2.5.
Coarse x4, X-Coarse x6 and the gains per type (x2.0 / x2.5 / x3.0) unchanged.
Older notes (v33b):
v33b = v33a with wider Grain Type steps and a gain boost per type (doc 116).

v33a camera test (user, 2026-12-21 13:54): row, per-mode storage and engine all work (0x0115 / 0x0119 = 0 / 0x011a at
every type), Fine vs Medium is visible, but Medium / Coarse / X-Coarse (x2.5 / x3 / x4) look alike. Photo analysis: the
enlarged grain carries little energy next to the camera's own noise, and less the more it is enlarged, so one x1.75
boost hides the larger clumps. v33b: Medium x2.5 (k 102), Coarse x4 (k 64), X-Coarse x6 (k 43); BOOST = the type
(1..3) and GGB picks a gain table per type: x2.0 / x2.5 / x3.0 of GAIN (0, 256, 384, 512, 768), capped at 2047.
Everything else as v33a.
Older notes (v33a):
v33a = v31b + GRAIN TYPE (doc 114 / 116): a "Grain Type" row (Fine / Medium / Coarse / X-Coarse, Fine by default)
on the five base Picture Mode settings pages, per picture mode, kept across power-off; Grain renamed "Grain Intensity".

Engine (route proven by v32e, camera 2026-12-21): for a grain still with Grain Intensity >= Light and type >= Medium,
the CPU fills a small 773 job buffer from the first pixels of the grain buffer D (word = 0x00808000 | low byte),
then stage 1025 enlarges it into D through a row-major 770 view (width D+14, height D+12, pitch D+10; output
+20..+55 = 0). Enlargement by type: Medium x2.5 (k 102; user 12:08, x2 was slow), Coarse x3 (k 86), X-Coarse x4 (k 64).
The enlarged grain is weaker, so a grain still whose buffer was enlarged uses GAIN2 = GAIN x 1.75 (GG detour; flag
BOOST, set by GXJ for every grain still before the combiner set-up). Fine = stock grain, untouched.

Blocks: GTUI (menu data and code) at file 0x3af60 (after LUI, free 0xFF in stock), GTYPE (engine) at 0x3c000.
Store PB5 = MODE store image + 0x1F0C0: 'PL8T' + 48 type bytes by GUI picture-mode value (as PB3 Grain / PB4 Halation).
Item 0x2e3 (element 8 of 0x84f9, record 112, attribute 0x7dcabef04 -> allowed 0..3), label string 1052 "Grain Type",
string 1056 "Grain" -> "Grain Intensity". Rows: stock, Grain Intensity, Grain Type, Halation.
Loading the row: VIEWH2 (menu matcher; writes VIEW like VLOAD, then the row, then VIEWH / VLOAD) and LOADC2 (item 0x6f on-change, after LOADC).
Saving: TSAVE (record 112 +24).
DLOG (Basic unless noted): 0x0115 route started (type << 16 | k), 0x0116 temp alloc (index, 64 = failed),
0x0119 enlarge result, 0x011a done (type), 0x011b grain buffer already enlarged (re-used, boost kept), 0x0131 Grain
Type row stored (index << 8 | type), 0x0132 Grain Type store initialised (old magic); Verbose 0x8110 wrapper (slot),
0x8111 D address, 0x8112 D width << 16 | height, 0x8117 temp address, 0x811e words filled, 0x8133 row loaded on page
open (index << 8 | type).
"""
import json, os, struct, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import gen_caves_v27e as V     # noqa: E402
import gen_caves_v31b as R     # noqa: E402

B, Asm, D2, D3, A2, A3 = V.B, V.Asm, V.D2, V.D3, V.A2, V.A3
UNC, NIDX, VALID, VIEW = V.UNC, V.NIDX, V.VALID, V.VIEW

UI_OFF, UI_LIMIT = 0x3af60, 0x3c000          # GTUI
GT_OFF, GT_LIMIT = 0x3c000, 0x3d000          # GTYPE
PB5, MAGIC5 = 0x609faac0 + 0x1F0C0, 0x54384c50   # 'PL8T'
T_ITEM, T_EL, T_REC, T_ATTR, T_LABEL = 0x2e3, 8, 112, 0x7dcabf04, 1052
T_LABELS = ("Fine", "Medium", "Coarse", "X-Coarse")
KT = (0, 128, 64, 43)                        # k by type (enlargement 256 / k): -, x2, x4, x6
CNT = 0xbda61384                             # u32 fill-offset counter (uncached gap RAM)
BOOST = 0xbda61380                           # byte, uncached; gap RAM next to the v22p block (0xbda61000-0xbda61348)
GG_SITE, GG_OLD, GG_RET = 0x7d9b7ba9, "fcdc207a9b7d", 0x7d9b7baf
GAIN_VA = 0x7d9b7a20
GAIN_T = {1: (0, 512, 768, 1024, 1536),        # GAIN (0, 256, 384, 512, 768) x 2.0 (Medium)
          2: (0, 640, 960, 1280, 1920),        # x 2.5 (Coarse)
          3: (0, 768, 1152, 1536, 2047)}       # x 3.0, capped (X-Coarse)
RAW2GUI_VA = 0x7d9ab420
EXEC = 0x7ddc50e9
EXEC_SITES = ((0x7ddc2520, "fccde950dc7d"), (0x7ddc254f, "fccce950dc7d"), (0x7ddc2865, "fccde950dc7d"), (0x7ddc2894, "fccce950dc7d"))
JOB_REQ, SUBMIT, REQ_FIX = 0x7ddc081b, 0x7ddc0073, 0x7ddc5516
JB_ALLOC, JB_FREE = 0x7ddbbca6, 0x7ddbbf89
JOB_MODE, JB_TABLE, JB_STRIDE = 11952, 5840, 88
TEMP_ID = 0x1064
FRAME = 32                                   # GXJ locals: (8) slot, (12) job, (16) type, (20) temp index, (28) temp address

TAGS = {
    "0x0115": "Grain Type route started, value = type << 16 | k (enlargement 256 / k; type 1 Medium, 2 Coarse, 3 X-Coarse)",
    "0x0116": "Grain Type temp buffer alloc, value = job buffer index (64 = failed: still gets Fine grain)",
    "0x0119": "Grain Type enlarge (stage 1025) result, 0 = OK, else 0x9eXX (still gets Fine grain)",
    "0x011a": "Grain Type applied: grain enlarged, value = type",
    "0x011b": "Grain Type: grain buffer already enlarged (re-used), value = Grain Type now",
    "0x0131": "Grain Type row stored, value = GUI mode index << 8 | type 0..3",
    "0x0132": "Grain Type store initialised (first use or lost), value = old magic found (not the valid one)",
    "0x8110": "Grain Type wrapper ran (grain stage executor), value = cache slot",
    "0x8111": "Grain Type grain buffer D address",
    "0x8112": "Grain Type grain buffer D width << 16 | height",
    "0x8117": "Grain Type temp buffer address",
    "0x811e": "Grain Type temp words filled by the CPU",
    "0x811f": "Grain Type fill start offset into D (bytes), new every photo",
    "0x8133": "Grain Type row loaded on page open, value = GUI mode index << 8 | type",
}


def site(a, tag, load):
    R.site(a, tag, load, PUTB, PUTV)


def common(a):
    n = [0]
    def jmpl(t):
        a.fix.append((len(a.c), ("j", t))); a.e(0xdc, 0, 0, 0, 0)
    def brl(op_inv, t):
        n[0] += 1; s = "_s%d" % n[0]; a.br(op_inv, s); jmpl(t); a.L(s)
    return jmpl, brl


def load_type(a, tag):                       # d1 := PB5[a1] if MAGIC and <= 3 else 0 ; uses d0, a0 ; a1 = index
    a.e(0x04)
    a.e(0xfc, 0xa4, *struct.pack("<I", PB5))
    a.imm(0xc8, MAGIC5); a.br(0xc9, tag)
    a.imm(0xdc, PB5 + 4); a.e(0xf1, 0x74); a.e(0xf0, 0x44)
    a.e(0xa5, 0x03); a.br(0xc7, tag); a.e(0x04)
    a.L(tag)


def ui_code(va0, viewh, loadc):
    a = Asm(va0)
    jmpl, brl = common(a)
    def get(idv, el=None):
        a.imm(0xcc, idv); a.e(0x90, 0x00)
        if el is None: a.e(0x04)
        else: a.e(0x85, el)
        a.call(V.GETTER, D2 | D3, 12)
    # ---- TLEVEL(d0 = job mode word) -> type 0..3 of the current picture mode (call [d2],8; as LEVEL) ----
    a.L("TLEVEL")
    a.e(0x82)
    get(V.ID_MODE); a.e(0xa8); a.br(0xc9, "tl_z")
    get(V.ID_SLOT)
    a.e(0x28, 0xff); a.e(0xa0, 17); a.br(0xc5, "tl_raw")
    a.e(0x28, 29); a.br(0xca, "tl_idx")
    a.L("tl_raw")
    a.e(0xaa, 0x05); a.br(0xc5, "tl_z")
    a.imm(0xdc, RAW2GUI_VA); a.e(0x88); a.e(0xf1, 0x60); a.e(0xf0, 0x40)
    a.e(0xa0, NIDX - 1); a.br(0xc5, "tl_z")
    a.L("tl_idx")
    a.e(0xf1, 0xe1)
    a.e(0xfc, 0xa4, *struct.pack("<I", PB5))
    a.imm(0xc8, MAGIC5); a.br(0xc9, "tl_z")
    a.imm(0xdc, PB5 + 4); a.e(0xf1, 0x74); a.e(0xf0, 0x40)
    a.e(0xa0, 3); a.br(0xc5, "tl_z")
    a.e(0xdf, 0x80, 0x08)
    a.L("tl_z"); a.e(0x00); a.e(0xdf, 0x80, 0x08)
    a.align()
    # ---- TSAVE (item 0x2e3 on-change; entered by calls; add -8 / ret [],8; as HSAVE) ----
    a.L("TSAVE")
    a.e(0xf8, 0xfe, 0xf8)
    a.imm(0xdc, VIEW); a.e(0xf8, 0x44, 0x01)
    a.e(0xa5, VALID); a.br(0xc9, "ts_pm")
    a.e(0xf0, 0x40); a.br(0xca, "ts_ck")
    a.L("ts_pm"); a.e(0x80, V.ID_PM_ITEM); a.call(V.ITEM_GET, D2 | D3 | A2 | A3, 20)
    a.L("ts_ck"); a.e(0xa0, NIDX - 1); brl(0xc7, "ts_x")          # index <= 47 continues
    a.e(0x42, 0x04)
    get(0x84f9, T_EL)
    a.e(0xa0, 3); brl(0xc7, "ts_x")                                # type <= 3 continues
    a.e(0x81)                                                      # d1 = type
    a.e(0xfc, 0xa4, *struct.pack("<I", PB5))
    a.imm(0xc8, MAGIC5); brl(0xc9, "ts_m")                         # valid store -> ts_m
    site(a, 0x0132, b"")                                           # old magic (d0)
    a.e(0x00)
    for base in (PB5 + 4, PB5 + 4 + UNC):
        a.imm(0xdc, base)
        for k in range(0, NIDX, 4): a.e(0xf8, 0x10, k)
    a.imm(0xcc, MAGIC5)
    a.imm(0xdc, PB5); a.e(0x60)
    a.imm(0xdc, PB5 + UNC); a.e(0x60)
    a.L("ts_m")
    a.e(0x58, 0x04)
    a.imm(0xdc, PB5 + 4); a.e(0xf1, 0x60); a.e(0xf0, 0x54)
    a.imm(0xdc, PB5 + 4 + UNC); a.e(0xf1, 0x60); a.e(0xf0, 0x54)
    site(a, 0x0131, bytes.fromhex("5804" "f8c008" "5908" "f214"))  # index << 8 | type
    a.L("ts_x"); a.e(0x00); a.e(0xdf, 0x00, 0x08)
    a.align()
    # ---- VIEWH2: menu matcher hook (V_SITE) -> load the Grain Type row for the page being opened, then VIEWH ----
    a.L("VIEWH2")
    a.e(0xf8, 0xfe, 0xec)                                          # add -20,sp
    a.e(0x42, 0x04); a.e(0x46, 0x08); a.e(0x43, 0x0c); a.e(0x47, 0x10)   # save d0, d1, a0, a1 ((0,sp) free)
    a.e(0x5c, 0x24); a.e(0xf8, 0x04, 0x48)                         # mov (36,sp),a0 (caller's (16,sp)) ; mov (72,a0),d1
    a.e(0xa5, V.PM_LIST_PAGE); a.br(0xc9, "vw_x")
    a.e(0xa0, NIDX - 1); a.br(0xc5, "vw_x")
    for base in (VIEW, VIEW + UNC):                                # set VIEW first (as VLOAD 0x7d9ab727), so the
        a.imm(0xdc, base); a.e(0xf0, 0x50)                         # setter's TSAVE writes this page's slot
        a.e(0x85, VALID); a.e(0xf8, 0x54, 0x01)                    # (review v33a: else the previous page's slot)
    a.e(0xf1, 0xe1)                                                # mov d0,a1
    load_type(a, "vw_t")
    site(a, 0x8133, bytes.fromhex("f1d4" "f8c008" "5908" "f214"))  # a1 (index) << 8 | caller d1 (type)
    a.e(0x2c, *struct.pack("<H", T_ITEM))
    a.call(V.GUI_SET, D2 | D3, 16)
    a.L("vw_x")
    a.e(0x58, 0x04); a.e(0x59, 0x08); a.e(0x5c, 0x0c); a.e(0x5d, 0x10)
    a.e(0xf8, 0xfe, 0x14)                                          # add 20,sp
    a.jmp(viewh)
    a.align()
    # ---- LOADC2: item 0x6f on-change -> LOADC (unchanged), then the Grain Type row ----
    a.L("LOADC2")
    a.e(0xf8, 0xfe, 0xf8)                                          # add -8,sp (original return address now at (8,sp))
    a.call(loadc, 0, 0)                                            # call LOADC,[],0 (LOADC: add -8 / ret [],8)
    a.e(0x80, V.ID_PM_ITEM); a.call(V.ITEM_GET, D2 | D3 | A2 | A3, 20)
    a.e(0xa0, NIDX - 1); a.br(0xc5, "lc_x")
    a.e(0xf1, 0xe1)
    load_type(a, "lc_t")
    a.e(0x2c, *struct.pack("<H", T_ITEM))
    a.call(V.ITEM_SETTER, D2 | D3 | A2, 16)
    a.L("lc_x"); a.e(0x00); a.e(0xdf, 0x00, 0x08)
    a.align()
    return bytes(a.done()), {k: va0 + a.lab[k] for k in ("TLEVEL", "TSAVE", "VIEWH2", "LOADC2")}


def gtype_code(va0, level_va, tlevel_va):
    a = Asm(va0)
    jmpl, brl = common(a)
    def copy_words(k):
        a.e(0x85, (-k) & 0xff); a.e(0xdb); a.e(0x70, 0x50, 0x61, 0x51, 0x44); a.e(0xd9)
    def boost(v):
        a.e(0x80, v) if v else a.e(0x00); a.imm(0xdc, BOOST); a.e(0xf0, 0x50)   # movbu d0,(a0)
    a.e(*b"GTYP")
    for t in (1, 2, 3):
        a.L("GT%d" % t); a.e(*b"".join(struct.pack("<H", g) for g in GAIN_T[t])); a.align()
    # ---- GGB: GG detour (gain table by BOOST = type) ----
    a.L("GGB")
    a.imm(0xdc, GAIN_VA)                                           # mov GAIN,a0 (replayed)
    a.imm(0xa9, BOOST)                                             # movbu (BOOST),d1
    a.e(0xa5, 0x00); a.br(0xc8, "gb_r")
    a.imm(0xdc, va0 + a.lab["GT1"]); a.e(0xa5, 0x01); a.br(0xc8, "gb_r")
    a.imm(0xdc, va0 + a.lab["GT2"]); a.e(0xa5, 0x02); a.br(0xc8, "gb_r")
    a.imm(0xdc, va0 + a.lab["GT3"])
    a.L("gb_r")
    a.jmp(GG_RET)
    a.align()
    # ---- EXW: grain stage executor wrapper ----
    a.L("EXW")
    a.e(0xcf, 0xf0); a.e(0xf8, 0xfe, 0xe8)
    a.e(0x43, 0x04); a.e(0x47, 0x08); a.e(0x42, 0x10); a.e(0x46, 0x14)
    a.e(0xf2, 0xe0); a.e(0x42, 0x0c)
    boost(0)                                                       # no boost unless GXJ says so (uses d0, a0)
    a.e(0x5d, 0x04); a.e(0xfa, 0x21, *struct.pack("<H", 13456))
    a.e(0xb0, 0x00); a.br(0xc8, "ex_x")
    site(a, 0x8110, bytes.fromhex("580c"))
    a.calll("GXJ", D2 | D3 | A2 | A3, 16)
    a.L("ex_x")
    a.e(0x58, 0x0c); a.e(0xf2, 0xf2)
    a.e(0x58, 0x10); a.e(0x59, 0x14); a.e(0x5c, 0x04); a.e(0x5d, 0x08)
    a.e(0xf8, 0xfe, 0x18); a.e(0xce, 0xf0)
    a.jmp(EXEC)
    a.align()
    # ---- GXJ(a0 = slot, a1 = job) ----
    a.L("GXJ")
    a.e(0xf8, 0xfe, (-FRAME) & 0xff)
    a.e(0x43, 0x08); a.e(0x47, 0x0c)
    a.e(0xfa, 0x01, *struct.pack("<H", JOB_MODE)); a.call(level_va, D2, 8)
    a.e(0xa0, 0x01); brl(0xc6, "out")                              # Grain Intensity Off -> out
    a.e(0x5c, 0x0c); a.e(0xfa, 0x00, *struct.pack("<H", JOB_MODE)); a.call(tlevel_va, D2, 8)   # mov (12,sp),a0 ; mov (11952,a0),d0
    a.e(0xf8, 0x92, 0x10)                                          # (16) type
    a.e(0x5e, 0x08); a.e(0x22, 0x04)                               # a2 = D
    a.e(0x5c, 0x08); a.e(0xf8, 0x44, 0x5f); a.e(0xa5, 0x00); a.br(0xc8, "fresh")
    a.imm(0xdc, BOOST); a.e(0xf0, 0x54)                            # BOOST = slot+95 (the buffer's type)
    site(a, 0x011b, bytes.fromhex("f8b820")); jmpl("out")
    a.L("fresh")
    a.e(0xf8, 0xb8, 0x10); a.e(0xa0, 0x01); brl(0xc6, "out")       # Fine -> out (stock grain)
    a.e(0x2d, *struct.pack("<H", KT[3])); a.e(0xa0, 0x03); a.br(0xc8, "k_ok")
    a.e(0x2d, *struct.pack("<H", KT[2])); a.e(0xa0, 0x02); a.br(0xc8, "k_ok")
    a.e(0x2d, *struct.pack("<H", KT[1]))
    a.L("k_ok")
    site(a, 0x8111, bytes.fromhex("72"))
    site(a, 0x8112, bytes.fromhex("f8620c" "f8c010" "f8660e" "f214"))
    site(a, 0x0115, bytes.fromhex("f8b820" "f8c010" "5908" "f214"))   # type << 16 | k (d1)
    # temp = k * the row-major view: width D+14, height D+12
    a.e(0xf8, 0x6a, 0x0e); a.e(0xf6, 0x06); a.e(0xfa, 0xc2, 0xff, 0x00); a.e(0xf8, 0xc6, 0x08)
    a.e(0xf8, 0x6e, 0x0c); a.e(0xf6, 0x07); a.e(0xfa, 0xc3, 0xff, 0x00); a.e(0xf8, 0xc7, 0x08)

    def job_req(stage):
        a.e(0x5c, 0x0c); a.e(0x00); a.call(JOB_REQ, A2, 8); a.e(0x93)
        a.imm(0xcc, 0xf005); a.e(0xf8, 0x73, 0x0c)
        a.e(0x2c, *struct.pack("<H", stage)); a.e(0xfa, 0x73, *struct.pack("<H", 576))
    def entry_a0():
        a.e(0x59, 0x14); a.e(0x80, JB_STRIDE); a.e(0xf6, 0x01)
        a.e(0x5c, 0x0c); a.e(0xf1, 0x64); a.e(0xfa, 0xd0, *struct.pack("<H", JB_TABLE))
    # temp 773 d2 x d3 (descriptor built on a job request only to size the buffer, as v32e; never submitted)
    job_req(1025)
    a.e(0x25, *struct.pack("<H", 276)); a.e(0xf1, 0x7d)
    a.e(0x2c, *struct.pack("<H", 773)); a.e(0xf8, 0x71, 0x08)
    a.e(0x88); a.e(0x28, 0x0f); a.imm(0xe0, -16); a.e(0xf8, 0x71, 0x0a)
    a.e(0xf8, 0x79, 0x0c); a.e(0xf8, 0x7d, 0x0e)
    a.e(0x00); a.e(0xf8, 0x71, 0x10); a.e(0xf8, 0x71, 0x12)
    a.e(0xf8, 0x65, 0x0a); a.e(0x8c); a.e(0xf6, 0x01); a.e(0x84); a.e(0x54)
    a.e(0x2d, *struct.pack("<H", TEMP_ID)); a.e(0x5c, 0x0c)
    a.call(JB_ALLOC, D2 | D3 | A2 | A3, 84)
    a.e(0x1c)
    site(a, 0x0116, b"")
    a.e(0xa0, 0x40); brl(0xc4, "out")                              # no temp -> out (Fine grain)
    a.e(0x42, 0x14)
    entry_a0()
    a.e(0x70); a.e(0x42, 0x1c)                                     # (28) temp address
    site(a, 0x8117, b"")
    # CPU fill: r16(width) x height words, 2 per loop from one D word
    a.e(0x88); a.e(0x28, 0x0f); a.imm(0xe0, -16)
    a.e(0xf6, 0x0c); a.e(0xf8, 0xc4, 0x01); a.e(0x83)
    a.imm(0xdc, CNT); a.e(0x70); a.e(0x40); a.e(0x60)              # CNT += 1 (mov (a0),d0 ; inc d0 ; mov d0,(a0))
    a.imm(0xcd, 0x9E3779B1); a.e(0xf6, 0x04)                       # mul d1,d0
    a.e(0xf8, 0xc4, 0x09); a.imm(0xe0, 0xFFFFFC)                   # lsr 9,d0 ; and 0xfffffc,d0 (byte offset)
    site(a, 0x811f, b"")
    a.e(0x81)                                                      # mov d0,d1
    a.e(0x5c, 0x1c); a.e(0xf0, 0x06); a.e(0xf1, 0x65)              # a0 = temp ; a1 = D pixels ; add d1,a1
    a.L("fill")
    a.e(0x71); a.e(0x51); a.e(0x81)
    a.e(0xf8, 0xe0, 0xff); a.imm(0xe4, 0x808000); a.e(0x60); a.e(0x50)
    a.e(0xf8, 0xc5, 0x10); a.e(0xf8, 0xe1, 0xff); a.imm(0xe5, 0x808000); a.e(0x64); a.e(0x50)
    a.e(0x2b, 0xff); a.br(0xc9, "fill")
    a.e(0xf1, 0xd0); a.e(0x59, 0x1c); a.e(0xf1, 0x04); a.e(0xf8, 0xc4, 0x02)
    site(a, 0x811e, b"")
    # enlarge: stage 1025, temp -> D (770 view)
    job_req(1025)
    entry_a0(); a.e(0x95, 20); a.e(0xf1, 0x7d); copy_words(16)
    a.e(0x5c, 0x0c); a.e(0x9d); a.call(REQ_FIX, 0, 0)
    a.e(0x25, *struct.pack("<H", 276)); a.e(0xf1, 0x7d)
    a.e(0x72); a.e(0x61)
    a.e(0x2c, *struct.pack("<H", 0x302)); a.e(0xf8, 0x71, 0x08)
    for src, dst in ((10, 10), (14, 12), (12, 14)):
        a.e(0xf8, 0x62, src); a.e(0xf8, 0x71, dst)
    a.e(0x00); a.e(0xf8, 0x71, 0x10); a.e(0xf8, 0x71, 0x12)
    a.e(0x25, *struct.pack("<H", 296)); a.e(0xf1, 0x7d)
    a.e(0x00); a.e(0x85, 0xf7); a.e(0xdb); a.e(0x61, 0x51, 0x44); a.e(0xd9)
    a.e(0x9c); a.e(0x95, 0x00); a.call(SUBMIT, D2 | D3 | A2, 52)
    a.e(0x1c)
    site(a, 0x0119, b"")
    a.e(0xa0, 0x00); brl(0xc8, "free")
    a.e(0x5c, 0x08); a.e(0xf8, 0xb8, 0x10); a.e(0xf8, 0x50, 0x5f)   # slot+95 = type (non-zero)
    a.imm(0xdc, BOOST); a.e(0xf0, 0x50)                            # BOOST = type
    site(a, 0x011a, bytes.fromhex("f8b820"))
    a.L("free")
    a.e(0x5c, 0x0c); a.e(0x58, 0x14); a.call(JB_FREE, A2 | A3, 12)
    a.L("out")
    a.e(0xf8, 0xfe, FRAME); a.e(0xdf, 0xf0, 0x10)
    a.align()
    return bytes(a.done()), {k: va0 + a.lab[k] for k in ("GT1", "GT2", "GT3", "GGB", "EXW", "GXJ")}


def u32(v): return struct.pack("<I", v).hex()


def main(out_name="caves_epl8_v33c.json", tag="v33c"):
    global PUTB, PUTV
    cv = json.load(open(os.path.join(V.HERE, "patch", "caves_epl8_v31b.json")))
    p0 = V.stock_p0()
    lab = {k: int(v, 16) if isinstance(v, str) else v for k, v in cv["dlog"]["labels"].items()}
    PUTB, PUTV = lab["PUTB"], lab["PUTV"]
    fl = {k: int(v, 16) for k, v in cv["film_grain"]["labels"].items()}
    lui = bytes.fromhex(cv["blocks"]["LUI"]["hex"]); lui0 = B + cv["blocks"]["LUI"]["file_off"]
    assert lui[:8] == V.RAW2GUI and lui0 == RAW2GUI_VA and fl["LEVEL"] == RAW2GUI_VA + 8
    assert fl["GAIN"] == GAIN_VA
    g = cv["blocks"]["GRAIN"]; gb = bytes.fromhex(g["hex"]); go = GG_SITE - (B + g["file_off"])
    assert gb[go:go + 6].hex() == GG_OLD and struct.unpack_from("<5H", gb, GAIN_VA - (B + g["file_off"])) == (0, 256, 384, 512, 768)
    for s, old in EXEC_SITES:
        assert p0[s - B:s - B + 6].hex() == old
    assert p0[T_ATTR - B:T_ATTR - B + 20].hex() == struct.pack("<H", T_ITEM).hex() + "8000a8a7ca7d000000001e00020001040000"
    rec = V.REC0 + 60 * T_REC
    assert p0[rec - B:rec - B + 60] == struct.pack("<I", T_ITEM) + bytes(56)
    assert struct.unpack_from("<I", p0, 0x7dcbefd0 - B + 4 * T_ITEM)[0] == (T_EL << 16 | 0x84f9)
    assert PB5 >= 0x609faac0 + 0x1F080 + 4 + NIDX and PB5 + 4 + NIDX <= 0x609faac0 + 0x20000
    ew = cv["extra_writes"]
    find = lambda pred: [w for w in ew if pred(w)]
    vsite = find(lambda w: w["va"] == V.V_SITE); assert len(vsite) == 1
    viewh = vsite[0]["va"] + struct.unpack("<i", bytes.fromhex(vsite[0]["new"])[1:5])[0]
    assert viewh == fl["VIEWH"]
    r27 = V.REC0 + 60 * V.REC_PM + 24
    lw = find(lambda w: w["va"] == r27); assert len(lw) == 1 and lw[0]["new"] == u32(fl["LOADC"])
    # ---- GTUI block: data, then code ----
    VA_UI = B + UI_OFF
    blob = bytearray()
    def put(data, align=4):
        while len(blob) % align: blob.append(0)
        o = len(blob); blob.extend(data); return VA_UI + o
    txt = [put(s.encode() + b"\0", 1) for s in T_LABELS]
    vlist = put(b"".join(struct.pack("<iII", v, 5, t) for v, t in enumerate(txt)))
    tval = put(struct.pack("<4h", 0, 1, 2, 3), 2)
    ext = {}
    for name in V.PAGES:
        def one(what):
            w = find(lambda w: w["what"] == "v28b: %s %s + Grain + Halation" % (name, what)); assert len(w) == 1
            return w[0]
        wr, wp, wi = one("view rows"), one("popups"), one("cursor items")
        rows_va, nrow = struct.unpack("<II", bytes.fromhex(wr["new"]))
        pops_va, npop = struct.unpack("<II", bytes.fromhex(wp["new"]))
        it_va, nit = struct.unpack("<II", bytes.fromhex(wi["new"]))
        off = lambda va: va - lui0
        rows = bytearray(lui[off(rows_va):off(rows_va) + 36 * nrow])
        items = list(struct.unpack_from("<%dH" % nit, lui, off(it_va)))
        pops = bytearray(lui[off(pops_va):off(pops_va) + 12 * npop])
        assert items[-2:] == [V.GRAIN_ITEM, 0x2e2] and struct.unpack_from("<I", rows, 36 * (nrow - 2))[0] == V.GRAIN_ITEM
        assert struct.unpack_from("<I", rows, 36 * (nrow - 1))[0] == 0x2e2
        assert pops[-24:] == struct.pack("<IHHI", 0, V.GRAIN_ITEM, 0, 0) + struct.pack("<IHHI", 0, 0x2e2, 0, 0)
        trow = bytearray(rows[36 * (nrow - 2):36 * (nrow - 1)])       # Grain row as template
        struct.pack_into("<I", trow, 0, T_ITEM); struct.pack_into("<HH", trow, 4, 4, T_LABEL)
        struct.pack_into("<II", trow, 12, vlist, 4); struct.pack_into("<I", trow, 20, 0)
        struct.pack_into("<II", trow, 28, vlist, 4)
        new_rows = rows[:36 * (nrow - 1)] + trow + rows[36 * (nrow - 1):]
        new_pops = pops[:-12] + struct.pack("<IHHI", 0, T_ITEM, 0, 0) + pops[-12:]
        new_items = items[:-1] + [T_ITEM] + items[-1:]
        ext[name] = ((wr, put(bytes(new_rows)), nrow + 1), (wp, put(bytes(new_pops)), npop + 1),
                     (wi, put(struct.pack("<%dH" % (nit + 1), *new_items), 2), nit + 1))
    while len(blob) % 4: blob.append(0)
    ucode, UL = ui_code(VA_UI + len(blob), viewh, fl["LOADC"])
    assert put(ucode) == UL["TLEVEL"]
    assert UI_OFF + len(blob) <= UI_LIMIT and all(x == 0xff for x in p0[UI_OFF:UI_OFF + len(blob)])
    code, GL = gtype_code(B + GT_OFF, fl["LEVEL"], UL["TLEVEL"])
    assert GT_OFF + len(code) <= GT_LIMIT and all(x == 0xff for x in p0[GT_OFF:GT_OFF + len(code)])
    for k, b in cv["blocks"].items():
        e = b["file_off"] + len(bytes.fromhex(b["hex"]))
        for o0, o1 in ((UI_OFF, UI_LIMIT), (GT_OFF, GT_LIMIT)):
            assert e <= o0 or b["file_off"] >= o1, k
    cv["blocks"]["GTUI"] = {"file_off": UI_OFF, "hex": bytes(blob).hex()}
    cv["blocks"]["GTYPE"] = {"file_off": GT_OFF, "hex": code.hex()}
    # ---- patches ----
    for name, parts in ext.items():
        for w, va, n in parts:
            w["new"] = u32(va) + u32(n); w["what"] = w["what"] + " + Grain Type (v33c)"
    vsite[0]["new"] = (bytes([0xdc]) + struct.pack("<i", UL["VIEWH2"] - V.V_SITE) + b"\xcb" * 4).hex()
    vsite[0]["what"] += "; v33a: -> VIEWH2 (Grain Type row) -> VIEWH"
    lw[0]["new"] = u32(UL["LOADC2"]); lw[0]["what"] += "; v33a: -> LOADC2 (LOADC, then Grain Type row)"
    gbb = bytearray(gb); gbb[go:go + 6] = bytes([0xdc]) + struct.pack("<i", GL["GGB"] - GG_SITE) + b"\xcb"
    g["hex"] = gbb.hex()
    for s, old in EXEC_SITES:
        ew.append({"va": s, "old": old, "new": old[:4] + u32(GL["EXW"]), "what": "%s: grain stage executor 0x7ddc50e9 -> EXW (Grain Type)" % tag})
    ew.append({"va": T_ATTR + 4, "old": u32(0x7dcaa7a8), "new": u32(tval), "what": "%s: item 0x2e3 allowed values -> 0..3" % tag})
    ew.append({"va": T_ATTR + 12, "old": "1e00", "new": "0800", "what": "%s: item 0x2e3 allowed-value byte count 30 -> 8" % tag})
    ew.append({"va": rec + 24, "old": u32(0), "new": u32(UL["TSAVE"]), "what": "%s: item 0x2e3 on-change -> TSAVE" % tag})
    es = cv["extra_strings"]
    gs = [s for s in es if s["id"] == V.LABEL_ID]; assert len(gs) == 1 and gs[0]["text"] == "Grain"
    gs[0]["text"] = "Grain Intensity"; gs[0]["what"] += "; v33a: renamed Grain Intensity"
    es.append({"id": T_LABEL, "text": "Grain Type", "stock_sha256": V.string_sha(T_LABEL),
               "what": "%s: Grain Type row label (donor 1052)" % tag})
    assert not set(TAGS) & set(cv["dlog"]["tags"])
    cv["dlog"]["tags"].update(TAGS)
    cv["film_grain"]["labels"].update({k: hex(v) for k, v in dict(UL, **GL).items()})
    cv["grain_type"] = {"doc": "114/116", "row": {"item": hex(T_ITEM), "label": T_LABEL, "values": list(T_LABELS)},
                        "per_mode": {"block": hex(PB5), "magic": hex(MAGIC5)}, "k_by_type": list(KT),
                        "gain_by_type": {str(k): list(v) for k, v in GAIN_T.items()}, "boost_byte": hex(BOOST), "fill_counter": hex(CNT), "temp_id": hex(TEMP_ID)}
    cv["edits"] = cv["edits"] + ["%s: Grain Type row (Fine / Medium / Coarse / X-Coarse) per picture mode, Grain renamed "
                                 "Grain Intensity; engine: CPU-filled small grain + stage-1025 enlarge x2 / x4 / x6, random fill offset, gains "
                                 "x2.0 / x2.5 / x3.0 by type (GTUI %d B at 0x%x, GTYPE %d B at 0x%x)" % (tag, len(blob), UI_OFF, len(code), GT_OFF)]
    out = os.path.join(V.HERE, "dev", "caves", out_name)
    json.dump(cv, open(out, "w"), indent=1)
    print("wrote", out, "GTUI", len(blob), "GTYPE", len(code), " ".join("%s=%s" % (k, hex(v)) for k, v in dict(UL, **GL).items()))


PUTB = PUTV = None
if __name__ == "__main__":
    main()
