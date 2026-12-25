#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
# Copyright (C) 2026 ClockworkIdiot
"""v24a = v23a + the toning and filter levels KEPT ACROSS POWER-OFF (doc 96).

Store: the camera's MODE settings store (store object at (0x60a1cb10), id 0x34, registry 0x7da3a480, 720 props; records
  packed by 0x7d9c6170 from image+8 with natural alignment end at image offset 0x131e8), live image 0x609faac0, 0x20000 B, one flash bank 0xbffca000. Boot copies the
  WHOLE bank into the image (0x7d9c4ee3 -> 0x7d9c5152, size/4 words); the save 0x7d9c4f7d compares image+8 .. size-4
  with the bank and, if different, bumps the counter, re-sums the whole image (0x7d9c50e5) and writes it all
  (0x7d9c38f8). So bytes in the unused tail are saved and reloaded by the camera itself. Nothing in stock references
  the image past 0x131e8 (cached or uncached alias) except the whole-image load/save/checksum routines. Same method as olympus-firmware-notes "saved settings"
  (E-M5 III store 50) and the Caduceus OM-3 port.
Block PB = image + 0x1F000 (0x60a19ac0; uncached 0xa0a19ac0): +0 u32 MAGIC 'PL8S', +4 toning level, +5 filter level
  (0..10, 5 = stock). Readers (M2, F, H) take the level only if MAGIC matches and the byte is 0..10, else 5. U/D write
  the defaults and MAGIC on the first press after a flash, then the new level; every store goes to the cached and the
  uncached address (as the stock property setter does) so a later cache write-back cannot undo it.
A camera menu reset (defaults builder 0x7d9c67c0) writes records only, so it keeps the levels;
  MAGIC is never cleared. Everything else as v23a (the gap bytes STR/STRF at 0xbda61000/04 are no longer used).

v23a = v22p + Monotone COLOUR FILTER strength -5..+5 on the SCP Color Filter strip (item 128), same UI as toning.
Filter engine: 0x7dde51b8(d0 = filter 1..4) returns a 3x3 int16 matrix (x256; rows sum to 256) that the colour-matrix
  stage multiplies in (0x7dde4ee6): Ye 0x7df3215a, Or 0x7df3216c, R 0x7df3217e, G 0x7df32190 (18 B each). Callers:
  0x7dde51f0 (main pipeline, from 0x7dde8c59) and 0x7dde5309. Both multiply the matrix in at once (into a stack
  buffer), so a pointer that is valid only until the next call is enough.
F (0x7dde51b8 entry -> jmp F): filter 1..4, level byte STRF (0xbda61004; 0..10, garbage -> 5):
  s == 5 -> the stock matrix pointer (exact stock); else M' = I + round((M - I) * s / 5) written to FBUF + 18*(f-1)
  (uncached gap, one buffer per filter) and returned. Filter not 1..4 -> stock "mov 0,a0; retf". Uses d0, d1, a0, a1
  and saves d2, d3 with movm; `mul` clobbers MDR, so F returns with `ret [],0` (return address at (sp) from the
  caller's `call 0x7dde51b8,[],0`).
U/D (strip host slots 11/12): item 129 -> STR (toning), item 128 -> STRF (filter). IDX 4 (N:Normal), 8 (N:None) or
  9 (N:Neutral) -> stock key. PEND = 4 (toning refresh; harmless for the filter), LAYOUT = 0 (label redraw), timer
  500 restart as v22p, `rets`.
H (string hook): ids S:Sepia 123, B:Blue 117, P:Purple 121, G:Green 118, N:Normal 2425, Ye:Yellow 124, Or:Orange 120,
  R:Red 122, N:None 2424, N:Neutral 119 -> idx 0..9. Item 129 accepts idx 0..4, item 128 accepts idx 3 and 5..9
  (G:Green is shared; the item picks the level byte). Records IDX; idx 4/8/9 -> stock label. Otherwise
  "<stock> @A057@(+N)" with the strip's level, saved to LV 0xbda61005 before the text copy.
Toning M2 and refresh G as v22p. Not yet: limit to Monotone (Art filters follow both strengths).
H may use d0, d1, a0, a1 (scratch) and d2 (saved by every caller's `call ...,[d2],8`); d3/a2/a3 untouched.
"""
import json, os, struct
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
B = 0x7d971020
OFF = 0x464d0                  # free run 0x464cd..0x46c00 in v18 (reserved from the plumbing allocator by the builder)
LIMIT = 0x46c00
VT = 0x7e618b80
ITEM, ITEM_F = 129, 128        # Monochrome Color strip, Color Filter strip (read on the camera, v22f)
SLOT11, SLOT12 = 0x7e30de67, 0x7e30de8f
TIMER_RESTART, TIMER_ID = 0x7e37f181, 500
IDX_NORMAL, IDX_NONE, IDX_NEUTRAL = 4, 8, 9
EXIT_89D8 = 0x7dde8aeb
G_SITE, G_RUN, G_SKIP = 0x7dde8b0b, 0x7dde8b11, 0x7dde8b74
S_SITE, S_CONT = 0x7e25f47b, 0x7e25f481
F_SITE, F_OLD = 0x7dde51b8, "14a001c810"     # extbu d0 ; cmp 1,d0 ; beq 0x7dde51cb
F_ZERO = 0x7dde51eb                          # stock: mov 0,a0 ; retf [],0
FMAT0 = 0x7df3215a                           # Ye, Or, R, G: 18 B each
FDIV5 = 13107                                # (x * s * 13107 + 0x8000) >> 16 = round(x * s / 5)
LANG, STRTAB, CTRL = 0x604953b8, 0x604a01f4, 0x604a23e8
STR_RAM, PEND_RAM, TOG_RAM, IDX_RAM = 0xbda61000, 0xbda61001, 0xbda61002, 0xbda61003
STRF_RAM, LV_RAM = 0xbda61004, 0xbda61005   # STRF unused since v24a (levels live in PB)
PB = 0x609faac0 + 0x1F000       # MODE store image tail block (cached); uncached = PB + 0x40000000
UNC = 0x40000000
MAGIC = 0x53384c50              # "PL8S"
OT, OF = 4, 5                   # toning / filter level offsets in PB
BUF0, BUF1 = 0xbda61100, 0xbda61200   # label buffers, 128 UTF-16 chars each
FBUF = 0xbda61300                      # 4 x 18 B filter matrices
PEND_N = 4
NS = 11                        # strengths 0..10
LABEL_IDS = (123, 117, 121, 118, 2425, 124, 120, 122, 2424, 119)   # S B P G N:Normal | Ye Or R N:None N:Neutral
ARROW = "@A057@"               # up/down arrow pair (v22n level 0, camera-confirmed)
LAYOUT = 0x604a1384            # current screen layout id; 0 makes the strip's next update do a full re-setup
REC = {1: (117, 141), 2: (139, 122), 3: (131, 133), 4: (121, 122)}
SELECT = {1: (0x7dde8ac1, 0x7df32a19), 2: (0x7dde8ac9, 0x7df32a1e), 3: (0x7dde8ad1, 0x7df32a23), 4: (0x7dde8ad9, 0x7df32a28)}


