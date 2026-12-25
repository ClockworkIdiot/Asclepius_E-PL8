#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
# Copyright (C) 2026 ClockworkIdiot
"""gen_caves_v39a.py: v39a = v38c + split toning, Blacks / Whites / Base Curve and Channel Swap per look (doc 129).

Settings (looks only; the rows are grey on the five stock modes). Defaults = no change to the picture.
  field 0 Shadow Tint (Off, 8 colours), 1 Shadow Level 1..5, 2 Highlight Tint, 3 Highlight Level, 4 Blacks -5..+5, 5 Whites -5..+5,
  6 Base Curve (Look, Soft, Light, Pop, Flat, Log), 7 Channel Swap (Off, R-G, G-B, R-B, GBR, BRG; colour looks only)

Store PL8Q (MODE store image + 0x1F200, unused in stock and v38c): magic, version, 23 entries of 16 bytes (entry order as PL8P: bases
0-4, looks 4 + slot; the bases stay 0). Bytes 0..7 = the fields as a signed distance from the default, so 0 = default; 8..10 reserved
for Highlight / Shadow / Midtones. Magic wrong = all defaults. Written through both aliases.

VIRTUAL ITEMS 900..907 (field k = item 900 + k). Not in any table of the camera, so in no Myset, dial, preset, reset or sweep list. Hooks:
  ATT 0x7dbeb628  not-found exit of the attribute lookup 0x7dbeb606 (only caller 0x7dbeb219): our attribute record. retf: no calls.
  REC 0x7dbe345d  not-found exit of the item-record lookup 0x7dbe343b: one shared record (only +24 = WSV used). retf: no calls.
  GET 0x7dc0bd56  raw read 0x7dc0bd55: our range reads VV; else the stock call.
  SET 0x7dc0bda8  raw write: our range writes VV; else the stock instructions.
  Stock table writers and the second getter skip or never see numbers above 851 (0x7dc0c234). VV (gap RAM) holds the shown values of the
  page that is open and ENT its entry; LOADV fills them when Right opens a page of the Picture Mode list (VIEWH4, in front of VIEWH3).
  WSV (record +24, after a value was set in the menu): every field that differs from the store is saved to entry ENT, PEND := 4.
Rows: on the five base pages after Gradation, before Grain (labels and values are ASCII texts, loader type 5); the four colour pages have
equal rows and now share one table. The new tables replace the superseded v35u ones at the start of block PS2.
Grey-out: LK2 in front of LK (rule lookup exit): row query only; all rows without a look's page, a Level row while its tint is Off.

PICTURE CODE (values read by look slot, for live view, stills and RAW Data Edit alike):
  TINT  from the look engine (TONE), after the look's T3 was copied to ctx12+136 (every frame): offset per knot along the tint's Cb / Cr direction with
        weights 6.75 y (1-y)^2 (shadows) and 6.75 y^2 (1-y) (highlights) of the knot's luma y, 20/1023 per level; clipped, kept rising.
  LC    from the look engine (Contrast 0 or skipped) and LB, C 0x7d9b7d6f (Contrast made the curve in the stock buffer): LUMA works on the look's
        curve in the stock buffer ctx12+4660: buffer[i] = P(T[Q(i)]); Q = base curve, 33 knots, bent in place (rising part upwards, falling
        part downwards), P = Blacks / Whites, zero at middle grey. LC copies the look's curve first and then does what C's end does
        (Highlight & Shadow only if set, pointer := stock buffer). Nothing set: the v38c path, except that a pointer left on the buffer goes
        back to the look's ROM table when Highlight & Shadow is off.
  ZH    from the look engine (MATRIX): Channel Swap = look matrix x (rows of the camera matrix permuted). Table SWOK (epl8mods.py) says which swaps keep
        the composed matrix below 1024; others are refused when chosen and ignored here. Monotone look with a tint: rows averaged,
        result made exactly equal, so grey stays grey.
  MR1/2 0x7dde8b2b, 0x7dddeac5: Monotone look with a tint: no Monochrome Color record (= the colour path), else the stock call.
Resets: Z67 (first use, reset after flashing in BOOT2 and RALLB2) and the slot reset in BOOT2 clear the entries too.

Log 0x09xx: Basic 0x0901 stored, 0x0902 swap refused, 0x0903 store initialised, 0x0904 / 0x0905 values of the look per still, 0x0906 out of
range; Verbose 0x8901 page opened, 0x8902 / 0x8905 shown values, 0x8903 / 0x8904 values used by the picture code changed, 0x8906 luma
path changed, 0x8907 change ignored, 0x8908 row grey.
"""
import colorsys, json, math, os, struct, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import gen_caves_v27e as V
import gen_caves_v35a as S2
import gen_caves_v36a as S3
from mn103asm import TextAsm, roundtrip

B, UNC = 0x7d971020, 0x40000000
TG, TG_LIMIT = 0x3e800, 0x3efe0                 # picture code
TH, TH_LIMIT = 0x3b910, 0x3c000                 # store, resets, page load, tables, menu texts
TL, TL_LIMIT, TL_ROWS = 0x3dd40, 0x3e000, 176   # v39b: list choice, then the short Monotone rows
TD, TD_LIMIT = 0xe9c00, 0xea000                 # item hooks, item records
QADR, QMAG, QVER, NENT = 0x609faac0 + 0x1F200, 0x51384c50, 1, 23          # 'PL8Q'
ITEM0, NF = 900, 8
VVM, VMAG, VV, ENT = 0xbda614b0, 0x4d495456, 0xbda614b4, 0xbda614bc       # 'VTIM', 8 shown values, entry of the open page
LAST, LASTL = 0xbda614c0, 0xbda614c8                                       # last values / luma path used by the picture code (log only)
NAMES = ("Shadow Tint", "Shadow Level", "Highlight Tint", "Highlight Level", "Blacks", "Whites", "Base Curve", "Channel Swap")
TINTS = ("Off", "Red", "Orange", "Yellow", "Green", "Teal", "Blue", "Purple", "Magenta")
HUES = (0, 30, 55, 120, 185, 225, 275, 315)                               # HSV hue of each tint; only its Cb / Cr direction is used
CURVES = ("Look", "Soft", "Light", "Pop", "Flat", "Log")
SWAPS = ("Off", "R-G", "G-B", "R-B", "GBR", "BRG")
PERM = ((1, 0, 2), (0, 2, 1), (2, 1, 0), (1, 2, 0), (2, 0, 1))             # output row i of the swapped camera matrix = row PERM[i]
MINT, MAXT, DEFT = (0, 1, 0, 1, -5, -5, 0, 0), (8, 5, 8, 5, 5, 5, 5, 5), (0, 3, 0, 3, 0, 0, 0, 0)
STEP, BWSTEP = 20, 16                                                     # peak tint offset per level, end shift per Blacks / Whites step (of 1023)
LK_SITE = 0x7dbe4e18
# v40b: two such pages. Items 908 / 909 ; page and list 0x60 tone, 0x61 tone on Monotone, 0x62 grain ; records and views 0xa0, 0xa1, 0xa2
SUBNAMES2, GRAINS, TL_ROWS_SUB2 = ("Tone & Tint Settings", "Grain & Halation Settings"), (0x2e1, 0x2e3, 0x2e2), 488
SUBNAME, SUB0, SUBREC, TL_ROWS_SUB = "Tone & Tint", 0x60, 0xa0, 400        # v40a: row / page name, controller page and list id, record and view id
TAGS = {
    "0x0901": "look setting stored from the menu, value = entry << 16 | field << 8 | stored byte (entry 4 + look slot; fields 0 Shadow Tint, 1 Shadow Level, 2 Highlight Tint, 3 Highlight Level, 4 Blacks, 5 Whites, 6 Base Curve, 7 Channel Swap; byte = signed distance from the default)",
    "0x0902": "Channel Swap refused (the look's matrix would overflow), set back to Off, value = entry << 8 | swap 1..5",
    "0x0903": "store PL8Q initialised (first use or lost), value = old magic found",
    "0x0904": "per still: stored bytes of the look, value = Highlight Level << 24 | Highlight Tint << 16 | Shadow Level << 8 | Shadow Tint (levels as signed distance from 3)",
    "0x0905": "per still: stored bytes of the look, value = Channel Swap << 24 | Base Curve << 16 | Whites << 8 | Blacks (signed bytes)",
    "0x0906": "look setting out of range, not stored, value = field << 8 | value",
    "0x8901": "settings page opened, value = entry (0-4 stock modes, 4 + look slot, 255 none)",
    "0x8902": "settings page opened: shown values, Highlight Level << 24 | Highlight Tint << 16 | Shadow Level << 8 | Shadow Tint",
    "0x8905": "settings page opened: shown values, Channel Swap << 24 | Base Curve << 16 | Whites << 8 | Blacks (signed bytes)",
    "0x8903": "picture code: values in use changed, stored bytes as 0x0904 (0 = none)",
    "0x8904": "picture code: values in use changed, stored bytes as 0x0905 (0 = none)",
    "0x8906": "picture code: luma step path changed, value = 0 not in use, 1 after Contrast, 2 without Contrast",
    "0x8907": "look setting change ignored, value = entry of the open page (0-4 stock mode, 255 none) or 0x100 (no page loaded)",
    "0x8908": "row greyed out, value = field",
}


def tint_table():
    """Per tint: s16 x 3 = 256 x the RGB offset of a unit step in Cb / Cr along the hue (luma-neutral)."""
    out = []
    for h in HUES:
        r, g, b = colorsys.hsv_to_rgb(h / 360, 1, 1)
        cb, cr = -.168736 * r - .331264 * g + .5 * b, .5 * r - .418688 * g - .081312 * b
        n = math.hypot(cb, cr); cb, cr = cb / n, cr / n
        out.append(tuple(round(256 * x) for x in (1.402 * cr, -.344136 * cb - .714136 * cr, 1.772 * cb)))
    return out


def curve_table():
    """Base curves 1..5: 33 knots (every 8 input steps) of s8 input shift in quarter steps. Own formulas."""
    bend = lambda a: lambda x: -a * math.sin(2 * math.pi * x) / (2 * math.pi)           # a > 0: more contrast
    fs = (bend(-.30), lambda x: .40 * x * (1 - x), bend(.40), bend(-.60), lambda x: .38 * (math.log2(1 + 15 * x) / 4 - x))
    t = [[round(4 * 256 * f(k / 32)) for k in range(33)] for f in fs]
    assert all(-128 <= v <= 127 for r in t for v in r) and all(r[0] == r[32] == 0 for r in t)
    return t


