#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
# Copyright (C) 2026 ClockworkIdiot
"""v34e = v34d + the preset table: the fixed per-mode preset lists of 0x7dc8c1e4 (66 keys, 8-byte entries {u16 item,
u16, u32 value}; read by 0x7dbeacc5 before the dial / Myset restores, 0x7dbeabef and 0x7dbeac5a) set item 0x2e0 to 0 in
56 lists (every SCN / AP / ART key): the cause of the level going Off on the dial (v34d review). Entry 0x2e0 -> 0x2fd
(spare, already in each of those lists) in all 56; nothing else then writes 0x2e0 except the item setter.
v34d = v34c with fix (2) redone. Camera (2026-12-21 18:55): the log level still went Off. Cause: Myset save / recall
copy whole working banks (35684 <-> 34260, 0x7dc0c14c / 0x7dc0c110), so with 0x2e0 out of the Myset list its bank slot
went stale (0) and the next mode-dial restore loaded it. Fix: item 0x2e0 is in no bulk list at all, so only the menu
(item setter) ever changes it: per-mode lists of 0x7dc988c8 entry 399 0x2e0 -> 0x2fd (spare, already in every list; the
duplicate only restores an unused spare twice), Reset / other-recall list 0x7dc9ac36 entry 388 -> 0x2fd, Myset list
entry 397 -> 0x2fe (as v34c). The v34c bank-byte writes are dropped. A Full Reset no longer sets the level Off.
Older notes (v34c):
v34c = v34b + (1) per-look settings only in P / A / S / M, (2) the Diagnostic Log level is no longer changed by the
mode dial or a Myset, (3) the log file is appended to (kept across power-off and level changes).
(1) ISPASM = item 26 in 3..6 and item 109 == 0: the keys of the four P / A / S / M entries of the stock per-mode
    table 0x7dc988c8 (the only entries whose lists differ just by mode and keep 0x6f in bank 0 with the default list).
    SWAP outside P/A/S/M: BULK cleared, ACTIVE := none, nothing flushed or loaded. PRE flushes only when the target
    context (items 26 / 109 already set by 0x7dbeacc5) is P/A/S/M, so scene presets never reach an entry (v34a review).
(2) Item 0x2e0 (log level): bank byte 1 -> 0 in every per-mode list of 0x7dc988c8 (one level for every dial
    position) and Myset list entry 397 0x2e0 -> 0x2fe (spare, which v33d took out of that list).
(3) FLUSH2 (block DLOGA, file 0xea000) replaces FLUSH at the FILEFGND loop-head hook: as FLUSH, but opens with "ab"
    and writes only the records not yet written; at the start of a log (flushed == 0: power-on or a level change)
    it writes the 48-byte header first. The file is a series of sessions {header, records}; dlog_decode.py reads all.
Older notes (v34b):
v34b = v34a + review hardening and a mode-dial probe (FLUSH checks entry < 23 and base < 5; Verbose 0x8606 in PRE =
item 26 value << 16 | item 109 value, the keys of the stock per-mode tables, to find the SCN / AP / ART dial positions
before gating on them). v34a review (PASS WITH CONDITIONS): SCN / AP presets (0x7dbeacc5) are written before the hooked
restore and could leak into a base entry; a restore with no following LOADC leaves BULK set (one wrong adopt).
Older notes (v34a):
v34a = v33d + per-look settings, stage S1 (doc 116-per-look-settings-research): each look and each base keeps its own
Contrast, Sharpness, Saturation, Gradation (and on Monotone Color Filter / Monochrome Color), kept across power-off.

Why a swap: the shot set-up (0x7dd2fa80) reads the base mode's own per-mode items by raw mode, so while a look is active
its values must sit in its base's items ("engine items"). Store PL8P in the MODE settings store tail keeps one 8-byte
entry per base (0 Vivid, 1 Natural, 2 Muted, 3 Monotone, 4 Portrait) and per look slot (5..22):
  {contrast, sharpness, saturation, gradation (GUI value 0..3), filter, toning, -, -} (strengths: stage S3).
Layout: +0 MAGIC 'PL8P', +4 ACTIVE entry (0xff none), +5 ACTIVE's base, +6 version 1, +8 entries.

LOADC3 (item 0x6f on-change, record 27 +24; then LOADC2 as before) runs SWAP before the stock apply:
  new = entry of the selected Picture Mode entry (looks by GUI value 29..46, their base from the raw mode word; bases
  by GUI value; anything else = none).
  - normal: if ACTIVE != new: FLUSH ACTIVE (engine items of its base -> its entry; this also keeps SCP / Live Control /
    menu edits and a camera Reset), then LOAD new (its entry -> its base's engine items via the item setter; bytes out
    of range -> stock default, Basic 0x0605). ACTIVE := new.
  - after a bulk restore (BULK): the engine items hold the restored values: ADOPT them into the new entry (Basic 0x0602).
First use: entries of the bases := their current engine items (stock modes unchanged); looks := stock 0 (Gradation Normal).
Restore hooks (entry of the stock bulk restores, before anything is overwritten): FLUSH ACTIVE, then set BULK, so the
next SWAP adopts the restored values: Myset recall (0x7dbea9f6, Myset no. 1..4) and mode-dial memory (0x7dbea92b;
0x7dbea9f6 with no. 0). The restored engine items hold the values that the restored entry had when it was saved.
Open (camera / DLOG): every bulk restore must be followed by a picture-mode on-change (LOADC); a restore with no
LOADC would leave BULK set and the next mode change would adopt instead of load (0x8604 then 0x0602 pairs show it).
No per-edit hooks: an entry is brought up to date when its look stops being active.
Not in S1: settings pages (they still show the engine items), look-only pages, strengths per look, toning defaults
from the pack, slot identity (stages S2 / S3).

DLOG: Basic 0x0601 swap (old << 8 | new), 0x0602 Myset values adopted (new), 0x0603 store initialised (old magic),
0x0605 stored value out of range, default used (entry << 8 | field); Verbose 0x8604 bulk restore starting
(Myset no. << 8 | ACTIVE).
"""
import json, os, struct, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import gen_caves_v27e as V     # noqa: E402
import gen_caves_v31b as R     # noqa: E402

