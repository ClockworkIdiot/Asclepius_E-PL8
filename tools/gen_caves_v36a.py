#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
# Copyright (C) 2026 ClockworkIdiot
"""gen_caves_v36a.py: v36d = v35v + per-look settings stage S3 (docs 86, 121, 116-per-look-settings-research):
  (1) Monotone toning / filter STRENGTHS per look,  (2) the look set's optional default toning,  (3) a slot is reset when a
  different look is put into it.
v36b = v36a (never flashed) + the fixes of its review (F1, F2, F7); camera PASS except that the Super Control
Panel kept the old Contrast of a reset slot until the next mode change. v36c (never flashed) clears
every saved copy (see RUN); v36d = v36c + the Gradation Auto flag (review of v36c, F1).
Base: caves_epl8_v35v.json, unchanged. All new code and data: block S3 (file 0x3d280..0x3e000, after DLOGR).

Strengths. PL8S (+0x1F000, levels 0..10, 5 = stock) stays the one place the picture code and the SCP strip use (block TONE
is not changed apart from the two log detours). It always holds the ACTIVE entry's levels; the entries keep them in bytes 6
(toning) and 7 (filter) as signed -5..+5.
  WTU / WTD  the Up / Down detours (0x7d9b76c0, 0x7d9b779d) come here first: the level just stored is also written to the
             ACTIVE entry, then the old log stubs run. So an entry is always up to date and nothing has to be flushed (no
             case for Myset, dial or power-off). ACTIVE none (outside P/A/S/M, art filters): PL8S only.
  SWAPS      replaces LOADC3's call of SWAP: (3)'s check, SWAP, then PL8S := the ACTIVE entry's levels (only if different),
             PEND := 4 (toning refresh). Every way of changing the picture mode ends here, adopt (Myset / dial) included.
             ACTIVE none: the levels of the look / base selected there (a look in the ART position looks as in P), and
             neutral 5 / 5 for art filters and scenes, so no look's strengths leak into them. Strip edits there are not kept.
Store version (PL8P +6) 1 -> 2, once:
  BOOT2      (end of BOOT, site S1: memory only, no firmware calls) store valid but version < 2: bytes 6-7 of all entries := 0,
             Monotone := the global levels so far (user decision: looks start at 0), PL8S := the ACTIVE entry's levels,
             identities stored, no look reset, stored tonings kept.
  ENS2       (entry of ENSURE) store invalid = first use: stock-value initialisation as before, then as above + tonings from TDEF.
Default toning: builder table TDEF[slot] (look set field "toning_default": sepia / blue / purple / green, Monotone base only;
0 = none). Used wherever a look gets defaults: ENS2, the reset after flashing (BOOT2 after BOOT, RALLB2), a slot reset.
Slot identity: 18 x u16 at PL8P +0xC0; builder table IDT (hash of name, base, matrix, T2, T3; 0 = empty slot). BOOT2 at
every power-on: IDT[s] != 0 and != stored -> entry of the slot := defaults (toning TDEF, strengths 0), its Grain / Halation /
Grain Type bytes := 0, identity stored, bit s of FRESH (PL8P +0xE4, u32) set. If the slot is ACTIVE: same base -> its engine
items (every saved copy, see Copies) := the defaults, PL8S := 5 / 5; other base -> ACTIVE := none.
  FRESH: Mysets and the dial memory can still hold the old look's values. The first time a fresh slot becomes the picture mode in
  P/A/S/M, SWAPS clears its bit and, if values were restored (BULK), loads the entry instead of adopting them. Leaving P/A/S/M with
  the fresh look ACTIVE clears its bit too (its live values, edits included, are the new look's).
  Copies (v36c): besides its own setting, the camera saves each value in two item-indexed tables (35684 dial working table,
  35668 last-set values) and, for the current mode, in the "current" items 8, 7, 59, 105, 130, 131 that the live view uses and
  only a mode change refreshes. RUN resets all of them for the current slot, and for the current mode in a reset-yes build.
  Gradation is two items; the second (831..835, current 159) is the Auto flag and is cleared too.
Works with --reset-looks-on-flash no as well as yes. Reset after flashing now also covers strengths, tonings, identities.

Log: Basic 0x0630 strengths loaded, 0x0631 store moved to version 2, 0x0632 slots reset (new look), 0x0633 fresh slot loaded;
Verbose 0x8630 strength stored in the ACTIVE entry. BOOT2 cannot log; it leaves BST2 (gap RAM), logged by the first SWAPS.
"""
import json, os, struct, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from gen_caves_v27e import Asm, D2, D3, A2, A3
import gen_caves_v27e as V
import gen_caves_v35a as S2
import gen_caves_v35t_bootreset as BR
import gen_caves_v34e as P