# ---------------- reference model (integer, as the camera code) used by the simulator test ----------------
def model_tint(t3, tab, e):
    """t3 = 3 x 9 knots; e = stored bytes (signed). -> new knots"""
    def coef(t, l):
        if not 1 <= t <= 8: return None
        l = l + 3 if -2 <= l <= 2 else 3
        return [c * STEP * l for c in tab[t - 1]]
    s, h = coef(e[0], e[1]), coef(e[2], e[3])
    if s is None and h is None: return t3
    s, h = s or [0] * 3, h or [0] * 3
    out = [[0] * 9 for _ in range(3)]; prev = [0] * 3
    for k in range(9):
        y = (306 * t3[0][k] + 601 * t3[1][k] + 117 * t3[2][k] + 512) >> 10
        t = y * (1023 - y) >> 10
        ws, wh = t * (1023 - y) * 27 >> 12, t * y * 27 >> 12
        for c in range(3):
            v = t3[c][k] + ((s[c] * ws + h[c] * wh + 0x20000) >> 18)
            v = max(min(max(v, 0), 1023), prev[c]); prev[c] = out[c][k] = v
    return out


def model_luma(t, cur, e, inplace=True):
    t = list(t); c, b, w = e[6], e[4], e[5]
    if 1 <= c <= 5:
        src = list(t); kn = cur[c - 1]
        def one(i, arr):
            j, f = i >> 3, i & 7
            d = kn[j] * 8 + (kn[j + 1] - kn[j]) * f
            p = min(max(i * 32 + d, 0), 8160); q, fr = p >> 5, p & 31
            return arr[q] if fr == 0 else arr[q] + ((arr[q + 1] - arr[q]) * fr + 16 >> 5), d
        if inplace:
            for i in range(1, 255):
                v, d = one(i, t)
                if d > 0: t[i] = v
            for i in range(254, 0, -1):
                v, d = one(i, t)
                if d < 0: t[i] = v
        else: t = [src[i] if i in (0, 255) else one(i, src)[0] for i in range(256)]
    b, w = (x if -5 <= x <= 5 else 0 for x in (b, w))
    if b or w:
        for i, v in enumerate(t):
            q = 512 - v
            t[i] = min(max(v + ((q * q * BWSTEP * (b if q >= 0 else w) + 0x20000) >> 18), 0), 1023)
    return t


def model_matrix(A9, L9, mode):
    """mode 1..5 swap, 255 monotone average -> 9 values handed to the stock normaliser"""
    if mode == 255:
        r = [((L9[j] + L9[3 + j] + L9[6 + j]) * 21846 + 32768) >> 16 for j in range(3)]; L = r * 3
    else:
        L = [0] * 9
        for r in range(3):
            for i in range(3): L[3 * r + PERM[mode - 1][i]] = L9[3 * r + i]
    o = [sum(map(int.__mul__, L[row:row + 3], A9[col::3])) >> 8 for row in (0, 3, 6) for col in range(3)]
    if mode == 255:
        g, b = o[1] + 1 & ~1, o[2] + 1 & ~1; o = [128 - g - b, g, b] * 3
    return o


