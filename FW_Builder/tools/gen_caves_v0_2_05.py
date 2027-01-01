#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
# Copyright (C) 2026 ClockworkIdiot
"""gen_caves_v0_2_05.py - writes caves_epl8_v0.2.05c.json = v0.2.04c + the new Halation glow, Halation Colour, and Fine grain that starts at a new place in every photo (project doc 137, 8c).

GLOW. Before: blur first, then cut off below 165, so nothing was left outside a lamp. Now the CPU works on the camera's small picture (about 160 x 120, 4 bytes per pixel: Y, two
colours) between the camera's shrink step and its enlarge step:
  e = min(2 (Y - 165), 90) ; blur e: two passes of y = (y + x) / 2 along rows and columns, there and back, in place (high half of the word) ; r = max(2 blur - 2 e, 0): only light
  that has spread beyond its source ; Y := r, colours := 128 + r k / 64 (k by Halation Colour). Then the combiner adds: picture + gain x (Y, colours), as stock Soft Focus does.
  RING  in front of the end of 0x7ddc7549 (0x7ddc762a), all of it above.   AXIS  one direction of the blur.
  SIZ   size of the small picture: long side 160, short side in proportion, so that the glow is round whatever size arrives here (stock: always 160 x 120). By the v0.2.05b review ordinary photos
        arrive uncropped, 4608 x 3456 in every aspect ratio, so the answer is 160 x 120 as in stock ; to be confirmed with tag 0x0204 (a078.. = 160 x 120).
  HALC  combiner 11 (photos: B = blur) and 12 (A = blur). RAN (gap RAM) tells it that RING has worked on this picture ; if not, nothing is added.
HALATION COLOUR. Virtual item 919, PL8Q entry byte 8: 0 Neutral, 1 Warm, 2 Red. Fourth row of the page Grain & Halation Settings ; grey while Halation is Off and on Monotone looks, which are
  always neutral. GET / SET read and write the store directly (no copy in RAM). All resets clear bytes 8-15 of an entry since v39a.
FINE GRAIN. The camera can shift the noise buffer by a random offset, but gives photos no spare columns and seed 0. WID: 128 spare columns ; REC2: the buffer's record keeps the visible
  size, as stock ; FN: after Grain Type's step, a new seed, only if Grain Intensity is not Off and the grain was not enlarged (Medium to X-Coarse have their own random start).
  STIR (v0.2.05c, in front of FN): the counter behind both starts had the same value at every power-on (camera, 31 Dec 2026), so the grain series repeated. Now the camera's free-running timer
  (0x98900074, counts down from 0x3fffffff ; stock reads it at 0x7d972d7e to measure times) is taken off the counter before each photo's grain.
VIDEO (v0.2.05c). Video jobs (type 0x2004, the type of stock's movie job: 0x7ded84d9, made at 0x7dedcd77) passed the gate in GA, so Grain and Halation ran on every video frame (about 9 new pictures per second).
  The type check in GA (gen_caves_v27e.py): type & 0x20f0 must be 0 (was: type & 0xf0), and type & 0xf00 must not be 0x100, as before. Stills are type 0x1000.
Log: see TAGS. Usage: normally through build_caves.py
"""
import json, os, struct, sys
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, os.path.join(HERE, "tools"))
from mn103asm import TextAsm, roundtrip
import gen_caves_v35a as S2
import gen_caves_v35t_bootreset as BR
B = 0x7d971020
H0, HALC, H1 = 0x7d9ab7b8, 0x7d9ab858, 0x7d9ab91b            # inside block LUI: HROWS and HALC of v29d
RO, RO_END, GO, GO_END, FO, FO_END = 0x46338, 0x464d0, 0x3f6cc, 0x3f868, 0x3ef80, 0x3efe0      # three free pieces
DATA, DATA_END = 0x7e6863b0, 0x7e68645c                      # rest of the camera's old touch table (moved by v0.2.04c)
ITEM, FIELD, SPARE = 919, 8, 128
RAN, SZ = 0xbda61544, 0xbda61548                             # gap RAM: 1 = RING has worked on the last small picture ; {width, height} for the camera
LIMIT, CAP = 165, 90
GAIN = (0, 256, 461, 717, 1024)                              # / 1024, on r (= twice the glow): Off, Light, Medium, Heavy, X-Heavy ; colours get twice that, at most 2047
COLOURS = (("Neutral", 0, 0), ("Warm", -11, 10), ("Red", -15, 27))        # colour difference per r, in 1/64 (stored at half size): Cb, Cr
LABEL = "Halation Colour"
TAGS = {
    "0x0135": "Fine grain starts at a new place, value = seed (the camera uses seed AND mask, bytes)",
    "0x8135": "Fine grain: mask of the noise buffer (0 = no spare columns, so no new place)",
    "0x0204": "halation glow made, value = width << 16 | height << 8 | colour << 4 | strength (colour 0 Neutral, 1 Warm, 2 Red)",
    "0x0205": "halation glow skipped, value = picture mode word",
    "0x8205": "halation glow: first pixel above the limit as the camera made it, value = 0, colour 2, colour 1, brightness (shows which colour is Cb)",
}



