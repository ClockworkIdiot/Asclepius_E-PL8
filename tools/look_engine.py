#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
# Copyright (C) 2026 ClockworkIdiot
"""look_engine.py - the look engine and the mode checks, block ENG (project docs 141, 142). Used by gen_caves_start.py and gen_caves_v44a.py.

Written from the behaviour description in doc 141 and the stock firmware. The six picture-mode comparisons are in lib/epl8_plumbing.py.

  LOOKC / LOOKM   which look is set: slot 1..18, or 0. Setting 40249 holds the slot; it counts only while setting 38017 equals the picture's
                  mode word. LOOKC takes that word from the job (d3 = ctx), LOOKM directly (d3 = mode word). call [d2,d3],12 ; used by blocks
                  TG, GTUI (H/S/L) and TGM too
  TONE            instead of stock's call of 0x7dde8447 (0x7dde8d00): stock's curve choice, then the look's T3 (three colour curves, 192 bytes)
                  into the job, tints (TG), Contrast (C), Blacks / Whites / Base Curve (TG), and the look's T2 (brightness curve). The
                  curve pointer (4656,ctx12) only ever points at the job's own buffer ctx12+4660 or at a table in ROM (doc 58)
  MATRIX          instead of stock's call of 0x7dde5145 (0x7dde527d): the same call with look matrix x camera matrix; Channel Swap is in TG
  MODEA / MODEB   ask the camera for the picture mode as ten stock checks do; for a look the answer is its base mode
  ROWS            one row per slot, {address of T3 or 0, address of T2}, filled in by epl8mods.py; T2 = 0: no look in this slot
Log: Verbose 0x8302 the look used by the picture code changed, 0x8303 a look was answered as its base mode.

"""
from mn103asm import TextAsm

B = 0x7d971020
CODE, MATS, ROWS, FREE, DATA = 0x3f000, 0x3f214, 0x3f358, 0x3f3e8, 0x3f900          # file offsets; FREE = first free byte behind the engine
SEEN = 0xbda61520                                                                   # gap RAM: slot << 16 | mode word last used by TONE
TAGS = {"0x8302": "look used by the picture code changed, value = slot << 16 | picture mode word (slot 0 = none)",
        "0x8303": "mode check: a look was answered as its base mode, value = look's GUI value << 8 | base mode's"}
STOCK = dict(SETTING=0x7d9c6c18, CURVE=0x7dde8447, AFTER=0x7ddbb83b, CLEAN=0x7dde5145, ITEM=0x7dbe284d, ITEMB=0x7dbe3e6b)

