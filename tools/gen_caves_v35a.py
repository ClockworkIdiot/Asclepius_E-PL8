#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
# Copyright (C) 2026 ClockworkIdiot
"""v35f (= v35a + the review fixes, the slider fix, the dial look-slot fix and Reset All Looks below) = v34e + per-look settings stage S2 (doc 116-per-look-settings-research, sections 3 and 5; doc 121).

S1 (v34e) keeps every look's and base's Contrast / Sharpness / Saturation / Gradation / Color Filter / Monochrome Color
in store PL8P and swaps them into the base's own items ("engine items") at a picture-mode change. The settings pages
still showed the engine items, so a page edited whichever entity was active (v34b camera note). S2:

WINDOWS: six spare items (unused WB-compensation elements, empty records, doc 105) stand in for the engine items on
every base settings page: W_C 0x2df, W_S 0x2e4, W_SAT 0x2e5, W_GRAD 0x2f8, W_FILT 0x2f9, W_TONE 0x2fa (field order
of a PL8P entry). Allowed values: C / S / Sat the stock -2..+2 list (as item 0x78), Gradation 0..3 (the rows' GUI
values), Filter / Toning 0..4. C / S / Sat are added to both popup flag lists (0x7e61196c, 0x7e612534; the stock
Contrast / Sharpness / Saturation items are in both, Gradation / Filter / Toning in neither), so their popups look
like stock.
- Rows: on the five base pages (Vivid, Natural, Muted, Portrait, Monotone) the view rows, popups and cursor item lists
  carry the window ids instead of the engine ids. Monotone's Color Filter / Monochrome Color rows open their own screens
  0x1e1 / 0x1e2 = {view type 5, W_FILT / W_TONE, frame 0x1b, explanation key 5 / 6} (as stock 0x12 / 0x13 for items
  0x80 / 0x81): the type-8 screen table (DLOGSCR copy, 241) is relocated with 2 entries more, and Monotone's Right
  transitions {1, item, 0, 8, screen, 0} are relocated with the window ids and new screens. Data only.
- WOPEN (hook V, before VIEWH2 / VIEWH): Right / OK on the Picture Mode list (controller page 3), d0 = highlighted GUI
  value: entry = look slot (29..46 -> 5..22) or base (G2B); if it is the ACTIVE entry, FLUSH it first (the engine items
  may have changed by SCP / Live Control / a Reset); then each window := entry field (range-checked, default if bad)
  through the GUI set API, with GUARD set so the windows' own on-change does nothing. Sets PAGE.
- WSAVE (record +24 of each window, via WCOMMON): only if PAGE is set and GUARD is not: entry = VIEW (the page being
  shown, PB3+0x34, as the Grain rows); field := window value (both aliases); if the entry is ACTIVE (P/A/S/M only, S1)
  and its base has that item, write through to the engine item via the item setter (its stock on-change re-applies
  the picture, as an SCP edit).
- PAGE is cleared by every picture-mode change (LOADC4 before LOADC3) and by both bulk-restore hooks (HKP before HK_MY /
  HK_MM), so the stock +24 sweeps after a restore or at power-on never store window values (they would be stale).
LOOK-ONLY PAGES (doc 116 section 5): built by the plumbing (it knows each look's base): plumbing step 14 (flag
`look_pages`): kind-0xE records and view descriptors relocated and extended, one each per look {id 0x80 + slot - 1,
controller page = base's, view = new}, view = base's descriptor (window rows) with title {4, NAME_DONOR[slot]} = the
look's name; the Picture Mode list's Right transition of each look points at its own record. This file supplies
cv["look_pages"] (the base descriptors as the caves leave them, the region for the tables).

Review v35a (FAIL, fixed in v35b): #1 the look-page view table was copied from stock, losing the plumbing's Picture Mode
menu list (view 1): now built from the caves image and the plumbing overlays its own earlier writes; #2 the row popup
style table 0x7e6532a4 ((view, item) -> style; C / S / Sat = style 2) gets the windows on views 3-7 and on look views
0x80-0x91 (relocated, 46 -> 114); #3 WOPEN clears PAGE on any Right on the Picture Mode list before the entry check.

v35b camera test (user, 19:50): pages 1-3 fine; on the settings pages the Contrast / Sharpness sliders are inverted (+2 picked
-> -2 shown). Cause (static): the 105-entry item list 0x7e611a12, read by 12 GUI list builders (each `mov list,aN` ... `cmp
105`), holds the stock C / S / Sat items of every base; membership takes a different list-building path. v35c: the list is
relocated with the C / S / Sat windows appended (12 pointers, 12 counts 105 -> 108).

v35c camera test (user, 19:58; log): P -> ART with Cool Slide (slot 8) active gave picture mode 27 (ART14): the
mode dial keeps item 0x6f (picture mode) per dial position (per-mode lists 0x7dc988c8, bank 1 in most SCN / ART keys)
but the look slot 0x316 is in no per-mode list, so every position shares one slot and {raw mode, slot} matched no tblA
row; choosing an art filter set the slot 0, so P came back as its base (Natural). Pre-existing (docs 119 / 120).
v35d: entry 399 of every per-mode list (spare duplicate 0x2fd since v34d) -> 0x316 with the bank of 0x6f in that list
(27 lists); entry {0x2fd, 0} of the 54 SCN / AP / ART preset lists that also preset 0x6f -> {0x316, 0} (slot 0 on
entering them; v35e, review v35d #1: the 2 lists without a 0x6f preset (0x7dc88a9c, 0x7dc8bd84) keep {0x2fd, 0}, else
P's look was lost after those positions). Data only,
no new log tags: 0x0301 / 0x0010 / 0x8606 show the result. Myset recall now also takes 0x316 from the same bank as 0x6f.

v35f: Custom Menu J. Utility > Reset All Looks (user, 21:47: bulk reset for testing): see reset_all() below.

v35g camera test (user, 22:03; log): Reset All Looks in ART, back to P -> Cool Slide still +2: the return restored P's
own bank copy (+2) and SWAP adopted it (0x0602). v35h: RALL outside P/A/S/M sets PL8P +7 = 0x5a; RCHK (from LOADC4) at
the next P/A/S/M picture-mode change clears BULK and the flag, so SWAP loads the entry (0x060f). Also: the dial
position entered with a Myset-5 recall (0x8604 0x5ff, list 0x7dc9ac36) lacked the look slot -> ART14 / raw Monotone +
slot 8; v35h puts 0x316 in that list too (entry 388, the 0x2fd duplicate since v34e).

v35i / v35j (looks hidden outside P/A/S/M via a hook on the availability lookup 0x7dbe7ba0) were removed (user, 22:36):
items 26 / 109 do not tell the ART position from P, and the availability re-check forced Natural during dial changes.
Looks stay selectable in ART, where they work as in P. The output of this generator is v35h.

v35k (user, 22:39): one-shot reset on the first start after flashing, a yes/no build option (epl8mods.py
--reset-looks-on-flash, default yes; web UI later). FLASHCHK (block RALL + 4, after the STAMP word; called by LOADC4 before RCHK):
if the build stamp (STAMP word, written by the builder; 0 = off) differs from PL8P +0xE8, run RALLB (the Reset All Looks
core, shared with the menu) once and store the stamp. Basic 0x0610.

DLOG (0x06xx): Basic 0x0608 page opened (entry << 8 | ACTIVE), 0x0609 window stored (entry << 16 | field << 8 | value),
0x060a written through (engine item << 8 | value), 0x060d window value out of range (field << 8 | value);
Verbose 0x860b window change ignored (field << 8 | reason 1 no page open, 3 page is not a per-look entry),
0x860c window loaded (entry << 16 | field << 8 | value).
"""
import json, os, struct, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import gen_caves_v27e as V     # noqa: E402
import gen_caves_v31b as R     # noqa: E402

B, Asm, D2, D3, A2, A3 = V.B, V.Asm, V.D2, V.D3, V.A2, V.A3
UNC, VIEW, VALID, NIDX = V.UNC, V.VIEW, V.VALID, V.NIDX
ALL = D2 | D3 | A2 | A3