PIC = """
; ==== QPTR(d0 = look slot) -> a0 = its PL8Q entry or 0 (slot not 1..18, store invalid). Uses d0. call [],0 ====
QPTR:   add -1,d0
        cmp 17,d0
        bhi qp_0
        asl 4,d0
        mov QADR+88,a0
        add d0,a0
        mov (QADR),d0
        cmp QMAG,d0
        beq qp_x
qp_0:   mov 0,a0
qp_x:   ret [],0

; ==== LKUP(d3 = ctx) -> a0 = entry of the look in use or 0 (as the look engine: slot 40249, only if 38017 is the picture's mode). call [d2,d3],12 ====
LKUP:   mov 40249,d0
        mov 0,a0
        mov 0,d1
        call H_CTX,[d2,d3],12
        call QPTR,[],0
        ret [d2,d3],12

; ==== TSITE: look engine, after the T3 copy. d3 ctx, a3 ctx12, a2 look descriptor ====
TSITE:  mov (a2),d0             ; a look without its own T3: stock's may be blank, no tint
        cmp 0,d0
        beq ts_x
        call TINT,[d2,d3,a2,a3],96
ts_x:   jmp X_Y

; (4) entry, (8..16) shadow coefficients R G B, (20..28) highlight, (32..40) last knot, (44..52) this knot, (56) ws, (60) wh, (64..72) new knot before, (76) k
TINT:   call LKUP,[d2,d3],12
        mov a0,(4,sp)
        clr d2
        clr d3
        cmp 0,a0
        beq t_l
        mov (a0),d2
        mov (4,a0),d3
t_l:    mov (LAST),d0
        cmp d2,d0
        bne t_log
        mov (LAST+4),d0
        cmp d3,d0
        beq t_go
t_log:  mov d2,(LAST)
        mov d3,(LAST+4)
        mov d2,d0
        mov 0x8903,d1
        call PUTV,[],0
        mov d3,d0
        mov 0x8904,d1
        call PUTV,[],0
t_go:   mov (4,sp),a0
        cmp 0,a0
        beq t_x
        movbu (a0),d0
        movbu (1,a0),d1
        mov sp,a1
        add 8,a1
        call SETC,[d2],8
        mov d0,d3
        mov (4,sp),a0
        movbu (2,a0),d0
        movbu (3,a0),d1
        mov sp,a1
        add 20,a1
        call SETC,[d2],8
        or d3,d0
        beq t_x
        mov 136,a2
        add a3,a2
        mov (56,a2),d0
        asr 12,d0
        mov (60,a2),d1
        add d1,d0
        mov d0,(32,sp)
        mov (120,a2),d0
        asr 12,d0
        mov (124,a2),d1
        add d1,d0
        mov d0,(36,sp)
        mov (184,a2),d0
        asr 12,d0
        mov (188,a2),d1
        add d1,d0
        mov d0,(40,sp)
        clr d0
        mov d0,(64,sp)
        mov d0,(68,sp)
        mov d0,(72,sp)
        mov d0,(76,sp)
t_k:    mov (76,sp),d0
        cmp 8,d0
        beq t_e
        mov (4,a2),d0
        mov (68,a2),d1
        mov (132,a2),d2
        bra t_y
t_e:    mov (32,sp),d0
        mov (36,sp),d1
        mov (40,sp),d2
t_y:    mov d0,(44,sp)
        mov d1,(48,sp)
        mov d2,(52,sp)
        mov 306,d3
        mul d3,d0
        mov 601,d3
        mul d3,d1
        add d1,d0
        mov 117,d3
        mul d3,d2
        add d0,d2
        add 512,d2
        asr 10,d2               ; y
        mov 1023,d1
        sub d2,d1               ; 1023 - y
        mov d1,d0
        mul d2,d0
        asr 10,d0               ; t
        mul d0,d1
        mul d0,d2
        mov 27,d0
        mul d0,d1
        mul d0,d2
        asr 12,d1
        asr 12,d2
        mov d1,(56,sp)
        mov d2,(60,sp)
        mov sp,a1
        add 8,a1
        mov a2,a0
        inc4 a0
        mov 3,d3
t_c:    mov (a1),d0
        mov (56,sp),d1
        mul d1,d0
        mov (12,a1),d1
        mov (60,sp),d2
        mul d2,d1
        add d1,d0
        add 0x20000,d0
        asr 18,d0
        mov (36,a1),d1
        add d1,d0
        cmp 0,d0
        bge t_1
        clr d0
t_1:    cmp 1023,d0
        ble t_2
        mov 1023,d0
t_2:    mov (56,a1),d1
        cmp d1,d0
        bge t_3
        mov d1,d0
t_3:    mov d0,(56,a1)
        mov (76,sp),d1
        cmp 8,d1
        beq t_4
        mov d0,(a0)
        add 64,a0
        bra t_5
t_4:    mov d0,(24,a1)
t_5:    inc4 a1
        add -1,d3
        bne t_c
        add 8,a2
        mov (76,sp),d0
        inc d0
        mov d0,(76,sp)
        cmp 9,d0
        blt t_k
        mov sp,a1               ; slopes: word 0 of a segment = x0 | slope << 12
        add 32,a1
        mov 136,a2
        add a3,a2
        mov 3,d3
t_p:    clr d2
t_q:    mov (12,a2),d0
        cmp 896,d2
        bne t_6
        mov (a1),d0
t_6:    mov (4,a2),d1
        sub d1,d0
        asl 12,d0
        or d2,d0
        mov d0,(a2)
        add 8,a2
        add 128,d2
        cmp 1024,d2
        blt t_q
        inc4 a1
        add -1,d3
        bne t_p
        mov (4,a3),d0
        or 65536,d0
        mov d0,(4,a3)
t_x:    ret [d2,d3,a2,a3],96

; ==== SETC(d0 = tint 0..8, d1 = level byte, a1 = 3 words out) -> d0 = 1 tint on, 0 off (words 0). call [d2],8 ====
SETC:   add -1,d0
        cmp 7,d0
        bhi sc_0
        extb d1
        add 2,d1
        cmp 4,d1
        bls sc_1
        mov 2,d1
sc_1:   inc d1
        mov 20,d2
        mul d1,d2
        mov HUE,a0
        add d0,d0
        add d0,a0
        add d0,d0
        add d0,a0
        movhu (a0),d0
        exth d0
        mul d2,d0
        mov d0,(a1)
        movhu (2,a0),d0
        exth d0
        mul d2,d0
        mov d0,(4,a1)
        movhu (4,a0),d0
        exth d0
        mul d2,d0
        mov d0,(8,a1)
        mov 1,d0
        ret [d2],8
sc_0:   clr d0
        mov d0,(a1)
        mov d0,(4,a1)
        mov d0,(8,a1)
        ret [d2],8

; ==== LUMA(a0 = entry, a3 = ctx12): the curve in the stock buffer, in place. (4) entry, (8) buffer, (12) direction, (16) Blacks, (20) Whites ====
LUMA:   mov a0,(4,sp)
        mov a3,a1
        add 4660,a1
        mov a1,(8,sp)
        movbu (6,a0),d0
        add -1,d0
        cmp 4,d0
        bhi lu_p
        mov d0,d1
        asl 5,d1
        add d1,d0
        mov BCURVE,a2
        add d0,a2
        mov 1,d3
        mov d3,(12,sp)
lu_i:   mov d3,d0
        lsr 3,d0
        mov a2,a0
        add d0,a0
        movbu (1,a0),d1
        extb d1
        movbu (a0),d0
        extb d0
        sub d0,d1
        mov d3,d2
        and 7,d2
        mul d2,d1
        asl 3,d0
        add d1,d0               ; shift in 1/32 input steps
        mov (12,sp),d2
        mov d0,d1
        mul d2,d1
        cmp 0,d1
        ble lu_n                ; not this pass
        mov d3,d1
        asl 5,d1
        add d1,d0
        cmp 0,d0
        bge lu_1
        clr d0
lu_1:   cmp 8160,d0
        ble lu_2
        mov 8160,d0
lu_2:   mov d0,d2
        and 31,d2
        lsr 5,d0
        add d0,d0
        mov (8,sp),a0
        add d0,a0
        movhu (a0),d0
        cmp 0,d2
        beq lu_3
        movhu (2,a0),d1
        sub d0,d1
        mul d2,d1
        add 16,d1
        asr 5,d1
        add d1,d0
lu_3:   mov d3,d1
        add d1,d1
        mov (8,sp),a0
        add d1,a0
        movhu d0,(a0)
lu_n:   mov (12,sp),d2
        add d2,d3
        cmp 0,d3
        beq lu_p                ; second pass done
        cmp 255,d3
        bne lu_i
        mov -1,d2
        mov d2,(12,sp)
        mov 254,d3
        bra lu_i
lu_p:   mov (4,sp),a0
        movbu (4,a0),d0
        call BWK,[],0
        mov d0,(16,sp)
        mov d0,d2
        movbu (5,a0),d0
        call BWK,[],0
        mov d0,(20,sp)
        or d2,d0
        beq lu_x
        mov (8,sp),a1
        mov 256,d3
lu_w:   movhu (a1),d0
        mov 512,d1
        sub d0,d1
        mov (16,sp),d2
        cmp 0,d1
        bge lu_4
        mov (20,sp),d2
lu_4:   mul d1,d1
        mul d2,d1
        add 0x20000,d1
        asr 18,d1
        add d1,d0
        cmp 0,d0
        bge lu_5
        clr d0
lu_5:   cmp 1023,d0
        ble lu_6
        mov 1023,d0
lu_6:   movhu d0,(a1)
        add 2,a1
        add -1,d3
        bne lu_w
lu_x:   ret [d2,d3,a2,a3],40

BWK:    add 5,d0                ; Blacks / Whites byte -> 16 x value, 0 if not -5..+5. Uses d0. call [],0
        extbu d0
        cmp 10,d0
        bls bw_1
        mov 5,d0
bw_1:   add -5,d0
        asl 4,d0
        ret [],0

; ==== LNEED(d3 = ctx) -> a0 = entry if Blacks, Whites or Base Curve is set, else 0. call [d2,d3],12 ====
LNEED:  call LKUP,[d2,d3],12
        cmp 0,a0
        beq ln_x
        mov (4,a0),d0
        and 0xffffff,d0
        bne ln_x
        mov 0,a0
ln_x:   ret [d2,d3],12

LLOG:   mov (LASTL),d1          ; d0 = path: log when it changes. Uses d1. call [],0 (frame 4: (0) free for the call)
        cmp d0,d1
        beq ll_x
        mov d0,(LASTL)
        mov 0x8906,d1
        call PUTV,[],0
ll_x:   ret [],4

; ==== LC: look engine with Contrast 0 or skipped. d0 = the look's T2, a3 = ctx12, d3 = ctx ; (4,sp), (8,sp) free from here on ====
LC:     mov d0,(4,sp)
        call LNEED,[d2,d3],12
        cmp 0,a0
        bne lc_1
        clr d0
        call LLOG,[],4
        mov a3,a1               ; nothing set, but the pointer may still be on the stock buffer from an earlier frame:
        add 4660,a1             ; without Highlight & Shadow go back to the look's own ROM table (0x7ddbb83b is not neutral)
        mov (4656,a3),d0
        cmp a1,d0
        bne lc_0
        mov d3,a0
        mov (4,a0),a0
        mov (948,a0),a0
        call HSGATE,[],0
        extbu d0
        cmp 0,d0
        bne lc_0
        mov (4,sp),d0
        mov d0,(4656,a3)
        jmp X_END
lc_0:   mov (4,sp),d0
        mov d0,a0
        mov 4660,a1
        jmp X_T2
lc_1:   mov a0,(8,sp)
        mov (4,sp),a0
        mov a3,a1
        add 4660,a1
        mov 256,d1
lc_2:   movhu (a0),d0
        movhu d0,(a1)
        add 2,a0
        add 2,a1
        add -1,d1
        bne lc_2
        mov 2,d0
        call LLOG,[],4
        mov (8,sp),a0
        call LUMA,[d2,d3,a2,a3],40
        mov d3,a0
        mov (4,a0),a0
        mov (948,a0),a0
        call HSGATE,[],0
        extbu d0
        cmp 0,d0
        beq lc_3
        mov a3,a0
        add 4660,a0
        mov 60,a1
        add d3,a1
        call HSPOST,[d2,d3,a2,a3],16
lc_3:   mov a3,a1
        add 4660,a1
        mov a1,(4656,a3)
        jmp X_END

; ==== LB: end of C's loop, curve with Contrast is in the buffer ; (16,sp) = ctx ====
LB:     mov (16,sp),d3
        mov d3,a0
        mov (12,a0),a3
        call LNEED,[d2,d3],12
        cmp 0,a0
        beq lb_1
        mov a0,(8,sp)
        mov 1,d0
        call LLOG,[],4
        mov (8,sp),a0
        call LUMA,[d2,d3,a2,a3],40
lb_1:   mov d3,a0
        mov (4,a0),a0
        jmp C_BACK

; ==== ZH: look engine (MATRIX) with d0 = slot - 1, d1 = 18 * d0 ; out matrix pointer (24,sp), camera matrix pointer (28,sp), result (4..20,sp) ====
ZH:     mov MATS,a2
        add d1,a2
        mov d0,d2
        inc d0
        call QPTR,[],0
        cmp 0,a0
        beq z_s
        mov BASET,a1
        add d2,a1
        movbu (a1),d1
        cmp 3,d1
        bne z_c
        movbu (a0),d0
        movbu (2,a0),d1
        or d1,d0
        beq z_s
        mov 255,d0
        bra z_g
z_c:    movbu (7,a0),d0
        cmp 0,d0
        beq z_s
        cmp 5,d0
        bhi z_s
        mov SWOK,a1
        add d2,a1
        movbu (a1),d1
        mov d0,d2
        add -1,d2
        lsr d2,d1
        btst 1,d1
        beq z_s
z_g:    mov sp,a0
        inc4 a0
        mov (28,sp),a1
        call ZC,[d2,d3,a2,a3],56
        mov (24,sp),a0
        jmp Z_M
z_s:    mov (24,sp),a0
        mov (28,sp),a1
        jmp Z_STK

; ==== ZC(a0 = out 9 x s16, a1 = camera matrix, a2 = look matrix, d0 = swap 1..5 or 255). (4) out, (8) camera, (12) mode, (16..33) look matrix used ====
ZC:     mov a0,(4,sp)
        mov a1,(8,sp)
        mov d0,(12,sp)
        mov sp,a3
        add 16,a3
        cmp 255,d0
        bne zc_s
        mov 3,d3
zc_a:   movhu (a2),d0           ; average of the three rows
        exth d0
        movhu (6,a2),d1
        exth d1
        add d1,d0
        movhu (12,a2),d1
        exth d1
        add d1,d0
        mov 21846,d1
        mul d1,d0
        add 32768,d0
        asr 16,d0
        movhu d0,(a3)
        movhu d0,(6,a3)
        movhu d0,(12,a3)
        add 2,a2
        add 2,a3
        add -1,d3
        bne zc_a
        bra zc_m
zc_s:   mov d0,d1               ; columns moved: used[r][PERM[i]] = look[r][i]
        add d1,d1
        add d1,d0
        mov PERMT-3,a1
        add d0,a1
        mov 3,d3
zc_r:   mov 3,d2
zc_i:   movbu (a1),d1
        inc a1
        mov a3,a0
        add d1,a0
        movhu (a2),d0
        add 2,a2
        movhu d0,(a0)
        add -1,d2
        bne zc_i
        add -3,a1
        add 6,a3
        add -1,d3
        bne zc_r
zc_m:   mov sp,a2               ; out[r][c] = sum used[r][j] * camera[j][c] >> 8
        add 16,a2
        mov (4,sp),a3
        mov 3,d3
zc_o:   mov (8,sp),a1
        mov 3,d2
zc_c:   movhu (a2),d0
        exth d0
        movhu (a1),d1
        exth d1
        mul d1,d0
        mov d0,a0
        movhu (2,a2),d0
        exth d0
        movhu (6,a1),d1
        exth d1
        mul d1,d0
        add d0,a0
        movhu (4,a2),d0
        exth d0
        movhu (12,a1),d1
        exth d1
        mul d1,d0
        add a0,d0
        asr 8,d0
        movhu d0,(a3)
        add 2,a3
        add 2,a1
        add -1,d2
        bne zc_c
        add 6,a2
        add -1,d3
        bne zc_o
        mov (12,sp),d0
        cmp 255,d0
        bne zc_x
        mov (4,sp),a0           ; monotone: three equal rows, even numbers, sum 128 (the normaliser then keeps them equal)
        movhu (2,a0),d0
        inc d0
        and 0xfffe,d0
        movhu (4,a0),d1
        inc d1
        and 0xfffe,d1
        mov 128,d2
        sub d0,d2
        sub d1,d2
        mov 3,d3
zc_e:   movhu d2,(a0)
        movhu d0,(2,a0)
        movhu d1,(4,a0)
        add 6,a0
        add -1,d3
        bne zc_e
zc_x:   ret [d2,d3,a2,a3],56

; ==== TON(d0 = mode word, d1 = request kind) -> d0 = 1: Monotone look with a tint. call [d2,d3],12 ====
TON:    mov d0,d3
        cmp 5,d3
        bne to_0
        exthu d1
        cmp 61441,d1            ; JPEG edit
        beq to_0
        mov 40249,d0
        mov 0,a0
        mov 0,d1
        call H_MODE,[d2,d3],12
        call QPTR,[],0
        cmp 0,a0
        beq to_0
        movbu (a0),d0
        movbu (2,a0),d1
        or d1,d0
        beq to_0
        mov 1,d0
        ret [d2,d3],12
to_0:   clr d0
        ret [d2,d3],12

"""