# (4) y counter / line length, (8) width, (12) height, (16) bytes per row, (20) passes, (24) line step, (28) line counter, (32) strength, (36) d2 of the camera, (40) job, (44) first bright pixel
RING = """
RING:   exthu d0
        cmp 0,d0
        beq rg_0
        jmp R_FAIL
rg_0:   mov (4,sp),a2                   ; the job's buffer table
        add -48,sp
        mov d2,(36,sp)
        exthu d2
        mov 88,d1
        mulu d1,d2
        mov a2,a3
        add d2,a3                       ; record of the small picture
        add -5840,a2
        mov a2,(40,sp)
        clr d0
        mov d0,(RAN)
        mov (11952,a2),d0               ; picture mode word: ours are below 256, art filters are not
        mov d0,d3
        cmp 255,d0
        bhi rg_no
        call HLEVEL,[d2],8
        cmp 0,d0
        beq rg_no
        mov d0,(32,sp)
        movhu (12,a3),d0
        cmp 0,d0
        beq rg_no
        mov d0,(8,sp)
        movhu (14,a3),d0
        cmp 0,d0
        beq rg_no
        mov d0,(12,sp)
        movhu (10,a3),d0
        asl2 d0
        mov d0,(16,sp)
        mov (a3),a3                     ; its first pixel
        cmp 0,a3
        bne rg_1
rg_no:  jmp RNO                         ; log, then RDONE

; ---- e in both halves: low byte e, high half 256 e ----
rg_1:   mov 0,a2                        ; 1 = a pixel above the limit was seen
        mov a3,a0
        mov (12,sp),d1
rg_ey:  mov (8,sp),d0
        mov a0,a1
rg_ex:  movbu (a1),d2
        add 0-LIMIT,d2
        bgt rg_e1
        clr d2
        bra rg_e3
rg_e1:  cmp 0,a2
        bne rg_e2
        mov (a1),d3
        mov d3,(44,sp)
        mov 1,a2
rg_e2:
        add d2,d2
        cmp CAP,d2
        ble rg_e3
        mov CAP,d2
rg_e3:  mov d2,d3
        asl 24,d3
        or d3,d2
        mov d2,(a1)
        inc4 a1
        add -1,d0
        bne rg_ex
        mov (16,sp),d0
        add d0,a0
        add -1,d1
        bne rg_ey
        cmp 0,a2
        beq rg_b0
        mov (44,sp),d0
        mov 0x8205,d1
        call PUTV,[],0

; ---- blur ----
rg_b0:  mov 2,d0
        mov d0,(20,sp)
rg_b:   mov (8,sp),d0                   ; rows
        mov (12,sp),d1
        mov 4,d2
        mov (16,sp),d3
        call AXIS,[],0
        mov (12,sp),d0                  ; columns
        mov (8,sp),d1
        mov (16,sp),d2
        mov 4,d3
        call AXIS,[],0
        mov (20,sp),d0
        add -1,d0
        mov d0,(20,sp)
        bne rg_b

; ---- colour of the look: a2 = 0, 1, 2 ----
        mov 0,a2
        mov 40249,d0
        mov 0,a0
        clr d1
        call GETTER,[d2,d3],12
        mov BASET-1,a0
        add d0,a0
        movbu (a0),d1
        cmp 3,d1                        ; Monotone
        beq rg_c
        call QPTR,[],0
        cmp 0,a0
        beq rg_c
        movbu (8,a0),d0
        cmp 2,d0
        bhi rg_c
        mov d0,a2
rg_c:   mov (8,sp),d0
        asl 8,d0
        mov (12,sp),d1
        or d1,d0
        asl 8,d0
        mov a2,d1
        asl 4,d1
        or d1,d0
        mov (32,sp),d1
        or d1,d0
        mov 0x0204,d1
        call PUTB,[],0
        mov a2,d0
        add d0,d0
        mov COL,a0
        add d0,a0
        movbu (a0),d2
        extb d2
        movbu (1,a0),d3
        extb d3

; ---- r and its colours ----
        mov (12,sp),d1
rg_fy:  mov d1,(4,sp)
        mov (8,sp),d1
        mov a3,a1
rg_fx:  mov d1,(28,sp)
        mov (a1),d0
        movbu (a1),d1
        lsr 23,d0
        add d1,d1
        sub d1,d0
        bge rg_f1
        clr d0
rg_f1:  movbu d0,(a1)
        mov d2,d1
        mul d0,d1
        asr 6,d1
        add 128,d1
        movbu d1,(1,a1)
        mov d3,d1
        mul d0,d1
        asr 6,d1
        add 128,d1
        movbu d1,(2,a1)
        clr d1
        movbu d1,(3,a1)
        inc4 a1
        mov (28,sp),d1
        add -1,d1
        bne rg_fx
        mov (16,sp),d0
        add d0,a3
        mov (4,sp),d1
        add -1,d1
        bne rg_fy
        mov 1,d0
        mov d0,(RAN)
RDONE:  mov (36,sp),d2
        add 48,sp
        jmp R_OK
"""