B, Asm, D2, D3, A2, A3 = V.B, V.Asm, V.D2, V.D3, V.A2, V.A3
UNC = V.UNC
ALL = D2 | D3 | A2 | A3

PL_OFF, PL_LIMIT = 0xe9000, 0xea000           # block PLOOK in the doc-68 run (EXTRA_REGIONS), after DLOGSCR (ends 0xe8bd0)
PL = 0x609faac0 + 0x1F100                    # MODE store tail, after PB5 'PL8T' (+0x1F0C0 .. +0x1F0F4)
MAGIC = 0x50384c50                           # 'PL8P'
NENT = 23
BULK, BULK_MAGIC = 0xbda613a4, 0x4b4c5542    # u32 in the never-loaded gap (uncached), 'BULK'
REC_PM = V.REC_PM
H_MY, H_MY_OLD = 0x7dbea9f6, "fca6cc88c97d"  # mov (0x7dc988cc),d2  (Myset / mode recall with item list)
H_MM, H_MM_OLD = 0x7dbea92b, "fcaec888c97d"  # movhu (0x7dc988c8),d2 (mode-dial memory recall)
ITEMS = (                                     # per base: contrast, sharpness, saturation, gradation, filter, toning
    (117, 118, 119, 312, 0, 0),               # 0 Vivid
    (120, 121, 122, 313, 0, 0),               # 1 Natural
    (123, 124, 125, 314, 0, 0),               # 2 Muted
    (126, 127, 0, 316, 128, 129),             # 3 Monotone
    (181, 182, 183, 315, 0, 0),               # 4 Portrait
)
RAW2B = bytes([0xff, 0, 1, 2, 4, 3, 0xff, 0xff])   # raw mode word -> base entry
G2B = bytes([0, 1, 2, 3, 0xff, 4, 0xff, 0xff])     # base GUI value -> base entry
MINT = bytes([0xfe, 0xfe, 0xfe, 0, 0, 0])
MAXT = bytes([2, 2, 2, 3, 4, 4])
DEFT = bytes([0, 0, 0, 1, 0, 0])                    # gradation GUI value 1 = Normal (tblB 0x7dc9be90)
DEF_W0 = 0x01000000                                 # entry bytes 0..3 = 0, 0, 0, 1

TAGS = {
    "0x0601": "per-look settings swap on picture-mode change, value = old entry << 8 | new entry (0-4 bases Vivid, Natural, Muted, Monotone, Portrait; 5-22 look slots 1-18; 255 none)",
    "0x0602": "per-look settings: values restored by a Myset recall or mode-dial memory adopted into the new entry, value = entry",
    "0x0603": "per-look settings store initialised (first use or lost), value = old magic found",
    "0x0605": "per-look settings: stored value out of range, stock default used, value = (8 + 8 x entry) << 8 | field (0 C, 1 S, 2 Sat, 3 Grad, 4 Filter, 5 Toning)",
    "0x8604": "per-look settings: stock bulk restore starting (entry flushed), value = Myset no. (0 = mode memory) << 8 | ACTIVE",
    "0x8607": "per-look settings: picture-mode change outside P/A/S/M, per-look off (ACTIVE := none), value = 0",
    "0x8606": "per-look settings probe: stock bulk restore keys, value = item 26 value << 16 | item 109 value (mode-dial key)",
}
PUTB = PUTV = None