S2_OFF, S2_LIMIT = 0xea400, 0xed000            # block PS2 (doc-68 run, after DLOGA)
LP_OFF, LP_LIMIT = 0xed000, 0xee000            # left blank for plumbing step 14 (look-only page tables)
PL = 0x609faac0 + 0x1F100                      # PL8P (S1)
PAGE, PAGE_MAGIC = 0xbda613b0, 0x45474150      # 'PAGE' (uncached gap RAM, next to BULK 0xbda613a4)
GUARD, GUARD_MAGIC = 0xbda613b4, 0x44524147    # 'GARD'
BULK = 0xbda613a4                              # S1 bulk-restore flag (v34e)
RESET_PEND = 0x5a                              # (v35h) PL8P +7: Reset All Looks ran outside P/A/S/M
WIN = (0x2df, 0x2e4, 0x2e5, 0x2f8, 0x2f9, 0x2fa)   # C, S, Sat, Grad, Filter, Toning
WREC = (107, 113, 117, 127, 128, 129)              # their (empty) item records
ATTR0, NATTR = 0x7dcab5b8, 614
CSS_LIST = 0x7dcaa952                          # stock s16 -2..+2 (item 0x78's allowed list)
FLAG1, FLAG1_N, FLAG1_PTR, FLAG1_CNT = 0x7e61196c, 83, 0x7e2fd9b6, 0x7e2fd9cb
FLAG2, FLAG2_N, FLAG2_PTR, FLAG2_CNT = 0x7e612534, 106, 0x7e2fd9d9, 0x7e2fd9ee
TOT, SCR_ENT = 0x7e6230a8, 0x7e6230ac         # table of tables; entry 0 (type 8) ptr / count
SCR_F, SCR_T = 0x1e1, 0x1e2
MONO_CTRL = 0x7e5578a0
ENGINE = {   # base page -> (field -> engine item) as on the stock pages
    "Vivid": {0: 0x75, 1: 0x76, 2: 0x77, 3: 0x138},
    "Natural": {0: 0x78, 1: 0x79, 2: 0x7a, 3: 0x139},
    "Muted": {0: 0x7b, 1: 0x7c, 2: 0x7d, 3: 0x13a},
    "Portrait": {0: 0xb5, 1: 0xb6, 2: 0xb7, 3: 0x13b},
    "Monotone": {0: 0x7e, 1: 0x7f, 3: 0x13c, 4: 0x80, 5: 0x81},
}
BASE_GUI = {"Vivid": 0, "Natural": 1, "Muted": 2, "Portrait": 5, "Monotone": 3}
VIEW_LOOKUP_TBL, VIEW_LOOKUP_CNT, NVIEW = 0x7e370fe6, 0x7e370ffc, 53
STY, STY_N, STY_PTR, STY_CNT = 0x7e6532a4, 46, 0x7e37170b, 0x7e371733   # row popup style by (view, item): {u16 view, u16 item, u16 item, u16 style}
IL3, IL3_N = 0x7e611a12, 105                 # GUI item list read by 12 list builders (cmp 105); holds the stock C / S / Sat items
IL3_REFS = (0x7e2fdabb, 0x7e2fdd5f, 0x7e2fdfe8, 0x7e2fe4fc, 0x7e2fe746, 0x7e2ff08c, 0x7e2ff3d1, 0x7e2ffd53, 0x7e2fffa2,
            0x7e3009a5, 0x7e300c7f, 0x7e300fa4)
LOOK_ID0, NSLOT = 0x80, 18
# (v35f) Custom Menu J > Reset All Looks
RA_ITEM, RA_REC, RA_LABEL, RA_SCR, RA_KEY = 0x2fb, 131, 2421, 0x1e3, 0x33   # spare item, its empty record, donor string (lever help), screen, explanation key
RA_OFF, RA_LIMIT = 0xee000, 0xeefe0
STAMP_AT = 0x609faac0 + 0x1F100 + 0xE8      # (v35k) PL8P +0xE8: build stamp of the last first-start reset (after the entries
                                            # +8..+0xC0 and the S3 slot-identity table planned at +0xC0..+0xE4)
RA_VALUES = ((0, b"No"), (1, b"Yes"))
RA_HELP = ((0, b"Keep current look settings."), (1, b"All looks and modes to default"))
STORES = ((0x609faac0 + 0x1F040, 0x48384c50), (0x609faac0 + 0x1F080, 0x41384c50), (0x609faac0 + 0x1F0C0, 0x54384c50))   # Grain, Halation, Grain Type                    # look-only views / kind-0xE records 0x80 + slot - 1 (plumbing step 14)

TAGS = {
    "0x0608": "per-look settings page opened (Right / OK on the Picture Mode list), value = entry << 8 | ACTIVE (entries: 0-4 bases Vivid, Natural, Muted, Monotone, Portrait; 5-22 look slots 1-18; 255 none)",
    "0x0609": "per-look settings window stored from a settings page, value = entry << 16 | field << 8 | value (fields 0 Contrast, 1 Sharpness, 2 Saturation, 3 Gradation, 4 Color Filter, 5 Monochrome Color; value as a signed byte)",
    "0x060a": "per-look settings: page edit of the ACTIVE entry written through to the engine item, value = engine item << 8 | value",
    "0x060d": "per-look settings window value out of range, not stored, value = field << 8 | value",
    "0x860b": "per-look settings window change ignored, value = field << 8 | reason (1 no settings page open: sweep / restore / load; 3 page is not a per-look entry)",
    "0x060e": "Reset All Looks (Custom Menu J): every per-look settings entry, Grain, Halation and Grain Type set to default, value = ACTIVE entry (reloaded if valid)",
    "0x060f": "Reset All Looks made outside P/A/S/M applied at the next P/A/S/M picture-mode change (entries loaded, restored values not adopted), value = 1",
    "0x0610": "first start after flashing: every look reset to default (one-shot, build option --reset-looks-on-flash), value = build stamp",
    "0x860c": "per-look settings window loaded on page open, value = entry << 16 | field << 8 | value",
}
PUTB = PUTV = None
RCHK_RELOAD = False   # (v35q) True: RCHK also reloads the five bases (main(..., rchk_reload=True))


def site(a, tag, load):
    R.site(a, tag, load, PUTB, PUTV)


def u32(v): return struct.pack("<I", v).hex()


def attr_of(p0, item):
    hits = [ATTR0 + 20 * k for k in range(NATTR) if struct.unpack_from("<H", p0, ATTR0 + 20 * k - B)[0] == item]
    assert len(hits) == 1, (hex(item), hits)
    return hits[0]