LOW = """
; ---- AXIS: d0 = pixels in a line, d1 = lines, d2 = step in a line, d3 = step to the next line, a3 = first pixel. Same stack as RING ; no call, no multiplication (retf). call [],0 ----
AXIS:   mov d0,(4,sp)
        mov d3,(24,sp)
        mov a3,a0
ax_l:   mov d1,(28,sp)
        mov a0,a1
        mov (4,sp),d0
        movhu (2,a1),d1
ax_f:   movhu (2,a1),d3
        add d3,d1
        lsr 1,d1
        movhu d1,(2,a1)
        add d2,a1
        add -1,d0
        bne ax_f
        mov (4,sp),d0
ax_b:   sub d2,a1
        movhu (2,a1),d3
        add d3,d1
        lsr 1,d1
        movhu d1,(2,a1)
        add -1,d0
        bne ax_b
        mov (24,sp),d3
        add d3,a0
        mov (28,sp),d1
        add -1,d1
        bne ax_l
        retf [],0

; ---- SIZ: size of the small picture, in place of the camera's lookup. d0 = job type, a3 = job, d2 = offset of the photo's record in the buffer table (4,sp) -> a0 = {width, height}. call [],4 ----
SIZ:    call TABS,[],4
        mov (11952,a3),d0
        cmp 255,d0
        bhi sz_x
        mov (8,sp),a1
        add d2,a1
        movhu (14,a1),d0
        movhu (12,a1),d1
        mov SZ+2,a1                     ; wide or square: width 160, height worked out
        cmp d1,d0
        bls sz_1
        mov d0,mdr                      ; tall (3:4): height 160, width worked out
        mov d1,d0
        mov mdr,d1
        add -2,a1
sz_1:   cmp 0,d1                        ; d0 = short side, d1 = long side
        beq sz_x
        mov d1,a0
        mov 160,d1
        mulu d1,d0
        mov a0,d1
        .byte 0xf2,0x74                 ; divu d1,d0 (MDR = 0 from the multiplication)
        add 2,d0
        and 0xfffc,d0
        bne sz_2
        mov 4,d0
sz_2:   mov SZ,a0
        mov 160,d1
        movhu d1,(a0)
        movhu d1,(2,a0)
        movhu d0,(a1)
sz_x:   ret [],4
        .align 4
GTAB:   .half %s
"""