def mr(n, back):
    return """
MR%(n)d:    add -20,sp
        mov d0,(4,sp)
        mov d1,(8,sp)
        mov a0,(12,sp)
        mov a1,(16,sp)
        call TON,[d2,d3],12
        cmp 0,d0                ; branch before the stack is restored: no flags carried across add imm,sp
        beq m%(n)d_s
        add 20,sp
        mov 0,a0
        jmp %(back)s
m%(n)d_s:   mov (4,sp),d0
        mov (8,sp),d1
        mov (12,sp),a0
        mov (16,sp),a1
        add 20,sp
        call MONREC,[d2,d3,a2],16
        jmp %(back)s
""" % dict(n=n, back=back)


PIC += mr(1, "M1_BACK") + mr(2, "M2_BACK") + """
; ==== PH: DLOG's per-still record 0x0010, then the look's stored values ; (40,sp) = look slot ====
PH:     add -8,sp
        call PUTB,[],0
        mov (40,sp),d0
        call QPTR,[],0
        cmp 0,a0
        beq ph_x
        mov (a0),d0
        mov 0x0904,d1
        call PUTB,[],0
        mov (4,a0),d0
        mov 0x0905,d1
        call PUTB,[],0
ph_x:   ret [],8
        .align 4
"""

STO = """
; ==== QZ: PL8Q := all defaults, valid. Plain memory (also used at power-on). Uses d0, d1, a0. call [],0 ====
QZ:     mov QADR,a0
qz_1:   clr d0
        mov d0,(a0)
        mov 92,d1
        add 8,a0
qz_2:   mov d0,(a0)
        inc4 a0
        add -1,d1
        bne qz_2
        add -376,a0
        mov QVER,d0
        mov d0,(4,a0)
        mov QMAG,d0
        mov d0,(a0)
        add 0x40000000,a0
        cmp QADR+0x40000000,a0
        beq qz_1
        ret [],0

; ==== Z67H: entry of S3's Z67 (all entries reset / store set up): PL8Q too, then Z67 ====
Z67H:   add -4,sp
        call QZ,[],0
        add 4,sp
        mov Z67_A0,a0
        jmp Z67_BACK

; ==== BSL: BOOT2's slot reset, d2 = slot - 1, d3 = toning (kept): the look's PL8Q entry := 0 ; then the replaced instruction ====
BSL:    mov d2,d0
        asl 4,d0
        mov QADR+88,a0
        add d0,a0
        clr d0
        mov d0,(a0)
        mov d0,(4,a0)
        mov d0,(8,a0)
        mov d0,(12,a0)
        add 0x40000000,a0
        mov d0,(a0)
        mov d0,(4,a0)
        mov d0,(8,a0)
        mov d0,(12,a0)
        mov (BSL_AT),d0
        jmp BSL_BACK

; ==== VIEWH4: Right / OK on a menu list, in front of VIEWH3. d0 = highlighted value ; (16,sp) = controller ====
VIEWH4: add -20,sp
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
        call LOADV,[d2,d3,a2,a3],20
vh_x:   mov (4,sp),d0
        mov (8,sp),d1
        mov (12,sp),a0
        mov (16,sp),a1
        add 20,sp
        jmp VIEWH3

; ==== LOADV(d0 = GUI value of the page being opened): ENT, VV := the entry's values ====
LOADV:  mov d0,d2
        add -29,d2
        cmp 17,d2
        bhi lv_b
        add 5,d2
        bra lv_e
lv_b:   mov 255,d2
        cmp 7,d0
        bhi lv_e
        mov G2B,a0
        add d0,a0
        movbu (a0),d2
        cmp 4,d2
        bls lv_e
        mov 255,d2
lv_e:   movbu d2,(ENT)
        mov d2,d0
        mov 0x8901,d1
        call PUTV,[],0
        mov 0,a2
        cmp 5,d2
        bcs lv_0
        cmp 22,d2
        bhi lv_0
        mov (QADR),d0
        cmp QMAG,d0
        bne lv_0
        mov QADR+8,a2
        asl 4,d2
        add d2,a2
lv_0:   clr d3
lv_l:   mov MINT,a3
        add d3,a3
        movbu (16,a3),d1
        cmp 0,a2
        beq lv_s
        movbu (a2),d0
        extb d0
        inc a2
        add d1,d0
        movbu (a3),d2
        extb d2
        cmp d2,d0
        blt lv_s
        movbu (8,a3),d2
        cmp d2,d0
        bgt lv_s
        mov d0,d1
lv_s:   mov VV,a0
        add d3,a0
        movbu d1,(a0)
        inc d3
        cmp 8,d3
        blt lv_l
        mov VMAG,d0
        mov d0,(VVM)
        mov (VV),d0
        mov 0x8902,d1
        call PUTV,[],0
        mov (VV+4),d0
        mov 0x8905,d1
        call PUTV,[],0
        ret [d2,d3,a2,a3],20

; ==== WSV: on-change of every virtual item (entered by calls) ====
WSV:    add -8,sp
        call SAVEV,[d2,d3,a2,a3],28
        clr d0
        ret [],8

SAVEV:  mov (VVM),d0            ; (4) entry * 16, (8) byte to store
        cmp VMAG,d0
        mov 0x100,d0
        bne sv_no
        movbu (ENT),d2
        mov d2,d0
        cmp 5,d2
        bcs sv_no
        cmp 22,d2
        bhi sv_no
        asl 4,d0
        mov d0,(4,sp)
        clr d3
sv_l:   mov VV,a0
        add d3,a0
        movbu (a0),d1
        extb d1
        mov MINT,a0
        add d3,a0
        movbu (a0),d0
        extb d0
        cmp d0,d1
        blt sv_bad
        movbu (8,a0),d0
        cmp d0,d1
        bgt sv_bad
        movbu (16,a0),d0
        sub d0,d1
        extbu d1
        mov (4,sp),d0
        add d3,d0
        mov QADR+8,a2
        add d0,a2
        mov (QADR),d0
        cmp QMAG,d0
        bne sv_z
        movbu (a2),d0
        bra sv_c
sv_z:   clr d0
sv_c:   cmp d0,d1
        beq sv_n
        cmp 7,d3
        bne sv_ok
        cmp 0,d1
        beq sv_ok
        mov SWOK-5,a0
        add d2,a0
        movbu (a0),d0
        add -1,d1
        lsr d1,d0
        inc d1
        btst 1,d0
        bne sv_ok
        clr d0                  ; swap refused: Off
        movbu d0,(VV+7)
        mov d2,d0
        asl 8,d0
        add d1,d0
        mov 0x0902,d1
        call PUTB,[],0
        bra sv_l
sv_ok:  mov d1,(8,sp)
        mov (QADR),d0
        cmp QMAG,d0
        beq sv_v
        mov 0x0903,d1
        call PUTB,[],0
        call QZ,[],0
        mov (8,sp),d1
sv_v:   movbu d1,(a2)
        add 0x40000000,a2
        movbu d1,(a2)
        mov d2,d0
        asl 8,d0
        add d3,d0
        asl 8,d0
        add d1,d0
        mov 0x0901,d1
        call PUTB,[],0
        mov 4,d0
        movbu d0,(PEND)
sv_n:   inc d3
        cmp 8,d3
        blt sv_l
        ret [d2,d3,a2,a3],28
sv_bad: extbu d1
        mov d3,d0
        asl 8,d0
        add d1,d0
        mov 0x0906,d1
        call PUTB,[],0
        bra sv_n
sv_no:  mov 0x8907,d1
        call PUTV,[],0
        ret [d2,d3,a2,a3],28
        .align 4
"""

ITM = """
; ==== not-found exits of the two lookups (d0 = item, a1 = 0: none ; retf functions: no calls, d0 kept) ====
ATT:    cmp 0,a1
        bne at_x
        mov a1,a0
        cmp ITEM0,d0
        bcs at_x
        cmp ITEM0+7,d0
        bhi at_x
        mov d0,d1
        add 0-ITEM0,d1
        asl2 d1
        mov ATTRS,a0
        add d1,a0
        asl2 d1
        add d1,a0
at_x:   retf [],0

REC:    cmp 0,a1
        bne rc_x
        mov a1,a0
        cmp ITEM0,d0
        bcs rc_x
        cmp ITEM0+7,d0
        bhi rc_x
        mov RECV,a0
rc_x:   retf [],0

; ==== raw read (d0 = item, u16) and raw write (d0 = item, d1 = value) ====
GET:    cmp ITEM0,d0
        bcs gt_s
        cmp ITEM0+7,d0
        bls gt_v
gt_s:   call RAWGET,[d2,d3,a2],20
        jmp GET_BACK
gt_v:   mov (VVM),a0
        cmp VMAG,a0
        mov VV-ITEM0,a0
        beq gt_1
        mov DEFT-ITEM0,a0
gt_1:   add d0,a0
        movbu (a0),d0
        extb d0
        jmp GET_BACK

SET:    mov d1,d3
        mov d0,d2
        exthu d0
        cmp ITEM0,d0
        bcs st_s
        cmp ITEM0+7,d0
        bhi st_s
        mov VV-ITEM0,a0
        add d0,a0
        movbu d3,(a0)
        ret [d2,d3],12
st_s:   mov d2,d0
        call SET_CHK,[],0
        jmp SET_BACK

; ==== LK2: rule lookup exit, in front of LK. (32,sp) = the evaluator's mode ; retf function ====
LK2:    cmp 0,a1
        bne lk_j
        cmp ITEM0,d0
        bcs lk_j
        cmp ITEM0+7,d0
        bhi lk_j
        movbu (32,sp),d1
        cmp 2,d1
        bne lk_j
        mov (VVM),a0
        cmp VMAG,a0
        bne lk_g
        movbu (ENT),d1
        cmp 5,d1
        bcs lk_g
        cmp 22,d1
        bhi lk_g
        movbu (VV),d1
        cmp ITEM0+1,d0
        beq lk_t
        movbu (VV+2),d1
        cmp ITEM0+3,d0
        bne lk_j
lk_t:   cmp 0,d1
        beq lk_g
lk_j:   jmp LK
lk_g:   add -12,sp
        mov mdr,d1
        mov d1,(4,sp)
        mov d0,(8,sp)
        add 0-ITEM0,d0
        mov 0x8908,d1
        call PUTV,[],0
        mov (4,sp),d1
        mov d1,mdr
        mov (8,sp),d0
        add 12,sp
        mov GRULE,a0
        retf [],0

TRUE0:  clr d0                  ; condition getter: always equal to its value 0
        retf [],0
        .align 4
GRULE:  .half ITEM0,2000
        .word GGRP,1,0,0
GGRP:   .word GCND
        .half 1,0
        .word GACT
        .half 1,0
GCND:   .half ITEM0,0
        .word TRUE0
GACT:   .half 0,0
"""