def code(va0, L, lab, viewh2):
    a = Asm(va0)
    n = [0]
    def jmpl(t):
        a.fix.append((len(a.c), ("j", t))); a.e(0xdc, 0, 0, 0, 0)
    def brl(op_inv, t):
        n[0] += 1; s = "_s%d" % n[0]; a.br(op_inv, s); jmpl(t); a.L(s)
    def store_abs(v, at):                                           # mov v,d0 ; mov d0,(at)
        a.imm(0xcc, v); a.e(0xfc, 0x81, *struct.pack("<I", at))
    def entry_of_d0(bad):                                           # d0 = GUI value -> d2 = entry 0..22, else jump bad
        n[0] += 1; t = "_e%d" % n[0]
        a.e(0x82); a.e(0x2a, (-29) & 0xff); a.e(0xaa, 18); a.br(0xc4, t + "lk")   # d2 = g - 29 ; unsigned < 18 -> look
        a.e(0xa0, 0x08); brl(0xc4, bad)                             # base: g < 8 (unsigned) else bad
        a.imm(0xdc, L["G2B"]); a.e(0xf1, 0x60); a.e(0xf0, 0x48)     # movbu G2B[g],d2
        a.e(0xaa, 0x05); brl(0xc4, bad)                             # entry < 5 (0xff = no entry) else bad
        a.br(0xca, t + "ok")
        a.L(t + "lk"); a.e(0x2a, 0x05)                              # d2 = 5 + slot - 1
        a.L(t + "ok")
    # ---- data ----
    a.L("WIT"); a.e(*struct.pack("<6H", *WIN)); a.align()
    a.L("GRADL"); a.e(*struct.pack("<4h", 0, 1, 2, 3)); a.align()
    a.L("FTL"); a.e(*struct.pack("<5h", 0, 1, 2, 3, 4)); a.align()

    # ---- WOPEN(d0 = GUI value of the page being opened). call [d2,d3,a2,a3],20 ----
    a.L("WOPEN")
    a.e(0x81)                                                       # d1 = GUI value (store_abs uses d0)
    store_abs(0, PAGE)                                              # (review v35a #3) any Right on the list clears PAGE
    a.e(0x84)                                                       # d0 = GUI value
    entry_of_d0("wo_x")
    store_abs(PAGE_MAGIC, PAGE)
    a.call(lab["ENSURE"], ALL, 20)
    site(a, 0x0608, b"\xfc\xdc" + struct.pack("<I", PL) + bytes.fromhex("f84004" "89" "f8c108" "f214"))   # entry << 8 | ACTIVE
    a.imm(0xdc, PL); a.e(0xf8, 0x40, 0x04); a.e(0xa8); brl(0xc8, "wo_nf")   # ACTIVE == entry -> flush first
    a.e(0xf8, 0x44, 0x05)                                           # d1 = ACTIVE's base
    a.call(lab["FLUSH"], ALL, 20)
    a.L("wo_nf")
    store_abs(GUARD_MAGIC, GUARD)
    a.e(0x0c)                                                       # d3 = field 0
    a.L("wo_l")
    a.imm(0xdc, PL); a.e(0x88); a.e(0xf8, 0xc0, 0x03); a.e(0xf1, 0x60); a.e(0xf1, 0x6c)
    a.e(0xf8, 0x44, 0x08); a.e(0x11)                                # d1 = (s8) entry byte
    a.imm(0xdc, L["MINT"]); a.e(0xf1, 0x6c); a.e(0xf0, 0x40); a.e(0x10)
    a.e(0xa1); a.br(0xc0, "wo_bad")                                 # d1 < min
    a.imm(0xdc, L["MAXT"]); a.e(0xf1, 0x6c); a.e(0xf0, 0x40); a.e(0x10)
    a.e(0xa1); a.br(0xc1, "wo_bad")                                 # d1 > max
    a.br(0xca, "wo_set")
    a.L("wo_bad")
    a.imm(0xdc, L["DEFT"]); a.e(0xf1, 0x6c); a.e(0xf0, 0x44); a.e(0x11)
    a.L("wo_set")
    site(a, 0x860c, bytes.fromhex("88" "f8c008" "f21c" "f8c008" "5908" "f8e1ff" "f214"))   # entry << 16 | field << 8 | value
    a.imm(0xdc, a.addr("WIT")); a.e(0x8c); a.e(0xe0); a.e(0xf1, 0x60); a.e(0xf0, 0x60)    # d0 = WIT[field]
    a.call(V.GUI_SET, D2 | D3, 16)
    a.e(0x4c); a.e(0xaf, 0x06); brl(0xc2, "wo_l")                  # inc d3 ; cmp 6,d3 ; blt
    store_abs(0, GUARD)
    a.L("wo_x")
    a.e(0xdf, 0xf0, 0x14)
    a.align()

    # ---- WCOMMON(d0 = field): a window's on-change. call [d2,d3,a2,a3],20 ----
    a.L("WCOMMON")
    a.e(0x83)                                                       # d3 = field
    a.e(0xfc, 0xa4, *struct.pack("<I", PAGE)); a.imm(0xc8, PAGE_MAGIC); a.br(0xc8, "wc_pg")
    site(a, 0x860b, bytes.fromhex("8c" "f8c008" "2801"))             # field << 8 | 1
    a.e(0xdf, 0xf0, 0x14)
    a.L("wc_pg")
    a.e(0xfc, 0xa4, *struct.pack("<I", GUARD)); a.imm(0xc8, GUARD_MAGIC); a.br(0xc9, "wc_gd")
    a.e(0xdf, 0xf0, 0x14)                                           # our own load: nothing to do
    a.L("wc_gd")
    a.imm(0xdc, VIEW); a.e(0xf8, 0x44, 0x01); a.e(0xa5, VALID); brl(0xc8, "wc_nv")
    a.e(0xf0, 0x40)                                                 # d0 = VIEW
    entry_of_d0("wc_nv")
    a.call(lab["ENSURE"], ALL, 20)
    a.imm(0xdc, a.addr("WIT")); a.e(0x8c); a.e(0xe0); a.e(0xf1, 0x60); a.e(0xf0, 0x60)
    a.call(V.ITEM_GET, ALL, 20)
    a.e(0x18); a.e(0x81)                                            # exth d0 ; d1 = value
    a.imm(0xdc, L["MINT"]); a.e(0xf1, 0x6c); a.e(0xf0, 0x40); a.e(0x10)
    a.e(0xa1); a.br(0xc0, "wc_bad")
    a.imm(0xdc, L["MAXT"]); a.e(0xf1, 0x6c); a.e(0xf0, 0x40); a.e(0x10)
    a.e(0xa1); a.br(0xc1, "wc_bad")
    a.br(0xca, "wc_st")
    a.L("wc_bad")
    site(a, 0x060d, bytes.fromhex("8c" "f8c008" "5908" "f8e1ff" "f214"))   # field << 8 | value
    a.e(0xdf, 0xf0, 0x14)
    a.L("wc_st")
    for base in (PL, PL + UNC):                                     # entry byte := value
        a.imm(0xdc, base); a.e(0x88); a.e(0xf8, 0xc0, 0x03); a.e(0xf1, 0x60); a.e(0xf1, 0x6c)
        a.e(0xf8, 0x54, 0x08)                                       # movbu d1,(8,a0)
    site(a, 0x0609, bytes.fromhex("88" "f8c008" "f21c" "f8c008" "5908" "f8e1ff" "f214"))
    a.imm(0xdc, PL); a.e(0xf8, 0x40, 0x04); a.e(0xa8); brl(0xc8, "wc_x")    # not ACTIVE -> done
    a.e(0xf8, 0x40, 0x05); a.e(0xa0, 0x05); brl(0xc4, "wc_x")       # ACTIVE's base < 5
    a.imm(0xdc, L["ITEMPTR"]); a.e(0x54); a.e(0xf1, 0x60); a.e(0xf0, 0x00)   # a0 = ITEMS[base]
    a.e(0x8c); a.e(0xe0); a.e(0xf1, 0x60); a.e(0xf0, 0x60)          # d0 = engine item for this field
    a.e(0xa0, 0x00); brl(0xc9, "wc_x")
    site(a, 0x060a, bytes.fromhex("f8c008" "5908" "f8e1ff" "f214"))   # item << 8 | value
    a.call(V.ITEM_SETTER, D2 | D3 | A2, 16)
    a.L("wc_x")
    a.e(0xdf, 0xf0, 0x14)
    a.L("wc_nv")
    site(a, 0x860b, bytes.fromhex("8c" "f8c008" "2803"))             # field << 8 | 3
    a.e(0xdf, 0xf0, 0x14)
    a.align()

    # ---- WS0..WS5: record +24 of each window (entered by calls; add -8 / ret [],8, as TSAVE) ----
    for k in range(6):
        a.L("WS%d" % k)
        a.e(0xf8, 0xfe, 0xf8); a.e(0x80, k)
        jmpl("WSC")
        a.align()
    a.L("WSC")
    a.calll("WCOMMON", ALL, 20)
    a.e(0x00); a.e(0xdf, 0x00, 0x08)
    a.align()

    # ---- VIEWH3: hook V target. Picture Mode list (page 3): WOPEN, then VIEWH2 (Grain Type) -> VIEWH (Grain) ----
    a.L("VIEWH3")
    a.e(0xf8, 0xfe, 0xec)
    a.e(0x42, 0x04); a.e(0x46, 0x08); a.e(0x43, 0x0c); a.e(0x47, 0x10)
    a.e(0x5c, 0x24); a.e(0xf8, 0x04, 0x48)                         # a0 = controller ; d1 = page
    a.e(0xa5, V.PM_LIST_PAGE); a.br(0xc9, "v3_x")
    a.e(0xa0, NIDX - 1); a.br(0xc5, "v3_x")
    a.calll("WOPEN", ALL, 20)
    a.L("v3_x")
    a.e(0x58, 0x04); a.e(0x59, 0x08); a.e(0x5c, 0x0c); a.e(0x5d, 0x10)
    a.e(0xf8, 0xfe, 0x14)
    a.jmp(viewh2)
    a.align()

    # ---- LOADC4: item 0x6f on-change -> PAGE := 0, then LOADC3 (S1 swap, LOADC2) ----
    a.L("LOADC4")
    a.e(0xf8, 0xfe, 0xf8)                                           # add -8,sp
    a.call(B + RA_OFF + 4, ALL, 20)                                 # (v35k) FLASHCHK (block RALL + 4): one-shot reset after flashing
    a.calll("RCHK", ALL, 20)                                        # (v35h) reset made outside P/A/S/M pending?
    a.e(0xf8, 0xfe, 0x08)                                           # add 8,sp
    store_abs(0, PAGE)
    a.jmp(lab["LOADC3"])
    a.align()
    # ---- RCHK (v35h): if Reset All Looks ran outside P/A/S/M (PL8P +7 == 0x5a) and this picture-mode change is in
    #      P/A/S/M: BULK := 0 (so SWAP loads the entry instead of adopting the restored engine items), flag := 0. ----
    a.L("RCHK")
    a.imm(0xdc, PL); a.e(0xf8, 0x40, 0x07); a.e(0xa0, RESET_PEND); brl(0xc8, "rc_x")
    a.call(lab["ISPASM"], ALL, 20); a.e(0xa0, 0x00); brl(0xc9, "rc_x")
    store_abs(0, BULK)
    if RCHK_RELOAD:                                                 # (v35q, review v35o #2) every base's engine items :=
        for b in range(5):                                          # its (default) entry, as RALLB does, so a later
            a.e(0x80, b); a.e(0x85, b); a.call(lab["LOADE"], ALL, 20)   # bulk restore cannot adopt pre-reset values
    a.e(0x80, 0x00)
    for base in (PL, PL + UNC):
        a.imm(0xdc, base); a.e(0xf8, 0x50, 0x07)                   # flag := 0
    site(a, 0x060f, b"\x80\x01")
    a.L("rc_x")
    a.e(0xdf, 0xf0, 0x14)
    a.align()
    # ---- HKP_MY / HKP_MM: bulk restore entry -> PAGE := 0, then the S1 hooks (registers and flags kept) ----
    for nm in ("MY", "MM"):
        a.L("HKP_" + nm)
        a.e(0xf8, 0xfe, 0xf8); a.e(0x42, 0x04)                     # add -8,sp ; mov d0,(4,sp)
        a.e(0x2c, 0x00, 0x00)                                       # mov 0,d0 (no flags)
        a.e(0xfc, 0x81, *struct.pack("<I", PAGE))
        a.e(0x58, 0x04); a.e(0xf8, 0xfe, 0x08)
        a.jmp(lab["HK_" + nm])
        a.align()
    return a


