#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
# Copyright (C) 2026 ClockworkIdiot
"""gen_caves_v41a.py: v41a = v40d + 12-colour editor per look (Hue, Saturation, Lightness for each of 12 colours; doc 131).
Writes dev/caves/caves_epl8_v41a.json.

MENU (user, 2026-12-22): on a colour look's page the rows "Highlight & Shadow Settings" (was "Tone & Tint Settings", without Channel Swap),
"Colour Settings" (new) and "Grain & Halation Settings". Page behind the new row: Colour (which of the 12 is edited, RAM only, Red when a
look's page opens), Hue, Saturation, Lightness (-7..+7 of that colour), Reset Colours (No / Yes), Channel Swap (item 907, moved here).
Virtual items 910 row, 911 Colour, 912 Hue, 913 Saturation, 914 Lightness, 915 Reset. They have hooks of their own in FRONT of v39's
(ATT5 / REC5 / GET5 / SET5 -> ATT / REC / GET / SET). GET5 also answers 908 (no Channel Swap in its On / Off any more).
Page and cursor list 0x63, record and view 0xa3. TGL is full: the last jumps of its CTL and LSP go to CTL5 and LSP5.

STORE PL8C at MODE store + 0x1F380 (unused in stock and v40d): magic, version, 18 looks x 12 colours x {hue, saturation, lightness} signed
bytes = 656 bytes, both aliases. 0 = Off. Wrong magic = everything Off. A byte outside -7..+7 (damaged store only) shifts
    nothing, but the look then uses our windows with the baseline.

PICTURE: HSLH replaces the call of the stock colour stage 0x7dde7d01 at 0x7dde8cf9 (directly in front of X; live view, stills, RAW Data
Edit). That stage gives the chip 12 windows (hue / chroma / luma range, curves, hue / saturation / lightness shift): records at ctx12+676
(24 bytes), mask +964, curve pointers +5172..5208. Stock uses 7 or 8 of them for small corrections of its own (table picked by 0x7dde750f).
  - Colour look with a value set: all 12 windows are ours. Colour c is centred at 110.4 + 30 c degrees of the Cb / Cr plane, 60 degrees wide,
    triangular curve; even colours in the first bank of six, odd ones in the second, so windows of one bank never overlap and the weights of
    two neighbours add up to 1. Chroma window 5..741 (greys get weight 0), no luma window. Shift = value x step + BASE (average of the
    corrections in the stock table this mode would have used, one line per stock table).
  - Everything else: the stock call. If the curves in ctx12 are still ours, it is made to run in full (bits 1 and 28 of ctx+56, bit 2 of
    ctx+88 set for this one call), because Natural-based look -> Natural does not change the mode word.
  - Curves are marked for upload (bit 2 of ctx+88) only when the memo obj+5616 says that others were loaded, as stock does.
  Curve pointers go to ROM only (own hue / chroma curves, a flat stock curve for luma). The tone pointer is not touched.

RESETS: HZ67 in front of Z67H (first use, reset after flashing) and HBSL in front of BSL (slot holds another look).
SPACE: curves, BASE and item tables in the superseded tables of LUI (0x3a964..0x3af5a), code in those of GTUI (0x3afb4..0x3b6ac), menu data
and the lookup hooks in the new blocks HSLM (after RALL) and HSLN (after PS2). Checked here: no pointer into the superseded tables (doc 135-free-and-reclaimable).
RAM: 0xbda614d0..0xbda61503. Log 0x0Axx, see TAGS.
"""
import json, os, struct, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import gen_caves_v27e as V
import gen_caves_v39a as T
from mn103asm import TextAsm, roundtrip

B, UNC = 0x7d971020, 0x40000000
LUI, LUI_END, GTU, GTU_END = 0x3a964, 0x3af5a, 0x3afb4, 0x3b6ac            # superseded tables inside blocks LUI and GTUI
HM, HM_END, HN, HN_END = 0xeebf4, 0xeefe0, 0xecc98, 0xed000                # after RALL, after PS2
QC, CMAG, CVER, NL, NC = 0x609faac0 + 0x1F380, 0x43384c50, 1, 18, 12       # 'PL8C'
SIZE = 8 + NL * 3 * NC
HVM, HMAG, HVV, HSEL, HRST, HENT, LASTH = 0xbda614d0, 0x4c534856, 0xbda614d4, 0xbda614f8, 0xbda614f9, 0xbda614fa, 0xbda614fc
ITEM0, ROW, COL, HUE, SAT, LIG, RST = 900, 910, 911, 912, 913, 914, 915
PAGE, REC = 0x63, 0xa3
COLOURS = ("Red", "Orange", "Yellow", "Lime", "Green", "Mint", "Teal", "Azure", "Blue", "Purple", "Magenta", "Rose")
NAME_HS, NAME_C = "Highlight & Shadow Settings", "Colour Settings"
LABELS = {COL: "Colour", HUE: "Hue", SAT: "Saturation", LIG: "Lightness", RST: "Reset Colours"}
LIM, HSTEP, SSTEP, SGREY, LSTEP = 7, 273, 36, -288, 20                     # hue 32768 = 360 degrees; saturation 256 = 100 %; lightness of 1023
CENTRE, WIDTH = 110.4, 5461                                                # degrees ; 1/6 turn
ANG = [round((CENTRE - 30 + 30 * c) * 32768 / 360) % 32768 for c in range(NC)]
CHROMA, RECIP = 736 << 16 | 5, 0x09b2 << 16 | 0x0cc0                       # start 5, width 736 ; 256 / 736 and 256 / 5461 as mantissa | shift << 8
TRI = (0, 8, 16, 24, 32, 39, 47, 55, 63, 55, 47, 39, 31, 24, 16, 8)
FLAT = 0x7df35984 + 0x450                                                  # stock curve, 63 everywhere (one full bank of six)
PTRS = (5172, 5176, 5180, 5188, 5184, 5192, 5196, 5200, 5204, 5208)        # hue u32 A / B, chroma u32 A / B, chroma u16 A / B, luma A / B, hue u16 A / B
# least-squares average of the stock corrections per colour, {hue / 8, saturation, lightness} x 12, by stock table (Vivid / Natural / Portrait, Muted)
BASE = ((0x7df32a34, (17, -6, -1, -2, -6, 0, 102, 12, 3, 23, -3, 0, -6, 1, 0, 2, -1, 1, -11, 15, -12, -5, 0, 2, 27, -6, 0, 20, -5, 0, -2, 1, 0, -7, 1, -1)),
        (0x7df33608, (9, -2, -1, 5, -5, 0, 9, 12, 3, 4, -3, 0, -2, 2, 0, 2, -3, 1, -24, 33, -12, -3, -3, 2, 27, -6, 0, 20, -5, 0, -2, 1, 0, -6, 0, -1)),
        (0x7df341dc, (20, -9, -1, 4, 5, 2, 50, 11, 3, 11, -4, -1, -3, 1, 0, 1, -1, 1, -10, 15, -12, -5, 0, 2, 27, -6, 0, 20, -5, 0, -3, 0, 0, -3, 2, 0)),
        (0x7df34db0, (14, -5, 0, 8, 5, 2, 10, 11, 3, 3, -4, -1, -1, 2, 0, 2, -3, 1, -24, 33, -12, -3, -3, 2, 27, -6, 0, 20, -5, 0, -3, 1, 0, -3, 1, 0)))