# ---- v39c (user, 2026-12-22): the two tints no longer overlap at their peaks (v39a: the shadow tint took half the colour out of the highlight tint) ----
W1, WC = 614, 178                                                          # weight = 4 t (1 - t), t = y / 614 (0.6), 0 from there on; highlights mirrored
LASTS = 0xbda614cc                                                         # last tint scale (log only)
TINT2 = """
; T3 is always worked out from the look's ROM curve (a2 = look descriptor, word 0). (4) entry, then ROM T3 ; (8..16), (20..28) coefficients R G B,
; (32..40) last knot, (44..52) this knot, (56) ws, (60) wh, (64..72) new knot before, (76) k, (80) scale 8..0 (eighths), (84) curve would fall
        mov (a2),d0
        mov d0,(4,sp)
        mov d0,a0
        mov (56,a0),d0
        asr 12,d0
        mov (60,a0),d1
        add d1,d0
        mov d0,(32,sp)
        mov (120,a0),d0
        asr 12,d0
        mov (124,a0),d1
        add d1,d0
        mov d0,(36,sp)
        mov (184,a0),d0
        asr 12,d0
        mov (188,a0),d1
        add d1,d0
        mov d0,(40,sp)
        mov 8,d0
        mov d0,(80,sp)
t_s:    clr d0
        mov d0,(64,sp)
        mov d0,(68,sp)
        mov d0,(72,sp)
        mov d0,(76,sp)
        mov d0,(84,sp)
        mov 136,a2
        add a3,a2
t_k:    mov (76,sp),d0
        cmp 8,d0
        beq t_e
        asl 3,d0
        mov (4,sp),a0
        add d0,a0
        mov (4,a0),d0
        mov (68,a0),d1
        mov (132,a0),d2
        bra t_y
t_e:    mov (32,sp),d0
        mov (36,sp),d1
        mov (40,sp),d2
t_y:    mov d0,(44,sp)
        mov d1,(48,sp)
        mov d2,(52,sp)
        mov 306,d3
        mul d3,d0
        mov 601,d3
        mul d3,d1
        add d1,d0
        mov 117,d3
        mul d3,d2
        add d0,d2
        add 512,d2
        asr 10,d2               ; y
        mov d2,d0
        call WGT,[],0
        mov d0,(56,sp)
        mov 1023,d0
        sub d2,d0
        call WGT,[],0
        mov d0,(60,sp)
        mov sp,a1
        add 8,a1
        mov a2,a0
        inc4 a0
        mov 3,d3
t_c:    mov (a1),d0
        mov (56,sp),d1
        mul d1,d0
        mov (12,a1),d1
        mov (60,sp),d2
        mul d2,d1
        add d1,d0
        add 0x20000,d0
        asr 18,d0
        mov (80,sp),d1
        mul d1,d0
        add 4,d0
        asr 3,d0
        mov (36,a1),d1
        add d1,d0
        cmp 0,d0
        bge t_1
        clr d0
t_1:    cmp 1023,d0
        ble t_2
        mov 1023,d0
t_2:    mov (56,a1),d1
        cmp d1,d0
        bge t_3
        mov d1,d2
        sub d0,d2
        cmp 4,d2
        ble t_7
        mov d2,(84,sp)          ; would fall by more than 4: too strong for this look
t_7:    mov d1,d0
t_3:    mov d0,(56,a1)
        mov (76,sp),d1
        cmp 8,d1
        beq t_5
        mov d0,(a0)
        add 64,a0
t_5:    inc4 a1
        add -1,d3
        bne t_c
        add 8,a2
        mov (76,sp),d0
        inc d0
        mov d0,(76,sp)
        cmp 9,d0
        blt t_k
        mov (84,sp),d0
        cmp 0,d0
        beq t_ok
        mov (80,sp),d0
        cmp 0,d0
        beq t_ok
        add -1,d0
        mov d0,(80,sp)
        bra t_s                 ; again with the whole tint an eighth weaker
t_ok:   mov (80,sp),d0
        mov (LASTS),d1
        cmp d0,d1
        beq t_8
        mov d0,(LASTS)
        mov 0x890a,d1
        call PUTV,[],0
t_8:    mov sp,a1               ; slopes: word 0 of a segment = x0 | slope << 12 ; the last knot is in (64..72)
        add 64,a1
"""
WGT = """
; ==== WGT(d0 = 0..1023) -> d0 = weight 0..1023. Uses d1. call [],0 ====
WGT:    cmp 614,d0
        bcc wg_0
        mov 614,d1
        sub d0,d1
        mul d1,d0
        mov 178,d1
        mul d1,d0
        lsr 14,d0
        ret [],0
wg_0:   clr d0
        ret [],0
"""


def pic2():
    """-> (picture code with the v39c tint, the parts moved to block TGM for room: Monotone record hooks and the per-still log)"""
    i = PIC.index("        mov 136,a2\n        add a3,a2\n        mov (56,a2),d0"); j = PIC.index("        mov sp,a1               ; slopes")
    k = PIC.index("        mov 136,a2\n", j)
    t = PIC[:i] + TINT2 + PIC[k:]
    t = t.replace("[d2,d3,a2,a3],96", "[d2,d3,a2,a3],104"); assert t.count("],104") == 2
    m = t.index("; ==== TON(")
    return t[:m] + WGT + "        .align 4\n", t[m:]


def model_tint2(t3, tab, e):
    """v39c: as model_tint with separated weights and the common scale -> (knots, scale)"""
    def coef(t, l):
        if not 1 <= t <= 8: return None
        l = l + 3 if -2 <= l <= 2 else 3
        return [c * STEP * l for c in tab[t - 1]]
    s, h = coef(e[0], e[1]), coef(e[2], e[3])
    if s is None and h is None: return t3, 8
    s, h = s or [0] * 3, h or [0] * 3
    w = lambda y: y * (W1 - y) * WC >> 14 if y < W1 else 0
    for sc in range(8, -1, -1):
        out = [[0] * 9 for _ in range(3)]; prev = [0] * 3; bad = False
        for k in range(9):
            y = (306 * t3[0][k] + 601 * t3[1][k] + 117 * t3[2][k] + 512) >> 10
            for c in range(3):
                o = (s[c] * w(y) + h[c] * w(1023 - y) + 0x20000) >> 18
                v = min(max(t3[c][k] + (o * sc + 4 >> 3), 0), 1023)
                if v < prev[c] - 4: bad = True
                v = max(v, prev[c]); prev[c] = out[c][k] = v
        if not bad: break
    return out, sc


LST = """
; ==== LS1 / LS2: the two initialisers of a page's cursor list, matching entry a2 {list id, items, count} found ====
; Settings pages (ids LID0..LID0+4): with a look's page open (ENT 5..22) the long list with the tone rows, else the table's short one.
; d0, d1, a0, a1 are free at both places ; (0,sp) free ; both functions end in ret (MDR free).
LS1:    call LSEL,[],4
        movhu (8,a2),d0
        mov 68,d2
        jmp LS1_BACK
LS2:    call LSEL,[],4
        movhu (8,a2),d0
        mov (12,sp),a3
        jmp LS2_BACK
LSEL:   mov (a2),d1
        add 0-LID0,d1
        cmp 4,d1
        bhi ls_x                ; another list
        mov (VVM),a0
        cmp VMAG,a0
        bne ls_0
        movbu (ENT),d0
        add -5,d0
        cmp 17,d0
        bhi ls_0
        mov 12,d0
        mul d0,d1
        mov LONG,a2
        add d1,a2
        mov (a2),d0
        asl 8,d0
        inc d0
        bra ls_l
ls_0:   mov (a2),d0
        asl 8,d0
ls_l:   mov 0x8909,d1
        call PUTV,[],0
ls_x:   ret [],4
        .align 4
"""