COMB = """
; ---- HALC: combiner 11 or 12 is set up. d0 = its number, a3 = ctx, d3 = 1024 ; frame [d2,d3,a2,a3],20 ----
HALC:   mov d0,d2
        mov (48,a3),d0
        cmp 256,d0
        bcs hc_0
        mov d2,d0
        jmp 0x7dddc59d                  ; stock Soft Focus
hc_0:   call HLEVEL,[d2],8
        mov (RAN),d1                    ; RING has not worked on the blur: add nothing
        cmp 0,d1
        bne hc_1
        clr d0
hc_1:   mov d2,d1
        asl 8,d1
        or d0,d1
        mov d0,a2
        mov d1,d0
        mov 0x0202,d1
        call PUTB,[],0
        mov a2,d0
        add d0,d0
        mov GTAB,a0
        add d0,a0
        movhu (a0),d3
        mov (8,a3),d0
        mov 6056,a2
        add d0,a2
        mov a2,a0
        call CINIT,[d2,d3],8
        mov 0x0eee2001,d0               ; control words as stock's 11 and 12
        mov d0,(4,a2)
        mov 0x002a0000,d0
        mov d0,(64,a2)
        mov d0,(108,a2)
        mov d3,d1                       ; blur: brightness and first colour in one word, second colour
        add d1,d1
        cmp 2047,d1
        ble hc_2
        mov 2047,d1
hc_2:   mov d1,d0
        asl 16,d0
        or d3,d0
        mov 0x04000400,d3               ; picture: 1.0
        mov 1024,a0
        cmp 12,d2
        beq hc_12
        mov d3,(68,a2)
        mov a0,(72,a2)
        mov d0,(112,a2)
        mov d1,(116,a2)
        ret [d2,d3,a2,a3],20
hc_12:  mov d0,(68,a2)
        mov d1,(72,a2)
        mov d3,(112,a2)
        mov a0,(116,a2)
        ret [d2,d3,a2,a3],20
COL:    .byte %s
"""

SEED = """
; ---- FN: after GXJ (Grain Type) in the wrapper of the grain step. a0 = slot, a1 = job. call [d2,d3,a2,a3],16 ----
FN:     add -12,sp
        mov a0,(4,sp)
        mov a1,(8,sp)
        call GXJ,[d2,d3,a2,a3],16
        movbu (BOOST),d0                ; not 0: the grain was enlarged
        cmp 0,d0
        bne fn_x
        mov (8,sp),a2
        mov (11952,a2),d0
        call LEVEL,[d2],8
        cmp 0,d0                        ; Grain Intensity Off
        beq fn_x
        mov CNT,a0
        mov (a0),d0
        inc d0
        mov d0,(a0)
        mov 0x9e3779b1,d1
        mulu d1,d0
        lsr 9,d0
        mov d0,(13452,a2)
        mov 0x0135,d1
        call PUTB,[],0
        mov (4,sp),a0
        mov (88,a0),d0
        mov 0x8135,d1
        call PUTV,[],0
fn_x:   ret [d2,d3,a2,a3],28
"""

GATE = bytes.fromhex("fae0f020")                             # in GA (v27e, v28a): and 0x20f0,d0

REST = """
; ---- RNO: RING has nothing to do. d3 = picture mode word. Must stay the first thing in this block ----
RNO:    mov d3,d0
        mov 0x0205,d1
        call PUTB,[],0
        jmp RDONE
; ---- WID: photos: allocated width = visible width -> SPARE more ----
WID:    movhu (136,sp),d0
        movhu (138,sp),d1
        cmp d0,d1
        bne wi_x
        add SPARE,d1
        movhu d1,(138,sp)
wi_x:   movhu (140,sp),d0
        clr d1
        add 31,d0
        jmp 0x7ddd3685

; ---- REC2: end of the buffer builder, d0 = mask ; the record gets the visible width again ----
REC2:   mov (48,sp),a0
        mov d0,(88,a0)
        movhu (136,sp),d0
        movhu (138,sp),d1
        sub d0,d1
        cmp SPARE,d1
        bne re_x
        movhu d0,(16,a0)
        movhu d0,(20,a0)
re_x:   jmp 0x7ddd3939

; ---- HCE: -> a0 = byte of Halation Colour of the look whose page is open, or 0. Uses d0. call [],0 ----
HCE:    mov (VVM),a0
        cmp VMAG,a0
        bne he_0
        movbu (ENT),d0
        cmp 5,d0
        bcs he_0
        cmp 22,d0
        bhi he_0
        mov (QADR),a0
        cmp QMAG,a0
        bne he_0
        asl 4,d0
        mov QADR+16,a0
        add d0,a0
        retf [],0
he_0:   mov 0,a0
        retf [],0

; ---- the lookups, in front of ATT5, REC5, GET5, SET5, LK2 (same rules as there) ----
ATT6:   cmp ITEM,d0
        bne at_j
        mov ATTR,a0
        retf [],0
at_j:   jmp ATTN
REC6:   cmp ITEM,d0
        bne rc_j
        mov RECV,a0
        retf [],0
rc_j:   jmp RECN
GET6:   cmp ITEM,d0
        beq gt_1
        jmp GETN
gt_1:   call HCE,[],0
        clr d0
        cmp 0,a0
        beq gt_x
        movbu (a0),d0
        cmp 2,d0
        bls gt_x
        clr d0
gt_x:   jmp GET_BACK
SET6:   mov d0,d2
        exthu d2
        cmp ITEM,d2
        beq st_1
        jmp SETN
st_1:   mov d1,d3
        cmp 2,d3
        bhi st_x
        mov (QADR),d0
        cmp QMAG,d0
        beq st_2
        mov 0x0903,d1
        call PUTB,[],0
        call QZ,[],0
st_2:   call HCE,[],0
        cmp 0,a0
        beq st_x
        movbu d3,(a0)
        add 0x40000000,a0
        movbu d3,(a0)
        movbu (ENT),d0
        asl 16,d0
        or FIELD*256,d0
        or d3,d0
        mov 0x0901,d1
        call PUTB,[],0
st_x:   ret [d2,d3],12
LK6:    cmp ITEM,d0
        bne lk_j
        movbu (32,sp),d1
        cmp 2,d1
        bne lk_j
        movbu (ENT),d1
        add -5,d1
        cmp 17,d1
        bhi lk_g
        mov BASET,a0
        add d1,a0
        movbu (a0),d1
        cmp 3,d1                        ; Monotone
        beq lk_g
        movbu (ENT),d1
        mov HAST+28,a0                  ; Halation of this look: one byte per Picture Mode value (entry + 24)
        add d1,a0
        movbu (a0),d1
        cmp 0,d1
        beq lk_g
lk_j:   jmp LKN
lk_g:   mov GRULE,a0
        retf [],0
; ---- STIR: between EXW and FN. a0, a1 = FN's inputs, kept ; d0, d1 free (GXJ sets them itself) ----
STIR:   mov (TMR),d0
        mov (CNT),d1
        sub d0,d1
        mov d1,(CNT)
        jmp FN
"""