def finish(a):
    for i, (pos, nm) in enumerate(a.fix):
        if isinstance(nm, tuple) and nm[0] == "call":
            a.fix[i] = (pos, ("j", nm[1]))
    return bytes(a.done())


def reset_all(cv, p0, img, lab, find, tag, menu=True):
    """(v35f) Custom Menu J. Utility > Reset All Looks: a row with its own page (No / Yes), as Diagnostic Log (doc 118).
    Yes -> RAS (item 0x2fb on-change): every PL8P entry (bases and looks) := defaults (C / S / Sat 0, Gradation Normal,
    Filter None, Toning N; bytes 6-7 kept), Grain / Halation / Grain Type bytes of all 48 modes := 0 (if the store is
    initialised); the item is first set back to 0 (No); every base's engine items := its (default) entry and the ACTIVE entry
    reloaded (LOADE, base range-checked), so a reset outside P/A/S/M holds too; PAGE cleared (v35g: review v35f #1-#3). 0x2fb is taken out of every bulk list (Myset, Reset/recall, per-mode, preset; replaced by spare 0x2fc, already
    in each), so only the menu sets it; the stock +24 sweeps see 0 and do nothing."""
    import gen_caves_dlog2 as G
    ew = cv["extra_writes"]
    rd = lambda va, n, f="I": struct.unpack_from("<%d%s" % (n, f), img, va - B)
    REC0 = V.REC0
    assert p0[REC0 + 60 * RA_REC - B:REC0 + 60 * RA_REC + 60 - B] == struct.pack("<I", RA_ITEM) + bytes(56)
    at = attr_of(p0, RA_ITEM)
    assert p0[at - B:at - B + 20].hex() == struct.pack("<H", RA_ITEM).hex() + "8000a8a7ca7d000000001e00020001040000"
    for va in (REC0 + 60 * RA_REC, at):
        assert not find(lambda w: va <= w["va"] < va + 60)
    assert all(s_["id"] != RA_LABEL for s_ in cv["extra_strings"])
    # current J state (DLOG relocated everything once)
    pj = rd(G.PAGE_J, 5); nj = pj[0] >> 16; assert pj[0] & 0xffff == 0x84f and nj == G.NJ + 1
    c = rd(G.CPE_J, 9); assert c[:5] == (0x3c, 4, 0x49, G.POPS_J, G.NPOP_J)
    nexp = img[G.EXPL_BOUND + 1 - B]; expl = rd(G.EXPL_SITE + 2, 1)[0]
    assert nexp == G.NEXPL + 1 and rd(expl + 24 * G.NEXPL, 1, "H")[0] == G.EXPL_KEY
    ex = bytes(img[expl - B:expl - B + 24 * nexp])
    assert RA_KEY not in [struct.unpack_from("<H", ex, 24 * k)[0] for k in range(nexp)] and RA_KEY == nexp
    dl_e = struct.unpack_from("<HH5I", ex, 24 * G.NEXPL)
    VA = B + RA_OFF
    assert all(x == 0xff for x in p0[RA_OFF:RA_LIMIT])
    for k_, b_ in cv["blocks"].items():
        e_ = b_["file_off"] + len(bytes.fromhex(b_["hex"])); assert e_ <= RA_OFF or b_["file_off"] >= RA_LIMIT, k_
    labs = {k: int(v, 16) for k, v in cv["per_look"]["labels"].items()}

    def build(addrs):
        a = Asm(VA)
        n = [0]
        def jmpl(t):
            a.fix.append((len(a.c), ("j", t))); a.e(0xdc, 0, 0, 0, 0)
        def brl(op_inv, t):
            n[0] += 1; s_ = "_s%d" % n[0]; a.br(op_inv, s_); jmpl(t); a.L(s_)
        # ---- STAMP (v35k): build stamp at the block's first word (fixed address VA), patched by epl8mods.py
        #      --reset-looks-on-flash (0 = option off). FLASHCHK follows at VA + 4 (LOADC4 calls it there). ----
        a.L("STAMP"); a.e(0, 0, 0, 0)
        # ---- FLASHCHK. call [d2,d3,a2,a3],20: if STAMP != 0 and != PL8P +0xE8, run the reset core once and store the
        #      stamp. Runs at every picture-mode change, including the power-on sweep. ----
        a.L("FLASHCHK")
        a.e(0xfc, 0xa4, *struct.pack("<I", VA))                       # mov (STAMP),d0
        a.e(0xa0, 0x00); brl(0xc9, "fc_x")                            # 0 -> option off
        a.e(0xfc, 0xa5, *struct.pack("<I", STAMP_AT)); a.e(0xa4); brl(0xc9, "fc_x")   # mov (stored),d1 ; cmp d1,d0 ; equal -> done
        a.calll("RALLB", ALL, 20)
        a.e(0xfc, 0xa4, *struct.pack("<I", VA))                       # mov (STAMP),d0
        a.e(0xfc, 0x81, *struct.pack("<I", STAMP_AT)); a.e(0xfc, 0x81, *struct.pack("<I", STAMP_AT + UNC))
        site(a, 0x0610, b"")                                          # value = stamp (in d0)
        a.L("fc_x")
        a.e(0xdf, 0xf0, 0x14)
        a.align()
        # ---- RAS: record +24 (entered by calls) ----
        a.L("RAS")
        a.e(0xf8, 0xfe, 0xf8)
        a.calll("RALL", ALL, 20)
        a.e(0x00); a.e(0xdf, 0x00, 0x08)
        a.align()
        # ---- RALL (menu: Yes). call [d2,d3,a2,a3],20 ----
        a.L("RALL")
        a.imm(0xcc, RA_ITEM); a.call(V.ITEM_GET, ALL, 20)
        a.e(0x18); a.e(0xa0, 0x01); brl(0xc8, "ra_x")               # exth d0 ; value == 1 ?
        a.imm(0xcc, RA_ITEM); a.e(0x04)                               # (review v35f #2) item := 0 (No) first
        a.call(V.GUI_SET, D2 | D3, 16)
        a.calll("RALLB", ALL, 20)
        a.L("ra_x")
        a.e(0xdf, 0xf0, 0x14)
        a.align()
        # ---- RALLB: the reset itself (menu and first start after flashing). call [d2,d3,a2,a3],20 ----
        a.L("RALLB")
        a.call(labs["ENSURE"], ALL, 20)
        site(a, 0x060e, b"\xfc\xdc" + struct.pack("<I", PL) + bytes.fromhex("f84004"))
        a.e(0x8a, 0x08)                                               # d2 = offset of entry 0
        a.L("ra_e")
        a.e(0x0c)                                                     # d3 = field 0
        a.L("ra_f")
        a.imm(0xdc, labs["DEFT"]); a.e(0xf1, 0x6c); a.e(0xf0, 0x44)   # d1 = DEFT[field]
        for base in (PL, PL + UNC):
            a.imm(0xdc, base); a.e(0xf1, 0x68); a.e(0xf1, 0x6c); a.e(0xf0, 0x54)   # movbu d1,(entry + field)
        a.e(0x4c); a.e(0xaf, 0x06); a.br(0xc0, "ra_f")
        a.e(0x2a, 0x08); a.e(0xfa, 0xca, *struct.pack("<H", 8 + 8 * 23)); brl(0xc2, "ra_e")   # add 8,d2 ; cmp ; bge -> done
        for i, (pb, mg) in enumerate(STORES):
            a.e(0xfc, 0xa4, *struct.pack("<I", pb)); a.imm(0xc8, mg); a.br(0xc9, "ra_n%d" % i)   # store initialised?
            a.e(0x04); a.e(0x8f, 0x04)                                # d1 = 0 ; d3 = 4
            a.L("ra_z%d" % i)
            for base in (pb, pb + UNC):
                a.imm(0xdc, base); a.e(0xf1, 0x6c); a.e(0xf0, 0x54)   # movbu d1,(pb + d3)
            a.e(0x4c); a.e(0xaf, 0x04 + NIDX); a.br(0xc0, "ra_z%d" % i)
            a.L("ra_n%d" % i)
        for b in range(5):                                            # (review v35f #3) every base's engine items := defaults,
            a.e(0x80, b); a.e(0x85, b); a.call(labs["LOADE"], ALL, 20)   # so a reset outside P/A/S/M is not adopted back
        a.imm(0xdc, PL); a.e(0xf8, 0x40, 0x04); a.e(0xf8, 0x44, 0x05)   # d0 = ACTIVE, d1 = its base
        a.e(0xa0, 23); a.br(0xc4, "ra_av")                            # ACTIVE < 23 -> reload it
        a.e(0x80, RESET_PEND)                                         # (v35h) none (outside P/A/S/M): mark the reset
        for base in (PL, PL + UNC):                                   # pending, so the next P/A/S/M picture-mode change
            a.imm(0xdc, base); a.e(0xf8, 0x50, 0x07)                  # loads the entries (RCHK) instead of adopting
        a.br(0xca, "ra_na")
        a.L("ra_av")
        a.e(0xa5, 5); a.br(0xc6, "ra_na")                             # (review v35f #1) base >= 5 -> skip
        a.call(labs["LOADE"], ALL, 20)
        a.L("ra_na")
        a.imm(0xcc, 0); a.e(0xfc, 0x81, *struct.pack("<I", PAGE))     # PAGE := 0
        a.e(0xdf, 0xf0, 0x14)
        a.align()
        # ---- data ----
        a.align(4); a.L("VALS"); vals_at = len(a.c); a.e(*bytes(12 * len(RA_VALUES)))
        vs = []
        for v, t in RA_VALUES:
            vs.append(len(a.c)); a.e(*(t + b"\0"))
        hs = []
        for v, t in RA_HELP:
            assert len(t) <= 32
            hs.append(len(a.c)); a.e(*(t + b"\0"))
        a.align(4); a.L("HELP"); help_at = len(a.c); a.e(*bytes(12 * len(RA_HELP)))
        a.L("TITLE"); a.e(*struct.pack("<HHI", 4, RA_LABEL, G.EXPL_NULL))
        a.align(2); a.L("ALLOWED"); a.e(*struct.pack("<2h", 0, 1))
        a.align(4); a.L("RECS"); recs_at = len(a.c)
        a.e(*img[pj[3] - B:pj[3] - B + 36 * nj]); a.e(*bytes(36))    # + the new row (patched below)
        a.align(4); a.L("EXPL"); expl_at = len(a.c)
        a.e(*ex); a.e(*bytes(24))
        for k in range(G.NVAR):
            cnt, ptr = rd(G.VAR_J + 8 * k + 2, 1, "H")[0], rd(G.VAR_J + 8 * k + 4, 1)[0]
            ids = list(rd(ptr, cnt, "H")); assert RA_ITEM not in ids
            a.align(2); a.L("JV%d" % k); a.e(*struct.pack("<%dH" % (cnt + 1), *(ids + [RA_ITEM])))
        new = struct.pack("<6I", 1, RA_ITEM, 0, 8, RA_SCR, 0)
        a.align(4); a.L("TRANS1"); a.e(*(img[c[5] - B:c[5] - B + 24 * c[6]] + new))
        a.align(4); a.L("TRANS2"); a.e(*(img[c[7] - B:c[7] - B + 24 * c[8]] + new))
        code = bytearray(finish(a))
        for i, (v, t) in enumerate(RA_VALUES):
            struct.pack_into("<iHHI", code, vals_at + 12 * i, v, 5, 0, VA + vs[i])
        for i, (v, t) in enumerate(RA_HELP):
            struct.pack_into("<iHHI", code, help_at + 12 * i, v, 5, 0, VA + hs[i])
        row = bytearray(img[pj[3] + 36 * (nj - 1) - B:pj[3] + 36 * nj - B])     # the Diagnostic Log row as template
        assert struct.unpack_from("<I", row, 0)[0] == 3 << 16 | 0x2e0
        struct.pack_into("<IIHHIHHI", row, 0, len(RA_VALUES) << 16 | RA_ITEM, len(RA_VALUES), 4, RA_LABEL, G.NULLP, 4, RA_LABEL, G.NULLP)
        struct.pack_into("<III", row, 24, VA + vals_at, 0, VA + vals_at)
        code[recs_at + 36 * nj:recs_at + 36 * nj + 36] = bytes(row)
        struct.pack_into("<HH5I", code, expl_at + 24 * nexp, RA_KEY, 0, a.addr("TITLE"), len(RA_VALUES), VA + vals_at, VA + help_at, dl_e[6])
        return a, bytes(code)
    a, code = build({})
    assert RA_OFF + len(code) <= RA_LIMIT
    cv["blocks"]["RALL"] = {"file_off": RA_OFF, "hex": code.hex()}
    if not menu:                                                    # (v35u, user 00:35) no menu row: the block keeps the
        assert a.addr("STAMP") == VA and a.addr("FLASHCHK") == VA + 4   # reset core RALLB for FLASHCHK; RAS / RALL / J data
        cv["per_look"]["reset_all"] = {"menu": None, "labels": {k: hex(a.addr(k)) for k in ("FLASHCHK", "STAMP", "RALLB")},
                                       "what": "Reset All Looks menu row removed (v35u); reset only after flashing (build option)"}
        cv["per_look"]["flash_reset"] = {"stamp_file_off": a.addr("STAMP") - B, "stored_at": hex(STAMP_AT),
                                         "option": "epl8mods.py --reset-looks-on-flash yes|no (default no)",
                                         "what": "one-shot look reset after flashing a build with a different stamp"}
        return
    one = lambda va: (lambda l: (len(l) == 1 or (_ for _ in ()).throw(AssertionError(hex(va)))) and l[0])(find(lambda w: w["va"] == va))
    w = one(G.PAGE_J); w["new"] = u32((nj + 1) << 16 | 0x84f); w["what"] += "; %s: + Reset All Looks (count %d)" % (tag, nj + 1)
    w = one(G.RECS_J); w["new"] = u32(a.addr("RECS")); w["what"] += "; %s: + Reset All Looks" % tag
    for k in range(G.NVAR):
        w = one(G.VAR_J + 8 * k + 2); cnt = struct.unpack("<H", bytes.fromhex(w["new"])[:2])[0]
        w["new"] = struct.pack("<HI", cnt + 1, a.addr("JV%d" % k)).hex(); w["what"] += "; %s: + 0x2fb" % tag
    w = one(G.CPE_J + 20)
    w["new"] = u32(a.addr("TRANS1")) + u32(c[6] + 1) + u32(a.addr("TRANS2")) + u32(c[8] + 1); w["what"] += "; %s: + {Reset All Looks -> screen 0x1e3}" % tag
    w = one(G.EXPL_SITE + 2); w["new"] = u32(a.addr("EXPL")); w["what"] += "; %s: + key 0x33 (Reset All Looks page)" % tag
    w = one(G.EXPL_BOUND + 1); assert w["new"] == "%02x" % nexp; w["new"] = "%02x" % (nexp + 1); w["what"] += "; %s: bound -> %d" % (tag, nexp + 1)
    ew.append({"va": REC0 + 60 * RA_REC + 24, "old": u32(0), "new": u32(a.addr("RAS")), "what": "%s: item 0x2fb on-change -> RAS (Reset All Looks)" % tag})
    ew.append({"va": at + 4, "old": u32(0x7dcaa7a8), "new": u32(a.addr("ALLOWED")), "what": "%s: item 0x2fb allowed values 0..1" % tag})
    ew.append({"va": at + 12, "old": "1e00", "new": "0400", "what": "%s: item 0x2fb allowed byte count" % tag})
    # 0x2fb out of every bulk list (-> spare 0x2fc, already in each)
    nrem = 0
    def rem(va, what):
        nonlocal nrem
        assert p0[va - B:va - B + 2] == struct.pack("<H", RA_ITEM) and not find(lambda w_: w_["va"] <= va < w_["va"] + len(bytes.fromhex(w_["new"])))
        ew.append({"va": va, "old": "fb02", "new": "fc02", "what": "%s: %s: 0x2fb (Reset All Looks) -> spare 0x2fc" % (tag, what)}); nrem += 1
    for tbl, stride in ((0x7dc988c8, 4), (0x7dc8c1e4, 8)):
        k = 0; seen = set()
        while True:
            a_, b_, ptr, cnt = struct.unpack_from("<HHIH", p0, tbl - B + 12 * k)
            if a_ == 0: break
            k += 1
            if ptr in seen: continue
            seen.add(ptr)
            its = [struct.unpack_from("<H", p0, ptr - B + stride * j)[0] for j in range(cnt)]
            assert its.count(RA_ITEM) <= 1 and (RA_ITEM not in its or 0x2fc in its)
            if RA_ITEM in its: rem(ptr + stride * its.index(RA_ITEM), "list 0x%x" % ptr)
    for L_, n_ in ((0x7dc9a89a, 462), (0x7dc9ac36, 452)):
        its = list(struct.unpack_from("<%dH" % n_, p0, L_ - B)); assert its.count(RA_ITEM) == 1 and 0x2fc in its
        rem(L_ + 2 * its.index(RA_ITEM), "list 0x%x" % L_)
    assert nrem == 85, nrem
    cv["extra_strings"] = cv["extra_strings"] + [{"id": RA_LABEL, "text": "Reset All Looks", "stock_sha256": V.string_sha(RA_LABEL),
                                                  "what": "%s: Reset All Looks row and page title (donor: lever help, no lever)" % tag}]
    cv["per_look"]["reset_all"] = {"item": hex(RA_ITEM), "screen": hex(RA_SCR), "explanation_key": hex(RA_KEY), "label": RA_LABEL,
                                   "menu": "Custom Menu J. Utility > Reset All Looks (No / Yes)",
                                   "labels": {k: hex(a.addr(k)) for k in ("FLASHCHK", "STAMP", "RAS", "RALL", "RALLB", "VALS", "RECS", "EXPL")}}
    assert a.addr("STAMP") == VA and a.addr("FLASHCHK") == VA + 4
    cv["per_look"]["flash_reset"] = {"stamp_file_off": a.addr("STAMP") - B, "stored_at": hex(STAMP_AT),
                                     "option": "epl8mods.py --reset-looks-on-flash yes|no (default yes)",
                                     "what": "one-shot Reset All Looks on the first start after flashing a build with a different stamp"}