SITE, STAGE = 0x7dde8cf9, 0x7dde7d01
TAGS = {
    "0x0a01": "colour value stored from the menu, value = look slot << 16 | index << 8 | signed byte (index = 3 x colour + 0 Hue, 1 Saturation, 2 Lightness; colours 0 Red, Orange, Yellow, Lime, Green, Mint, 6 Teal, Azure, Blue, Purple, Magenta, 11 Rose)",
    "0x0a02": "Reset Colours: all 12 colours of the look set to 0, value = look slot",
    "0x0a03": "store PL8C initialised (first use or lost), value = old magic found",
    "0x0a04": "per still: colours of the look that have a value, value = look slot << 16 | bit per colour (bit 0 Red .. bit 11 Rose; 0 = none)",
    "0x0a06": "colour value out of range, not stored, value = index << 8 | byte",
    "0x8a01": "look page opened: colour values loaded, value = look slot << 16 | bit per colour (0xff0000 = no look)",
    "0x8a02": "picture code: colours in use changed, value = stock table << 28 (0-3, 4 unknown) | look slot << 16 | bit per colour ; 0 = stock colour stage",
    "0x8a04": "picture code: stock colour stage refreshed after a look with colour values, value = picture mode word",
    "0x8a07": "colour setting change ignored (no look's page loaded), value = 0",
}


def clamp(v): return v if -LIM <= v <= LIM else 0