def site(a, tag, load):
    R.site(a, tag, load, PUTB, PUTV)


def code(va0, loadc2):
    a = Asm(va0)
    n = [0]
    def jmpl(t):
        a.fix.append((len(a.c), ("j", t))); a.e(0xdc, 0, 0, 0, 0)
    def brl(op_inv, t):                       # long conditional branch: op_inv skips the jmp
        n[0] += 1; s = "_s%d" % n[0]; a.br(op_inv, s); jmpl(t); a.L(s)
    def both(emit):                           # emit(a) once with a0 = PL, once with a0 = PL + UNC
        for base in (PL, PL + UNC):
            a.imm(0xdc, base); emit()
    # ---- data ----
    a.L("ITEMS")
    for row in ITEMS: a.e(*struct.pack("<6H", *row))
    a.align()
    a.L("ITEMPTR")
    for k in range(len(ITEMS)): a.e(*struct.pack("<I", va0 + 12 * k))
    a.L("RAW2B"); a.e(*RAW2B)
    a.L("G2B"); a.e(*G2B)
    a.L("MINT"); a.e(*MINT)
    a.L("MAXT"); a.e(*MAXT)
    a.L("DEFT"); a.e(*DEFT)
    a.align()

    def prologue():                           # d0 = entry, d1 = base -> d2 = entry offset, a2 = item list, d3 = 0
        a.e(0x82)                             # mov d0,d2
        a.e(0xf8, 0xc2, 0x03)                 # asl 3,d2
        a.e(0x2a, 0x08)                       # add 8,d2
        a.imm(0xdc, a.addr("ITEMPTR"))        # mov ITEMPTR,a0
        a.e(0x55)                             # asl2 d1
        a.e(0xf1, 0x64)                       # add d1,a0
        a.e(0xf0, 0x08)                       # mov (a0),a2
        a.e(0x0c)                             # clr d3

    # ---- FLUSH(d0 = entry, d1 = base): engine items -> entry. call [d2,d3,a2,a3],20 ----
    a.L("FLUSH")
    a.e(0xa0, NENT); a.br(0xc4, "fl_e")                             # entry < 23
    a.e(0xdf, 0xf0, 0x14)
    a.L("fl_e")
    a.e(0xa5, len(ITEMS)); a.br(0xc4, "fl_b")                       # base < 5
    a.e(0xdf, 0xf0, 0x14)
    a.L("fl_b")
    prologue()
    a.L("fl_l")
    a.e(0xf0, 0x62); a.e(0xa0, 0x00); a.br(0xc8, "fl_n")          # movhu (a2),d0 ; cmp 0,d0 ; beq next
    a.call(V.ITEM_GET, ALL, 20)                                     # d0 = value
    def st():
        a.e(0xf1, 0x68); a.e(0xf1, 0x6c); a.e(0xf0, 0x50)         # add d2,a0 ; add d3,a0 ; movbu d0,(a0)
    both(st)
    a.L("fl_n")
    a.e(0x22, 0x02); a.e(0x4c); a.e(0xaf, 0x06); a.br(0xc0, "fl_l")  # add 2,a2 ; inc d3 ; cmp 6,d3 ; blt
    a.e(0xdf, 0xf0, 0x14)
    a.align()

    # ---- LOADE(d0 = entry, d1 = base): entry -> engine items (item setter). call [d2,d3,a2,a3],20 ----
    a.L("LOADE")
    prologue()
    a.L("lo_l")
    a.e(0xf0, 0x62); a.e(0xa0, 0x00); brl(0xc9, "lo_n")           # item 0 -> next
    a.imm(0xdc, PL); a.e(0xf1, 0x68); a.e(0xf1, 0x6c); a.e(0xf0, 0x44); a.e(0x11)   # d1 = (s8) entry byte
    a.imm(0xdc, a.addr("MINT")); a.e(0xf1, 0x6c); a.e(0xf0, 0x40); a.e(0x10)       # d0 = min
    a.e(0xa1); a.br(0xc0, "lo_bad")                                 # cmp d0,d1 ; blt bad
    a.imm(0xdc, a.addr("MAXT")); a.e(0xf1, 0x6c); a.e(0xf0, 0x40); a.e(0x10)       # d0 = max
    a.e(0xa1); a.br(0xc1, "lo_bad")                                 # cmp d0,d1 ; bgt bad
    a.br(0xca, "lo_set")
    a.L("lo_bad")
    site(a, 0x0605, bytes.fromhex("88" "f8c008" "f21c"))            # entry offset... see below
    a.imm(0xdc, a.addr("DEFT")); a.e(0xf1, 0x6c); a.e(0xf0, 0x44); a.e(0x11)       # d1 = default
    a.L("lo_set")
    a.e(0xf0, 0x62)                                                 # movhu (a2),d0 (item)
    a.call(V.ITEM_SETTER, D2 | D3 | A2, 16)
    a.L("lo_n")
    a.e(0x22, 0x02); a.e(0x4c); a.e(0xaf, 0x06); brl(0xc2, "lo_l")  # ... cmp 6,d3 ; blt (long)
    a.e(0xdf, 0xf0, 0x14)
    a.align()

    # ---- ENSURE: initialise the store if its magic is not valid. call [d2,d3,a2,a3],20 ----
    a.L("ENSURE")
    a.e(0xfc, 0xa4, *struct.pack("<I", PL)); a.imm(0xc8, MAGIC); a.br(0xc9, "en_i")
    a.e(0xdf, 0xf0, 0x14)
    a.L("en_i")
    site(a, 0x0603, b"")                                            # old magic in d0
    a.e(0x80, 0xff); both(lambda: (a.e(0xf8, 0x50, 0x04), a.e(0xf8, 0x50, 0x05)))   # ACTIVE, base := none
    a.e(0x80, 0x01); both(lambda: a.e(0xf8, 0x50, 0x06))            # version 1
    for b in range(len(ITEMS)):                                     # bases: their current engine items
        a.e(0x80, b); a.e(0x85, b); a.calll("FLUSH", ALL, 20)
    a.e(0x8a, 8 + 8 * len(ITEMS))                                   # d2 = offset of entry 5
    a.L("en_l")
    a.imm(0xcc, DEF_W0); a.e(0x04)                                  # d0 = word 0, d1 = 0
    both(lambda: (a.e(0xf1, 0x68), a.e(0x60), a.e(0xf8, 0x14, 0x04)))   # add d2,a0 ; mov d0,(a0) ; mov d1,(4,a0)
    a.e(0x2a, 0x08); a.e(0xfa, 0xca, *struct.pack("<H", 8 + 8 * NENT)); a.br(0xc0, "en_l")
    a.imm(0xcc, MAGIC)
    a.e(0xfc, 0x81, *struct.pack("<I", PL)); a.e(0xfc, 0x81, *struct.pack("<I", PL + UNC))   # magic last
    a.e(0xdf, 0xf0, 0x14)
    a.align()

    # ---- ISPASM -> d0 = 1 in P / A / S / M (item 26 in 3..6, item 109 == 0), else 0. call [d2,d3,a2,a3],20 ----
    a.L("ISPASM")
    a.e(0x80, 26); a.call(V.ITEM_GET, ALL, 20)
    a.e(0x28, (-3) & 0xff); a.e(0xa0, 0x04); a.br(0xc4, "ip_1")    # (item 26 - 3) unsigned < 4
    a.L("ip_0"); a.e(0x00); a.e(0xdf, 0xf0, 0x14)
    a.L("ip_1")
    a.e(0x80, 109); a.call(V.ITEM_GET, ALL, 20)
    a.e(0xa0, 0x00); a.br(0xc9, "ip_0")
    a.e(0x80, 0x01); a.e(0xdf, 0xf0, 0x14)
    a.align()

    # ---- SWAP (picture-mode change). call [d2,d3,a2,a3],20 ----
    a.L("SWAP")
    a.calll("ENSURE", ALL, 20)
    a.calll("ISPASM", ALL, 20); a.e(0xa0, 0x00); brl(0xc8, "sw_pasm")
    a.e(0x00); a.e(0xfc, 0x81, *struct.pack("<I", BULK))           # not P/A/S/M: BULK := 0, ACTIVE := none
    site(a, 0x8607, b"")
    a.e(0x80, 0xff); both(lambda: (a.e(0xf8, 0x50, 0x04), a.e(0xf8, 0x50, 0x05)))
    a.e(0xdf, 0xf0, 0x14)
    a.L("sw_pasm")
    a.e(0x80, V.ID_PM_ITEM); a.call(V.ITEM_GET, ALL, 20)           # d0 = GUI value
    a.e(0x82); a.e(0x2a, (-29) & 0xff); a.e(0xaa, 18); brl(0xc4, "sw_nl")   # d2 = g - 29 ; unsigned < 18 -> look
    a.e(0x2a, 0x05)                                                 # d2 = entry 5..22
    a.imm(0xcc, V.ID_MODE); a.e(0x90, 0x00); a.e(0x04); a.call(V.GETTER, D2 | D3, 12)   # d0 = raw mode word
    a.e(0xa0, 0x08); brl(0xc4, "sw_none")
    a.imm(0xdc, a.addr("RAW2B")); a.e(0xf1, 0x60); a.e(0xf0, 0x4c)  # d3 = base
    a.e(0xaf, 0x05); brl(0xc4, "sw_none")
    jmpl("sw_have")
    a.L("sw_nl")
    a.e(0xa0, 0x08); brl(0xc4, "sw_none")                           # g < 8
    a.imm(0xdc, a.addr("G2B")); a.e(0xf1, 0x60); a.e(0xf0, 0x4c)    # d3 = base entry
    a.e(0xaf, 0x05); brl(0xc4, "sw_none")
    a.e(0x8e)                                                       # d2 = d3
    jmpl("sw_have")
    a.L("sw_none")
    a.e(0x8a, 0xff); a.e(0x16); a.e(0x8f, 0xff); a.e(0x17)          # d2 = d3 = 0xff
    a.L("sw_have")
    a.e(0xfc, 0xa4, *struct.pack("<I", BULK)); a.imm(0xc8, BULK_MAGIC); brl(0xc8, "sw_norm")
    a.e(0x00); a.e(0xfc, 0x81, *struct.pack("<I", BULK))           # BULK := 0
    a.e(0xaa, NENT); brl(0xc4, "sw_act")                            # no entry -> just set ACTIVE
    site(a, 0x0602, b"\x88")                                        # value = entry
    a.e(0x88); a.e(0x8d); a.calll("FLUSH", ALL, 20)                 # adopt: engine items -> new entry
    jmpl("sw_act")
    a.L("sw_norm")
    a.imm(0xdc, PL); a.e(0xf8, 0x40, 0x04); a.e(0xf8, 0x44, 0x05)  # d0 = ACTIVE, d1 = its base
    a.e(0xa8); brl(0xc9, "sw_ret")                                  # cmp d2,d0 ; equal -> nothing to do
    a.e(0xa0, NENT); brl(0xc4, "sw_ld")                             # ACTIVE valid -> flush it
    a.calll("FLUSH", ALL, 20)
    a.L("sw_ld")
    a.e(0xaa, NENT); brl(0xc4, "sw_lg")                             # new valid -> load it
    a.e(0x88); a.e(0x8d); a.calll("LOADE", ALL, 20)
    a.L("sw_lg")
    site(a, 0x0601, b"\xfc\xdc" + struct.pack("<I", PL) + bytes.fromhex("f84004" "f8c008" "f218"))   # ACTIVE << 8 | new
    a.L("sw_act")
    both(lambda: (a.e(0x88), a.e(0xf8, 0x50, 0x04), a.e(0x8c), a.e(0xf8, 0x50, 0x05)))
    a.L("sw_ret")
    a.e(0xdf, 0xf0, 0x14)
    a.align()

    # ---- PRE(d0 = Myset no., 0 = mode memory): before a stock bulk restore. call [d2,d3,a2,a3],20 ----
    a.L("PRE")
    a.e(0x82)                                                       # d2 = no.
    a.e(0x80, 26); a.call(V.ITEM_GET, ALL, 20); a.e(0x83)           # d3 = item 26 (mode-dial key)
    a.e(0x80, 109); a.call(V.ITEM_GET, ALL, 20)                     # d0 = item 109
    site(a, 0x8606, bytes.fromhex("8d" "f8c110" "f214"))            # item 26 << 16 | item 109
    a.e(0xfc, 0xa4, *struct.pack("<I", PL)); a.imm(0xc8, MAGIC); brl(0xc8, "pr_x")
    a.imm(0xdc, PL); a.e(0xf8, 0x40, 0x04); a.e(0xf8, 0x44, 0x05)  # d0 = ACTIVE, d1 = base
    site(a, 0x8604, bytes.fromhex("89" "f8c108" "f214"))            # no. << 8 | ACTIVE
    a.e(0xa0, NENT); brl(0xc4, "pr_m")
    a.calll("ISPASM", ALL, 20); a.e(0xa0, 0x00); brl(0xc9, "pr_m")   # target not P/A/S/M: no flush
    a.imm(0xdc, PL); a.e(0xf8, 0x40, 0x04); a.e(0xf8, 0x44, 0x05)  # reload ACTIVE, base
    a.calll("FLUSH", ALL, 20)
    a.L("pr_m")
    a.imm(0xcc, BULK_MAGIC); a.e(0xfc, 0x81, *struct.pack("<I", BULK))   # the next SWAP adopts the restored values
    a.L("pr_x")
    a.e(0xdf, 0xf0, 0x14)
    a.align()

    # ---- hooks ----
    def hook(name, site_va, old, kind_my):
        a.L(name)
        a.e(0xf8, 0xfe, 0xec)                                       # add -20,sp
        a.e(0x42, 0x04); a.e(0x46, 0x08); a.e(0x43, 0x0c); a.e(0x47, 0x10)   # save d0, d1, a0, a1
        if not kind_my: a.e(0x00)                                   # mode memory: no. 0
        a.calll("PRE", ALL, 20)
        a.e(0x58, 0x04); a.e(0x59, 0x08); a.e(0x5c, 0x0c); a.e(0x5d, 0x10)
        a.e(0xf8, 0xfe, 0x14)                                       # add 20,sp
        a.e(*bytes.fromhex(old))                                    # replay the stock instruction
        a.jmp(site_va + 6)
        a.align()
    hook("HK_MY", H_MY, H_MY_OLD, True)
    hook("HK_MM", H_MM, H_MM_OLD, False)

    # ---- LOADC3: item 0x6f on-change -> SWAP, then LOADC2 (LOADC + Grain Type row) ----
    a.L("LOADC3")
    a.e(0xf8, 0xfe, 0xf8)                                           # add -8,sp
    a.calll("SWAP", ALL, 20)
    a.e(0xf8, 0xfe, 0x08)                                           # add 8,sp
    a.jmp(loadc2)
    a.align()
    return a