B, UNC, ALL = 0x7d971020, V.UNC, D2 | D3 | A2 | A3
OFF, LIMIT = 0x3d280, 0x3e000
PL, PLM, NENT = S2.PL, 0x50384c50, 23
PS, PSM = 0x609faac0 + 0x1F000, 0x53384c50          # PL8S: +4 toning level, +5 filter level
IDS, FRESH = PL + 0xC0, PL + 0xE4                   # 18 x u16 ; u32 bit mask (stamp at +0xE8)
PEND = 0xbda61001
BST2, BST2_M = 0xbda613d0, 0x32545342               # 'BST2', +4 migrated flag, +8 mask of slots reset, +12 ACTIVE at power-on, +16 old Contrast note (gap RAM)
BULK, BULK_M = P.BULK, P.BULK_MAGIC
VER = 2
TU, TD = (0x7d9b76c0, 0x7d9ae1c8), (0x7d9b779d, 0x7d9ae204)     # site in TONE, log stub in DLOGR
DEFT = bytes([0, 0, 0, 1, 0])                       # C, S, Sat, Gradation, filter (toning from TDEF)
CIT = (8, 7, 59, 105, 130, 131, 159)                # "current" copies the apply routine 0x7dbea0da fills at a mode change: C, S,
                                                    # Sat, Gradation, filter, toning (live view); own settings, default 0
GAUTO = {105: 159, 312: 831, 313: 832, 314: 833, 315: 834, 316: 835}   # Gradation is two settings: the second is the Auto flag
                                                    # (stock pair table 0x7dc5eb70, written together by the stock setter)
AIT = tuple(GAUTO[S2.ENGINE[b][3]] for b in ("Vivid", "Natural", "Muted", "Monotone", "Portrait"))   # Auto flags of the bases, by base entry
TBLS = (BR.SET_TBL, 35668)                          # item-indexed copies (u32 per item): dial working table, last-set values (0x7dc0c234)
BT_0 = "f8fee04204"                                 # BOOT after its DISPATCH call: add -32,sp ; mov d0,(4,sp)
BT_X = "58045a085b0c5e10f8fe201cdf0030"             # BOOT's tail
EIT = BR.EITEMS                                      # RTBL order
SPAN = {0: (0, 4), 1: (4, 4), 2: (8, 4), 4: (12, 4), 3: (16, 5)}  # base entry -> (first, count) in EITEMS / RTBL
TAGS = {
    "0x0630": "per-look strengths loaded, value = entry (255 none: neutral) << 16 | toning level << 8 | filter level (levels 0..10, 5 = 0)",
    "0x0631": "per-look store moved to version 2 (strengths per look), value = 1 at power-on (Monotone keeps the old global levels), 2 on first use",
    "0x0632": "slots holding a different look since the last start, reset to default, value = bit mask (bit 0 = slot 1)",
    "0x0633": "first use of a slot after its look changed, value = entry << 8 | 1 if restored (Myset / dial) values were ignored",
    "0x8632": "slot reset while its look was current: old Contrast copies found and cleared at power-on (not logged if all were 0), bytes = engine item own / last-set table, current copy own / last-set table",
    "0x8630": "strength stored in the ACTIVE entry, value = entry << 16 | field (6 toning, 7 filter) << 8 | level 0..10",
}