# v40a: the tone rows move to a page of their own behind one row, item 908 "Tone & Tint" (doc 129 section 11).
# The row opens a kind-0xE record like any settings page of the Picture Mode list ; the camera keeps the look's page on its page stack.
# The new page has its own controller page and cursor-list number (SUB0 colour looks, SUB0+1 Monotone: no Channel Swap row).
LSTSUB = """
; ==== CTL: controller lookup of a new page (0x7e2b7910), before the search loop. a3 page object, a2 free (saved by the function) ====
CTL:    clr d0
        clr d1
        mov (72,a3),a1
        mov CTE,a2
        cmp SUB0,a1
        beq ct_f
        add 36,a2
        cmp SUB0+1,a1
        beq ct_f
;CT3
        jmp CTL_LOOP
ct_f:   jmp CTL_FOUND
; ==== LSP: first list initialiser, before the search loop. a3 list object ; d0, d1, d2, a0, a1, a2 free ====
LSP:    movhu d0,(a0)
        clr d1
        clr d2
        mov (60,a3),a0
        mov SUBE,a2
        cmp SUB0,a0
        beq lp_f
        add 12,a2
        cmp SUB0+1,a0
        beq lp_f
;LP3
        jmp LSP_LOOP
lp_f:   mov (a2),d0
        asl 8,d0
        add 2,d0
        mov 0x8909,d1
        call PUTV,[],0
        movhu (8,a2),d0
        mov 68,d2
        jmp LS1_BACK
        .align 4
"""
GETSUB = ("""        bls gt_v
gt_s:   call RAWGET""", """        bls gt_v
        cmp ITEM0+8,d0
        beq gt_t
gt_s:   call RAWGET""", """gt_1:   add d0,a0
        movbu (a0),d0
        extb d0
        jmp GET_BACK
""", """gt_1:   add d0,a0
        movbu (a0),d0
        extb d0
        jmp GET_BACK
gt_t:   mov (VVM),a0            ; item 908: 1 if a tone setting of the open page is in use (a level alone does nothing)
        clr d0
        cmp VMAG,a0
        bne gt_u
        mov (VV),d0
        and 0x00ff00ff,d0
        mov (VV+4),d1
        or d1,d0
        beq gt_u
        mov 1,d0
gt_u:   jmp GET_BACK
""")
LST3 = ((";CT3\n", "        add 36,a2\n        cmp SUB0+2,a1\n        beq ct_f\n"), (";LP3\n", "        add 12,a2\n        cmp SUB0+2,a0\n        beq lp_f\n"))
GET2 = ("""        bls gt_v
gt_s:   call RAWGET""", """        bls gt_v
        cmp ITEM0+9,d0
        bhi gt_s
        jmp GT89
gt_s:   call RAWGET""")
GT89 = """
; ==== GT89: raw read of 908 / 909, the rows that open the two pages: 1 (On) if something on that page is in use ; only d0, d1, a0, a1 change ====
GT89:   cmp ITEM0+8,d0
        bne g9_g
        mov (VVM),a0            ; 908: a tint, Blacks, Whites, Base Curve or Channel Swap of the open page (a level alone does nothing)
        clr d0
        cmp VMAG,a0
        bne g9_x
        mov (VV),d0
        and 0x00ff00ff,d0
        mov (VV+4),d1
        or d1,d0
        beq g9_x
        mov 1,d0
g9_x:   jmp GET_BACK
g9_g:   add -8,sp               ; 909: Grain Intensity or Halation (rows of the open page, loaded by VIEWH) not Off
        mov 0x2e1,d0
        call RAWGET,[d2,d3,a2],20
        mov d0,(4,sp)
        mov 0x2e2,d0
        call RAWGET,[d2,d3,a2],20
        mov (4,sp),d1
        add 8,sp
        or d1,d0
        beq g9_x
        mov 1,d0
        bra g9_x
"""
ATTSUB2 = ("        cmp ITEM0+7,d0\n        bhi at_x", "        cmp ITEM0+9,d0\n        bhi at_x")
ATTSUB = ("        cmp ITEM0+7,d0\n        bhi at_x", "        cmp ITEM0+8,d0\n        bhi at_x")