import dlog as D   # noqa: E402

DA_OFF, DA_LIMIT = 0xea000, 0xea400                 # block DLOGA (FLUSH2), doc-68 run, after PLOOK
MYSET_LIST, LVL_IDX = 0x7dc9a89a, 397
OVR_TABLE = 0x7dc988c8


def flush2(va0, mode_va_off):
    """FLUSH2: FILEFGND loop-head hook target (append). Uses d0, d1, a0, a1 only; ends with jmp BACK."""
    a = Asm(va0)
    a.L("AB"); a.e(*b"ab\0"); a.align()
    a.L("FLUSH2")
    ST = D.ST
    a.e(0x00); a.imm(0x81, D.GLOBAL)                           # replayed: clr d0 ; mov d0,(0x60788754)
    a.imm(0xdc, ST)
    a.e(0x70); a.imm(0xc8, D.MAGIC); a.br(0xc8, "f_init_ok")
    a.e(0x04)
    for o in range(4, D.HDR, 4): a.e(0xf8, 0x14, o)
    a.imm(0xcc, D.VERSION | D.CAP << 16); a.e(0xf8, 0x10, 0x04)
    a.imm(0xcc, D.MAGIC); a.e(0x60)
    a.L("f_init_ok")
    a.imm(0xcc, D.LEVEL_SETTING); a.e(0x85, D.LEVEL_ELEMENT); a.e(0x90, 0x00)
    a.call(D.GETTER, 0xc0, 12)
    a.e(0xa0, 0x03); a.br(0xc4, "f_lvok"); a.e(0x00)
    a.L("f_lvok")
    a.imm(0xdc, ST)
    a.e(0xf8, 0x04, 0x10); a.e(0xa1); a.br(0xc8, "f_same")
    a.e(0x04)
    for o in (8, 12, 20, 24, 28): a.e(0xf8, 0x14, o)
    a.e(0xf8, 0x10, 0x10)
    a.L("f_same")
    a.e(0xa0, 0x00); a.br(0xc8, "f_x")
    a.e(0xf8, 0x00, 0x08); a.e(0xf8, 0x04, 0x14); a.e(0xa1); a.br(0xc8, "f_x")
    a.e(0xf8, 0x64, 0x1e); a.e(0xa5, D.FAIL_CAP); a.br(0xc6, "f_x")
    a.e(0xf8, 0x64, 0x1c); a.e(0x29, 0x01); a.e(0xf8, 0x74, 0x1c)
    a.e(0xa5, D.FLUSH_GAP); a.br(0xc4, "f_x")
    a.br(0xca, "f_go"); a.L("f_x"); a.jmp(D.BACK); a.L("f_go")
    a.imm(0xdc, mode_va_off["PATH"]); a.imm(0xdd, va0 + a.lab["AB"])
    a.call(D.FOPEN, 0x00, 4)
    a.e(0xf1, 0xd0); a.e(0xa0, 0x00); a.br(0xc9, "f_open")
    a.imm(0xdc, ST); a.e(0xf8, 0x64, 0x1e); a.e(0x29, 0x01); a.e(0xf8, 0x74, 0x1e)
    a.br(0xca, "f_out")
    a.L("f_open")
    a.e(0xf1, 0xe1)                                            # a1 = handle
    a.imm(0xdc, ST)
    a.e(0xf8, 0x34, 0x20)                                      # keep the handle at (32,ST)
    a.e(0xf8, 0x04, 0x08)                                      # d1 = n (index)
    a.imm(0xc9, D.CAP + 1); a.br(0xc4, "f_ncap"); a.imm(0xcd, D.CAP)
    a.L("f_ncap")
    a.e(0xf8, 0x00, 0x14)                                      # d0 = already written
    a.e(0xf8, 0x14, 0x14)                                      # written := n
    a.e(0xa0, 0x00); a.br(0xc8, "f_hdr")
    a.e(0xf1, 0x01)                                            # d1 = n - written
    a.e(0xf8, 0xc1, 0x03)                                      # bytes = 8 (n - written)
    a.e(0xf8, 0xc0, 0x03); a.e(0x28, D.HDR); a.e(0xf1, 0x60)   # a0 = ST + 48 + 8 written
    a.br(0xca, "f_wr")
    a.L("f_hdr")
    a.e(0x55); a.e(0xe5); a.e(0x29, D.HDR)                     # bytes = 48 + 8 n, a0 = ST (header + records)
    a.L("f_wr")
    a.e(0x80, 0x01)
    a.call(D.FWRITE, 0xf0, 24)
    a.imm(0xdc, ST); a.e(0xf8, 0x20, 0x20)
    a.call(D.FCLOSE, 0xb0, 16)
    a.imm(0xdc, ST); a.e(0x04); a.e(0xf8, 0x14, 0x1c)          # passes := 0, failed opens := 0
    a.L("f_out")
    a.jmp(D.BACK)
    a.align()
    return a