def main(src="caves_epl8_v0.2.04c.json", out_name="caves_epl8_v0.2.05c.json", tag="v0.2.05c", objdump=os.environ.get("EPL8_OBJDUMP"), mutate=None, change=None, gate=None):
    G = dict(GAIN=GAIN, COLOURS=COLOURS, LIMIT=LIMIT, CAP=CAP, SPARE=SPARE); G.update(change or {})
    cv = json.load(open(os.path.join(HERE, "dev", "caves", src))); bl, ew = cv["blocks"], cv["extra_writes"]; p0 = BR.V.stock_p0()
    img = bytearray(p0)
    for b in bl.values(): h = bytes.fromhex(b["hex"]); img[b["file_off"]:b["file_off"] + len(h)] = h
    for w in ew: h = bytes.fromhex(w["new"]); img[w["va"] - B:w["va"] - B + len(h)] = h
    rd = lambda a, f, d=img: struct.unpack_from("<" + f, d, a - B); I = lambda x: int(x, 16)
    assert not set(TAGS) & set(cv["dlog"]["tags"])
    for va, n, st in ((0x7dcab5b8, 614, 20), (BR.V.REC0, 130, 60), (0x7dc79ad0, 115, 12), (0x7e40af5c, 479, 12), (0x7dc5eb70, 84, 34)):
        assert not [k for k in range(n) if rd(va + st * k, "H", p0)[0] == ITEM], "item number in use"

    def inblock(va, data, old=None):
        n, b = next((n, b) for n, b in bl.items() if b["file_off"] <= va - B < b["file_off"] + len(b["hex"]) // 2); h = bytearray.fromhex(b["hex"]); o = va - B - b["file_off"]
        assert o + len(data) <= len(h) and (old is None or h[o:o + len(old)] == old), (n, hex(va), h[o:o + len(data)].hex())
        h[o:o + len(data)] = data; b["hex"] = h.hex()
    def write(va, data, what, old):
        old = bytes.fromhex(old) if isinstance(old, str) else old; assert p0[va - B:va - B + len(old)] == old and len(old) == len(data), (hex(va), p0[va - B:va - B + len(old)].hex())
        assert not [x for x in ew if x["va"] < va + len(data) and va < x["va"] + len(x["new"]) // 2], hex(va)
        ew.append({"va": va, "old": old.hex(), "new": bytes(data).hex(), "what": "%s %s" % (tag, what)})
    jump = lambda s, t, n=5: (b"\xdc" + struct.pack("<i", t - s)).ljust(n, b"\xcb")
    def before(va):                                          # the jump that is there now, and where it goes
        w = next(x for x in ew if x["va"] == va); h = bytes.fromhex(w["new"]); assert h[0] == 0xdc; return w, va + struct.unpack_from("<i", h, 1)[0]

    # ---- the page: its tables, their places ----
    sp = next(x for x in cv["look_pages"]["sub_pages"] if x["rec"] == 0xa2); assert sp["ctrl"] == 0x62 and sp["n"] == 3
    rows = sp["rows"]; assert [rd(rows + 36 * k, "I")[0] for k in range(3)] == [0x2e1, 0x2e3, 0x2e2]
    find = lambda pat: list(_all(img, pat))
    ct = find(struct.pack("<3I", 0x62, 3, 0x62)); assert len(ct) == 1; ct = ct[0] + B; pops, n = rd(ct + 12, "2I"); assert n == 3 and [rd(pops + 12 * k, "I2H")[1] for k in range(3)] == [0x2e1, 0x2e3, 0x2e2]
    ls = [i + B for i in find(struct.pack("<I", 0x62)) if rd(i + B + 8, "I")[0] == 3 and rd(i + B + 4, "I")[0] in range(B, B + len(img) - 6) and rd(rd(i + B + 4, "I")[0], "3H") == (0x2e1, 0x2e3, 0x2e2)]
    assert len(ls) == 1; ls = ls[0]; items = rd(ls + 4, "I")[0]
    ps = bl["PS2"]; lo, hi = B + ps["file_off"], B + ps["file_off"] + len(ps["hex"]) // 2; assert all(lo <= a < hi for a in (rows, pops, items))
    for a, k in ((rows, 108), (pops, 36), (items, 6)):       # nothing but this page uses them
        for va in range(a, a + k):
            for x in (va, va ^ 0x20000000): assert [i + B for i in find(struct.pack("<I", x)) if i + B not in (ct + 12, ls + 4)] == [], (hex(va), "in use")
    tl = cv["tone_group"]["labels"]; txt = lambda a: bytes(img[a - B:img.index(b"\0", a - B)]).decode()
    red = next(t for t in (rd(I(tl["VT"]) + 12 * k + 8, "I")[0] for k in range(9)) if txt(t) == "Red")
    P = bytearray(); at = {}
    def put(name, b): at[name] = rows + len(P); P.extend(b)
    put("POPS", bytes(img[pops - B:pops - B + 36]) + struct.pack("<I2HI", 0, ITEM, 0, 0)); at["LISTV"] = rows + len(P); P.extend(bytes(36))
    put("TITLE", LABEL.encode() + b"\0"); put("Warm", b"Warm\0"); at["Red"], at["Neutral"] = red, pops; assert len(P) <= 108
    P[at["LISTV"] - rows:at["LISTV"] - rows + 36] = b"".join(struct.pack("<3I", k, 5, at[c[0]]) for k, c in enumerate(COLOURS))
    row = struct.pack("<I2HI2I2I2I", ITEM, 5, 0, at["TITLE"], at["LISTV"], 3, 0, 0x7e64c820, at["LISTV"], 3); assert rd(rows + 108 - 36 + 20, "2I") == (0, 0x7e64c820) and len(row) == 36
    D = bytes(img[rows - B:rows - B + 108]) + row; at["ITEMS"] = DATA + len(D); D += struct.pack("<4H", 0x2e1, 0x2e3, 0x2e2, ITEM); at["ATTR"] = DATA + len(D)
    D += struct.pack("<2H2I2H4B", ITEM, 128, I(tl["ALLOW"]) + 10, 0, 6, 2, 0, 4, 0, 0); assert DATA + len(D) <= DATA_END and rd(I(tl["ALLOW"]) + 10, "3h") == (0, 1, 2)
    inblock(rows, bytes(P).ljust(108, b"\0")); inblock(pops, b"Neutral\0".ljust(36, b"\0")); inblock(items, bytes(6))
    inblock(ct + 12, struct.pack("<2I", at["POPS"], 4)); inblock(ls + 4, struct.pack("<2I", at["ITEMS"], 4)); sp["rows"], sp["n"] = DATA, 4
    write(DATA, D, "page Grain & Halation Settings: rows, cursor list, item 919", p0[DATA - B:DATA - B + len(D)])

    # ---- code ----
    pl, dl = cv["per_look"], cv["dlog"]["labels"]; fg = cv["film_grain"]["labels"]; hooks = {k: before(va) for k, va in (("ATTN", 0x7dbeb628), ("RECN", 0x7dbe345d), ("GETN", 0x7dc0bd56), ("SETN", 0x7dc0bda8), ("LKN", 0x7dbe4e18))}
    assert S2.STORES[1][0] - S2.STORES[0][0] == 0x40
    sym = dict(PUTB=I(dl["PUTB"]), PUTV=I(dl["PUTV"]), HLEVEL=I(fg["HLEVEL"]), LEVEL=I(fg["LEVEL"]), GXJ=I(fg["GXJ"]), GETTER=0x7d9c6c18, CINIT=0x7dddc26f, TABS=0x7ddb4935, BASET=I(pl["strengths"]["labels"]["BASET"]),
               QPTR=I(tl["QPTR"]), QZ=I(tl["QZ"]), QADR=I(cv["tone_group"]["store"]), QMAG=I(cv["tone_group"]["magic"]), VVM=0xbda614b0, VMAG=0x4d495456, ENT=0xbda614bc, RECV=I(tl["RECV"]), GRULE=I(tl["GRULE"]), GET_BACK=0x7dc0bd5b,
               RAN=RAN, SZ=SZ, LIMIT=G["LIMIT"], CAP=G["CAP"], SPARE=G["SPARE"], ITEM=ITEM, CNT=0xbda61384, TMR=0x98900074, BOOST=0xbda61380, HAST=S2.STORES[1][0], ATTR=at["ATTR"], R_OK=0x7ddc7633, R_FAIL=0x7ddc762f, **{k: v[1] for k, v in hooks.items()})
    src_ = {"RING": RING, "LOW": LOW % ",".join(map(str, G["GAIN"])), "COMB": COMB % ",".join(str(v & 255) for c in G["COLOURS"] for v in c[1:]), "SEED": SEED, "REST": REST.replace("FIELD*256", str(FIELD * 256))}
    for x, y in (mutate or {}).items():
        k = [k for k in src_ if x in src_[k]]; assert len(k) == 1 and src_[k[0]].count(x) == 1, (k, x); src_[k[0]] = src_[k[0]].replace(x, y)
    low = TextAsm(H0, sym, tight=True).text(src_["LOW"]); c_low = low.done(); assert len(c_low) <= HALC - H0, len(c_low)
    for k in ("AXIS", "SIZ", "GTAB"): sym[k] = low.addr(k)
    comb = TextAsm(HALC, sym, tight=True).text(src_["COMB"]); c_comb = comb.done(); assert len(c_comb) <= H1 - HALC, len(c_comb); sym["COL"] = comb.addr("COL")
    sym["RNO"] = B + GO; ring = TextAsm(B + RO, sym, tight=True).text(src_["RING"]); c_ring = ring.done(); assert len(c_ring) <= RO_END - RO, ('RING', len(c_ring), len(c_low), len(c_comb))
    del sym["RNO"]; sym["RDONE"] = ring.addr("RDONE")
    sym["FN"] = B + FO; rest = TextAsm(B + GO, sym, tight=True).text(src_["REST"]); c_rest = rest.done(); assert rest.addr("RNO") == B + GO and len(c_rest) <= GO_END - GO, len(c_rest)
    del sym["FN"]; seed = TextAsm(B + FO, sym, tight=True).text(src_["SEED"]); c_seed = seed.done(); assert seed.addr("FN") == B + FO and len(c_seed) <= FO_END - FO, len(c_seed)
    if objdump:
        t = TextAsm(H0, {k: v for k, v in sym.items() if k not in ("AXIS", "SIZ", "GTAB", "COL")}, tight=True).text(src_["LOW"].replace(".byte 0xf2,0x74", "nop\nnop").split("GTAB:")[0]); t.done()
        u = TextAsm(HALC, {k: v for k, v in sym.items() if k != "COL"}, tight=True).text(src_["COMB"].split("COL:")[0]); u.done()
        print("round trip: %d instructions" % sum(roundtrip(a, objdump) for a in (t, u, ring, rest, seed)))
    lab = {k: a.addr(k) for a in (low, comb, ring, rest, seed) for k in a.allab if k.isupper() or k[:-1].isupper()}
    old = bytes(img[H0 - B:H1 - B]); assert rd(H0, "2I") == (0x04000400, 0x400) and rd(HALC, "B")[0] == 0x82
    inblock(H0, c_low.ljust(HALC - H0, b"\xff") + c_comb.ljust(H1 - HALC, b"\xff"))
    for n, o, e, c in (("RING", RO, RO_END, c_ring), ("GHX", GO, GO_END, c_rest), ("GHSEED", FO, FO_END, c_seed)):
        assert set(p0[o:e]) == {0xff} and n not in bl and not [k for k, b in bl.items() if b["file_off"] < e and o < b["file_off"] + len(b["hex"]) // 2]; bl[n] = {"file_off": o, "hex": c.hex()}

    # ---- HALC's old log piece in DLOGR: its only way in was the jump inside the old HALC ----
    a, e = 0x7d9ae166, 0x7d9ae19b; assert img[e - 5 - B] == 0xdc and e - 5 + rd(e - 4, "i")[0] == HALC + 0x20
    new = bytearray(img); new[H0 - B:H1 - B] = b"\xff" * (H1 - H0); new[a - B:e - B] = b"\xff" * (e - a)
    for i in range(len(new) - 5):
        if new[i] in (0xdc, 0xdd): assert not a <= B + i + struct.unpack_from("<i", new, i + 1)[0] < e, hex(B + i)
    for x in range(a, e): assert not list(_all(new, struct.pack("<I", x))), hex(x)
    inblock(a, b"\xff" * (e - a))

    # ---- hooks ----
    write(0x7ddc762a, jump(0x7ddc762a, lab["RING"]), "halation: small picture ready -> RING", "1ca000c806")
    write(0x7ddc75b1, b"\xdd" + struct.pack("<i", lab["SIZ"] - 0x7ddc75b1) + b"\0\4", "halation: size of the small picture (SIZ)", "dd84d3feff0004")
    write(0x7ddd367f, jump(0x7ddd367f, lab["WID"], 6), "Fine grain: spare columns for photos (WID)", "f8bc8c04281f")
    write(0x7ddd3934, jump(0x7ddd3934, lab["REC2"]), "Fine grain: record of the noise buffer (REC2)", "5c30f81058")
    ga = I(fg["GA"]); k = bytes(img[ga - B:ga - B + 122]).index(GATE)                  # video is turned away in GA itself since v0.2.09
    if gate: inblock(ga + k, bytes.fromhex(gate))                                   # the test of broken builds
    ex = I(fg["EXW"]); g = bytes(img[ex - B:ex - B + 0x64]); call = [i for i in range(len(g) - 7) if g[i] == 0xdd and ex + i + struct.unpack_from("<i", g, i + 1)[0] == sym["GXJ"]]; assert len(call) == 1 and g[call[0] + 5:call[0] + 7] == b"\xf0\x10"
    inblock(ex + call[0], b"\xdd" + struct.pack("<i", lab["STIR"] - ex - call[0]))
    for k, l in (("ATTN", "ATT6"), ("RECN", "REC6"), ("GETN", "GET6"), ("SETN", "SET6"), ("LKN", "LK6")):
        w = hooks[k][0]; w["new"] = (jump(w["va"], lab[l]) + bytes.fromhex(w["new"])[5:]).hex(); w["what"] += "; %s: -> %s (item 919) first" % (tag, l)

    cv["dlog"]["tags"].update(TAGS)
    cv["ring"] = {"doc": "137", "item": ITEM, "store": "PL8Q entry byte 8", "gain": list(G["GAIN"]), "colours": [list(c) for c in G["COLOURS"]], "limit": G["LIMIT"], "cap": G["CAP"], "ram": {"RAN": hex(RAN), "SZ": hex(SZ)},
                  "labels": {k: hex(v) for k, v in sorted(lab.items())}, "data": {k: hex(v) for k, v in at.items()}}
    cv["edits"] = ["%s: Halation with a real glow round lights, Halation Colour (item 919), Fine grain from a new place in every photo (doc 137)" % tag] + cv["edits"]
    json.dump(cv, open(os.path.join(HERE, "dev", "caves", out_name), "w"), indent=1)
    print("%s: RING %d of %d, GHX %d of %d, GHSEED %d of %d, LOW %d of %d, HALC %d of %d bytes" % (out_name, len(c_ring), RO_END - RO, len(c_rest), GO_END - GO, len(c_seed), FO_END - FO, len(c_low), HALC - H0, len(c_comb), H1 - HALC))


def _all(d, pat):
    i = d.find(pat)
    while i >= 0: yield i; i = d.find(pat, i + 1)


if __name__ == "__main__":
    main()