def code(va0, lab, putb, putv, rtbl, ctbl, atbl, boot0_back):
    a = Asm(va0); n = [0]
    w32 = lambda v: struct.pack("<I", v & 0xffffffff)
    def jmpl(t): a.fix.append((len(a.c), ("j", t))); a.e(0xdc, 0, 0, 0, 0)
    INV = {0xc8: 0xc9, 0xc9: 0xc8, 0xc4: 0xc6, 0xc6: 0xc4, 0xc5: 0xc7, 0xc7: 0xc5}
    def brl(op, t): n[0] += 1; s = "_s%d" % n[0]; a.br(INV[op], s); jmpl(t); a.L(s)      # long branch-if-op
    def ld(r, at): a.e(0xfc, 0xa4 + r, *w32(at))                     # mov (at),dr
    def st(at): a.e(0xfc, 0x81, *w32(at))                            # mov d0,(at)
    def st2(at): st(at); st(at + UNC)
    def ldb(r, at): a.e(0xfc, 0xa8 + r, *w32(at))                    # movbu (at),dr
    def stb2(at): a.e(0xfc, 0x82, *w32(at)); a.e(0xfc, 0x82, *w32(at + UNC))   # movbu d0,(at), both aliases
    def cmpi(r, v): a.imm(0xc8 + r, v)
    def adr(op, name): a.imm(op, 0); fixes.append((len(a.c) - 4, name))
    def put(tag): a.imm(0xcd, tag); a.call(putv if tag & 0x8000 else putb, 0, 0)          # d0 = value
    fixes = []
    BOTH = (0, UNC)
    RETA = (0xdf, 0xf0, 0x14)

    # ---- data, the first three patched by epl8mods.py ----
    a.L("IDT"); a.e(*bytes(36)); a.L("TDEF"); a.e(*bytes(18)); a.L("BASET"); a.e(*bytes(18))
    a.L("SPAN"); a.e(*b"".join(bytes(SPAN[b]) for b in range(5))); a.align()
    a.L("EIT"); a.e(*struct.pack("<%dH" % len(EIT), *EIT)); a.align()
    a.L("CIT"); a.e(*struct.pack("<%dH" % len(CIT), *CIT)); a.align()
    a.L("CTBL"); a.e(*ctbl)                                          # as BOOT's RTBL, for CIT
    a.L("AIT"); a.e(*struct.pack("<%dH" % len(AIT), *AIT)); a.align()
    a.L("ATBL"); a.e(*atbl)
    a.L("TT"); a.e(*b"".join(struct.pack("<II", BR.DTAB_A + (t >> 4) * 8 + 4, BR.DTAB_C + (t >> 4) * 8 + 4) for t in TBLS))

    # ==== leaf helpers (plain memory, safe at S1) ====
    # Z67: bytes 6-7 of every entry := 0. Uses d0, d1, a0. call [],0
    a.L("Z67")
    for k, u in enumerate(BOTH):
        a.imm(0xdc, PL + 8 + 6 + u); a.e(0x85, NENT); a.e(0x00)
        a.L("z_%d" % k); a.e(0xf0, 0x70); a.e(0x20, 0x08); a.e(0x29, 0xff); a.br(0xc9, "z_%d" % k)
    a.e(0xdf, 0, 0); a.align()
    # TDS: toning byte of every look entry := TDEF. Uses d0, d1, a0, a1. call [],0
    a.L("TDS")
    for k, u in enumerate(BOTH):
        a.imm(0xdc, PL + 8 + 8 * 5 + 5 + u); adr(0xdd, "TDEF"); a.e(0x85, 18)
        a.L("t_%d" % k); a.e(0xf0, 0x41); a.e(0xf0, 0x50); a.e(0x20, 0x08); a.e(0x21, 0x01); a.e(0x29, 0xff); a.br(0xc9, "t_%d" % k)
    a.e(0xdf, 0, 0); a.align()
    # IDV: identities := IDT, FRESH := 0, version := 2. Uses d0, d1, a0, a1. call [],0
    a.L("IDV")
    for k, u in enumerate(BOTH):
        a.imm(0xdc, IDS + u); adr(0xdd, "IDT"); a.e(0x85, 18)
        a.L("i_%d" % k); a.e(0xf0, 0x61); a.e(0xf0, 0x70); a.e(0x20, 0x02); a.e(0x21, 0x02); a.e(0x29, 0xff); a.br(0xc9, "i_%d" % k)
    a.e(0x00); st2(FRESH)
    a.e(0x80, VER); stb2(PL + 6)
    a.e(0xdf, 0, 0); a.align()
    # MON: Monotone's strengths := the global levels, if valid (bytes 6-7 are 0 already). Uses d0. call [],0
    a.L("MON")
    ld(0, PS); cmpi(0, PSM); a.br(0xc9, "mo_x")
    for o in (4, 5):
        ldb(0, PS + o); a.e(0xa0, 10); a.br(0xc5, "mo_%d" % o)        # > 10 (unsigned) -> leave 0
        a.e(0x28, 0xfb); stb2(PL + 8 + 8 * 3 + 2 + o)                   # -5 ; entry 3 byte 6 / 7
        a.L("mo_%d" % o)
    a.L("mo_x"); a.e(0xdf, 0, 0); a.align()
    # NEU: PL8S := 5 / 5 if valid. Uses d0. call [],0
    a.L("NEU")
    ld(0, PS); cmpi(0, PSM); a.br(0xc9, "ne_x")
    a.e(0x80, 5); stb2(PS + 4); stb2(PS + 5)
    a.L("ne_x"); a.e(0xdf, 0, 0); a.align()
    # LDS(d0 = entry; >= 23: neutral, levels 5 / 5): PL8S := that entry's levels. -> d0 = 1 changed (d1 = value for the log), 0 not. Uses d0, d1, a0. call [d2,d3],12
    a.L("LDS")
    a.e(0x82)                                                       # d2 = entry
    ldb(1, PL + 6); a.e(0xa5, VER); brl(0xc9, "ls_0")
    a.imm(0xcd, 0x505); a.e(0xaa, NENT); a.br(0xc6, "ls_c")            # no entry: neutral
    for r, o in ((3, 6), (1, 7)):                                     # d3 = toning level, d1 = filter level
        a.imm(0xdc, PL + 8 + o); a.e(0x88); a.e(0xf8, 0xc0, 0x03); a.e(0xf1, 0x60)       # a0 = byte o of entry d2
        a.e(0xf0, 0x40); a.e(0x28, 0x05); a.e(0x14); a.e(0xa0, 10); a.br(0xc7, "ls_%d" % o)   # (byte + 5) & 255 <= 10 ?
        a.e(0x80, 5)
        a.L("ls_%d" % o); a.e(0x80 | r)                                 # mov d0,dr
    a.e(0x8c); a.e(0xf8, 0xc0, 0x08); a.e(0xe4); a.e(0x81)              # d1 = toning << 8 | filter
    a.L("ls_c")
    ld(0, PS); cmpi(0, PSM); a.br(0xc8, "ls_m")
    a.imm(0xc9, 0x505); brl(0xc8, "ls_0")                              # store not in use and nothing to set
    a.br(0xca, "ls_w")
    a.L("ls_m")
    ldb(0, PS + 5); a.e(0x83); ldb(0, PS + 4); a.e(0xf8, 0xc0, 0x08); a.e(0xec)       # d0 = current << as d1
    a.e(0xa4); brl(0xc8, "ls_0")                                      # equal
    a.L("ls_w")
    a.e(0x84); a.e(0xf8, 0xc4, 0x08); stb2(PS + 4)                      # toning (d1 >> 8)
    a.e(0x84); stb2(PS + 5)                                           # filter
    a.imm(0xcc, PSM); st2(PS)
    a.e(0x88); a.e(0xf8, 0xc0, 0x10); a.e(0xe1)                         # d1 |= entry << 16
    a.e(0x80, 1); a.e(0xdf, 0xc0, 0x0c)
    a.L("ls_0"); a.e(0x00); a.e(0xdf, 0xc0, 0x0c); a.align()

    def ptr(t):                                                     # d0 = data pointer as 0x7d9c6128 (a2 = {&table A, &table C})
        a.e(0xfc, 0xac, *w32(BR.DFLAG)); a.e(0xa0, 0); a.br(0xc8, t + "a")
        a.e(0xf8, 0x22, 0x04); a.e(0x70); a.e(0xa0, 0); a.br(0xc9, t + "p")
        a.L(t + "a"); a.e(0xf0, 0x02); a.e(0x70)
        a.L(t + "p")
    # WEL(a2 = RTBL / CTBL entry, d1 = value): the item's own setting element := value, if in the MODE image below PB3.
    # -> d0 = old value (0xff not written). Uses d1, a0. call [d3],8
    a.L("WEL")
    a.e(0x87); ptr("we")                                             # d3 = value
    a.e(0xf8, 0x66, 0x08); a.e(0xe4); a.e(0xf1, 0xe0)                    # a0 = d0 = pointer + offset
    cmpi(0, BR.MODE_LO); a.br(0xc4, "we_x"); cmpi(0, BR.PB3_AT - 4); a.br(0xc6, "we_x")
    a.e(0xf8, 0x46, 0x0a); a.e(0xa5, 2); a.br(0xc8, "we_h")              # d1 = size
    a.e(0xf0, 0x44); a.e(0xf0, 0x5c); a.imm(0xd0, UNC); a.e(0xf0, 0x5c); a.br(0xca, "we_d")
    a.L("we_h")
    a.e(0xf8, 0xe0, 0x01); a.br(0xc9, "we_x")                            # aligned
    a.e(0xf0, 0x64); a.e(0xf0, 0x7c); a.imm(0xd0, UNC); a.e(0xf0, 0x7c)
    a.L("we_d"); a.e(0x84); a.e(0xdf, 0x40, 0x08)
    a.L("we_x"); a.imm(0xcc, 0xff); a.e(0xdf, 0x40, 0x08); a.align()
    # WTB(d2 = item, d1 = value): the item's word in both tables := value. -> d0 = old 35668 word (0xff not written).
    # Uses d1, a0, a1. call [d3,a2],12
    a.L("WTB")
    a.e(0x87); adr(0xde, "TT"); a.e(0x85, len(TBLS)); a.imm(0xcc, 0xff); a.e(0xf1, 0xe1)     # d3 = value ; a1 = result
    a.L("wt_l")
    ptr("wt")
    cmpi(0, BR.MODE_LO); a.br(0xc4, "wt_n"); cmpi(0, BR.PB3_AT - 4 * (max(EIT + list(CIT) + list(AIT)) + 1)); a.br(0xc6, "wt_n")
    a.e(0xf1, 0xe0); a.e(0xf8, 0xe0, 0x03); a.br(0xc9, "wt_n")            # aligned
    a.e(0x88); a.e(0x54); a.e(0xf1, 0x60)                                # a0 += 4 * item
    a.e(0x70); a.e(0xf1, 0xe1)                                          # old word
    a.e(0x6c); a.imm(0xd0, UNC); a.e(0x6c)
    a.L("wt_n")
    a.e(0x22, 0x08); a.e(0x29, 0xff); a.br(0xc9, "wt_l")
    a.e(0xf1, 0xd4); a.e(0xdf, 0x60, 0x0c); a.align()
    # RUN(a2 = first table entry, a1 = its item list, d1 = count, d0 = toning): own element and table words of each item := 0, items
    # 0x81 / 131 := toning. -> d0 = old own element << 8 | old 35668 word of the first item (bytes). call [d2,d3,a2,a3],40
    a.L("RUN")
    a.e(0x42, 0x04); a.e(0x46, 0x08); a.e(0x97)                          # (4,sp) toning, (8,sp) count ; a3 = item list
    a.e(0x00); a.e(0x42, 0x0c); a.e(0x0c)                                # (12,sp) = result ; d3 = index
    a.L("ru_l")
    a.e(0xf0, 0x6b); a.e(0x23, 0x02)                                     # d2 = item ; next
    a.e(0x04); a.e(0xfa, 0xca, *struct.pack("<H", 0x81)); a.br(0xc8, "ru_t")
    a.e(0xfa, 0xca, *struct.pack("<H", 131)); a.br(0xc9, "ru_v")
    a.L("ru_t"); a.e(0x59, 0x04)
    a.L("ru_v"); a.e(0x46, 0x10)                                        # (16,sp) = value
    a.calll("WEL", D3, 8); a.e(0x14); a.e(0xf8, 0xc0, 0x08); a.e(0x42, 0x14)
    a.e(0x59, 0x10); a.calll("WTB", D3 | A2, 12); a.e(0x14)
    a.e(0x59, 0x14); a.e(0xe4)
    a.e(0xaf, 0); a.br(0xc9, "ru_n"); a.e(0x42, 0x0c)
    a.L("ru_n")
    a.e(0x22, 0x0c); a.e(0x4c)
    a.e(0x58, 0x08); a.e(0xac); a.br(0xc9, "ru_l")                        # index != count
    a.e(0x58, 0x0c); a.e(0xdf, 0xf0, 0x28); a.align()

    # ==== ENS2: entry of ENSURE (jmp; frame as entered: [d2,d3,a2,a3],20) ====
    a.L("ENS2")
    ld(0, PL); cmpi(0, PLM); a.br(0xc9, "en_i"); a.e(*RETA)
    a.L("en_i")
    a.call(lab["ENSURE"] + 17, ALL, 20)                               # ENSURE's own initialisation (d0 = old magic)
    a.calll("Z67", 0, 0); a.calll("MON", 0, 0); a.calll("TDS", 0, 0); a.calll("IDV", 0, 0)
    a.e(0x80, 2); put(0x0631)
    a.e(*RETA); a.align()

    # ==== RALLB2: FLASHCHK's reset (only when BOOT could not do it: store invalid at power-on). [d2,d3,a2,a3],20 ====
    a.L("RALLB2")
    a.call(lab["RALLB"], ALL, 20)
    a.calll("Z67", 0, 0); a.calll("TDS", 0, 0); a.calll("IDV", 0, 0); a.calll("NEU", 0, 0)
    a.e(0x80, 0xff); stb2(PL + 4); stb2(PL + 5)                        # ACTIVE none: SWAP (next) loads the entry
    a.e(0x00); st(BULK)
    a.e(*RETA); a.align()

    # ==== SWAPS: LOADC3 calls it in place of SWAP. [d2,d3,a2,a3],20 ====
    a.L("SWAPS")
    ld(0, BST2); cmpi(0, BST2_M); a.br(0xc9, "sw_1")                   # BOOT2's note, once
    a.e(0x00); st(BST2)
    ld(0, BST2 + 4); a.e(0xa0, 0); a.br(0xc8, "sw_a"); put(0x0631)
    a.L("sw_a"); ld(0, BST2 + 8); a.e(0xa0, 0); a.br(0xc8, "sw_1"); put(0x0632)
    ld(0, BST2 + 16); a.e(0xa0, 0); a.br(0xc8, "sw_1"); put(0x8632)
    a.L("sw_1")
    ld(0, PL); cmpi(0, PLM); brl(0xc9, "sw_go")
    ldb(0, PL + 6); a.e(0xa0, VER); brl(0xc9, "sw_go")
    ld(0, FRESH); a.e(0xa0, 0); brl(0xc8, "sw_go")
    a.call(lab["ISPASM"], ALL, 20); a.e(0xa0, 0); a.br(0xc9, "sw_pm")
    ldb(2, PL + 4); a.e(0x2a, (-5) & 0xff); a.e(0xaa, 18); brl(0xc6, "sw_go")   # leaving P/A/S/M with a fresh look ACTIVE: its
    a.e(0x8f, 1); a.e(0xf2, 0x9b); a.e(0xf2, 0x33)                      # live values (edits included) are the new look's:
    ld(0, FRESH); a.e(0xf2, 0x0c); st2(FRESH); jmpl("sw_go")           # clear its bit (review v36a F1)
    a.L("sw_pm")
    a.e(0x80, V.ID_PM_ITEM); a.call(V.ITEM_GET, ALL, 20)
    a.e(0x82); a.e(0x2a, (-29) & 0xff); a.e(0xaa, 18); brl(0xc6, "sw_go")   # d2 = slot - 1
    a.e(0x8f, 1); a.e(0xf2, 0x9b)                                      # d3 = 1 << d2
    ld(0, FRESH); a.e(0x81); a.e(0xf2, 0x0d); brl(0xc8, "sw_go")        # and d3,d1 ; bit clear
    a.e(0xf2, 0x33); a.e(0xf2, 0x0c); st2(FRESH)                        # not d3 ; and d3,d0
    a.e(0x0c)                                                       # d3 = 0
    ld(0, BULK); cmpi(0, BULK_M); a.br(0xc9, "sw_n")
    a.e(0x00); st(BULK); a.e(0x80, 0xff); stb2(PL + 4); stb2(PL + 5)      # load, do not adopt
    a.e(0x8f, 1)
    a.L("sw_n"); a.e(0x88); a.e(0x28, 5); a.e(0xf8, 0xc0, 0x08); a.e(0xec); put(0x0633)
    a.L("sw_go")
    a.call(lab["SWAP"], ALL, 20)
    ldb(0, PL + 4); a.e(0xa0, NENT); a.br(0xc4, "sw_l")                 # ACTIVE's levels; none (outside P/A/S/M, art filter):
    a.e(0x80, V.ID_PM_ITEM); a.call(V.ITEM_GET, ALL, 20)               # those of the look / base selected there, else neutral
    a.e(0x82); a.e(0x2a, (-29) & 0xff); a.e(0xaa, 18); a.br(0xc6, "sw_b")
    a.e(0x88); a.e(0x28, 5); a.br(0xca, "sw_l")
    a.L("sw_b"); a.e(0xa0, 8); a.br(0xc4, "sw_t"); a.e(0x80, 0xff); a.br(0xca, "sw_f")
    a.L("sw_t"); a.imm(0xdc, lab["G2B"]); a.e(0xf1, 0x60); a.e(0xf0, 0x40)    # d0 = G2B[g] (0xff = no entry)
    a.L("sw_f"); a.e(0x14)
    a.L("sw_l")
    a.calll("LDS", D2 | D3, 12); a.e(0xa0, 0); a.br(0xc8, "sw_x")
    a.e(0x80, 4); a.e(0xfc, 0x82, *w32(PEND))                           # toning refresh
    a.e(0x84); put(0x0630)
    a.L("sw_x"); a.e(*RETA); a.align()

    # ==== WTU / WTD: strip Up / Down after the level was stored (a1 = PL8S byte, cached). All registers kept. ====
    for nm, stub in (("WTU", TU[1]), ("WTD", TD[1])):
        a.L(nm)
        a.e(0xf8, 0xfe, 0xe8)                                       # add -24,sp
        a.e(0x42, 0x04); a.e(0x46, 0x08); a.e(0x43, 0x0c); a.e(0x4a, 0x10)
        ld(0, PL); cmpi(0, PLM); brl(0xc9, nm + "x")
        ldb(0, PL + 6); a.e(0xa0, VER); brl(0xc9, nm + "x")
        ldb(0, PL + 4); a.e(0xa0, NENT); brl(0xc6, nm + "x")
        a.e(0x82)                                                   # d2 = entry
        a.imm(0xdc, PL + 8 + 6); a.e(0xf8, 0xc0, 0x03); a.e(0xf1, 0x60)        # a0 = entry's byte 6
        a.e(0xf1, 0xd5); a.imm(0xc1, -(PS + 4)); a.e(0xa5, 1); brl(0xc5, nm + "x")   # d1 = 0 toning, 1 filter
        a.e(0xf1, 0x64)                                             # add d1,a0
        a.e(0xf0, 0x41); a.e(0x28, 0xfb)                               # d0 = level - 5
        a.e(0xf0, 0x50); a.imm(0xd0, UNC); a.e(0xf0, 0x50)
        a.e(0x88); a.e(0xf8, 0xc0, 0x08); a.e(0xe4); a.e(0x28, 6); a.e(0xf8, 0xc0, 0x08)   # (entry << 8 + field) << 8
        a.e(0xf0, 0x45); a.e(0xe4); put(0x8630)
        a.L(nm + "x")
        a.e(0x58, 0x04); a.e(0x59, 0x08); a.e(0x5c, 0x0c); a.e(0x5a, 0x10)
        a.e(0xf8, 0xfe, 0x18)
        a.jmp(stub); a.align()

    # ==== BOOT0: BOOT, just after the images were loaded: note ACTIVE before BOOT can clear it ====
    a.L("BOOT0")
    a.e(*bytes.fromhex(BT_0))
    ldb(0, PL + 4); st(BST2 + 12)
    a.jmp(boot0_back); a.align()

    # ==== BOOT2: jmp from BOOT's tail (S1; its 32-byte frame, (20..31,sp) free). Memory only. d2, d3, a2 saved by BOOT ====
    a.L("BOOT2")
    a.e(0x4f, 0x14)                                                 # mov a3,(20,sp)
    a.e(0x00); st(BST2); st(BST2 + 4); st(BST2 + 8); st(BST2 + 16)
    ld(0, PL); cmpi(0, PLM); brl(0xc9, "b_x")
    ld(0, BR.BRST); cmpi(0, BR.BRST_MAGIC); a.br(0xc9, "b_1")            # BOOT has just reset everything
    a.calll("Z67", 0, 0); a.calll("TDS", 0, 0); a.calll("IDV", 0, 0); a.calll("NEU", 0, 0)
    def run(tab, items, n=None):                                    # RUN over a whole table, toning 0
        if isinstance(tab, str): adr(0xde, tab)
        else: a.imm(0xde, tab)
        adr(0xdd, items); a.e(0x85, n); a.e(0x00); a.calll("RUN", ALL, 40)
    run(rtbl, "EIT", len(EIT))                                       # the engine items' table words (BOOT did the elements)
    run("ATBL", "AIT", len(AIT))                                     # Gradation Auto flags: own elements and table words
    ld(0, BST2 + 12); a.e(0xa0, NENT); brl(0xc6, "b_x")                 # a look / base was current: its "current" copies too
    run("CTBL", "CIT", len(CIT))
    jmpl("b_x")
    a.L("b_1")
    ldb(0, PL + 6); a.e(0xa0, VER); a.br(0xc8, "b_2")
    a.calll("Z67", 0, 0); a.calll("MON", 0, 0); a.calll("IDV", 0, 0)   # version 1 -> 2
    ldb(0, PL + 4); a.e(0xa0, NENT); a.br(0xc6, "b_na"); a.calll("LDS", D2 | D3, 12)
    a.L("b_na")
    a.e(0x80, 1); st(BST2 + 4)
    jmpl("b_n")
    a.L("b_2")                                                      # identities ; d2 = slot - 1
    a.e(0x08)
    a.L("b_l")
    a.e(0x88); a.e(0xe0)                                            # d0 = 2 * d2
    adr(0xdc, "IDT"); a.e(0xf1, 0x60); a.e(0xf0, 0x64)                 # d1 = IDT[s]
    a.e(0xa5, 0); brl(0xc8, "b_c")                                    # empty slot
    a.imm(0xdc, IDS); a.e(0xf1, 0x60); a.e(0xf0, 0x60)                 # d0 = stored
    a.e(0xa4); brl(0xc8, "b_c")
    # a different look: identity
    for u in BOTH:
        a.imm(0xdc, IDS + u); a.e(0x88); a.e(0xe0); a.e(0xf1, 0x60); a.e(0xf0, 0x74)
    # entry := defaults (d3 = toning)
    adr(0xdc, "TDEF"); a.e(0xf1, 0x68); a.e(0xf0, 0x4c)
    for u in BOTH:
        a.imm(0xdc, PL + 8 + 8 * 5 + u); a.e(0x88); a.e(0xf8, 0xc0, 0x03); a.e(0xf1, 0x60)
        for f, v in enumerate(DEFT): a.e(0x80, v); a.e(0xf8, 0x50, f)
        a.e(0xf8, 0x5c, 5); a.e(0x00); a.e(0xf8, 0x50, 6); a.e(0xf8, 0x50, 7)
    # Grain, Halation, Grain Type bytes (GUI value 29 + d2)
    for k, (pb, mg) in enumerate(S2.STORES):
        ld(0, pb); cmpi(0, mg); a.br(0xc9, "b_g%d" % k)
        for u in BOTH: a.imm(0xdc, pb + 4 + 29 + u); a.e(0xf1, 0x68); a.e(0x00); a.e(0xf0, 0x50)
        a.L("b_g%d" % k)
    # FRESH and the note
    a.e(0x80, 1); a.e(0xf2, 0x98)                                 # d0 = 1 << d2
    ld(1, FRESH); a.e(0xf2, 0x14); st2(FRESH)                           # or d1,d0
    a.e(0x80, 1); a.e(0xf2, 0x98); ld(1, BST2 + 8); a.e(0xf2, 0x14); st(BST2 + 8)
    # is it the ACTIVE entry?
    ldb(0, PL + 4); a.e(0x28, 0xfb); a.e(0xa8); brl(0xc9, "b_c")         # ACTIVE - 5 == d2 ?
    a.calll("NEU", 0, 0)
    adr(0xdc, "BASET"); a.e(0xf1, 0x68); a.e(0xf0, 0x40)                # d0 = the new look's base
    ldb(1, PL + 5); a.e(0xa4); a.br(0xc8, "b_same")
    a.e(0x80, 0xff); stb2(PL + 4); stb2(PL + 5); jmpl("b_c")
    a.L("b_same")
    a.e(0xa0, 5); brl(0xc6, "b_c")
    a.e(0x4a, 0x18)                                                 # (24,sp) = d2 (slot - 1)
    a.e(0xe0); adr(0xdc, "SPAN"); a.e(0xf1, 0x60); a.e(0xf0, 0x48); a.e(0xf8, 0x44, 0x01)   # d2 = first, d1 = count
    a.e(0x88); a.e(0xe0); adr(0xdd, "EIT"); a.e(0xf1, 0x61)                # a1 = item list
    a.e(0xe8); a.e(0x54); a.imm(0xde, rtbl); a.e(0xf1, 0x62)              # a2 = RTBL + 12 * first
    a.e(0x8c); a.calll("RUN", ALL, 40)                                # the base's engine items := defaults, toning d3
    a.e(0x82)
    ldb(0, PL + 5); a.e(0xe0); adr(0xdd, "AIT"); a.e(0xf1, 0x61)            # the base's Gradation Auto flag
    a.e(0x81) ; a.e(0xe0); a.e(0xe4); a.e(0xe0)
    adr(0xde, "ATBL"); a.e(0xf1, 0x62); a.e(0x85, 1); a.e(0x00); a.calll("RUN", ALL, 40)
    adr(0xde, "CTBL"); adr(0xdd, "CIT"); a.e(0x85, len(CIT)); a.e(0x8c); a.calll("RUN", ALL, 40)     # and the "current" copies
    a.e(0xf8, 0xc2, 0x10); a.e(0xe8); st(BST2 + 16)                       # note: old engine Contrast << 16 | old current Contrast
    a.e(0x5a, 0x18)                                                 # d2 back
    a.L("b_c")
    a.e(0x48); a.e(0xaa, 18); brl(0xc9, "b_l")
    ld(0, BST2 + 8); a.e(0xa0, 0); a.br(0xc8, "b_x")
    a.L("b_n"); a.imm(0xcc, BST2_M); st(BST2)
    a.L("b_x")
    a.e(0x5f, 0x14)                                                 # mov (20,sp),a3
    a.e(*bytes.fromhex(BT_X))                                       # BOOT's own tail
    a.align()
    for pos, nm in fixes: struct.pack_into("<I", a.c, pos, a.addr(nm))
    for i, (pos, nm) in enumerate(a.fix):
        if isinstance(nm, tuple) and nm[0] == "call": a.fix[i] = (pos, ("j", nm[1]))
    return a, bytes(a.done())