ENG = """
; ---- which look is set ----
LOOKC:  mov d3,a0
        mov (48,a0),d3
LOOKM:  mov 38017,d0
        mov 0,a0
        mov 0,d1
        call SETTING,[d2,d3],12
        cmp d3,d0
        bne lk_no
        mov 40249,d0
        mov 0,a0
        mov 0,d1
        call SETTING,[d2,d3],12
        cmp 0,d0
        beq lk_no
        cmp 18,d0
        bls lk_x
lk_no:  clr d0
lk_x:   ret [d2,d3],12

; ---- tone curves. a0 = d3 = ctx. call [d2,d3,a2,a3],28 ; (4,sp) the look's T2, as blocks C and TG expect ; a3 = ctx12, a2 = row ----
TONE:   call CURVE,[d2,d3,a2,a3],28
        mov d3,a0
        mov (48,a0),d2
        cmp 255,d2
        bhi tn_x                ; art filters
        call LOOKC,[d2,d3],12
        mov d0,d1
        asl 16,d1
        or d2,d1
        mov (SEEN),d2
        cmp d1,d2
        beq tn_1
        mov d1,(SEEN)
        mov d0,(8,sp)
        mov d1,d0
        mov 0x8302,d1
        call PUTV,[],0
        mov (8,sp),d0
tn_1:   cmp 0,d0
        beq tn_x
        asl 3,d0
        mov ROWS-8,a2
        add d0,a2
        mov (4,a2),d0
        cmp 0,d0
        beq tn_x
        mov d0,(4,sp)
        mov d3,a0
        mov (12,a0),a3
        mov (a2),d0
        cmp 0,d0
        beq TINTED
        mov d0,a0
        mov a3,a1
        add 136,a1
        mov 48,d1
tn_c:   mov (a0),d0
        mov d0,(a1)
        inc4 a0
        inc4 a1
        add -1,d1
        bne tn_c
        mov (4,a3),d0
        or 0x10000,d0
        mov d0,(4,a3)
        jmp TSITE               ; tints ; comes back to TINTED
TINTED: jmp CONTR               ; Contrast ; comes back to PLAIN (nothing to do) or READY (curve is in the job's buffer)
PLAIN:  mov (4,sp),d0
        jmp LC                  ; Blacks, Whites, Base Curve ; comes back to LOOKT2 (nothing to do) or READY
LOOKT2: mov (4,sp),a0
        mov a3,a1
        add 4660,a1
        mov (4656,a3),d0
        cmp a1,d0
        beq tn_b
        mov a0,(4656,a3)
        bra READY
tn_b:   mov 256,d1              ; the pointer is on the job's buffer: refill it, then Highlight & Shadow as stock does
tn_w:   movhu (a0),d0
        movhu d0,(a1)
        add 2,a0
        add 2,a1
        add -1,d1
        bne tn_w
        mov a3,a0
        add 4660,a0
        mov d3,a1
        add 60,a1
        call AFTER,[d2,d3,a2,a3],16
READY:  mov d3,a0
        mov (4,a0),a0
        mov (924,a0),a0
        cmp 0,a0
        beq tn_x
        clr d0
        mov d0,(5592,a0)        ; have the curves sent again with this frame
tn_x:   mov d3,a0               ; as the covered instruction
        ret [d2,d3,a2,a3],28

; ---- colour matrix. a0 = result, a1 = camera matrix, d3 = mode word. call [d2,a2,a3],48 ; (4..22,sp) product, (24) a0, (28) a1, as TG expects ----
MATRIX: mov a0,(24,sp)
        mov a1,(28,sp)
        call LOOKM,[d2,d3],12
        cmp 0,d0
        beq NOSWAP2
        mov d0,d1
        asl 3,d1
        mov ROWS-4,a0
        add d1,a0
        mov (a0),d1
        cmp 0,d1
        beq NOSWAP2
        add -1,d0
        mov d0,d1
        asl 3,d1
        add d0,d1
        add d1,d1               ; 18 bytes a matrix
        jmp ZH                  ; Channel Swap: comes back to SWAPPED (product done) or NOSWAP (a0 result, a1 camera, a2 look matrix)
NOSWAP: mov sp,a0
        inc4 a0
        call MUL,[d2,d3,a2,a3],24
SWAPPED: mov (24,sp),a0
        mov sp,a1
        inc4 a1
        bra mx_s
NOSWAP2: mov (24,sp),a0
        mov (28,sp),a1
mx_s:   call CLEAN,[d2,a2,a3],12
        mov (144,sp),a0         ; the covered instruction: (96,sp) of the caller
        ret [d2,a2,a3],48

; ---- a0 = a2 x a1, 3 x 3 signed 16-bit, each sum >> 8 ----
MUL:    mov a0,a3
        mov 3,d3
mu_r:   mov 3,d0
        mov d0,(4,sp)
mu_c:   clr d2
%s        asr 8,d2
        movhu d2,(a3)
        add 2,a3
        add 2,a1
        mov (4,sp),d0
        add -1,d0
        mov d0,(4,sp)
        bne mu_c
        add -6,a1
        add 6,a2
        add -1,d3
        bne mu_r
        ret [d2,d3,a2,a3],24

; ---- picture mode for stock's ten checks. MODEB: d0, d1 as stock set them. call [],4 ----
MODEB:  mov 111,a0
        call ITEMB,[d2],8
        bra md_0
MODEA:  mov 111,d0
        call ITEM,[d2,d3,a2,a3],20
md_0:   mov d0,d1
        add -29,d1
        cmp 17,d1
        bhi md_x
        mov BASEOF,a0
        add d1,a0
        asl 8,d0
        clr d1
        movbu (a0),d1
        or d1,d0
        mov 0x8303,d1
        call PUTV,[],0
        extbu d0
md_x:   ret [],4
BASEOF: .zero 18
""" % "".join("""        movhu (%d,a2),d0
        exth d0
        movhu (%d,a1),d1
        exth d1
        mul d1,d0
        add d0,d2
""" % (2 * k, 6 * k) for k in range(3)).replace("(0,", "(")


LINKS = ("PUTV", "CONTR", "TSITE", "LC", "ZH")                                      # places in other blocks the engine jumps to or calls


def engine(**links):
    """-> TextAsm of block ENG. A link that is not known yet may be left out: only the jumps' targets change, no address inside the block."""
    sym = dict(STOCK, ROWS=B + ROWS, SEEN=SEEN, **{k: B for k in LINKS}); assert set(links) <= set(LINKS); sym.update(links)
    a = TextAsm(B + CODE, sym, tight=True); a.text(ENG); code = a.done(); assert CODE + len(code) <= MATS
    return a, code