def model(vals, base):
    """Reference model: 36 signed bytes, 36 baseline numbers -> 12 records of 6 words, in the chip's order."""
    out = [None] * 12
    for c in range(NC):
        h, s, l = (clamp(v) for v in vals[3 * c:3 * c + 3]); bh, bs, bl = base[3 * c:3 * c + 3]
        H = h * HSTEP + 8 * bh; S = (SGREY if s == -LIM else s * SSTEP) + bs; L = l * LSTEP + bl
        out[c // 2 + 6 * (c & 1)] = (WIDTH << 16 | ANG[c], CHROMA, 0, RECIP, (H & 0xffff) << 16, (L & 0xffff) << 16 | S & 0xffff)
    return out


CODE = """
; ==== HPTR(d0 = look slot) -> a0 = its 36 bytes or 0 (slot not 1..18, store invalid). Uses d0. call [],0 ====
HPTR:   add -1,d0
        cmp 17,d0
        bhi hp_0
        asl2 d0
        mov QC+8,a0
        add d0,a0
        asl 3,d0
        add d0,a0
        mov (QC),d0
        cmp CMAG,d0
        beq hp_x
hp_0:   mov 0,a0
hp_x:   ret [],0

; ==== HBY(d0 = byte) -> d0 = signed value, 0 if not -7..+7. call [],0 ====
HBY:    add 7,d0
        extbu d0
        cmp 14,d0
        bls hb_1
        mov 7,d0
hb_1:   add -7,d0
        ret [],0

; ==== HMASK(a0 = 36 bytes) -> d0 = bit per colour with a value. Uses d1, a0. call [d2,d3],12 ====
HMASK:  clr d0
        mov 1,d1
hm_1:   movbu (a0),d2
        movbu (1,a0),d3
        or d3,d2
        movbu (2,a0),d3
        or d3,d2
        cmp 0,d2
        beq hm_2
        or d1,d0
hm_2:   add 3,a0
        add d1,d1
        cmp 4096,d1
        bne hm_1
        ret [d2,d3],12

; ==== HSLH: in place of the stock colour stage. a0 = ctx -> a0 = ctx. call [d2,d3,a2,a3],48 ====
; (4) the look's 36 bytes, (8) bit per colour, (12) look slot, (16) ctx, (20) colour, (24) hue word, (28) bits of ctx+56 kept
HSLH:   mov a0,d3
        mov d3,(16,sp)
        mov (4,a0),a2
        movhu (12,a2),d0
        cmp 61453,d0            ; stock switches its stage off for this request
        beq h_pl
        mov (48,a0),d0          ; picture mode word: colour modes only (not 5 Monotone, no art filter)
        cmp 255,d0
        bhi h_st
        cmp 5,d0
        beq h_st
        mov (956,a2),d0         ; table handed in from outside
        cmp 0,d0
        bne h_st
        mov 40249,d0
        mov 0,a0
        mov 0,d1
        call H_CTX,[d2,d3],12
        mov d0,(12,sp)
        call HPTR,[],0
        cmp 0,a0
        beq h_st
        mov a0,(4,sp)
        call HMASK,[d2,d3],12
        mov d0,(8,sp)
        cmp 0,d0
        beq h_st

        mov d3,a1               ; baseline of the table stock would use
        mov (4,a1),a0
        call PICK,[d2,a2,a3],12
        mov (a0),d0
        mov BASE,a0
        mov 0,d1
h_b:    mov (a0),d2
        cmp d0,d2
        beq h_bf
        add 40,a0
        inc d1
        cmp 4,d1                ; not found: line 4, all 0
        bne h_b
h_bf:   inc4 a0
        mov a0,a1               ; a1 = baseline
        asl 12,d1               ; log when the values in use change
        mov (12,sp),d0
        or d1,d0
        asl 16,d0
        mov (8,sp),d1
        or d1,d0
        mov (LASTH),d1
        cmp d0,d1
        beq h_l
        mov d0,(LASTH)
        mov 0x8a02,d1
        call PUTV,[],0
h_l:    mov d3,a0
        mov (12,a0),a3
        mov (4,sp),a2
        mov a3,a0
        add 676,a0              ; first bank: records 0..5, second bank 144 bytes on
        mov ANG,d0
        mov d0,(24,sp)
        clr d0
        mov d0,(20,sp)
h_c:    movbu (a2),d0           ; hue
        call HBY,[],0
        mov HSTEP,d1
        mul d1,d0
        movbu (a1),d2
        extb d2
        asl 3,d2
        add d2,d0
        asl 16,d0
        mov d0,(16,a0)
        movbu (2,a2),d0         ; lightness
        call HBY,[],0
        mov LSTEP,d1
        mul d1,d0
        movbu (2,a1),d2
        extb d2
        add d2,d0
        asl 16,d0
        mov d0,d3
        movbu (1,a2),d0         ; saturation
        call HBY,[],0
        cmp -7,d0
        bne h_s
        mov SGREY,d0
        bra h_s1
h_s:    mov SSTEP,d1
        mul d1,d0
h_s1:   movbu (1,a1),d2
        extb d2
        add d2,d0
        exthu d0
        or d3,d0
        mov d0,(20,a0)
        mov (24,sp),d0          ; window
        mov d0,d1
        add 2,d1
        mov d1,(24,sp)
        mov a0,d2
        mov d0,a0
        movhu (a0),d0
        mov d2,a0
        or WIDTH16,d0
        mov d0,(a0)
        mov CHROMA,d0
        mov d0,(4,a0)
        clr d0
        mov d0,(8,a0)
        mov RECIP,d0
        mov d0,(12,a0)
        add 3,a2
        add 3,a1
        mov (20,sp),d0
        btst 1,d0
        beq h_o
        add -120,a0             ; odd -> next record of the first bank
        bra h_n
h_o:    add 144,a0              ; even -> same place in the second bank
h_n:    inc d0
        mov d0,(20,sp)
        cmp 12,d0
        bne h_c
        mov 0xfff,d0
        mov d0,(964,a3)
        mov (8,a3),d0
        and -17,d0
        mov d0,(8,a3)
        mov CHUE,d0
        mov d0,(5172,a3)
        mov d0,(5176,a3)
        mov CCHR,d0
        mov d0,(5180,a3)
        mov d0,(5188,a3)
        mov CCHR2,d0
        mov d0,(5184,a3)
        mov d0,(5192,a3)
        mov FLAT,d0
        mov d0,(5196,a3)
        mov d0,(5200,a3)
        mov CHUE2,d0
        mov d0,(5204,a3)
        mov d0,(5208,a3)
        mov (16,sp),a2          ; curves to the chip only when others were loaded (memo obj+5616, as stock)
        mov (52,a2),a0
        cmp 0,a0
        beq h_u
        mov (5616,a0),d0
        cmp CHUE,d0
        bne h_k
        mov (88,a2),d0
        and -5,d0
        mov d0,(88,a2)
        bra h_x
h_k:    mov CHUE,d0
        mov d0,(5616,a0)
h_u:    mov (88,a2),d0
        or 4,d0
        mov d0,(88,a2)
h_x:    mov (16,sp),a0
        ret [d2,d3,a2,a3],48

h_st:   mov (16,sp),a2          ; stock
        mov (12,a2),a3
        mov (5172,a3),d0
        cmp CHUE,d0
        beq h_rf
h_pl:   mov (LASTH),d0
        cmp 0,d0
        beq h_p1
        clr d0
        mov d0,(LASTH)
        mov 0x8a02,d1
        call PUTV,[],0
h_p1:   mov (16,sp),a0
        call STAGE,[d2,a2,a3],16
        bra h_x
h_rf:   mov (48,a2),d0          ; our curves are still in this context: one full refresh
        mov 0x8a04,d1
        call PUTV,[],0
        clr d0
        mov d0,(LASTH)
        mov (56,a2),d0
        mov d0,(28,sp)
        or 0x10000002,d0
        mov d0,(56,a2)
        mov (88,a2),d0
        or 4,d0
        mov d0,(88,a2)
        mov a2,a0
        call STAGE,[d2,a2,a3],16
        mov (16,sp),a2
        mov (28,sp),d0
        mov d0,(56,a2)
        bra h_x

; ==== HQZ: PL8C := all 0, valid. Plain memory (also used at power-on). Uses d0, d1, a0. call [],0 ====
HQZ:    mov QC,a0
hq_1:   clr d0
        mov d0,(a0)
        mov NWORDS,d1
        add 8,a0
hq_2:   mov d0,(a0)
        inc4 a0
        add -1,d1
        bne hq_2
        add 0-SIZE,a0
        mov CVER,d0
        mov d0,(4,a0)
        mov CMAG,d0
        mov d0,(a0)
        add 0x40000000,a0
        cmp QC+0x40000000,a0
        beq hq_1
        ret [],0

HZ67:   add -4,sp               ; all entries reset / store set up: PL8C too
        call HQZ,[],0
        add 4,sp
        jmp Z67H

; ==== HBSL: BOOT2's slot reset, d2 = slot - 1 (d3 kept): the look's 36 bytes := 0, then BSL. Only d0 and a0 change ====
HBSL:   mov d2,d0
        asl2 d0
        mov QC+8,a0
        add d0,a0
        asl 3,d0
        add d0,a0
        clr d0
;CLR9
        add 0x40000000,a0
;CLR9
        jmp BSL

; ==== HPH: DLOG's per-still record: our record first, then PH. (32,sp) = look slot ; d0, d1 are PH's ====
HPH:    add -16,sp
        mov d0,(4,sp)
        mov d1,(8,sp)
        mov (48,sp),d0
        call HPTR,[],0
        cmp 0,a0
        beq hh_x
        call HMASK,[d2,d3],12
        mov (48,sp),d1
        asl 16,d1
        or d1,d0
        mov 0x0a04,d1
        call PUTB,[],0
hh_x:   mov (4,sp),d0
        mov (8,sp),d1
        add 16,sp
        jmp PH

; ==== VIEWH5: Right / OK on a menu list, in front of VIEWH4. d0 = highlighted value ; (16,sp) = controller ====
VIEWH5: add -20,sp
        mov d0,(4,sp)
        mov d1,(8,sp)
        mov a0,(12,sp)
        mov a1,(16,sp)
        mov (36,sp),a0
        mov (72,a0),d1
        cmp 3,d1
        bne vh_x
        cmp 47,d0
        bhi vh_x
        call HLOAD,[d2,d3,a2,a3],20
vh_x:   mov (4,sp),d0
        mov (8,sp),d1
        mov (12,sp),a0
        mov (16,sp),a1
        add 20,sp
        jmp VIEWH4

; ==== HLOAD(d0 = GUI value of the page being opened): HENT = slot or 255, HVV = its values, Colour := Red ====
HLOAD:  mov d0,d2
        add -28,d2
        mov d2,d0
        add -1,d0
        cmp 17,d0
        bls hl_1
        mov 255,d2
hl_1:   movbu d2,(HENT)
        clr d0
        movbu d0,(HSEL)
        movbu d0,(HRST)
        mov d2,d0
        call HPTR,[],0
        mov a0,a2
        mov HVV,a3
        mov 36,d3
hl_2:   clr d0
        cmp 0,a2
        beq hl_3
        movbu (a2),d0
        call HBY,[],0
        inc a2
hl_3:   movbu d0,(a3)
        inc a3
        add -1,d3
        bne hl_2
        mov HMAG,d0
        mov d0,(HVM)
        mov HVV,a0
        call HMASK,[d2,d3],12
        asl 16,d2
        or d2,d0
        mov 0x8a01,d1
        call PUTV,[],0
        ret [d2,d3,a2,a3],20

; ==== HWSV: on-change of every new item (entered by calls) ====
HWSV:   add -8,sp
        call HSAVE,[d2,d3,a2,a3],28
        clr d0
        ret [],8

; (4) index 0..35, (8) 1 after Reset Colours: one record instead of 36
HSAVE:  mov (HVM),d0
        cmp HMAG,d0
        bne hs_no
        movbu (HENT),d2
        mov d2,d0
        add -1,d0
        cmp 17,d0
        bhi hs_no
        clr d1
        mov d1,(4,sp)
        movbu (HRST),d0
        mov d0,(8,sp)
        cmp 0,d0
        beq hs_1
        movbu d1,(HRST)
        mov HVV,a0
        mov 9,d0
hs_0:   mov d1,(a0)
        inc4 a0
        add -1,d0
        bne hs_0
        mov d2,d0
        mov 0x0a02,d1
        call PUTB,[],0
hs_1:   mov d2,d0               ; a2 = the look's bytes, valid or not
        add -1,d0
        asl2 d0
        mov QC+8,a2
        add d0,a2
        asl 3,d0
        add d0,a2
        mov HVV,a3
hs_l:   movbu (a3),d3
        mov d3,d0
        call HBY,[],0
        extbu d0
        cmp d0,d3
        beq hs_2
        mov (4,sp),d0
        asl 8,d0
        or d3,d0
        mov 0x0a06,d1
        call PUTB,[],0
        bra hs_n
hs_2:   clr d0
        mov (QC),d1
        cmp CMAG,d1
        bne hs_3
        movbu (a2),d0
hs_3:   cmp d0,d3
        beq hs_n
        cmp CMAG,d1
        beq hs_4
        mov d1,d0
        mov 0x0a03,d1
        call PUTB,[],0
        call HQZ,[],0
hs_4:   movbu d3,(a2)
        mov a2,a0
        add 0x40000000,a0
        movbu d3,(a0)
        mov (8,sp),d0
        cmp 0,d0
        bne hs_n
        mov d2,d0
        asl 8,d0
        mov (4,sp),d1
        or d1,d0
        asl 8,d0
        or d3,d0
        mov 0x0a01,d1
        call PUTB,[],0
hs_n:   inc a2
        inc a3
        mov (4,sp),d0
        inc d0
        mov d0,(4,sp)
        cmp 36,d0
        bne hs_l
        ret [d2,d3,a2,a3],28
hs_no:  clr d0
        mov 0x8a07,d1
        call PUTV,[],0
        ret [d2,d3,a2,a3],28

; ==== raw read (d0 = item) in front of GET: 908 and 910..915. Only d0, d1, a0, a1 change ====
GET5:   cmp ITEM0+8,d0
        bcs g5_j
        beq g5_8
        cmp ROW,d0
        bcs g5_j
        cmp RST,d0
        bhi g5_j
        mov (HVM),a0
        cmp HMAG,a0
        bne g5_0
        add 0-ROW,d0
        cmp 0,d0
        beq g5_r
        cmp 1,d0
        beq g5_c
        cmp 5,d0
        beq g5_0
        mov HVV-2,a0            ; Hue, Saturation, Lightness of the colour chosen
        add d0,a0
        movbu (HSEL),d0
        add d0,a0
        add d0,d0
        add d0,a0
        movbu (a0),d0
        extb d0
        jmp GET_BACK
g5_c:   movbu (HSEL),d0
        jmp GET_BACK
g5_r:   mov HVV,a0              ; the row: On if a colour has a value or Channel Swap is set
        mov 9,d1
        mov 0,a1
g5_1:   mov (a0),d0
        cmp 0,d0
        bne g5_y
        inc4 a0
        add -1,d1
        bne g5_1
        mov (VVM),a0
        cmp VMAG,a0
        bne g5_0
        movbu (VV+7),d0
        cmp 0,d0
        beq g5_0
g5_y:   mov 1,d0
        jmp GET_BACK
g5_0:   clr d0
        jmp GET_BACK
g5_8:   mov (VVM),a0            ; Highlight & Shadow Settings: a tint, Blacks, Whites or Base Curve (a level alone does nothing)
        cmp VMAG,a0
        bne g5_0
        mov (VV),d0
        and 0x00ff00ff,d0
        mov (VV+4),d1
        and 0x00ffffff,d1
        or d1,d0
        cmp 0,d0
        bne g5_y
        bra g5_0
g5_j:   jmp GET

; ==== raw write (d0 = item, d1 = value) in front of SET ; frame [d2,d3],12 of the function hooked ====
SET5:   mov d0,d2
        exthu d2
        cmp ROW,d2
        bcs s5_j
        cmp RST,d2
        bhi s5_j
        mov (HVM),a0
        cmp HMAG,a0
        bne s5_x
        cmp COL,d2
        bcs s5_x                ; the row itself holds no value
        beq s5_c
        cmp RST,d2
        beq s5_r
        mov HVV-HUE,a0
        add d2,a0
        movbu (HSEL),d2
        add d2,a0
        add d2,d2
        add d2,a0
        movbu d1,(a0)
s5_x:   ret [d2,d3],12
s5_c:   cmp 11,d1
        bhi s5_x
        movbu d1,(HSEL)
        ret [d2,d3],12
s5_r:   movbu d1,(HRST)
        ret [d2,d3],12
s5_j:   jmp SET
"""

CODE2 = """
; ==== not-found exits of the two lookups (d0 = item, a1 = 0: none ; retf functions: no calls, d0 kept) ====
ATT5:   cmp 0,a1
        bne a5_j
        cmp ROW,d0
        bcs a5_j
        cmp RST,d0
        bhi a5_j
        mov d0,d1
        add 0-ROW,d1
        asl2 d1
        mov ATTRS5,a0
        add d1,a0
        asl2 d1
        add d1,a0
        retf [],0
a5_j:   jmp ATT

REC5:   cmp 0,a1
        bne r5_j
        cmp ROW,d0
        bcs r5_j
        cmp RST,d0
        bhi r5_j
        mov RECV5,a0
        retf [],0
r5_j:   jmp REC

; ==== CTL5 / LSP5: page and cursor list 0x63, behind the compares of CTL and LSP (block TGL is full) ====
CTL5:   mov CTE5,a2
        cmp PAGE,a1
        beq c5_f
        jmp CTL_LOOP
c5_f:   jmp CT_F
LSP5:   mov SUBE5,a2
        cmp PAGE,a0
        beq l5_f
        jmp LSP_LOOP
l5_f:   jmp LP_F
        .align 4
CTE5:   .word PAGE,3,PAGE,POP5,6,0,0,0,0
SUBE5:  .word PAGE,LIST5,6
RECV5:  .word ROW,0,0,0,0,0,HWSV,0,0,0,0,0,0,0,0
"""


def main(src="caves_epl8_v40d.json", out_name="caves_epl8_v41a.json", tag="v41a", objdump=os.environ.get("EPL8_OBJDUMP"), mutate=None, tail_order=None):
    """tail_order: the last three items of a look's page (v42a). mutate: {old text: new text} of the code for the deliberately broken builds of the simulator test."""
    p0 = V.stock_p0(); cv = json.load(open(os.path.join(V.HERE, "dev", "caves", src)))
    ew, dl, tl = cv["extra_writes"], cv["dlog"]["labels"], {k: int(v, 16) for k, v in cv["tone_group"]["labels"].items()}
    for w in ew:
        if isinstance(w["va"], str): w["va"] = int(w["va"], 16)
    img = bytearray(p0)
    for b in cv["blocks"].values(): h = bytes.fromhex(b["hex"]); img[b["file_off"]:b["file_off"] + len(h)] = h
    for w in ew: h = bytes.fromhex(w["new"]); img[w["va"] - B:w["va"] - B + len(h)] = h
    rd = lambda va, n, f="I": struct.unpack_from("<%d%s" % (n, f), img, va - B)
    txt = lambda va: bytes(img[va - B:img.index(0, va - B)]).decode("ascii")
    assert not set(TAGS) & set(cv["dlog"]["tags"])
    # ---- space: superseded tables without a pointer into them (any byte position, cached / uncached, relative calls and jumps) ----
    dead = ((LUI - 2, LUI_END), (GTU, GTU_END)); inside = lambda o: any(s <= o < e for s, e in dead)
    for i in range(len(img) - 4):
        if img[i + 3] in (0x7d, 0xbd) and img[i + 2] in (0x9a, 0x9b):
            t = (struct.unpack_from("<I", img, i)[0] & ~UNC) - B; assert not inside(t) or inside(i), (hex(i), hex(t))
    for nm, (s, e) in zip(("LUI", "GTUI"), dead):
        b = cv["blocks"][nm]; assert b["file_off"] <= s and e <= b["file_off"] + len(b["hex"]) // 2, nm
    for o, e in ((HM, HM_END), (HN, HN_END)):
        assert all(x == 0xff for x in img[o:e]) and all(b["file_off"] + len(b["hex"]) // 2 <= o or b["file_off"] >= e for b in cv["blocks"].values())
    # ---- the new numbers are in none of the camera's tables, nor in ours ----
    for va, n, st in ((0x7dcab5b8, 614, 20), (V.REC0, 130, 60), (0x7dc79ad0, 115, 12), (0x7e40af5c, 479, 12), (0x7dc5eb70, 84, 34)):
        assert not [k for k in range(n) if ROW <= struct.unpack_from("<H", p0, va - B + st * k)[0] <= RST]
    lp = cv["look_pages"]; sp = lp["sub_pages"]; assert [s["ctrl"] for s in sp] == [0x60, 0x61, 0x62] and [s["n"] for s in sp] == [8, 7, 3]

    # ---- menu data ----
    lr = lp["look_rows"]; R0, n0 = lr["3"]; assert n0 == 6 and all(lr[k] == [R0, 6] for k in "3456")
    rows = [bytes(img[R0 - B + 36 * k:R0 - B + 36 * k + 36]) for k in range(6)]
    ids = [struct.unpack_from("<I", r)[0] for r in rows]; assert ids[-2:] == [908, 909] and max(ids[:-2]) < 900, ids
    onoff = struct.unpack_from("<II", rows[4], 12); assert onoff[1] == 2 and [txt(rd(onoff[0] + 12 * k + 8, 1)[0]) for k in (0, 1)] == ["Off", "On"]
    tone = sp[0]["rows"]; swap = bytes(img[tone - B + 36 * 7:tone - B + 36 * 8]); assert struct.unpack_from("<I", swap)[0] == 907
    have = {txt(rd(tl[l] + 12 * k + 8, 1)[0]): rd(tl[l] + 12 * k + 8, 1)[0] for l, n in (("VT", 9), ("VB", 11)) for k in range(n)}
    assert len(have) == 20 and all(x in have for x in ("Off", "Red", "Teal", "Magenta", "-5", "0", "+5"))
    blob, blob2, done = bytearray(), bytearray(), {}
    def put(data, al=4, second=False):
        if data in done: return done[data]
        o, b, lim = (HN, blob2, HN_END) if second else (HM, blob, HM_END)
        while (o + len(b)) % al: b.append(0)
        done[data] = B + o + len(b); b.extend(data); assert o + len(b) <= lim, "menu data too long"
        return done[data]
    def s(t):
        assert len(t) <= 32 and t.isascii(); return have[t] if t in have else put(t.encode() + b"\0", 1, True)
    vals = lambda l: (put(b"".join(struct.pack("<iII", v, 5, s(x)) for v, x in l), second=True), len(l))
    VCOL, V7 = vals(list(enumerate(COLOURS))), vals([(k, "%+d" % k if k else "0") for k in range(-LIM, LIM + 1)])
    VYN = vals([(0, "No"), (1, "Yes")])
    row = lambda it, label, l: struct.pack("<IHHI", it, 5, 0, s(label)) + struct.pack("<II", *l) + struct.pack("<II", 0, 0x7e64c820) + struct.pack("<II", *l)
    ROWS5 = put(b"".join(row(i, LABELS[i], l) for i, l in ((COL, VCOL), (HUE, V7), (SAT, V7), (LIG, V7), (RST, VYN))) + swap)
    order = (COL, HUE, SAT, LIG, RST, 907)
    POP5, LIST5 = put(b"".join(struct.pack("<IHHI", 0, i, 0, 0) for i in order)), put(struct.pack("<6H", *order), 2)
    TIT, TIT_HS = (put(struct.pack("<HHI", 5, 0, s(n))) for n in (NAME_C, NAME_HS))
    # the colour looks' page: one row more ; the row and page name "Tone & Tint Settings" -> "Highlight & Shadow Settings"
    old_name = struct.unpack_from("<I", rows[4], 8)[0]; assert txt(old_name) == "Tone & Tint Settings"
    rows[4] = rows[4][:8] + struct.pack("<I", s(NAME_HS)) + rows[4][12:]
    rows.insert(5, row(ROW, NAME_C, onoff))
    if tail_order: k_ = {struct.unpack_from("<I", r)[0]: r for r in rows[4:]}; rows[4:] = [k_[i] for i in tail_order]
    RLOOK, ILOOK = put(b"".join(rows)), put(struct.pack("<7H", *[struct.unpack_from("<I", r)[0] for r in rows]), 2)
    for k in "3456": lr[k] = [RLOOK, 7]
    def inblk(blk, va, old, new):
        b = cv["blocks"][blk]; h = bytearray.fromhex(b["hex"]); o = va - B - b["file_off"]
        assert len(old) == len(new) and bytes(h[o:o + len(old)]) == old, (blk, hex(va), h[o:o + len(old)].hex(), old.hex())
        h[o:o + len(new)] = new; b["hex"] = h.hex(); img[va - B:va - B + len(new)] = new
    u32 = lambda *v: struct.pack("<%dI" % len(v), *v)
    RM, nm = lr["7"]; assert nm == 7 and rd(RM + 36 * 5, 1)[0] == 908 and rd(RM + 36 * 5 + 8, 1)[0] == old_name       # Monotone looks: only the name
    inblk("PS2", RM + 36 * 5 + 8, u32(old_name), u32(s(NAME_HS)))
    for x in sp[:2]: x["title"] = TIT_HS
    sp[0]["n"] = 7
    inblk("TGL", tl["CTE"] + 16, u32(8), u32(7)); inblk("TGL", tl["SUBE"] + 8, u32(8), u32(7))                         # Channel Swap leaves page 0x60
    for k in range(4):                                                                                                  # long cursor lists of the four colour bases
        e = rd(tl["LONG"] + 12 * k, 3); assert e[2] == 6 and list(rd(e[1], 6, "H")) == ids
        inblk("TGL", tl["LONG"] + 12 * k + 4, u32(e[1], 6), u32(ILOOK, 7))
    sp.append({"rec": REC, "ctrl": PAGE, "view": REC, "rows": ROWS5, "n": 6, "title": TIT, "like": 3})
    trs = [w for w in ew if w["what"].startswith("v40b: settings page 0x") and len(w["new"]) == 32]; assert len(trs) == 4
    one = struct.unpack("<4I", bytes.fromhex(trs[0]["new"])); assert one[0] == one[2] and one[1] == one[3] == 2 and all(w["new"] == trs[0]["new"] for w in trs)
    TR = put(bytes(img[one[0] - B:one[0] - B + 48]) + u32(1, ROW, 0, 0xe, REC, 0))
    for w in trs: w["new"] = u32(TR, 3, TR, 3).hex(); w["what"] += "; %s: + Colour Settings" % tag

    # ---- tables (in LUI) ----
    lut32, lut16 = (lambda c, last: b"".join(struct.pack("<I", v << 8 | (n - v & 255) | v << 24 | (n - v & 255) << 16) for v, n in zip(c, c[1:] + (last,))) * 6,
                    lambda c, last: b"".join(struct.pack("<H", v << 8 | (n - v & 255)) for v, n in zip(c, c[1:] + (last,))) * 6)
    CH = (0,) + (63,) * 15
    dat = bytearray(); dv = B + LUI; assert dv % 4 == 0; dsym = {}
    def dput(n, x, al=4):
        while len(dat) % al: dat.append(0)
        dsym[n] = dv + len(dat); dat.extend(x)
    dput("CHUE", lut32(TRI, 0)); dput("CCHR", lut32(CH, 63)); dput("CHUE2", lut16(TRI, 0)); dput("CCHR2", lut16(CH, 63))
    dput("BASE", b"".join(u32(t) + struct.pack("<36b", *r) for t, r in BASE) + bytes(40))
    dput("ANG", struct.pack("<12H", *ANG), 2)
    ALLOW = put(struct.pack("<19h", *range(-LIM, 12)), 2, True)                                                          # allowed values, one list for all
    al = lambda lo: ALLOW + 2 * (lo + LIM)
    spec = ((0, 2), (0, 12), (-LIM, 15), (-LIM, 15), (-LIM, 15), (0, 2))
    dput("ATTRS5", b"".join(struct.pack("<HHIIHH4B", ROW + k, 128, al(lo), 0, 2 * n, 2, 0, 4, 0, 0) for k, (lo, n) in enumerate(spec)))
    assert LUI + len(dat) <= LUI_END, len(dat)
    # ---- code (in GTUI) ----
    ct = tl["CTL"]; tg = cv["blocks"]["TGL"]; tb = bytes.fromhex(tg["hex"]); to = B + tg["file_off"]
    def jump_to(target, lo, hi):
        r = [va for va in range(lo, hi - 4) if tb[va - to] == 0xdc and va + struct.unpack_from("<i", tb, va - to + 1)[0] == target]; assert len(r) == 1; return r[0]
    CTL_LOOP, LSP_LOOP = 0x7e2b7916, 0x7e2fce6a
    jc, jl = jump_to(CTL_LOOP, ct, tl["LSP"]), jump_to(LSP_LOOP, tl["LSP"], tl["CTE"])
    sym = dict(QC=QC, CMAG=CMAG, CVER=CVER, SIZE=SIZE, NWORDS=(SIZE - 8) // 4, HVM=HVM, HMAG=HMAG, HVV=HVV, HSEL=HSEL, HRST=HRST, HENT=HENT, LASTH=LASTH,
               ITEM0=ITEM0, ROW=ROW, COL=COL, HUE=HUE, RST=RST, PAGE=PAGE, HSTEP=HSTEP, SSTEP=SSTEP, LSTEP=LSTEP, SGREY=SGREY, WIDTH16=WIDTH << 16, CHROMA=CHROMA, RECIP=RECIP,
               FLAT=FLAT, STAGE=STAGE, PICK=0x7dde750f, H_CTX=int(cv["engine_labels"]["LOOKC"], 16), PUTB=int(dl["PUTB"], 16), PUTV=int(dl["PUTV"], 16), VVM=T.VVM, VMAG=T.VMAG, VV=T.VV, GET_BACK=0x7dc0bd5b,
               Z67H=tl["Z67H"], BSL=tl["BSL"], PH=tl["PH"], VIEWH4=tl["VIEWH4"], ATT=tl["ATT"], REC=tl["REC"], GET=tl["GET"], SET=tl["SET"], CTL_LOOP=CTL_LOOP, LSP_LOOP=LSP_LOOP, CT_F=jc + 5, LP_F=jl + 5,
               POP5=POP5, LIST5=LIST5, **dsym)
    code = CODE.replace(";CLR9\n", "        mov d0,(a0)\n" + "".join("        mov d0,(%d,a0)\n" % (4 * k) for k in range(1, 9)))
    for x, y in (mutate or {}).items(): assert code.count(x) == 1, x; code = code.replace(x, y)
    a = TextAsm(B + GTU, sym, tight=True); a.text(code); c = a.done(); assert GTU + len(c) <= GTU_END, (len(c), GTU_END - GTU)
    while (HM + len(blob)) % 4: blob.append(0)
    a2 = TextAsm(B + HM + len(blob), dict(sym, HWSV=a.addr("HWSV")), tight=True); a2.text(CODE2); c2 = a2.done(); blob += c2; assert HM + len(blob) <= HM_END, len(blob)
    n = roundtrip(a, objdump) + roundtrip(a2, objdump) if objdump else 0; L2 = {**{k: a.addr(k) for k in a.allab}, **{k: a2.addr(k) for k in a2.allab}}
    for nm_, (s_, e_), x in (("LUI", (LUI, LUI_END), bytes(dat)), ("GTUI", (GTU, GTU_END), c)):
        b = cv["blocks"][nm_]; h = bytearray.fromhex(b["hex"]); o = s_ - b["file_off"]; h[o:e_ - b["file_off"]] = x + b"\xcb" * (e_ - s_ - len(x)); b["hex"] = h.hex()
    cv["blocks"]["HSLM"] = {"file_off": HM, "hex": bytes(blob).hex()}; cv["blocks"]["HSLN"] = {"file_off": HN, "hex": bytes(blob2).hex()}
    print("%s: code %d of %d bytes (GTUI), tables %d of %d (LUI), menu %d of %d (HSLM) + %d of %d (HSLN), %d instructions checked against objdump"
          % (tag, len(c), GTU_END - GTU, len(dat), LUI_END - LUI, len(blob), HM_END - HM, len(blob2), HN_END - HN, n))

    # ---- sites ----
    J = lambda va, t, k=5: b"\xdc" + struct.pack("<i", t - va) + b"\xcb" * (k - 5)
    inblk("TGL", jc, J(jc, CTL_LOOP), J(jc, L2.get("CTL5"))); inblk("TGL", jl, J(jl, LSP_LOOP), J(jl, L2.get("LSP5")))
    def redirect(va, old, new, what):
        w = [w for w in ew if w["va"] == va]; assert len(w) == 1; w = w[0]; k = len(w["new"]) // 2
        assert w["new"] == J(va, old, k).hex(), (hex(va), w["new"]); w["new"] = J(va, new, k).hex(); w["what"] += "; %s: -> %s" % (tag, what)
    redirect(0x7dbeb628, tl["ATT"], L2.get("ATT5"), "ATT5 (items 910..915) first"); redirect(0x7dbe345d, tl["REC"], L2.get("REC5"), "REC5 first")
    redirect(0x7dc0bd56, tl["GET"], L2.get("GET5"), "GET5 first"); redirect(0x7dc0bda8, tl["SET"], L2.get("SET5"), "SET5 first")
    redirect(V.V_SITE, tl["VIEWH4"], L2.get("VIEWH5"), "VIEWH5 (colour values) first")
    z67 = int(cv["per_look"]["strengths"]["labels"]["Z67"], 16); inblk("S3", z67, J(z67, tl["Z67H"], 6), J(z67, L2.get("HZ67"), 6))
    s3 = cv["blocks"]["S3"]; sb = bytes.fromhex(s3["hex"]); so = B + s3["file_off"]
    bs = [so + i for i in range(len(sb) - 5) if sb[i] == 0xdc and so + i + struct.unpack_from("<i", sb, i + 1)[0] == tl["BSL"]]; assert len(bs) == 1
    inblk("S3", bs[0], J(bs[0], tl["BSL"], 6), J(bs[0], L2.get("HBSL"), 6))
    pz = 0x7d9af2e5; cl = lambda t: b"\xdd" + struct.pack("<i", t - pz); inblk("DLOG", pz, cl(tl["PH"]), cl(L2.get("HPH")))
    old = "cd08f0b010" "f1ec"; assert p0[SITE - B:SITE - B + 7].hex() == old and not [w for w in ew if w["va"] < SITE + 7 and SITE < w["va"] + len(w["new"]) // 2]
    ew.append({"va": SITE, "old": old, "new": (b"\xdd" + struct.pack("<i", L2.get("HSLH") - SITE) + b"\xf0\x30").hex(),
               "what": "%s: colour stage -> HSLH (12-colour editor; returns with a0 = context, the replaced second instruction)" % tag})
    cv["dlog"]["tags"].update(TAGS)
    cv["dlog"]["tags"]["0x8909"] = "settings page row list chosen, value = list id << 8 | 2 page behind a row (list 0x60 Highlight & Shadow, 0x61 the same on Monotone, 0x62 Grain & Halation, 0x63 Colour), 1 look's page, 0 stock mode's page"
    cv["tone_group"]["sub_page"]["names"] = [NAME_HS, "Grain & Halation Settings"]
    if tail_order: cv["colour_editor_text"] = {**{LABELS[i]: s(LABELS[i]) for i in (HUE, SAT, LIG)}, NAME_C: s(NAME_C)}; cv["colour_editor_value_rows"] = VCOL[0]
    cv["colour_editor"] = {"doc": "131", "items": [hex(i) for i in range(ROW, RST + 1)], "store": hex(QC), "magic": hex(CMAG), "colours": COLOURS, "page": hex(PAGE), "record": hex(REC),
                           "ram": {"HVM": hex(HVM), "HVV": hex(HVV), "HSEL": hex(HSEL), "HRST": hex(HRST), "HENT": hex(HENT), "LASTH": hex(LASTH)},
                           "labels": {**{k: hex(v) for k, v in dsym.items()}, **{k: hex(v) for k, v in sorted(L2.items()) if k[:2].isupper()}}}
    cv["edits"] = cv["edits"] + ["%s: per look: Hue, Saturation and Lightness for 12 colours (page Colour Settings, items 910..915, store PL8C); Channel Swap moved there; "
                                 "Tone & Tint Settings renamed Highlight & Shadow Settings (doc 131)" % tag]
    json.dump(cv, open(os.path.join(V.HERE, "dev", "caves", out_name), "w"), indent=1)
    return cv, a


if __name__ == "__main__":
    main()