def main(src="caves_epl8_v35v.json", out_name="caves_epl8_v36d.json", tag="v36d"):
    p0 = V.stock_p0()
    cv = json.load(open(os.path.join(V.HERE, "dev", "caves", src)))
    pl = {k: int(v, 16) for k, v in cv["per_look"]["labels"].items()}
    pl["RALLB"] = int(cv["per_look"]["reset_all"]["labels"]["RALLB"], 16)
    flashchk = int(cv["per_look"]["reset_all"]["labels"]["FLASHCHK"], 16)
    boot = {k: int(v, 16) for k, v in cv["per_look"]["boot_reset"]["labels"].items()}
    dl = {k: int(v, 16) if isinstance(v, str) else v for k, v in cv["dlog"]["labels"].items()}
    assert all(x == 0xff for x in p0[OFF:LIMIT]) and not set(TAGS) & set(cv["dlog"]["tags"])
    for k, b in cv["blocks"].items():
        assert b["file_off"] + len(b["hex"]) // 2 <= OFF or b["file_off"] >= LIMIT, k
    assert all(P.ITEMS[b] == tuple((list(EIT[SPAN[b][0]:sum(SPAN[b])]) + [0, 0])[:6]) for b in (0, 1, 2, 4))
    assert [EIT[i] for i in range(16, 21)] == [126, 127, 316, 128, 129] and P.ITEMS[3] == (126, 127, 0, 316, 128, 129)
    def cells(items):
        r = b""
        for it in items:
            st_, el = struct.unpack_from("<HH", p0, BR.IMAP + 4 * it - B)
            assert st_ & 7 == 1, it                                  # all byte settings of the MODE registry
            r += struct.pack("<IIHBB", BR.DTAB_A + (st_ >> 4) * 8 + 4, BR.DTAB_C + (st_ >> 4) * 8 + 4, el, 1, 0)
        return r
    pairs = {h[0]: h[2] for h in (struct.unpack_from("<17H", p0, 0x7dc5eb70 - B + 34 * k) for k in range(84))}
    assert all(pairs[m] == x for m, x in GAUTO.items())
    a, c = code(B + OFF, pl, dl["PUTB"], dl["PUTV"], boot["RTBL"], cells(CIT), cells(AIT), boot["BOOT"] + 7 + 5); assert OFF + len(c) <= LIMIT

    def patch(blk, va, old, target, call=None):
        b = cv["blocks"][blk]; o = va - B - b["file_off"]; h = bytearray.fromhex(b["hex"]); old = bytes.fromhex(old)
        assert h[o:o + len(old)] == old, (blk, hex(va), h[o:o + len(old)].hex())
        new = (b"\xdd" if call else b"\xdc") + struct.pack("<i", target - va)
        h[o:o + 5] = new; b["hex"] = h.hex()
    rel = lambda va, t: struct.pack("<i", t - va).hex()
    patch("PLOOK", pl["ENSURE"], "fca4" + struct.pack("<I", PL).hex() + "fcc8" + struct.pack("<I", PLM).hex() + "c905dff014", a.addr("ENS2"))
    s = pl["LOADC3"] + 3; patch("PLOOK", s, "dd" + rel(s, pl["SWAP"]) + "f014", a.addr("SWAPS"), True)
    s = flashchk + 29; patch("RALL", s, "dd" + rel(s, pl["RALLB"]) + "f014", a.addr("RALLB2"), True)
    for (site, stub), nm in ((TU, "WTU"), (TD, "WTD")): patch("TONE", site, "dc" + rel(site, stub), a.addr(nm))
    bh = cv["blocks"]["BRST"]; o = bytes.fromhex(bh["hex"]).find(bytes.fromhex(BT_X)); assert bh["hex"].count(BT_X) == 1
    patch("BRST", B + bh["file_off"] + o, BT_X, a.addr("BOOT2"))
    patch("BRST", boot["BOOT"] + 7, BT_0, a.addr("BOOT0"))

    cv["blocks"]["S3"] = {"file_off": OFF, "hex": c.hex()}
    cv["dlog"]["tags"].update(TAGS)
    names = ("IDT", "TDEF", "BASET", "Z67", "TDS", "IDV", "MON", "NEU", "LDS", "ENS2", "RALLB2", "SWAPS", "WTU", "WTD", "WEL", "WTB", "RUN", "BOOT0", "BOOT2")
    cv["per_look"]["stage"] = "S3"
    cv["per_look"]["strengths"] = {"doc": "86, 121", "labels": {k: hex(a.addr(k)) for k in names}, "note_ram": hex(BST2)}
    cv["per_look"]["slot_tables"] = {"id_file_off": a.addr("IDT") - B, "toning_file_off": a.addr("TDEF") - B, "base_file_off": a.addr("BASET") - B,
                                     "what": "per slot: u16 look identity, u8 default toning, u8 base entry (0xff empty); written by epl8mods.py"}
    cv["edits"] = cv["edits"] + ["%s: per-look toning / filter strengths, default toning from the look set, a slot is reset when its look changes" % tag]
    out = os.path.join(V.HERE, "dev", "caves", out_name)
    json.dump(cv, open(out, "w"), indent=1)
    print("wrote", out, "S3", len(c), " ".join("%s=%s" % (k, hex(a.addr(k))) for k in names))


if __name__ == "__main__":
    main()