def main(out_name="caves_epl8_v35k.json", tag="v35k", rchk_reload=False, ra_menu=True):
    global PUTB, PUTV, RCHK_RELOAD
    RCHK_RELOAD = rchk_reload
    p0 = V.stock_p0()
    cv = json.load(open(os.path.join(V.HERE, "dev", "caves", "caves_epl8_v34e.json")))
    dl = {k: int(v, 16) if isinstance(v, str) else v for k, v in cv["dlog"]["labels"].items()}
    PUTB, PUTV = dl["PUTB"], dl["PUTV"]
    lab = {k: int(v, 16) for k, v in cv["per_look"]["labels"].items()}
    fl = {k: int(v, 16) for k, v in cv["film_grain"]["labels"].items()}
    ew = cv["extra_writes"]
    find = lambda pred: [w for w in ew if pred(w)]

    # image = stock + v34e (to read the relocated tables as they are)
    img = bytearray(p0)
    for k, b in cv["blocks"].items():
        hb = bytes.fromhex(b["hex"]); img[b["file_off"]:b["file_off"] + len(hb)] = hb
    for w in ew:
        nb = bytes.fromhex(w["new"]); img[w["va"] - B:w["va"] - B + len(nb)] = nb
    rd = lambda va, n, f="I": struct.unpack_from("<%d%s" % (n, f), img, va - B)

    # ---- checks on the stock items ----
    REC0 = V.REC0
    for it, r in zip(WIN, WREC):
        assert p0[REC0 + 60 * r - B:REC0 + 60 * r + 60 - B] == struct.pack("<I", it) + bytes(56), hex(it)
        assert not find(lambda w: REC0 + 60 * r <= w["va"] < REC0 + 60 * r + 60)
        at = attr_of(p0, it)
        assert p0[at - B:at - B + 20].hex() == struct.pack("<H", it).hex() + "8000a8a7ca7d000000001e00020001040000"
        assert not find(lambda w: at <= w["va"] < at + 20)
    assert p0[attr_of(p0, 0x78) - B + 4:attr_of(p0, 0x78) - B + 14] == struct.pack("<I", CSS_LIST) + bytes(4) + b"\x0a\x00"
    f1 = list(struct.unpack_from("<%dH" % FLAG1_N, p0, FLAG1 - B)); f2 = list(struct.unpack_from("<%dH" % FLAG2_N, p0, FLAG2 - B))
    for eng in ENGINE.values():
        for k, it in eng.items():
            assert (it in f1) == (k < 3) and (it in f2) == (k < 3), hex(it)
    assert not set(WIN) & (set(f1) | set(f2))
    assert p0[FLAG1_PTR - B - 2:FLAG1_PTR - B + 4] == b"\xfc\xdd" + struct.pack("<I", FLAG1) and p0[FLAG1_CNT - B - 1:FLAG1_CNT - B + 1] == b"\xa5\x53"
    assert p0[FLAG2_PTR - B - 2:FLAG2_PTR - B + 4] == b"\xfc\xdd" + struct.pack("<I", FLAG2) and p0[FLAG2_CNT - B - 1:FLAG2_CNT - B + 1] == b"\xaa\x6a"
    assert p0[VIEW_LOOKUP_TBL - B - 2:VIEW_LOOKUP_TBL - B + 4] == b"\xfc\xc1" + struct.pack("<I", 0x7e652cf8)
    assert p0[VIEW_LOOKUP_CNT - B - 1:VIEW_LOOKUP_CNT - B + 1] == b"\xaa\x35"
    # screen table (type 8) as v34e has it
    ty, sptr, scnt = rd(TOT, 3); assert ty == 8 and scnt == 241
    sw = find(lambda w: w["va"] == SCR_ENT); assert len(sw) == 1
    scr = bytes(img[sptr - B:sptr - B + 24 * scnt])
    ids = [struct.unpack_from("<I", scr, 24 * k)[0] for k in range(scnt)]
    assert SCR_F not in ids and SCR_T not in ids
    sf = scr[24 * ids.index(0x12):24 * ids.index(0x12) + 24]; st_ = scr[24 * ids.index(0x13):24 * ids.index(0x13) + 24]
    assert struct.unpack("<6I", sf) == (0x12, 5, 0x80, 0x1b, 5, 0) and struct.unpack("<6I", st_) == (0x13, 5, 0x81, 0x1b, 6, 0)
    # Monotone controller transitions (stock)
    mc = rd(MONO_CTRL, 9); assert mc[0] == 9 and mc[5] == 0x7e5540e4 and mc[6] == 2
    assert rd(mc[5], 12) == (1, 0x80, 0, 8, 0x12, 0, 1, 0x81, 0, 8, 0x13, 0)
    assert not find(lambda w: MONO_CTRL + 20 <= w["va"] < MONO_CTRL + 28)

    # ---- block PS2: data ----
    for k, b in cv["blocks"].items():
        s, e = b["file_off"], b["file_off"] + len(bytes.fromhex(b["hex"]))
        assert e <= S2_OFF or s >= LP_LIMIT, k
    assert all(x == 0xff for x in p0[S2_OFF:LP_LIMIT])
    VA = B + S2_OFF
    blob = bytearray()
    def put(data, align=4):
        while len(blob) % align: blob.append(0)
        o = len(blob); blob.extend(data); return VA + o
    pages = {}
    for name, (cpe, vde, ile) in V.PAGES.items():
        c = rd(cpe, 9); v = rd(vde, 5); il = rd(ile, 3)
        rows = bytearray(img[v[1] - B:v[1] - B + 36 * v[2]])
        pops = bytearray(img[c[3] - B:c[3] - B + 12 * c[4]])
        items = list(rd(il[1], il[2], "H"))
        m = {eng: WIN[k] for k, eng in ENGINE[name].items()}
        nr = 0
        for r in range(v[2]):
            it = struct.unpack_from("<I", rows, 36 * r)[0]
            if it in m: struct.pack_into("<I", rows, 36 * r, m[it]); nr += 1
        np_ = 0
        for j in range(c[4]):
            it = struct.unpack_from("<H", pops, 12 * j + 4)[0]
            if it in m: struct.pack_into("<H", pops, 12 * j + 4, m[it]); np_ += 1
        ni = sum(1 for it in items if it in m)
        items = [m.get(it, it) for it in items]
        assert nr == ni == len(m) and np_ == len(m) - (2 if name == "Monotone" else 0), name
        def one(what):
            w = find(lambda w: w["what"].startswith("v28b: %s %s + Grain + Halation" % (name, what))); assert len(w) == 1
            return w[0]
        wr, wp, wi = one("view rows"), one("popups"), one("cursor items")
        assert struct.unpack("<II", bytes.fromhex(wr["new"])) == (v[1], v[2])
        assert struct.unpack("<II", bytes.fromhex(wp["new"])) == (c[3], c[4])
        assert struct.unpack("<II", bytes.fromhex(wi["new"])) == (il[1], il[2])
        pages[name] = dict(rows=(wr, put(bytes(rows)), v[2]), pops=(wp, put(bytes(pops)), c[4]),
                           items=(wi, put(struct.pack("<%dH" % len(items), *items), 2), len(items)),
                           view=vde, ctrl=cpe, view_id=v[0], nrows=v[2])
    mtr = put(struct.pack("<12I", 1, WIN[4], 0, 8, SCR_F, 0, 1, WIN[5], 0, 8, SCR_T, 0))
    nf1 = put(struct.pack("<%dH" % (FLAG1_N + 3), *(f1 + list(WIN[:3]))), 2)
    nf2 = put(struct.pack("<%dH" % (FLAG2_N + 3), *(f2 + list(WIN[:3]))), 2)
    sty = list(struct.unpack_from("<%dH" % (4 * STY_N), p0, STY - B))
    assert p0[STY_PTR - B - 2:STY_PTR - B + 4] == b"\xfc\xd0" + struct.pack("<I", STY) and p0[STY_CNT - B - 1:STY_CNT - B + 1] == b"\xa5\x2e"
    for name, eng in ENGINE.items():                                # stock: style 2 for C / S / Sat on views 3..7
        vid = rd(V.PAGES[name][1], 1)[0]
        for k in range(3):
            if k in eng:
                j = [i for i in range(STY_N) if sty[4 * i] == vid and sty[4 * i + 1] == eng[k]]
                assert len(j) == 1 and sty[4 * j[0] + 2:4 * j[0] + 4] == [eng[k], 2], (name, k)
    add = []
    for name, eng in ENGINE.items():
        vid = rd(V.PAGES[name][1], 1)[0]
        add += [(vid, WIN[k], WIN[k], 2) for k in range(3) if k in eng]
    add += [(LOOK_ID0 + s_, WIN[k], WIN[k], 2) for s_ in range(NSLOT) for k in range(3)]
    nsty_n = STY_N + len(add); assert nsty_n <= 127
    il3 = list(struct.unpack_from("<%dH" % IL3_N, p0, IL3 - B))
    for eng in ENGINE.values():
        for k, it in eng.items(): assert (it in il3) == (k < 3), hex(it)
    assert not set(WIN) & set(il3)
    il3_cnt = []
    for r in IL3_REFS:
        assert p0[r - B - 2] == 0xfc and p0[r - B - 1] in (0xdc, 0xdd, 0xde) and struct.unpack_from("<I", p0, r - B)[0] == IL3
        win = p0[r - B + 4:r - B + 40]
        c = [r + 4 + i + 1 for i in range(len(win) - 1) if 0xa0 <= win[i] <= 0xaf and win[i + 1] == IL3_N]
        assert len(c) == 1, hex(r); il3_cnt.append(c[0])
    nil3 = put(struct.pack("<%dH" % (IL3_N + 3), *(il3 + list(WIN[:3]))), 2)
    nsty = put(struct.pack("<%dH" % (4 * STY_N), *sty) + b"".join(struct.pack("<4H", *e) for e in add))
    nscr = put(scr + struct.pack("<6I", SCR_F, 5, WIN[4], 0x1b, 5, 0) + struct.pack("<6I", SCR_T, 5, WIN[5], 0x1b, 6, 0)
               + struct.pack("<6I", RA_SCR, 5, RA_ITEM, 0x1b, RA_KEY, 0))
    assert RA_SCR not in ids
    while len(blob) % 4: blob.append(0)
    # ---- code ----
    vsite = find(lambda w: w["va"] == V.V_SITE); assert len(vsite) == 1
    viewh2 = V.V_SITE + struct.unpack("<i", bytes.fromhex(vsite[0]["new"])[1:5])[0]
    assert viewh2 == fl["VIEWH2"]
    a2 = code(VA + len(blob), lab, lab, viewh2)
    cb = finish(a2)
    CL = {k: VA + len(blob) + v for k, v in a2.lab.items() if not k.startswith(("_", "wo_", "wc_", "v3_"))}
    blob.extend(cb)
    assert S2_OFF + len(blob) <= S2_LIMIT
    cv["blocks"]["PS2"] = {"file_off": S2_OFF, "hex": bytes(blob).hex()}
    gradl, ftl = CL["GRADL"], CL["FTL"]

    # ---- patches ----
    for name, pg in pages.items():
        for key in ("rows", "pops", "items"):
            w, va, cnt = pg[key]
            w["new"] = u32(va) + u32(cnt); w["what"] += "; %s: window items (per-look S2)" % tag
    ew.append({"va": MONO_CTRL + 20, "old": u32(0x7e5540e4), "new": u32(mtr),
               "what": "%s: Monotone Right transitions -> windows Filter / Toning, screens 0x1e1 / 0x1e2" % tag})
    sw[0]["new"] = u32(nscr) + u32(scnt + 3); sw[0]["what"] += "; %s: + screens 0x1e1 / 0x1e2 (Filter / Toning windows), 0x1e3 (Reset All Looks)" % tag
    for r, cva in zip(IL3_REFS, il3_cnt):
        ew.append({"va": r, "old": u32(IL3), "new": u32(nil3), "what": "%s: GUI item list 0x7e611a12 + C / S / Sat windows (reader 0x%x)" % (tag, r)})
        ew.append({"va": cva, "old": "%02x" % IL3_N, "new": "%02x" % (IL3_N + 3), "what": "%s: GUI item list 0x7e611a12 count (reader 0x%x)" % (tag, r)})
    ew.append({"va": STY_PTR, "old": u32(STY), "new": u32(nsty), "what": "%s: row popup style table (view, item) + C / S / Sat windows on views 3-7 and look views 0x80-0x91" % tag})
    ew.append({"va": STY_CNT, "old": "2e", "new": "%02x" % nsty_n, "what": "%s: row popup style table count" % tag})
    ew.append({"va": FLAG1_PTR, "old": u32(FLAG1), "new": u32(nf1), "what": "%s: popup flag list 1 + C / S / Sat windows" % tag})
    ew.append({"va": FLAG1_CNT, "old": "53", "new": "%02x" % (FLAG1_N + 3), "what": "%s: popup flag list 1 count" % tag})
    ew.append({"va": FLAG2_PTR, "old": u32(FLAG2), "new": u32(nf2), "what": "%s: popup flag list 2 + C / S / Sat windows" % tag})
    ew.append({"va": FLAG2_CNT, "old": "6a", "new": "%02x" % (FLAG2_N + 3), "what": "%s: popup flag list 2 count" % tag})
    for k, (it, r) in enumerate(zip(WIN, WREC)):
        at = attr_of(p0, it)
        lst, bc = (CSS_LIST, 10) if k < 3 else (gradl, 8) if k == 3 else (ftl, 10)
        ew.append({"va": at + 4, "old": u32(0x7dcaa7a8), "new": u32(lst), "what": "%s: window 0x%x allowed values" % (tag, it)})
        ew.append({"va": at + 12, "old": "1e00", "new": struct.pack("<H", bc).hex(), "what": "%s: window 0x%x allowed byte count" % (tag, it)})
        ew.append({"va": REC0 + 60 * r + 24, "old": u32(0), "new": u32(CL["WS%d" % k]), "what": "%s: window 0x%x on-change -> WS%d" % (tag, it, k)})
    vsite[0]["new"] = (bytes([0xdc]) + struct.pack("<i", CL["VIEWH3"] - V.V_SITE) + b"\xcb" * 4).hex()
    vsite[0]["what"] += "; %s: -> VIEWH3 (window load) -> VIEWH2" % tag
    r27 = REC0 + 60 * V.REC_PM + 24
    lw = find(lambda w: w["va"] == r27); assert len(lw) == 1 and lw[0]["new"] == u32(lab["LOADC3"])
    lw[0]["new"] = u32(CL["LOADC4"]); lw[0]["what"] += "; %s: -> LOADC4 (PAGE := 0, then LOADC3)" % tag
    for va, nm in ((0x7dbea9f6, "MY"), (0x7dbea92b, "MM")):
        hw = find(lambda w: w["va"] == va); assert len(hw) == 1
        assert va + struct.unpack("<i", bytes.fromhex(hw[0]["new"])[1:5])[0] == lab["HK_" + nm]
        hw[0]["new"] = (bytes([0xdc]) + struct.pack("<i", CL["HKP_" + nm] - va) + b"\xcb").hex()
        hw[0]["what"] += "; %s: -> HKP_%s (PAGE := 0) -> HK_%s" % (tag, nm, nm)

    # ---- (v35d) look slot 0x316 kept per mode-dial position, paired with the picture mode 0x6f ----
    OVR, PRE_T, SLOT = 0x7dc988c8, 0x7dc8c1e4, 0x316
    k = 0; seen = set(); nper = 0
    while True:
        a_, b_, ptr, cnt = struct.unpack_from("<HHIH", p0, OVR - B + 12 * k)
        if a_ == 0: break
        k += 1
        if ptr in seen: continue
        seen.add(ptr)
        its = [struct.unpack_from("<HH", p0, ptr - B + 4 * j) for j in range(cnt)]
        m = dict(its); assert SLOT not in m and 0x6f in m and its[399][0] == 0x2e0
        w = find(lambda w: w["va"] == ptr + 4 * 399); assert len(w) == 1 and w[0]["new"] == "fd02"
        w[0]["new"] = struct.pack("<H", SLOT).hex(); w[0]["what"] += "; %s: -> look slot 0x316" % tag
        if its[399][1] != m[0x6f]:
            ew.append({"va": ptr + 4 * 399 + 2, "old": struct.pack("<H", its[399][1]).hex(), "new": struct.pack("<H", m[0x6f]).hex(),
                       "what": "%s: per-mode list 0x%x entry 399 bank -> %d (as item 0x6f)" % (tag, ptr, m[0x6f])})
        nper += 1
    assert k == 66 and nper == 27
    k = 0; seen = set(); npre = 0
    while True:
        a_, b_, ptr, cnt = struct.unpack_from("<HHIH", p0, PRE_T - B + 12 * k)
        if a_ == 0: break
        k += 1
        if ptr in seen: continue
        seen.add(ptr)
        its = [struct.unpack_from("<H", p0, ptr - B + 8 * j)[0] for j in range(cnt)]
        if 0x2e0 not in its: continue
        j = its.index(0x2e0); assert SLOT not in its and struct.unpack_from("<I", p0, ptr - B + 8 * j + 4)[0] == 0
        if 0x6f not in its: continue          # (review v35d #1) no picture-mode preset: keep the slot paired with 0x6f
        w = find(lambda w: w["va"] == ptr + 8 * j); assert len(w) == 1 and w[0]["new"] == "fd02"
        w[0]["new"] = struct.pack("<H", SLOT).hex(); w[0]["what"] += "; %s: -> look slot 0x316 := 0 (no look in SCN / AP / ART)" % tag
        npre += 1
    assert npre == 54
    L2 = 0x7dc9ac36                                   # (v35h) the other recall list (Myset no. 0 / 5+, log 0x8604 0x5ff)
    w = find(lambda w: w["va"] == L2 + 2 * 388); assert len(w) == 1 and w[0]["new"] == "fd02"
    assert SLOT not in struct.unpack_from("<452H", p0, L2 - B)
    w[0]["new"] = struct.pack("<H", SLOT).hex(); w[0]["what"] += "; %s: -> look slot 0x316 (recall list 0x7dc9ac36)" % tag

    # ---- look-only pages: data for plumbing step 14 ----
    for va in (VIEW_LOOKUP_TBL, VIEW_LOOKUP_CNT, TOT + 16, TOT + 20):
        assert not find(lambda w: w["va"] <= va < w["va"] + len(bytes.fromhex(w["new"])))
    vt = bytearray(img[0x7e652cf8 - B:0x7e652cf8 + 20 * NVIEW - B])   # (review v35a #1) as the caves leave it
    bases = {}
    for name, pg in pages.items():
        vid = pg["view_id"]; assert struct.unpack_from("<I", vt, 20 * vid)[0] == vid
        struct.pack_into("<II", vt, 20 * vid + 4, pg["rows"][1], pg["rows"][2])
        c = rd(pg["ctrl"], 9)
        bases[str(BASE_GUI[name])] = {"view": vid, "ctrl": c[0]}
    cv["look_pages"] = {"doc": "116-per-look section 5 / 121", "region": [LP_OFF, LP_LIMIT], "rec_id0": LOOK_ID0, "view_id0": LOOK_ID0,
                        "view_table": vt.hex(), "view_lookup": [VIEW_LOOKUP_TBL, VIEW_LOOKUP_CNT], "bases": bases}
    reset_all(cv, p0, img, lab, find, tag, menu=ra_menu)
    assert not set(TAGS) & set(cv["dlog"]["tags"])
    cv["dlog"]["tags"].update(TAGS)
    cv["per_look"]["stage"] = "S2"
    cv["per_look"]["windows"] = [hex(x) for x in WIN]
    cv["per_look"]["labels"].update({k: hex(v) for k, v in CL.items()})
    cv["per_look"]["page_flag"] = hex(PAGE); cv["per_look"]["guard_flag"] = hex(GUARD)
    cv["edits"] = cv["edits"] + ["%s: per-look settings S2: window items on the five base settings pages (Monotone filter / toning "
                                 "on screens 0x1e1 / 0x1e2), loaded on page open, stored per entry with write-through for the "
                                 "active one; look-only settings pages titled with the look's name (plumbing step 14); "
                                 "PS2 %d B at 0x%x" % (tag, len(blob), S2_OFF)]
    out = os.path.join(V.HERE, "dev", "caves", out_name)
    json.dump(cv, open(out, "w"), indent=1)
    print("wrote", out, "PS2", len(blob), " ".join("%s=%s" % (k, hex(v)) for k, v in sorted(CL.items(), key=lambda t: t[1])))


if __name__ == "__main__":
    main()