class Asm:
    def __init__(s, va): s.va, s.c, s.lab, s.fix = va, bytearray(), {}, []
    def e(s, *b): s.c.extend(b)
    def L(s, n): assert n not in s.lab, n; s.lab[n] = len(s.c)
    def br(s, op, n): s.fix.append((len(s.c), n)); s.e(op, 0)
    def jmp(s, t): j = s.va + len(s.c); s.e(0xdc, *struct.pack("<i", t - j))
    def imm(s, op2, v): s.e(0xfc, op2, *struct.pack("<I", v & 0xffffffff))
    def align(s, n=4):
        while len(s.c) % n: s.e(0xcb)
    def addr(s, n): return s.va + s.lab[n]
    def done(s):
        for pos, n in s.fix:
            rel = s.lab[n] - pos; assert -128 <= rel <= 127, n; s.c[pos + 1] = rel & 0xff
        return bytes(s.c)


def lvl(a, n, off, tag):
    """d<n> = level at PB+off if MAGIC is valid and the byte is 0..10, else 5. Uses only d<n>."""
    a.e(0xfc, 0xa4 + n, *struct.pack("<I", PB))          # mov (PB),dn
    a.e(0xfc, 0xc8 + n, *struct.pack("<I", MAGIC))       # cmp MAGIC,dn
    a.br(0xc9, tag + "_df")                              # bne default
    a.e(0xfc, 0xa8 + n, *struct.pack("<I", PB + off))    # movbu (PB+off),dn
    a.e(0xa0 + 5 * n, NS - 1); a.br(0xc7, tag + "_ok")   # cmp 10,dn ; bls ok
    a.L(tag + "_df"); a.e(0x80 + 5 * n, 0x05)            # mov 5,dn
    a.L(tag + "_ok")