def main(src="caves_epl8_v38c.json", out_name="caves_epl8_v39a.json", tag="v39a", objdump=os.environ.get("EPL8_OBJDUMP"), hide=False, sep=False, sub=False):
    p0 = V.stock_p0()
    cv = json.load(open(os.path.join(V.HERE, "dev", "caves", src)))
    ew = cv["extra_writes"]; dl = cv["dlog"]["labels"]
    pl = {k: int(v, 16) for k, v in cv["per_look"]["labels"].items()}
    s3 = {k: int(v, 16) for k, v in cv["per_look"]["strengths"]["labels"].items()}
    lk = int(cv["grain_type"]["grey_out"]["labels"]["LK"], 16)
    img = bytearray(p0)
    for b in cv["blocks"].values():
        h = bytes.fromhex(b["hex"]); img[b["file_off"]:b["file_off"] + len(h)] = h
    for w in ew: h = bytes.fromhex(w["new"]); img[w["va"] - B:w["va"] - B + len(h)] = h
    rd = lambda va, n, f="I": struct.unpack_from("<%d%s" % (n, f), img, va - B)
    at = lambda va, n: bytes(img[va - B:va - B + n]).hex()
    for o, e in ((TG, TG_LIMIT), (TH, TH_LIMIT), (TD, TD_LIMIT)):
        assert all(x == 0xff for x in p0[o:e])
        for k, b in cv["blocks"].items(): assert b["file_off"] + len(b["hex"]) // 2 <= o or b["file_off"] >= e, k
    assert not set(TAGS) & set(cv["dlog"]["tags"])
    # the item numbers are in none of the camera's item-keyed tables
    # (attributes, records, change dependencies, GUI state rules, menu settings groups)
    for va, n, st in ((0x7dcab5b8, 614, 20), (V.REC0, 130, 60), (0x7dc79ad0, 115, 12), (0x7e40af5c, 479, 12), (0x7dc5eb70, 84, 34)):
        assert not [k for k in range(n) if ITEM0 <= struct.unpack_from("<H", p0, va - B + st * k)[0] < ITEM0 + NF]

    HUE, CUR = tint_table(), curve_table()
    eng = {k: int(v, 16) for k, v in cv["engine_labels"].items()}                        # look engine (look_engine.py)
    sym = dict(QADR=QADR, QMAG=QMAG, QVER=QVER, VVM=VVM, VMAG=VMAG, VV=VV, ENT=ENT, LAST=LAST, LASTL=LASTL, ITEM0=ITEM0, PEND=S3.PEND,
               PUTB=int(dl["PUTB"], 16), PUTV=int(dl["PUTV"], 16), G2B=pl["G2B"], VIEWH3=pl["VIEWH3"], LK=lk, BASET=s3["BASET"],
               H_CTX=eng["LOOKC"], H_MODE=eng["LOOKM"], X_Y=eng["TINTED"], X_T2=eng["LOOKT2"], X_END=eng["READY"], C_BACK=0x7d9b7d76,
               HSGATE=0x7ddbb4f0, HSPOST=0x7ddbb83b, MATS=B + cv["layout"]["MATS"], Z_M=eng["SWAPPED"], Z_STK=eng["NOSWAP"],
               MONREC=0x7dde89d8, M1_BACK=0x7dde8b30, M2_BACK=0x7dddeacc,
               RAWGET=0x7dc0bd5e, GET_BACK=0x7dc0bd5b, SET_CHK=0x7dc0c7e1, SET_BACK=0x7dc0bdaf)
    # ---- resets: places in block S3 ----
    z67 = s3["Z67"]; assert at(z67, 2) == "fcdc"
    sym.update(Z67_A0=rd(z67 + 2, 1)[0], Z67_BACK=z67 + 6)
    s3b = bytes.fromhex(cv["blocks"]["S3"]["hex"]); s3o = B + cv["blocks"]["S3"]["file_off"]
    pat = b"\xfc\xa4" + struct.pack("<I", S2.STORES[0][0]) + b"\xfc\xc8" + struct.pack("<I", S2.STORES[0][1])     # BOOT2: first store of the slot reset
    assert s3b.count(pat) == 1; bsl = s3o + s3b.find(pat); assert bsl > s3["BOOT2"]
    sym.update(BSL_AT=S2.STORES[0][0], BSL_BACK=bsl + 6)

    # ---- small tables: picture tables with the picture code, limits with the store code ----
    sto = TextAsm(B + TH, sym); pic = TextAsm(B + TG, sym); itm = TextAsm(B + TD, sym)
    byt = lambda v: ".byte " + ",".join(str(x) for x in v)
    pic_text, moved = pic2() if sep else (PIC, "")
    two = sub == 2; nsub = 2 if two else 1 if sub else 0
    if two: pic_text += GT89
    if sep: pic.sym["LASTS"] = LASTS
    itm_text = ITM
    if sub:
        assert hide and sep
        for a_, b_ in ((GET2, ATTSUB2) if two else ((GETSUB[0], GETSUB[1]), (GETSUB[2], GETSUB[3]), ATTSUB)): assert itm_text.count(a_) == 1; itm_text = itm_text.replace(a_, b_)
    itm.text(itm_text + moved)
    sto.text(STO)
    sto.text("MINT: %s\nMAXT: %s\nDEFT: %s\n.align 4" % tuple(byt(t) for t in (MINT, MAXT, DEFT)))
    pic.text(pic_text)
    sto.text("HUE: .half " + ",".join(str(x) for t in HUE for x in t))
    sto.text("BCURVE: " + "\n".join(byt(r) for r in CUR))
    sto.text("PERMT: " + byt([2 * x for p in PERM for x in p]))
    sto.text("SWOK: .zero 18\n.align 4")
    # ---- menu data ----
    strs = {}
    def sid(t):
        assert len(t) <= 32
        return strs.setdefault(t, "S_%d" % len(strs))
    BW = range(-5, 6)
    lists = {"VT": list(enumerate(TINTS)), "VL": [(k, str(k)) for k in range(1, 6)], "VB": [(k, "%+d" % k if k else "0") for k in BW],
             "VC": list(enumerate(CURVES)), "VS": list(enumerate(SWAPS))}
    of = ("VT", "VL", "VT", "VL", "VB", "VB", "VC", "VS")
    t = ["ALLOW: .half " + ",".join(str(k) for k in range(-5, 9)), ".align 4", "ATTRS:"]
    for k in range(NF):
        lo, n = MINT[k], MAXT[k] - MINT[k] + 1; assert [v for v, _ in lists[of[k]]] == list(range(lo, lo + n))
        t += [".half ITEM0+%d,128" % k, ".word ALLOW+%d,0" % (2 * (lo + 5)), ".half %d,2" % (2 * n), ".byte 0,4,0,0"]
    for k in range(nsub): t += [".half ITEM0+%d,128" % (8 + k), ".word ALLOW+10,0", ".half 4,2", ".byte 0,4,0,0"]
    t += ["RECV: .word ITEM0,0,0,0,0,0,WSV,0,0,0,0,0,0,0,0"]
    itm.text("\n".join(t)); t = []
    for nm, l in lists.items():
        t.append(nm + ":"); t += [".word %d,5,%s" % (v, sid(x)) for v, x in l]
    lab = [sid(n) for n in NAMES] + ([sid(SUBNAME)] if sub == 1 else []); onoff = [sid("Off")] + ([sid("On")] if sub == 1 else []) if sub else []
    t += ['%s: .asciz "%s"' % (s_, x) for x, s_ in strs.items()] + [".align 4"]
    sto.text("\n".join(t))
    sto.done()
    pic.sym.update({k: sto.addr(k) for k in ("HUE", "BCURVE", "PERMT", "SWOK")})
    pic.done(); itm.sym["QPTR"] = pic.addr("QPTR")
    if two: itm.sym["GT89"] = pic.addr("GT89")
    rec = itm if sep else pic                                            # block of MR1 / MR2 / PH
    itm.sym.update({k: sto.addr(k) for k in ("WSV", "DEFT")})
    code = {"TG": (TG, TG_LIMIT, pic), "TGS": (TH, TH_LIMIT, sto), "TGM": (TD, TD_LIMIT, itm)}
    for nm, (o, e, a) in code.items():
        c = a.done(); n = roundtrip(a, objdump) if objdump else 0
        print("%s: %s %d bytes at 0x%x (limit %d), %d instructions checked against objdump" % (tag, nm, len(c), o, e - o, n))
        assert o + len(c) <= e, nm
        cv["blocks"][nm] = {"file_off": o, "hex": c.hex()}

    # ---- pages: rows, popups, cursor lists (into the space of the tables they replace, start of PS2) ----
    ps = cv["blocks"]["PS2"]; pv = B + ps["file_off"]; pb = bytearray.fromhex(ps["hex"])
    mtr = [w for w in ew if w["va"] == S2.MONO_CTRL + 20]; assert len(mtr) == 1
    room = struct.unpack("<I", bytes.fromhex(mtr[0]["new"]))[0] - pv                    # the first table after the old page tables
    tl_rows = TL_ROWS_SUB2 if two else TL_ROWS_SUB if sub else TL_ROWS
    blob = bytearray(); done = {}; pages = {}; longs = []; tail = b""
    def put(data, al=4):
        while len(blob) % al: blob.append(0)
        if data in done: return done[data]
        done[data] = pv + len(blob); blob.extend(data); return done[data]
    a = sto.addr                                                        # value lists and texts
    if sub:                                                             # value list of the row "Tone & Tint" (no room left in TGS)
        own = {}
        if two:                                                         # texts of the two rows / pages and "On": here too
            for i_, x in enumerate(SUBNAMES2): assert len(x) <= 32; own["L%d" % i_] = put(x.encode() + b"\0", 1); lab.append("L%d" % i_)
            own["LON"] = put(b"On\0", 1); onoff.append("LON")
        ad = lambda n: own[n] if n in own else sto.addr(n)
        lists["VO"] = [0, 1]; own["VO"] = put(b"".join(struct.pack("<iII", k, 5, ad(x)) for k, x in enumerate(onoff)))
        a = ad
    ends = []; subp = {}
    row = lambda k, l: struct.pack("<IHHI", ITEM0 + k, 5, 0, a(lab[k])) + struct.pack("<II", a(l), len(lists[l])) + struct.pack("<II", 0, 0x7e64c820) + struct.pack("<II", a(l), len(lists[l]))
    if sub:
        subp = {"R": put(b"".join(row(k, of[k]) for k in range(NF))), "P": put(b"".join(struct.pack("<IHHI", 0, ITEM0 + k, 0, 0) for k in range(NF))),
                "I": put(struct.pack("<%dH" % NF, *(ITEM0 + k for k in range(NF))), 2), "T": put(struct.pack("<HHI", 5, 0, a(lab[NF])))}
        if two: subp["T2"] = put(struct.pack("<HHI", 5, 0, a(lab[NF + 1])))
    for name, (cpe, vde, ile) in V.PAGES.items():
        c, v, il = rd(cpe, 9), rd(vde, 5), rd(ile, 3)
        rows = [bytes(img[v[1] - B + 36 * k:v[1] - B + 36 * k + 36]) for k in range(v[2])]
        pops = [bytes(img[c[3] - B + 12 * k:c[3] - B + 12 * k + 12]) for k in range(c[4])]
        its = list(rd(il[1], il[2], "H"))
        ends += [v[1] + 36 * v[2], c[3] + 12 * c[4], il[1] + 2 * il[2]]
        for x in (v[1], c[3], il[1]): assert pv <= x < pv + room
        if name != "Monotone":                                          # equal value lists, stored once per page in stock: use Vivid's
            for k in range(4):
                p = struct.unpack_from("<II", rows[k], 12); q = struct.unpack_from("<II", pages["rows0"][k], 12) if "rows0" in pages else p
                assert p[1] == q[1] and img[p[0] - B:p[0] - B + 12 * p[1]] == img[q[0] - B:q[0] - B + 12 * q[1]], (name, k)
                rows[k] = rows[k][:12] + struct.pack("<I", q[0]) + rows[k][16:]
                p = struct.unpack_from("<II", rows[k], 28); q = struct.unpack_from("<II", pages["rows0"][k], 28) if "rows0" in pages else p
                assert p[1] == q[1] and img[p[0] - B:p[0] - B + 12 * p[1]] == img[q[0] - B:q[0] - B + 12 * q[1]], (name, k)
                rows[k] = rows[k][:28] + struct.pack("<II", *q)
            pages.setdefault("rows0", rows[:])
        ids = [struct.unpack_from("<I", r)[0] for r in rows]; assert ids == its and 0x2f8 in ids
        if two:                                                         # Grain Intensity, Grain Type, Halation: equal on all five pages, moved to their own page
            gi = ids.index(GRAINS[0]); assert tuple(ids[gi:]) == GRAINS
            pit = [struct.unpack_from("<H", x, 4)[0] for x in pops]; gp = pit.index(GRAINS[0]); assert tuple(pit[gp:]) == GRAINS
            g_ = (b"".join(rows[gi:]), b"".join(pops[gp:])); assert subp.setdefault("grain", g_) == g_, name
            rows, its, pops = rows[:gi] + [row(NF + 1, "VO")], its[:gi] + [ITEM0 + NF + 1], pops[:gp]
        fields = range(NF - 1) if name == "Monotone" else range(NF)
        i = ids.index(0x2f8) + 1; assert ids[i] == V.GRAIN_ITEM
        if sub: fields = [NF]                                           # only the row that opens the new page
        new = [row(k, "VO" if k == NF else of[k]) for k in fields]
        rows[i:i] = new; its[i:i] = [ITEM0 + k for k in fields]
        j = None if two else [struct.unpack_from("<H", x, 4)[0] for x in pops].index(V.GRAIN_ITEM)
        if not sub: pops[j:j] = [struct.pack("<IHHI", 0, ITEM0 + k, 0, 0) for k in fields]
        else:                                                           # Right and OK on the row open the page
            mono = name == "Monotone"; tr = struct.pack("<6I", 1, ITEM0 + NF, 0, 0xe, SUBREC + mono, 0)
            old = struct.unpack_from("<4I", img, cpe + 20 - B); assert old[2:] == (0, 0) and (old[1] == 2 if mono else old[:2] == (0, 0)), (name, old)
            if two: tr += struct.pack("<6I", 1, ITEM0 + NF + 1, 0, 0xe, SUBREC + 2, 0)
            one = put(tr); both = put(bytes(img[old[0] - B:old[0] - B + 48]) + tr) if mono else one
            subp.setdefault("tr", []).append((cpe + 20, both, nsub + 2 if mono else nsub, one, nsub))
        nn = len(new); short = (b"".join(rows[:i] + rows[i + nn:]), struct.pack("<%dH" % (len(its) - nn), *(its[:i] + its[i + nn:])))
        R, P, I = put(b"".join(rows)), put(b"".join(pops)), put(struct.pack("<%dH" % len(its), *its), 2)
        nr, ni, lp = len(rows), len(its), cv["look_pages"]
        if hide:                                                        # base page: short rows and list ; long ones: look views, LONG
            longs.append((il[0], I, ni)); lp.setdefault("look_rows", {})[str(v[0])] = [R, nr]
            nr, ni = (v[2] - 2, il[2] - 2) if two else (v[2], il[2]); assert len(short[0]) == 36 * nr and len(short[1]) == 2 * ni
            I = put(short[1], 2)
            if name == "Monotone": R, tail = B + TL + tl_rows, short[0]  # no room left in PS2: behind the list code
            else: R = put(short[0])
        for va, ptr, n in ((vde + 4, R, nr), (cpe + 12, P, len(pops)), (ile + 4, I, ni)):
            w = [w for w in ew if w["va"] == va]; assert len(w) == 1 and len(w[0]["new"]) == 16
            w[0]["new"] = struct.pack("<II", ptr, n).hex(); w[0]["what"] += "; %s: + tone rows" % tag
        vt = bytearray.fromhex(lp["view_table"]); vid = v[0]
        assert struct.unpack_from("<III", vt, 20 * vid) == (vid, v[1], v[2])
        struct.pack_into("<II", vt, 20 * vid + 4, R, nr); lp["view_table"] = vt.hex()
    subl = [(subp["R"], subp["P"], subp["I"], NF - m, subp["T"], v) for m, v in ((0, 3), (1, 7))] if sub else []        # rows, popups, list, n, title, footer like view
    if two: subl.append((put(subp["grain"][0]), put(subp["grain"][1]), put(struct.pack("<3H", *GRAINS), 2), 3, subp["T2"], 3))
    assert max(ends) <= pv + room and len(blob) <= room, (len(blob), room)
    blob += b"\0" * (room - len(blob)); pb[:room] = blob; ps["hex"] = bytes(pb).hex()

    lst = None
    if hide:
        assert [x[0] for x in longs] == list(range(longs[0][0], longs[0][0] + 5)), longs
        assert all(x == 0xff for x in p0[TL:TL_LIMIT])
        for k, b in cv["blocks"].items(): assert b["file_off"] + len(b["hex"]) // 2 <= TL or b["file_off"] >= TL_LIMIT, k
        lst = TextAsm(B + TL, dict(sym, LID0=longs[0][0], LS1_BACK=0x7e2fce81, LS2_BACK=0x7e2fd454))
        lst.text(LST)
        if sub:
            lst.sym.update(SUB0=SUB0, CTL_LOOP=0x7e2b7916, CTL_FOUND=0x7e2b7928, LSP_LOOP=0x7e2fce6a)
            t_ = LSTSUB
            for x, y in LST3: assert t_.count(x) == 1; t_ = t_.replace(x, y if two else "")
            lst.text(t_)
            lst.text("CTE: " + "\n".join(".word %d,3,%d,%d,%d,0,0,0,0" % (SUB0 + m, SUB0 + m, x[1], x[3]) for m, x in enumerate(subl)))
            lst.text("SUBE: " + "\n".join(".word %d,%d,%d" % (SUB0 + m, x[2], x[3]) for m, x in enumerate(subl)))
        lst.text("LONG: " + "\n".join(".word %d,%d,%d" % x for x in longs))
        c = lst.done(); n = roundtrip(lst, objdump) if objdump else 0
        assert len(c) <= tl_rows, len(c); c += b"\0" * (tl_rows - len(c)) + tail; assert TL + len(c) <= TL_LIMIT
        cv["blocks"]["TGL"] = {"file_off": TL, "hex": c.hex()}
        print("%s: TGL %d bytes at 0x%x (limit %d), %d instructions checked against objdump" % (tag, len(c), TL, TL_LIMIT - TL, n))

    # ---- sites ----
    J = lambda va, t, n=5: (b"\xdc" + struct.pack("<i", t - va) + b"\xcb" * (n - 5)).hex()
    def inblk(blk, va, old, new):
        b = cv["blocks"][blk]; h = bytearray.fromhex(b["hex"]); o = va - B - b["file_off"]; old, new = bytes.fromhex(old), bytes.fromhex(new)
        assert len(old) == len(new) and h[o:o + len(old)] == old, (blk, hex(va), h[o:o + len(old)].hex())
        h[o:o + len(new)] = new; b["hex"] = h.hex()
    def stock(va, old, new, what):
        n = len(old) // 2; assert p0[va - B:va - B + n].hex() == old and len(new) == 2 * n, (hex(va), p0[va - B:va - B + n].hex())
        assert not [w for w in ew if w["va"] < va + n and va < w["va"] + len(w["new"]) // 2]
        ew.append({"va": va, "old": old, "new": new, "what": "%s: %s" % (tag, what)})
    inblk("C", 0x7d9b7d6f, at(0x7d9b7d6f, 7), J(0x7d9b7d6f, pic.addr("LB"), 7)); assert at(0x7d9b7d6f, 7) == "5b10" + "f1ec" + "f82004"
    stock(0x7dde8b2b, "cdadfee010", J(0x7dde8b2b, rec.addr("MR1")), "Monochrome Color record: none for a Monotone look with a tint (MR1)")
    stock(0x7dddeac5, "dd139f0000e010", J(0x7dddeac5, rec.addr("MR2"), 7), "the same, second pass (MR2)")
    pz = 0x7d9af2e5; assert at(pz, 5) == "dd" + struct.pack("<i", sym["PUTB"] - pz).hex()
    inblk("DLOG", pz, at(pz, 5), "dd" + struct.pack("<i", rec.addr("PH") - pz).hex())
    inblk("S3", z67, at(z67, 6), J(z67, sto.addr("Z67H"), 6))
    inblk("S3", bsl, at(bsl, 6), J(bsl, sto.addr("BSL"), 6))
    vs = [w for w in ew if w["va"] == V.V_SITE]; assert len(vs) == 1 and vs[0]["new"][:10] == J(V.V_SITE, pl["VIEWH3"])
    vs[0]["new"] = J(V.V_SITE, sto.addr("VIEWH4"), len(vs[0]["new"]) // 2); vs[0]["what"] += "; %s: -> VIEWH4 (tone rows) first" % tag
    ls = [w for w in ew if w["va"] == LK_SITE]; assert len(ls) == 1 and ls[0]["new"] == J(LK_SITE, lk)
    ls[0]["new"] = J(LK_SITE, itm.addr("LK2")); ls[0]["what"] += "; %s: -> LK2 (tone rows) first" % tag
    stock(0x7dbeb628, "b500c90394", J(0x7dbeb628, itm.addr("ATT")), "virtual items 900..907: attribute lookup, not-found exit (ATT)")
    stock(0x7dbe345d, "b500c90394", J(0x7dbe345d, itm.addr("REC")), "virtual items: item-record lookup, not-found exit (REC)")
    stock(0x7dc0bd56, "cd0800e014", J(0x7dc0bd56, itm.addr("GET")), "virtual items: raw read (GET)")
    stock(0x7dc0bda8, "8782cd370a0000", J(0x7dc0bda8, itm.addr("SET"), 7), "virtual items: raw write (SET)")

    if hide:
        stock(0x7e2fce7c, "f862088a44", J(0x7e2fce7c, lst.addr("LS1")), "settings pages: tone rows only on a look's page (cursor list, LS1)")
        stock(0x7e2fd44f, "f862085f0c", J(0x7e2fd44f, lst.addr("LS2")), "the same, second initialiser (LS2)")
        cv["dlog"]["tags"]["0x8909"] = "settings page row list chosen, value = list id << 8 | 1 long list with the tone rows (look), 0 short list (stock mode)"
    if sub:
        for va, p1_, n1, p2_, n2 in subp["tr"]:
            w = [w for w in ew if w["va"] < va + 16 and va < w["va"] + len(w["new"]) // 2]
            if va == S2.MONO_CTRL + 20:                                 # Monotone: the two strength windows' transitions are already moved
                assert len(w) == 1 and w[0]["va"] == va and len(w[0]["new"]) == 8
                w[0]["new"] = struct.pack("<I", p1_).hex(); w[0]["what"] += "; %s: + Tone & Tint" % tag
                stock(va + 4, "02000000" + "00" * 8, struct.pack("<3I", n1, p2_, n2).hex(), "Monotone settings page: OK on Tone & Tint opens its page")
            else:
                assert not w; stock(va, "00" * 16, struct.pack("<4I", p1_, n1, p2_, n2).hex(), "settings page 0x%x: Right / OK on Tone & Tint opens its page" % rd(va - 20, 1)[0])
        stock(0x7e2b7911, "0004f82748", J(0x7e2b7911, lst.addr("CTL")), "page controller lookup: own pages 0x60 / 0x61 (CTL)")
        stock(0x7e2fce63, at(0x7e2fce63, 7), J(0x7e2fce63, lst.addr("LSP"), 7), "cursor list lookup: own lists 0x60 / 0x61 (LSP)")
        cv["look_pages"]["sub_pages"] = [{"rec": SUBREC + m, "ctrl": SUB0 + m, "view": SUBREC + m, "rows": x[0], "n": x[3], "title": x[4], "like": x[5]} for m, x in enumerate(subl)]
        cv["dlog"]["tags"]["0x8909"] = "settings page row list chosen, value = list id << 8 | 2 Tone & Tint page (list 0x60, Monotone 0x61), 1 look's page with the Tone & Tint row, 0 stock mode's page"
        if two: cv["dlog"]["tags"]["0x8909"] = "settings page row list chosen, value = list id << 8 | 2 page behind a row (list 0x60 Tone & Tint, 0x61 the same on Monotone, 0x62 Grain & Halation), 1 look's page, 0 stock mode's page"
    cv["dlog"]["tags"].update(TAGS)
    if sep:
        assert "0x890a" not in cv["dlog"]["tags"]
        cv["dlog"]["tags"]["0x890a"] = "picture code: tint strength used changed, value = eighths (8 = as set; less = scaled down because the look's curves would fall)"
    cv["tone_group"] = {"doc": "129", "items": [hex(ITEM0 + k) for k in range(NF)], "fields": NAMES, "store": hex(QADR), "magic": hex(QMAG),
                        "swap_ok_file_off": sto.addr("SWOK") - B, "swap_perm": PERM, "hue": HUE, "curves": CUR,
                        "ram": {"VVM": hex(VVM), "VV": hex(VV), "ENT": hex(ENT), "LAST": hex(LAST), "LASTL": hex(LASTL)},
                        "labels": {k: hex(x.addr(k)) for x in (pic, sto, itm) + ((lst,) if lst else ()) for k in sorted(x.allab) if k.isupper() and not k.startswith("S_")}}
    cv["edits"] = cv["edits"] + ["%s: per look: split toning (Shadow / Highlight Tint and Level), Blacks, Whites, Base Curve, Channel Swap; "
                                 "rows after Gradation on the settings pages (virtual items 900..907), store PL8Q" % tag]
    if sub: cv["tone_group"]["sub_page"] = {"item": hex(ITEM0 + NF), "name": SUBNAME, "records": [hex(SUBREC), hex(SUBREC + 1)], "pages": [hex(SUB0), hex(SUB0 + 1)]}
    if two: cv["tone_group"]["sub_page"] = {"items": [hex(ITEM0 + NF + k) for k in (0, 1)], "names": SUBNAMES2, "records": [hex(SUBREC + k) for k in range(3)], "pages": [hex(SUB0 + k) for k in range(3)]}
    if sep: cv["tone_group"]["tint"] = "separated"; cv["tone_group"]["ram"]["LASTS"] = hex(LASTS)
    json.dump(cv, open(os.path.join(V.HERE, "dev", "caves", out_name), "w"), indent=1)
    print("%s: page tables %d of %d bytes" % (tag, len(blob.rstrip(b'\0')), room))
    return cv, pic, sto, itm


if __name__ == "__main__":
    main()
    # v39b (user, 2026-12-22): the stock modes' pages keep their old short lists, only a look's page has the tone rows
    main(out_name="caves_epl8_v39b.json", tag="v39b", hide=True)
    main(out_name="caves_epl8_v39c.json", tag="v39c", hide=True, sep=True)
    # v40a (user, 2026-12-22): the tone rows on a page of their own, opened by one row
    main(out_name="caves_epl8_v40a.json", tag="v40a", hide=True, sep=True, sub=True)
    # v40b (user, 2026-12-22 17:13): two pages, "Tone & Tint Settings" (looks) and "Grain & Halation Settings" (looks and stock modes)
    main(out_name="caves_epl8_v40b.json", tag="v40b", hide=True, sep=True, sub=2)