def extra_v34c(cv, p0, tag):
    ew = cv["extra_writes"]
    # (2) log level: one bank for every dial position, and not in the Myset list
    o = MYSET_LIST + 2 * LVL_IDX
    assert p0[o - B:o - B + 2] == struct.pack("<H", 0x2e0)
    ew.append({"va": o, "old": "e002", "new": "fe02", "what": "%s: Myset list entry %d: log level 0x2e0 -> spare 0x2fe" % (tag, LVL_IDX)})
    k = 0; seen = set()
    while True:
        a_, b_, ptr, cnt = struct.unpack_from("<HHIH", p0, OVR_TABLE - B + 12 * k)
        if a_ == 0: break                                   # the stock loops stop at key 0
        k += 1
        if ptr in seen: continue
        seen.add(ptr)
        its = [struct.unpack_from("<H", p0, ptr - B + 4 * j)[0] for j in range(cnt)]
        assert its.index(0x2e0) == 399 and 0x2fd in its
        ew.append({"va": ptr + 4 * 399, "old": "e002", "new": "fd02", "what": "%s: per-mode list 0x%x entry 399: log level 0x2e0 -> spare 0x2fd" % (tag, ptr)})
    assert k == 66 and len(seen) == 27
    k = 0; seen = set(); nfix = 0
    while True:                                             # preset lists: 8-byte entries {u16 item, u16, u32 value}
        a_, b_, ptr, cnt = struct.unpack_from("<HHIH", p0, 0x7dc8c1e4 - B + 12 * k)
        if a_ == 0: break
        k += 1
        if ptr in seen: continue
        seen.add(ptr)
        its = [struct.unpack_from("<H", p0, ptr - B + 8 * j)[0] for j in range(cnt)]
        if 0x2e0 not in its: continue
        j = its.index(0x2e0); assert its.count(0x2e0) == 1 and 0x2fd in its
        ew.append({"va": ptr + 8 * j, "old": "e002", "new": "fd02", "what": "%s: preset list 0x%x entry %d: log level 0x2e0 -> spare 0x2fd" % (tag, ptr, j)})
        nfix += 1
    assert k == 66 and len(seen) == 66 and nfix == 56, (k, len(seen), nfix)
    L2 = 0x7dc9ac36
    assert p0[L2 + 2 * 388 - B:L2 + 2 * 388 - B + 2] == struct.pack("<H", 0x2e0)
    ew.append({"va": L2 + 2 * 388, "old": "e002", "new": "fd02", "what": "%s: list 0x7dc9ac36 entry 388: log level 0x2e0 -> spare 0x2fd" % tag})
    # (3) FLUSH2 and the hook
    lab = {kk: int(v, 16) for kk, v in cv["dlog"]["labels"].items()}
    a = flush2(B + DA_OFF, lab)
    blob = finish(a)
    assert DA_OFF + len(blob) <= DA_LIMIT and all(x == 0xff for x in p0[DA_OFF:DA_OFF + len(blob)])
    cv["blocks"]["DLOGA"] = {"file_off": DA_OFF, "hex": blob.hex()}
    hw = [w for w in ew if w["va"] == D.SITE]; assert len(hw) == 1
    f2 = B + DA_OFF + a.lab["FLUSH2"]
    hw[0]["new"] = (bytes([0xdc]) + struct.pack("<i", f2 - D.SITE) + b"\xcb\xcb").hex()
    hw[0]["what"] += "; %s: -> FLUSH2 (append, header per session)" % tag
    cv["dlog"]["labels"]["FLUSH2"] = hex(f2)
    cv["dlog"]["file_mode"] = "append: sessions {48-byte header, records}"