def table():
    t = bytearray()
    for c in (1, 2, 3, 4):
        for s in range(NS):
            cb, cr = (max(0, min(255, 128 + int(round((v - 128) * s / 5.0)))) for v in REC[c])
            t += bytes((1, cb, cr, cb, cr))
    return bytes(t)


def build(va0):
    a = Asm(va0)
    a.L("TAB"); a.e(*table()); a.align()
    TAB = a.addr("TAB")

    # ---- M2: d0 = colour 1..4 (from the patched selects) -> a0 = TAB + 55*(c-1) + 5*s (as v22p) ----
    a.L("M2")
    a.e(0x28, 0xff)                               # add -1,d0
    lvl(a, 1, OT, "m")                            # d1 = toning level
    a.imm(0xdc, TAB)
    a.L("m_lp"); a.e(0xa0, 0x00); a.br(0xc8, "m_dn")
    a.e(0x20, 5 * NS); a.e(0x28, 0xff); a.br(0xca, "m_lp")
    a.L("m_dn")
    a.e(0x84); a.e(0x54); a.e(0xe4)               # mov d1,d0 ; asl2 d0 ; add d1,d0  (x5)
    a.e(0xf1, 0x60)                               # add d0,a0
    a.jmp(EXIT_89D8)
    a.align()

    # ---- U / D: strip host slots 11 / 12 (entered by calls; a0 = this) ----
    def key(name, stock, up):
        a.L(name)
        a.e(0xf8, 0xfe, 0xfc); a.e(0x42, 0x00)    # add -4,sp ; mov d0,(0,sp)
        a.e(0xf8, 0x60, 0x60)                     # movhu (96,a0),d0   item
        a.imm(0xdd, PB + OT)                      # mov PB+4,a1   (toning level)
        a.e(0xfa, 0xc8, *struct.pack("<H", ITEM)); a.br(0xc8, name + "_it")       # cmp 129,d0 ; beq
        a.imm(0xdd, PB + OF)                      # mov PB+5,a1   (filter level)
        a.e(0xfa, 0xc8, *struct.pack("<H", ITEM_F)); a.br(0xc9, name + "_miss")   # cmp 128,d0 ; bne miss
        a.L(name + "_it")
        a.e(0xfc, 0xa8, *struct.pack("<I", IDX_RAM))   # movbu (IDX),d0
        for v in (IDX_NORMAL, IDX_NONE, IDX_NEUTRAL):
            a.e(0xa0, v); a.br(0xc8, name + "_miss")   # N:Normal / N:None / N:Neutral selected -> stock key
        a.br(0xca, name + "_go")
        a.L(name + "_miss")                       # (placed here to keep the short branches in range)
        a.e(0x58, 0x00); a.e(0xf8, 0xfe, 0x04)    # mov (0,sp),d0 ; add 4,sp
        a.jmp(stock)
        a.L(name + "_go")
        a.e(0xf8, 0xfe, 0x04)                     # add 4,sp
        # first press after a flash: write the defaults, then MAGIC (cached and uncached)
        a.e(0xfc, 0xa4, *struct.pack("<I", PB))   # mov (PB),d0
        a.e(0xfc, 0xc8, *struct.pack("<I", MAGIC)); a.br(0xc8, name + "_mg")   # cmp MAGIC,d0 ; beq
        a.e(0x80, 0x05)                           # mov 5,d0
        for ad in (PB + OT, PB + OT + UNC, PB + OF, PB + OF + UNC):
            a.e(0xfc, 0x82, *struct.pack("<I", ad))                 # movbu d0,(ad)
        a.e(0xfc, 0xcc, *struct.pack("<I", MAGIC))                  # mov MAGIC,d0
        for ad in (PB, PB + UNC):
            a.e(0xfc, 0x81, *struct.pack("<I", ad))                 # mov d0,(ad)
        a.L(name + "_mg")
        a.e(0xf0, 0x41)                           # movbu (a1),d0   level
        a.e(0xa0, NS - 1); a.br(0xc7, name + "_ok")
        a.e(0x80, 0x05)                           # garbage -> 5
        a.L(name + "_ok")
        if up: a.e(0xa0, NS - 1); a.br(0xc6, name + "_lim"); a.e(0x40)        # cmp 10 ; bcc lim ; inc d0
        else:  a.e(0xa0, 0x00); a.br(0xc8, name + "_lim"); a.e(0x28, 0xff)    # cmp 0 ; beq lim ; add -1,d0
        a.e(0xf0, 0x51); a.imm(0xd1, UNC); a.e(0xf0, 0x51); a.imm(0xd1, -UNC)   # movbu d0,(a1) cached and uncached
        a.e(0x80, PEND_N); a.e(0xfc, 0x82, *struct.pack("<I", PEND_RAM))   # mov 4,d0 ; movbu d0,(PEND)
        a.e(0x00); a.e(0xfc, 0x81, *struct.pack("<I", LAYOUT))             # clr d0 ; mov d0,(LAYOUT)
        a.e(0x80, 0x01); a.br(0xca, name + "_t")  # mov 1,d0 ; bra tail
        a.L(name + "_lim")
        a.e(0xf0, 0x51); a.imm(0xd1, UNC); a.e(0xf0, 0x51); a.imm(0xd1, -UNC)   # movbu d0,(a1) cached and uncached   # store the sanitised value
        a.e(0x00)                                 # clr d0
        a.L(name + "_t")                          # restart the inactivity timer as the stock wrapper does
        a.e(0xf8, 0xfe, 0xf8); a.e(0x42, 0x04)    # add -8,sp ; mov d0,(4,sp)
        a.e(0xf8, 0x04, 0x04); a.e(0xa5, 0x01)    # mov (4,a0),d1 ; cmp 1,d1
        a.br(0xc9, name + "_ts")
        a.e(0xf8, 0x04, 0x68)                     # mov (104,a0),d1
        a.e(0x2c, *struct.pack("<H", TIMER_ID))   # mov 500,d0
        j = a.va + len(a.c); a.e(0xdd, *struct.pack("<i", TIMER_RESTART - j), 0xc0, 0x0c)   # call 0x7e37f181,[d2,d3],12
        a.L(name + "_ts")
        a.e(0x58, 0x04); a.e(0xf8, 0xfe, 0x08)    # mov (4,sp),d0 ; add 8,sp
        a.e(0xf0, 0xfc)                           # rets
        a.align()
    key("U", SLOT11, True)
    key("D", SLOT12, False)

    # ---- G: one-shot toning refresh (as v22p) ----
    a.L("G")
    a.e(0xfa, 0xec, *struct.pack("<H", 40966)); a.br(0xc8, "g_nd")
    a.jmp(G_RUN)
    a.L("g_nd")
    a.e(0xf8, 0x03, 0x30)                         # mov (48,a3),d0
    a.e(0xa0, 0x05); a.br(0xc9, "g_skip")
    a.imm(0xdc, PEND_RAM)
    a.e(0xf0, 0x40); a.e(0x28, 0xff)              # movbu (a0),d0 ; add -1,d0
    a.e(0xa0, PEND_N - 1); a.br(0xc1, "g_skip")   # bgt
    a.e(0xa0, 0x00); a.br(0xc0, "g_skip")         # blt
    a.e(0xf0, 0x50)                               # movbu d0,(a0)
    a.jmp(G_RUN)
    a.L("g_skip")
    a.jmp(G_SKIP)
    a.align()

    # ---- F: filter matrix with strength (jmp from 0x7dde51b8; d0 = filter; returns a0) ----
    a.L("F")
    a.e(0x14)                                     # extbu d0
    a.e(0xa0, 0x01); a.br(0xc0, "f_zero")         # cmp 1,d0 ; blt
    a.e(0xa0, 0x04); a.br(0xc1, "f_zero")         # cmp 4,d0 ; bgt
    a.imm(0xdc, FMAT0)                            # mov FMAT0,a0
    a.imm(0xdd, FBUF)                             # mov FBUF,a1
    a.L("f_sel"); a.e(0x28, 0xff); a.br(0xc8, "f_got")   # add -1,d0 ; beq
    a.e(0x20, 18); a.e(0x21, 18); a.br(0xca, "f_sel")    # add 18,a0 ; add 18,a1 ; bra
    a.L("f_got")
    lvl(a, 0, OF, "f")                            # d0 = filter level
    a.e(0xa0, 0x05); a.br(0xc8, "f_ret")          # s == 5 -> stock matrix (a0)
    a.e(0xcf, 0xc0)                               # movm [d2,d3],(sp)
    a.imm(0xce, FDIV5)                            # mov 13107,d2
    a.e(0xf2, 0x42)                               # mul d0,d2     d2 = s * 13107
    a.e(0x8f, 0x09)                               # mov 9,d3      coefficients left
    a.L("f_lp")
    a.e(0xf0, 0x60); a.e(0x18)                    # movhu (a0),d0 ; exth d0
    a.e(0x04)                                     # clr d1        identity term
    a.e(0xaf, 0x09); a.br(0xc8, "f_dg")           # cmp 9,d3 ; beq   (diagonal: elements 0, 4, 8)
    a.e(0xaf, 0x05); a.br(0xc8, "f_dg")
    a.e(0xaf, 0x01); a.br(0xc9, "f_nd")
    a.L("f_dg"); a.e(0x2d, 0x00, 0x01)            # mov 256,d1
    a.L("f_nd")
    a.e(0xf1, 0x04)                               # sub d1,d0     M - I
    a.e(0xf2, 0x48)                               # mul d2,d0
    a.imm(0xc0, 0x8000)                           # add 0x8000,d0
    a.e(0xf8, 0xc8, 0x10)                         # asr 16,d0     round((M - I) * s / 5)
    a.e(0xe4)                                     # add d1,d0     + I
    a.e(0xf0, 0x71)                               # movhu d0,(a1)
    a.e(0x20, 0x02); a.e(0x21, 0x02)              # add 2,a0 ; add 2,a1
    a.e(0x2b, 0xff); a.br(0xc9, "f_lp")           # add -1,d3 ; bne
    a.e(0x94)                                     # mov a1,a0
    a.e(0x20, 0xee)                               # add -18,a0    start of this filter's buffer
    a.e(0xce, 0xc0)                               # movm (sp),[d2,d3]
    a.L("f_ret")
    a.e(0xdf, 0x00, 0x00)                         # ret [],0
    a.L("f_zero")
    a.jmp(F_ZERO)
    a.align()

    # ---- H: string lookup hook (jmp from 0x7e25f47b; d0 = string id) ----
    a.L("H")
    a.e(0x82)                                     # mov d0,d2   (as stock)
    for i, sid in enumerate(LABEL_IDS):
        if sid < 128: a.e(0xaa, sid)                              # cmp imm8,d2
        else: a.e(0xfa, 0xca, *struct.pack("<H", sid))            # cmp imm16,d2
        a.br(0xc8, "h_i%d" % i)
    a.br(0xca, "h_stock")
    for i in range(len(LABEL_IDS)):
        a.L("h_i%d" % i); a.e(0x85, i)                            # mov i,d1   (label index)
        a.br(0xca, "h_hit")
    a.L("h_stock")
    a.e(0xfc, 0xa8, *struct.pack("<I", LANG))     # movbu (LANG),d0   (= 0x7e25f492's body)
    a.jmp(S_CONT)                                 # 0x7e25f481: extbu d0 ; table lookup ; ret [d2],8
    a.L("h_hit")
    a.e(0xfc, 0xa0, *struct.pack("<I", CTRL))     # mov (CTRL),a0
    a.e(0xb0, 0x00); a.br(0xc8, "h_stock")        # cmp 0,a0 ; beq
    a.e(0xf0, 0x00)                               # mov (a0),a0      actuator
    a.e(0xb0, 0x00); a.br(0xc8, "h_stock")
    a.e(0x70)                                     # mov (a0),d0      vtable
    a.e(0xfc, 0xc8, *struct.pack("<I", VT)); a.br(0xc9, "h_stock")
    a.e(0xf8, 0x60, 0x60)                         # movhu (96,a0),d0  item
    a.e(0xfa, 0xc8, *struct.pack("<H", ITEM)); a.br(0xc8, "h_tn")
    a.e(0xfa, 0xc8, *struct.pack("<H", ITEM_F)); a.br(0xc9, "h_stock")
    # Color Filter strip: G:Green (3) and Ye/Or/R/None/Neutral (5..9)
    a.e(0xa5, 0x03); a.br(0xc8, "h_fo")           # cmp 3,d1 ; beq
    a.e(0xa5, 0x05); a.br(0xc4, "h_stock")        # cmp 5,d1 ; bcs (idx < 5) -> stock
    a.L("h_fo")
    lvl(a, 0, OF, "hf")                           # d0 = filter level
    a.br(0xca, "h_lv")
    a.L("h_tn")                                   # Monochrome Color strip: idx 0..4
    a.e(0xa5, 0x05); a.br(0xc6, "h_stock")        # cmp 5,d1 ; bcc (idx >= 5) -> stock
    lvl(a, 0, OT, "ht")                           # d0 = toning level
    a.L("h_lv")
    a.e(0xa0, NS - 1); a.br(0xc7, "h_lok"); a.e(0x80, 0x05)
    a.L("h_lok")
    a.e(0xfc, 0x82, *struct.pack("<I", LV_RAM))   # movbu d0,(LV)
    a.e(0xfc, 0x86, *struct.pack("<I", IDX_RAM))  # movbu d1,(IDX)
    a.e(0xa5, IDX_NORMAL); a.br(0xc8, "h_st2")    # N:Normal
    a.e(0xa5, IDX_NONE); a.br(0xc8, "h_st2")      # N:None
    a.e(0xa5, IDX_NEUTRAL); a.br(0xc8, "h_st2")   # N:Neutral
    a.br(0xca, "h_go")
    a.L("h_st2")                                  # second copy of the stock path (branch range)
    a.e(0xfc, 0xa8, *struct.pack("<I", LANG))     # movbu (LANG),d0
    a.jmp(S_CONT)
    a.L("h_go")
    # stock text: a0 = ((u32*)STRTAB[lang])[id]
    a.e(0xfc, 0xa8, *struct.pack("<I", LANG))     # movbu (LANG),d0
    a.e(0x54)                                     # asl2 d0
    a.imm(0xdc, STRTAB)                           # mov STRTAB,a0
    a.e(0xf3, 0x80)                               # mov (d0,a0),a0
    a.e(0x88); a.e(0x54)                          # mov d2,d0 ; asl2 d0
    a.e(0xf3, 0x80)                               # mov (d0,a0),a0   stock UTF-16 text
    a.e(0xb0, 0x00); a.br(0xc8, "h_st2")          # NULL -> stock path
    # pick the buffer: toggle byte
    a.imm(0xdd, TOG_RAM)
    a.e(0xf0, 0x41); a.e(0x40); a.e(0xf8, 0xe0, 0x01); a.e(0xf0, 0x51)   # movbu (a1),d0 ; inc ; and 1 ; store
    a.imm(0xdd, BUF0)
    a.e(0xa0, 0x00); a.br(0xc8, "h_b0")
    a.imm(0xdd, BUF1)
    a.L("h_b0")
    a.e(0xf1, 0xd6)                               # mov a1,d2   (buffer start; the id is no longer needed)
    a.e(0x85, 40)                                 # mov 40,d1   copy at most 40 chars
    a.L("h_cp")
    a.e(0xf0, 0x60); a.e(0xa0, 0x00); a.br(0xc8, "h_app")   # movhu (a0),d0 ; cmp 0 ; beq
    a.e(0xf0, 0x71)
    a.e(0x20, 0x02); a.e(0x21, 0x02)
    a.e(0x29, 0xff); a.br(0xc9, "h_cp")
    a.L("h_app")
    def putc(ch):
        a.e(0x80, ch); a.e(0xf0, 0x71); a.e(0x21, 0x02)          # mov ch,d0 ; movhu d0,(a1) ; add 2,a1
    putc(0x20)
    for ch in ARROW.encode(): putc(ch)
    putc(0x28)                                    # '('
    a.e(0xfc, 0xa8, *struct.pack("<I", LV_RAM))   # movbu (LV),d0   (0..10)
    a.e(0xa0, NS - 1); a.br(0xc7, "h_s2"); a.e(0x80, 0x05)
    a.L("h_s2")
    a.e(0x28, 0xfb)                               # add -5,d0   level -5..+5
    a.e(0xa0, 0x00); a.br(0xc8, "h_dig"); a.br(0xc0, "h_neg")
    a.e(0x85, 0x2b); a.e(0xf0, 0x75); a.e(0x21, 0x02)     # '+'
    a.br(0xca, "h_dig")
    a.L("h_neg")
    a.e(0x85, 0x2d); a.e(0xf0, 0x75); a.e(0x21, 0x02)     # '-'
    a.e(0x81); a.e(0x00); a.e(0xf1, 0x04)         # mov d0,d1 ; clr d0 ; sub d1,d0   (d0 = -level)
    a.L("h_dig")
    a.e(0x28, 0x30)                               # add '0',d0
    a.e(0xf0, 0x71); a.e(0x21, 0x02)
    putc(0x29)                                    # ')'
    a.e(0x00); a.e(0xf0, 0x71)                    # NUL
    a.e(0xf1, 0xe8)                               # mov d2,a0   (buffer start)
    a.e(0xdf, 0x80, 0x08)                         # ret [d2],8  (as stock 0x7e25f48f)
    a.align()
    code = a.done()
    return code, {k: va0 + a.lab[k] for k in ("TAB", "M2", "U", "D", "G", "F", "H")}


def main():
    va0 = B + OFF
    code, L = build(va0)
    assert OFF + len(code) <= LIMIT, len(code)
    cv = json.load(open(os.path.join(HERE, "dev", "caves", "caves_epl8_start.json")))
    assert not cv.get("extra_writes") and LIMIT <= cv["layout"]["END"]
    BLK = "TONE"
    assert BLK not in cv["blocks"], "block name %s already used by the base caves" % BLK
    for k, b in cv["blocks"].items():
        e = b["file_off"] + len(bytes.fromhex(b["hex"]))
        assert e <= OFF or b["file_off"] >= OFF + len(code), "overlaps base block %s" % k
    cv["blocks"][BLK] = {"file_off": OFF, "hex": code.hex()}
    u32 = lambda v: struct.pack("<I", v).hex()
    ew = []
    for c, (site, rec) in SELECT.items():
        old = "fcdc" + u32(rec) + "ca" + bytes([(EXIT_89D8 - (site + 6)) & 0xff]).hex()
        new = "80%02x" % c + "dc" + struct.pack("<i", L["M2"] - (site + 2)).hex() + "cb"
        ew.append({"va": site, "old": old, "new": new, "what": "v24a toning: record %d select -> M2" % c})
    ew.append({"va": G_SITE, "old": "faec06a0c865", "new": "dc" + struct.pack("<i", L["G"] - G_SITE).hex() + "cb",
               "what": "v24a toning: toning-stage dirty test -> G (one-shot recompute)"})
    ew.append({"va": S_SITE, "old": "82cd16000000", "new": "dc" + struct.pack("<i", L["H"] - S_SITE).hex() + "cb",
               "what": "v24a label: string lookup entry -> H (level on the Monochrome Color / Color Filter strip labels)"})
    ew.append({"va": F_SITE, "old": F_OLD, "new": "dc" + struct.pack("<i", L["F"] - F_SITE).hex(),
               "what": "v24a filter: Monotone filter matrix lookup 0x7dde51b8 -> F (strength)"})
    ew.append({"va": VT + 44, "old": u32(SLOT11), "new": u32(L["U"]), "what": "v24a: strip host slot 11 (up) -> U"})
    ew.append({"va": VT + 48, "old": u32(SLOT12), "new": u32(L["D"]), "what": "v24a: strip host slot 12 (down) -> D"})
    cv["extra_writes"] = ew
    cv["toning_strength"] = {"doc": "94/95/96", "block": hex(PB), "magic": hex(MAGIC),
                             "range": "0..10 = -5..+5, 5 = stock", "labels": {k: hex(v) for k, v in L.items()}}
    cv["edits"] = cv["edits"] + ["v24a toning + filter strength -5..+5 with on-screen level: block TONE (%d B) at file 0x%x" % (len(code), OFF)]
    out = os.path.join(HERE, "dev", "caves", "caves_epl8_v24a.json")
    json.dump(cv, open(out, "w"), indent=1)
    print("wrote", out, len(code), "bytes;", " ".join("%s=%s" % (k, hex(v)) for k, v in L.items()))


if __name__ == "__main__":
    main()