def finish(a):
    # calll fixups are ("call", label): resolve like ("j", label)
    for i, (pos, n) in enumerate(a.fix):
        if isinstance(n, tuple) and n[0] == "call":
            a.fix[i] = (pos, ("j", n[1]))
    return bytes(a.done())


def main(out_name="caves_epl8_v34e.json", tag="v34e"):
    global PUTB, PUTV
    p0 = V.stock_p0()
    cv = json.load(open(os.path.join(V.HERE, "dev", "caves", "caves_epl8_v33d.json")))
    extra_v34c(cv, p0, tag)
    lab = {k: int(v, 16) if isinstance(v, str) else v for k, v in cv["dlog"]["labels"].items()}
    PUTB, PUTV = lab["PUTB"], lab["PUTV"]
    fl = {k: int(v, 16) for k, v in cv["film_grain"]["labels"].items()}
    loadc2 = fl["LOADC2"]
    ew = cv["extra_writes"]
    r27 = V.REC0 + 60 * REC_PM + 24
    lw = [w for w in ew if w["va"] == r27]; assert len(lw) == 1 and lw[0]["new"] == struct.pack("<I", loadc2).hex()
    for va, old in ((H_MY, H_MY_OLD), (H_MM, H_MM_OLD)):
        assert p0[va - B:va - B + 6].hex() == old
        assert not any(w["va"] <= va < w["va"] + len(bytes.fromhex(w["new"])) or va <= w["va"] < va + 6 for w in ew)
    for b, row in enumerate(ITEMS):           # every item has a record with a stock family callback (sanity)
        for it in row:
            if it: assert struct.unpack_from("<I", p0, 0x7dcbefd0 - B + 4 * it)[0] & 0xffff
    assert PL >= 0x609faac0 + 0x1F0C0 + 4 + V.NIDX and PL + 8 + 8 * NENT <= 0x609faac0 + 0x20000
    for k, bl in cv["blocks"].items():
        s, e = bl["file_off"], bl["file_off"] + len(bytes.fromhex(bl["hex"]))
        assert e <= PL_OFF or s >= PL_LIMIT, k
    a = code(B + PL_OFF, loadc2)
    blob = finish(a)
    assert PL_OFF + len(blob) <= PL_LIMIT and all(x == 0xff for x in p0[PL_OFF:PL_OFF + len(blob)])
    L = {k: B + PL_OFF + v for k, v in a.lab.items() if not k.startswith(("_", "fl_", "lo_", "en_", "sw_", "pr_"))}
    cv["blocks"]["PLOOK"] = {"file_off": PL_OFF, "hex": blob.hex()}
    lw[0]["new"] = struct.pack("<I", L["LOADC3"]).hex(); lw[0]["what"] += "; %s: -> LOADC3 (per-look swap, then LOADC2)" % tag
    for va, old, lbl in ((H_MY, H_MY_OLD, "HK_MY"), (H_MM, H_MM_OLD, "HK_MM")):
        new = bytes([0xdc]) + struct.pack("<i", L[lbl] - va) + b"\xcb"
        ew.append({"va": va, "old": old, "new": new.hex(), "what": "%s: stock bulk restore entry -> %s (per-look flush first)" % (tag, lbl)})
    assert not set(TAGS) & set(cv["dlog"]["tags"])
    cv["dlog"]["tags"].update(TAGS)
    cv["per_look"] = {"doc": "116-per-look-settings-research", "stage": "S1", "store": hex(PL), "magic": hex(MAGIC),
                      "entries": NENT, "items": [list(r) for r in ITEMS], "bulk_flag": hex(BULK),
                      "labels": {k: hex(v) for k, v in L.items()}}
    cv["edits"] = cv["edits"] + ["%s: per-look Contrast / Sharpness / Saturation / Gradation / Color Filter / Monochrome Color "
                                 "(stage S1: swap at picture-mode change, Myset / mode-memory aware; PLOOK %d B at 0x%x)" % (tag, len(blob), PL_OFF)]
    out = os.path.join(V.HERE, "dev", "caves", out_name)
    json.dump(cv, open(out, "w"), indent=1)
    print("wrote", out, "PLOOK", len(blob), " ".join("%s=%s" % (k, hex(v)) for k, v in sorted(L.items(), key=lambda t: t[1])))


if __name__ == "__main__":
    main()
