#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
# Copyright (C) 2026 ClockworkIdiot
"""gen_caves_v0_2_04.py - writes caves_epl8_v0.2.04c.json = v0.2.03h + the look's settings on the Super Control Panel (project doc 136). Block SCP and data, both inside block DLOGSCR.

The lower right part of the panel (user, 30 Dec 2026):
        G&H   | H&S             Grain & Halation Settings | Highlight & Shadow Settings, the pages of the look that is set ; MENU goes back to the panel
        H/S/L | Channel Swap    H/S/L Wheel over live view | a tray with the six values, like that of the drive mode
        Button Function         stock, at half its height
Colour Space and Face Priority leave the panel (they stay in the Custom Menu, G and A). A green dot in a cell: the look has something set there, by the rule of the On / Off in its menu.

**To put something else in a place, change CELLS** (one line per place). A place holds either a stock cell of the camera (its item, its own pictures) or one of our own:
an item number of ours, a picture with a short name, a caption and what OK does (WHAT). Cells 34 and 35 are new, the others are the camera's own numbers.

How the panel works: a grid (cell table 0x7e61305c: item and the six neighbours of every cell, cursor = cell number), a viewer that turns values into numbers (screen part 51) and a panel of
159 elements that draws them. The first number of screen part 51 is the caption (a text number), so each own cell has a caption that no other cell has: the panel and the touch code know from it that the cursor is there.
Dimmed (OK does nothing): all four on stock modes, art filters and Custom ; H/S/L and Channel Swap on looks on the Monotone base.
Log 0x0Bxx, see TAGS. Usage: normally through build_caves.py
"""
import hashlib, json, os, struct, sys
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, os.path.join(HERE, "tools"))
from mn103asm import TextAsm, roundtrip
import gen_caves_v35a as S2
import gen_caves_v35t_bootreset as BR
import gen_caves_v43a as W
V = S2.V
B = 0x7d971020
OFF, LIMIT = 0xe8708, 0xe8bd0                                # code: the old table of the explanation pages (moved by v0.2.03h), the end of block DLOGSCR
DOFF, DLIMIT = 0xe74d0, 0xe7800                              # data: what is left of the old screen table in the same block
PEND, SEEN = 0xbda6153c, 0xbda61540                          # gap RAM: our page is asked for / open (magic << 8 | record) ; last thing logged by the drawing
ASKED, OPENED = 0x534341, 0x53434f                           # "SCA", "SCO"

# what OK does: {looks on a colour base, looks on the Monotone base}: 0 = nothing (dimmed), 1 = H/S/L Wheel, 2 = tray of Channel Swap, else the number of a menu page (kind-0xE record)
WHAT = {"grain": (0xa2, 0xa2), "tone": (0xa0, 0xa1), "wheel": (1, 0), "swap": (2, 0)}
CAPTIONS = {"grain": (2363, "Grain & Halation Settings"), "tone": (2364, "Highlight & Shadow Settings"), "wheel": (2531, None), "swap": (2365, "Channel Swap")}      # text numbers: help for a lever this camera does not have ; 2531 is ours already
LEFT, RIGHT, ROW1, ROW2 = 390, 510, 231, 277                 # places on the panel (640 x 480) ; the touch screen counts 40 more to the right
# dot: the element that shows the green dot ; on: another picture with the dot in it (element 61 has room for five, and there are only three elements to spare)
# picture: the name, or for the wheel a drawing (PICTURES) ; dim: another picture while the cell cannot be used (only element 62 has room for two)
PICTURES = {0x3ee: "wheel", 0xd3a: "wheel, grey", 0x8d2: "swap", 0x8d0: "swap, dot"}
CELLS = [   # cell, place, up, down, left, right, dial next, dial previous ; then a stock item or our own cell
    dict(cell=19, at=(LEFT, ROW1),  go=(16, 35, 9, 34, 34, 17),  item=916, do="grain", name="G&H",   element=33, picture=0x8d4, dot=34),
    dict(cell=34, at=(RIGHT, ROW1), go=(17, 18, 19, 1, 35, 19),  item=918, do="tone",  name="H&S",   element=32, picture=0x8d3, dot=35),
    dict(cell=35, at=(LEFT, ROW2),  go=(19, 20, 8, 18, 18, 34),  item=917, do="wheel", name="H/S/L", element=62, picture=0x3ee, dim=0xd3a, dot=36),
    dict(cell=18, at=(RIGHT, ROW2), go=(34, 20, 35, 2, 20, 35),  item=920, do="swap",  name="Swap",  element=61, picture=0x8d2, on=0x8d0),
]
BUTTONS = dict(cell=20, at=(LEFT, 323), go=(35, 13, 12, 3, 21, 18), item=0x1b6)                                                 # Button Function, 240 x 46
NEIGHBOURS = {16: {"down": 19}, 17: {"down": 34, "next": 19}, 2: {"left": 18}, 8: {"right": 35}, 21: {"prev": 20}}              # stock cells that lead here
SKIP_UP = {(13, 14): 19, (19, 16): 13, (34, 17): 13}         # {from, to a cell that cannot be chosen: go there instead}: Sharpness to Gradation with an art filter
SKIP_DIAL = {(13, 14): 19, (19, 17): 13}
FRAME = 31                                                   # one selection frame for cells 14-19, 34 and 35. The frames 34 to 36 are no longer needed: they show the dots
DOT, DOT_AT = 0x8d1, (0, 6, 120, 10)                         # picture of the dot, as wide as a cell ; its place in the cell
COLUMN = {LEFT: 14, RIGHT: 35}; ROW = {139: 22, 185: 25, ROW1: 14, ROW2: 24}      # elements that stand in each column and row: 14 = the background, 22 to 25 = frames of the camera's own cells, 35 = a dot
KINDS = {"grain": 0, "tone": 1, "wheel": 2, "swap": 3}       # what CHG looks at
SWAPS = ("OFF", "R-G", "G-B", "R-B", "GBR", "BRG"); SWAP = 907      # names in the tray, by value ; the setting's item number (the cell has its own: 907 counts as blocked until a look's values are loaded)
RECTS = 2                                                    # every element has its rectangle twice: which one is used depends on the display (the LCD takes the second), and the camera then adds the panel's place (LCD: 40, 0)
UPPER = {14: (LEFT, 139), 15: (RIGHT, 139), 16: (LEFT, 185), 17: (RIGHT, 185)}
SLOTS = {17: 14, 18: 15, 19: 16, 20: 16, 21: 17, 22: 17}             # value slots of the panel -> cell (23 and 24 = cells 18 and 19 are ours)

CELLT, SKIPT, DIALT, LASTT, TOUCHT, CAPT, FRAMES, ELEMENTS = 0x7e61305c, 0x7e613238, 0x7e613286, 0x7e613050, 0x7e6862a4, 0x7e62f320, 0x7e596c10, 0x7db237a8
PALETTES = 1615463176 + 0x1d685ac0                          # start values of the list of palettes {number of colours, colours}
KIND18, TREC, TNO = 0x7e621d10, TOUCHT + 3 * 72, 0x7f      # screens of state 7 (row 96) ; our tray record {number, pictures, chosen, count, .., captions, count} ; its number, which no stock record has
SHOWPIC, SHOWTEXT = 0x7e633dac, 0x7e629b7c                  # what the camera uses for picture and text rows
EVENTS, HANDLERS = 0x7e63f314, 0x7e63f728                    # application 4: {event, row} x 72 ; row x 18 states -> number of the routine (1 = none) ; state 9 (column 8) = the small menu
TAGS = {
    "0x0b01": "control panel, OK on an own cell (0x8b01 follows when its page opened): item << 16 | Picture Mode value << 8 | page (1 = H/S/L Wheel, 2 = tray of Channel Swap)",
    "0x0b02": "control panel, OK on an own cell that is dimmed, or H/S/L while Picture Mode cannot be set: item << 16 | Picture Mode value << 8",
    "0x0b03": "control panel, our page closed with MENU or Left, back to the panel: page << 16 | key",
    "0x8b01": "control panel, page made: page number (54 = stock Button Function)",
    "0x8b03": "control panel drawn, cursor or picture mode changed: caption << 16 | Picture Mode value << 8 | own cells that can be used (bit 0 = G&H, H&S, H/S/L, Channel Swap) | those with something set (bit 4 up)",
}

CODE = """
; ---- ROW: d0 = item -> a0 = its line in OWN, or 0. call [d2],8 ----
ROW:    mov OWN,a0
        mov NOWN,d2
ro_l:   movhu (a0),d1
        cmp d0,d1
        beq ro_x
        add 16,a0
        add -1,d2
        bne ro_l
        mov 0,a0
ro_x:   ret [d2],8

; ---- WHICH: d0 = Picture Mode value, a0 = line of OWN -> d0 = 0 dimmed, 1 wheel, 2 tray, else page number. call [],4 ----
WHICH:  add -29,d0
        cmp 17,d0
        bhi wh_0
        mov BASET,a1
        add d0,a1
        movbu (a1),d0
        cmp 4,d0                        ; 0xff: no look in this slot
        bhi wh_0
        cmp 3,d0                        ; Monotone
        beq wh_m
        movbu (8,a0),d0
        ret [],4
wh_m:   movbu (9,a0),d0
        ret [],4
wh_0:   clr d0
        ret [],4

; ---- HOK: OK on the panel. d0 = item ; d2 = d3 = 0 = stay. Next state = d3 << 8 | d2 ----
HOK:    clr d1
        mov d1,(PEND)
        cmp 438,d0
        bne ho_1
        jmp 0x7e34ac54                  ; Button Function: stock
ho_1:   mov d0,d2
        call ROW,[d2],8
        cmp 0,a0
        bne ho_2
        clr d2
        jmp 0x7e34acaa                  ; every other cell: stock (strip)
ho_2:   mov d2,d0
        call OPEN,[d2,d3,a2,a3],24
        clr d2
        cmp 0,d0
        beq ho_x
        cmp 9,d0
        bne ho_w
        jmp 0x7e34ac54                  ; a menu page: stock's own check as for Button Function (d2 = d3 = 0): none while Live Composite is ready
ho_w:   mov d0,d2
        mov 4,d3
ho_x:   jmp 0x7e34acae

; ---- OPEN: d0 = item, a0 = its line -> d0 = next state: 0 stay, 7 wheel or tray, 9 menu page. call [d2,d3,a2,a3],24 ----
OPEN:   mov d0,d3
        asl 16,d3
        mov a0,a2
        mov 111,d0
        call GET,[d2,d3,a2,a3],20
        extbu d0
        mov d0,d2                       ; Picture Mode value
        asl 8,d0
        or d0,d3
        mov d2,d0
        mov a2,a0
        call WHICH,[],4
        mov d0,a3
        cmp 0,d0
        beq op_no
        cmp 2,d0
        bhi op_pg
        call RULES,[],4                 ; can Picture Mode be set now ? as on the other ways to the wheel
        mov (a0),a1
        mov 111,d0
        mov (a1),a1
        calls (a1)
        cmp 1,d0
        bne op_no
        cmp 2,a3
        beq op_sw
        mov d2,d0
        call WASK,[],4                  ; notes the slot for the wheel's start (HC)
        cmp 0,d0
        beq op_no
        mov 662,d0
        movhu d0,(0x604a2408)           ; item of the next screen: HC makes it the wheel
        mov 7,d2
        bra op_lg
op_sw:  mov d2,d0                       ; Channel Swap: the look's values, then the camera's own tray for item 907
        call LOADV,[d2,d3,a2,a3],20
        mov SWAP,d0
        movhu d0,(0x604a2408)
        mov 7,d2
        bra op_lg
op_pg:  or ASKED0,d0
        mov d0,(PEND)
        mov d2,d0
        call LOADV,[d2,d3,a2,a3],20     ; tone rows
        clr d1                          ; Grain Type, as VIEWH2 does
        mov (PLT),d0
        cmp PLTM,d0
        bne op_gt
        mov PLT+4,a0
        add d2,a0
        movbu (a0),d1
        cmp 3,d1
        bls op_gt
        clr d1
op_gt:  mov 0x2e3,d0
        call GUISET,[d2,d3],16
        mov d2,d0
        call VLOAD,[d2,d3,a2,a3],20     ; Grain Intensity, Halation ; notes the look for saving
        mov 9,d2
op_lg:  mov a3,d0
        or d3,d0
        mov 0x0b01,d1
        call PUTB,[],0
        mov d2,d0
        ret [d2,d3,a2,a3],24
op_no:  mov d3,d0
        mov 0x0b02,d1
        call PUTB,[],0
        clr d0
        ret [d2,d3,a2,a3],24

; ---- HPG: the page a new small menu starts with. a0 = its entry ----
HPG:    mov (PEND),d0
        mov d0,d1
        lsr 8,d1
        cmp ASKED,d1
        mov 0,d1
        bne hp_s
        extbu d0
        mov d0,d1
        or OPENED0,d1
        bra hp_w
hp_s:   mov 54,d0                       ; stock: Button Function
hp_w:   mov d1,(PEND)
        movhu d0,(12,a0)
        mov 0x8b01,d1
        call PUTV,[],0
        jmp 0x7e3642d0

; ---- HBK: the small menu is closed. d3 = key ----
HBK:    mov (PEND),d0
        mov d0,d1
        lsr 8,d1
        cmp OPENED,d1
        bne hb_s
        mov 0x900e,d1                   ; MENU
        cmp d1,d3
        beq hb_o
        mov 0x9008,d1                   ; Left
        cmp d1,d3
        bne hb_s
hb_o:   clr d1
        mov d1,(PEND)
        extbu d0
        asl 16,d0
        or d3,d0
        mov 0x0b03,d1
        call PUTB,[],0
        mov 4,d2                        ; as stock's INFO: back to the panel
        mov 3,a2
        jmp 0x7e34cfb2
hb_s:   mov 1,d2                        ; stock
        mov 4,a2
        mov 14,d0
        mov 3,d1
        jmp 0x7e34cfab

; ---- HLIST: the grid's live list gets cells 34 and 35 (stock: a count that nothing reads) ----
HLIST:  mov LIST34,d0
        mov d0,(144,a2)
        mov a2,a0
        ret [],0

; ---- HTAP: a touch on cell a2 - 1. d2 = its place in the camera's list, 34 = not found ----
HTAP:   mov (16,sp),d0
        add 56,d0
        mov d0,(20,sp)
        mov d0,a0
        mov (a0),d0                     ; 0 = panel, 1 = flash remote control
        cmp 0,d0
        bne ht_s
        mov a2,d0
        add -35,d0
        cmp 1,d0
        bhi ht_s
        add 34,d0
        mov d0,d2
        mov d0,a3
        jmp 0x7e303e45
ht_s:   jmp 0x7e303e22                  ; a0 is set, d0 is read again there

; ---- HSEL: is the touched cell the chosen one ? a2 = screen part 51 ----
HSEL:   movhu (48,sp),d0
        cmp 255,d0
        bls hs_s
        movhu (a2),d1                   ; an own cell: its caption is on the screen
        cmp d0,d1
        beq hs_y
        jmp 0x7e39767e
hs_y:   jmp 0x7e39767c
hs_s:   asl 4,d0
        add d0,a2
        jmp 0x7e397675

; ---- HCAP: captions of cells with one text ----
HCAP:   mov CAPS,a1
        mov NCAPS,d1
        jmp 0x7e3283b5

; ---- DRAW: in place of the panel's routine for cells 18 to 20. a0 = panel ; frame [d2,a2,a3],36 ----
DRAW:   mov a0,d2
        call DSTK,[d2,a2,a3],36
        mov d2,a0
        call OURS,[d2,d3,a2,a3],56
        ret [d2,a2,a3],36
DSTK:   mov a0,d2                       ; the nine bytes that the jump to DRAW replaced
        mov 61,d0
        call ELEM,[],0
        jmp 0x7e2db93f

; ---- CHG: d0 = look slot 1 to 18, d1 = kind -> d0 = 1: the look has something set there (as the rows' On / Off), read from what is saved. call [],4 ----
CHG:    cmp 1,d1
        beq ch_t
        bhi ch_2
        mov GRS,a0                      ; Grain Intensity, Halation: one byte per Picture Mode value
        mov (a0),d1
        cmp GRM,d1
        bne ch_0
        mov (64,a0),d1
        cmp HAM,d1
        bne ch_0
        add d0,a0
        movbu (32,a0),d0
        movbu (96,a0),d1
        or d1,d0
        bra ch_e
ch_2:   cmp 2,d1
        beq ch_w
ch_t:   mov d1,a1                       ; tints, Blacks, Whites, Base Curve (a level alone does nothing) ; Channel Swap
        call QPTR,[],0
        cmp 0,a0
        beq ch_0
        mov (4,a0),d0
        cmp 3,a1
        beq ch_s
        and 0x00ffffff,d0
        mov (a0),d1
        and 0x00ff00ff,d1
        or d1,d0
        bra ch_e
ch_s:   lsr 24,d0
        bra ch_e
ch_w:   call HPTR,[],0
        cmp 0,a0
        beq ch_0
        mov 9,d1
ch_l:   mov (a0),d0
        cmp 0,d0
        bne ch_1
        inc4 a0
        add -1,d1
        bne ch_l
ch_e:   cmp 0,d0
        beq ch_0
ch_1:   mov 1,d0
        ret [],4
ch_0:   clr d0
        ret [],4

; ---- SCAP: the tray of Channel Swap has a record of its own (pictures, caption): in front of a call in the tray's drawing. a3 = viewer ----
SCAP:   mov a3,a0
        movhu (8,a0),d0                 ; number of the tray
        cmp TNO,d0
        bne sc_x
        mov TREC,d0
        mov d0,(7096,a0)
sc_x:   call 0x7e323cdc,[d2,d3,a2,a3],16
        jmp 0x7e32319f

; OURS: a0 = panel. (4,sp) usable cells, + 16 x those with something set, (8,sp) bit, (12,sp) cell with the frame, (16,sp) rectangle of the frame, (24,sp) picture mode, (28,sp) something set
OURS:   mov a0,a3
        mov 111,d0
        call GET,[d2,d3,a2,a3],20
        extbu d0
        mov d0,(24,sp)
        clr d0
        mov d0,(4,sp)
        mov 1,d0
        mov d0,(8,sp)
        mov 0,a0
        mov a0,(12,sp)
        movhu (1444,a3),d3              ; caption on the screen
        mov OWN,a2
ou_l:   mov (24,sp),d0
        mov a2,a0
        call WHICH,[],4
        mov 3,d2                        ; dimmed
        cmp 0,d0
        beq ou_1
        mov (24,sp),d0
        add -28,d0
        movbu (13,a2),d1
        call CHG,[],4
        mov 1,d2                        ; normal
        mov (8,sp),d1
        cmp 0,d0
        beq ou_0
        mov d1,a0
        asl 4,d1
        add a0,d1
ou_0:   mov (4,sp),a0
        add d1,a0
        mov a0,(4,sp)
ou_1:   mov d0,(28,sp)
        movbu (12,a2),d0                ; the dot: an element of its own ..
        cmp 0,d0
        beq ou_4
        mov a3,a0
        call ELEM,[],0
        mov (28,sp),d0
        call SHOW,[d2,d3,a2],16
ou_4:   movbu (11,a2),d1                ; .. or the second picture of the cell ; the wheel's second picture: grey, while the cell cannot be used
        cmp 0,d1
        beq ou_3
        mov d1,(32,sp)
        movbu (10,a2),d0
        mov a3,a0
        call ELEM,[],0
        mov (28,sp),d0
        mov (32,sp),d1
        cmp 2,d1
        beq ou_5
        clr d0
        cmp 3,d2
        bne ou_5
        mov 1,d0
ou_5:   call PICNO,[d2,a2],12
ou_3:   mov (8,sp),d0
        add d0,d0
        mov d0,(8,sp)
        movhu (2,a2),d0
        cmp d0,d3
        bne ou_2
        mov 2,d2                        ; the cursor is here
        mov a2,a0
        inc4 a0
        mov a0,(12,sp)
ou_2:   movbu (10,a2),d0
        mov a3,a0
        call ELEM,[],0
        mov a0,a1
        mov a3,a0
        mov d2,d0
        call LOOKS,[d2,a2,a3],16        ; shows the element in the colours of this state
        add 16,a2
        cmp OWNEND,a2
        bne ou_l

        mov (12,sp),a0                  ; the frame: on an own cell, or on the stock cell that is marked as chosen
        cmp 0,a0
        bne ou_f
        mov SLOTT,a2
ou_c:   movhu (a2),d0
        mov a3,a0
        add d0,a0
        movbu (a0),d0
        cmp 2,d0
        beq ou_g
        add 6,a2
        cmp SLOTEND,a2
        bne ou_c
        bra ou_v
ou_g:   mov a2,a0
        add 2,a0
ou_f:   movhu (a0),d2                   ; elements that stand in this column / this row: where the camera has put them is right on every screen
        movhu (2,a0),d3
        mov a3,a0
        mov d2,d0
        call ELEM,[],0
        mov sp,a1
        add 16,a1
        mov (a0),a2
        mov (52,a2),a2                  ; its rectangle on the screen
        calls (a2)
        movhu (16,sp),d2
        mov a3,a0
        mov d3,d0
        call ELEM,[],0
        mov sp,a1
        add 16,a1
        mov (a0),a2
        mov (52,a2),a2
        calls (a2)
        movhu (18,sp),d3
        movhu d2,(16,sp)
        movhu d3,(18,sp)
        add 119,d2
        add 45,d3
        movhu d2,(20,sp)
        movhu d3,(22,sp)
        mov FRAME,d0
        mov a3,a0
        call ELEM,[],0
        mov a0,a2
        mov sp,a1
        add 16,a1
        call MOVE,[d2,a2,a3],48
        mov a2,a0
        mov 1,d0
        call SHOW,[d2,d3,a2],16
ou_v:   movhu (1444,a3),d0
        asl 8,d0
        mov (24,sp),d1
        or d1,d0
        asl 8,d0
        mov (4,sp),d1
        or d1,d0
        mov (SEEN),d1
        cmp d0,d1
        beq ou_x
        mov d0,(SEEN)
        mov 0x8b03,d1
        call PUTV,[],0
ou_x:   ret [d2,d3,a2,a3],56
"""


def label_sha(p1, i):
    """SHA-256 of a stock picture's stream: the builder checks the user's own file with it"""
    sys.path.insert(0, os.path.join(HERE, "lib")); import epl8_plumbing as PL
    h = PL._img_header(p1, i); return hashlib.sha256(p1[h["df"]:h["df"] + h["size"]]).hexdigest()


def tray_pictures():
    """twelve pictures: value 0 small, value 0 chosen, value 1 small .. ; four in slots of their own, the others in what is left of the old frame picture 0x3ee, under numbers that lost their picture to the look and Silent icons"""
    own = {("OFF", 0): 609, ("OFF", 1): 607, ("R-G", 0): 0x8ce}; free = [2920, 2922, 2924, 2925, 3378, 3379, 2929, 2930, 3381]; out = []
    for t in SWAPS:
        for k in (0, 1): i = own.get((t, k)); out.append({"text": t, "chosen": k, "picture": i or free.pop(0), "own": bool(i)})
    return out


def main(src="caves_epl8_v0.2.03h.json", out_name="caves_epl8_v0.2.04c.json", tag="v0.2.04c", objdump=os.environ.get("EPL8_OBJDUMP"), mutate=None, change=None):
    cv = json.load(open(os.path.join(HERE, "dev", "caves", src))); bl, dl, ew = cv["blocks"], cv["dlog"], cv["extra_writes"]
    p0 = BR.V.stock_p0(); at = lambda a, n: p0[a - B:a - B + n]; ro = lambda a, f: struct.unpack_from("<" + f, p0, a - B)
    sys.path.insert(0, os.path.join(HERE, "lib")); import firmware_file
    p1 = firmware_file.read(open(os.environ["EPL8_STOCK"], "rb").read())[1][1]
    G = dict(CELLS=CELLS, NEIGHBOURS=NEIGHBOURS, SKIP_UP=SKIP_UP, SKIP_DIAL=SKIP_DIAL, WHAT=WHAT, SLOTS=SLOTS, RECTS=RECTS, EVENT=True); G.update(change or {})
    cells, own = G["CELLS"], [c for c in G["CELLS"] if "do" in c]; place = {c["cell"]: c["at"] for c in cells}; new = [c for c in cells if c["cell"] > 33]
    assert [c["cell"] for c in new] == [34, 35] and all("do" in c for c in new) and len({c["element"] for c in cells}) == len(cells) and all(c["element"] > FRAME for c in cells), "a label must lie above the frame"
    assert not set(TAGS) & set(dl["tags"])

    def write(va, data, what, old=None):
        data = bytes(data); old = at(va, len(data)) if old is None else old
        assert at(va, len(old)) == old and len(old) == len(data), (hex(va), what)
        assert not [x for x in ew if x["va"] < va + len(data) and va < x["va"] + len(x["new"]) // 2], hex(va)
        if data != old: ew.append({"va": va, "old": old.hex(), "new": data.hex(), "what": "%s control panel: %s" % (tag, what)})

    tray = {"holder": 0x3ee, "from": 1256, "holder_sha256": label_sha(p1, 0x3ee), "pictures": [dict(x, stock_sha256=label_sha(p1, x["picture"])) for x in tray_pictures()], "dot": {"picture": DOT, "size": DOT_AT[2:], "top": DOT_AT[1], "stock_sha256": label_sha(p1, DOT)}}

    # ---- data ----
    data = bytearray(); lab = {}
    def put(name, b, align=4):
        data.extend(b"\xcb" * (-len(data) % align)); lab[name] = B + DOFF + len(data); data.extend(b); return lab[name]
    put("OWN", b"".join(struct.pack("<4H6BH", c["item"], CAPTIONS[c["do"]][0], COLUMN[c["at"][0]], ROW[c["at"][1]], *G["WHAT"][c["do"]], c["element"], 1 if "dim" in c else 2 if "on" in c else 0, c.get("dot", 0), KINDS[c["do"]], 0) for c in own)); lab["OWNEND"] = B + DOFF + len(data)
    where = {**UPPER, **place}
    put("SLOTT", b"".join(struct.pack("<3H", 1464 + 16 * s + 3, COLUMN[where[c][0]], ROW[where[c][1]]) for s, c in G["SLOTS"].items()), 2); lab["SLOTEND"] = B + DOFF + len(data)
    caps = dict(ro(CAPT + 8 * i, "2I") for i in range(13)); assert caps[18] == 130 and caps[19] == 88 and 34 not in caps
    for c in own: caps[c["cell"]] = CAPTIONS[c["do"]][0]
    put("CAPS", b"".join(struct.pack("<2I", *x) for x in sorted(caps.items())))
    last = [ro(LASTT + 4 * i, "2H") for i in range(3)] + [(c["item"], c["cell"]) for c in new] + [(SWAP, 18)]        # 907: the camera notes the tray's item. items that are not in the list of cells 0 to 21
    put("LAST", b"".join(struct.pack("<2H", *x) for x in last))
    # skip rules: 13 lines, the first thing behind the cell table ; they move, because lines 34 and 35 of the cell table go there
    def rules(va, n, new_):
        r = [ro(va + 6 * i, "3H") for i in range(n)]; stock = {"up": {(13, 14): 18, (19, 17): 13, (18, 16): 13}, "dial": {(13, 14): 18, (18, 17): 13}}["up" if n == 13 else "dial"]
        assert all((a, b, c) in r for (a, b), c in stock.items()) and len(new_) == len(stock)
        keep = [x for x in r if stock.get(x[:2]) != x[2]]; assert len(keep) == n - len(stock); return b"".join(struct.pack("<3H", *x) for x in keep + [(a, b, c) for (a, b), c in new_.items()])
    put("SKIP", rules(SKIPT, 13, G["SKIP_UP"]), 2)
    # touch areas: {x0, y0, x1, y1, cell + 1, area number, value slot}. Own cells have their caption in place of the slot
    t = [list(ro(TOUCHT + 20 * i, "4H3I")) for i in range(22)]; assert t[18][:4] == [430, 231, 549, 276] and t[20][:4] == [430, 277, 669, 368] and [x[4] for x in t[18:21]] == [19, 20, 21]
    area = lambda c, w=120: [c["at"][0] + 40, c["at"][1], c["at"][0] + 40 + w - 1, c["at"][1] + 45]
    for c in cells:
        r = area(c) + [c["cell"] + 1, 98 + min(c["cell"], 21) if c["cell"] < 22 else 117, CAPTIONS[c["do"]][0] if "do" in c else t[c["cell"]][6]]
        if c["cell"] < 22: t[c["cell"]] = r
        else: t.append(r)
    t[20] = area(BUTTONS, 240) + t[20][4:]
    put("TOUCH", b"".join(struct.pack("<4H3I", *x) for x in t)); assert len(t) == 24
    used = len(data); assert DOFF + used <= DLIMIT

    # ---- code ----
    pl, tg, wh, s3 = cv["per_look"]["labels"], cv["tone_group"]["labels"], cv["wheel"]["labels"], cv["per_look"]["strengths"]["labels"]; I = lambda x: int(x, 16)
    sym = dict(lab, NOWN=len(own), NCAPS=len(caps), BASET=I(s3["BASET"]), PEND=PEND, SEEN=SEEN, ASKED=ASKED, OPENED=OPENED, ASKED0=ASKED << 8, OPENED0=OPENED << 8, FRAME=FRAME,
               GET=V.ITEM_GET, RULES=0x7dfece27, GUISET=V.GUI_SET, LOADV=I(tg["LOADV"]), VLOAD=0x7d9ab723, WASK=I(wh["WASK"]), PLT=0x60a19b80, PLTM=0x54384c50, PUTB=I(dl["labels"]["PUTB"]), PUTV=I(dl["labels"]["PUTV"]),
               ELEM=0x7e2da67c, LOOKS=0x7e2dc50c, SHOW=0x7e36c1f4, MOVE=0x7e36c309, PICNO=0x7e36c218, SWAP=SWAP, TREC=TREC, TNO=TNO, GRS=S2.STORES[0][0], GRM=S2.STORES[0][1], HAM=S2.STORES[1][1], QPTR=I(tg["QPTR"]), HPTR=I(cv["colour_editor"]["labels"]["HPTR"]), LIST34=new[1]["item"] << 16 | new[0]["item"])
    code = CODE
    for x, y in (mutate or {}).items(): assert code.count(x) == 1, (code.count(x), x); code = code.replace(x, y)
    a = TextAsm(B + OFF, sym, tight=True); a.text(code); c_ = a.done(); assert OFF + len(c_) <= LIMIT, (len(c_), LIMIT - OFF)
    if objdump: print("round trip: %d instructions" % roundtrip(a, objdump))
    d = bl["DLOGSCR"]; h = bytearray.fromhex(d["hex"]); o = d["file_off"]
    assert h[DOFF - o:DLIMIT - o] == at(0x7e61fe38, DLIMIT - o)[DOFF - o:], "the old copy of the screen table is not where it was"
    ex = next(w for w in ew if w["va"] == 0x7e377b4d); assert struct.unpack("<I", bytes.fromhex(ex["new"]))[0] == B + 0xe6ff0, "the explanation table has not moved away"
    old = h[OFF - o:LIMIT - o]; assert o + len(h) == LIMIT and struct.unpack_from("<H", old, 24 * 50)[0] == 0x32 and old[:24 * 50] == h[:24 * 50], "the old explanation table is not where it was"
    h[DOFF - o:DOFF - o + used] = data; h[OFF - o:LIMIT - o] = bytes(c_).ljust(LIMIT - OFF, b"\xff"); d["hex"] = h.hex()

    # ---- jumps into our code ----
    J = lambda s, l, n: (b"\xdc" + struct.pack("<i", a.addr(l) - s)).ljust(n, b"\xcb")
    for s, stock, l, what in ((0x7e34ac4e, "fac8b601c958", "HOK", "OK"), (0x7e3642cb, "8036f8700c", "HPG", "first page of the small menu"), (0x7e34cfa3, "8a019a04800e8503", "HBK", "small menu closed"),
                              (0x7e303e1a, "581028384214", "HTAP", "touch"), (0x7e39766d, "f8bc30f8c004f162", "HSEL", "touch, cell chosen already"), (0x7e2db936, "f1d2803dcd42ed0000", "DRAW", "drawing")):
        stock = bytes.fromhex(stock); write(s, J(s, l, len(stock)), what, stock)
    write(0x7e3041af, b"\xdd" + struct.pack("<i", a.addr("HLIST") - 0x7e3041af) + b"\0\0", "live list: cells 34 and 35", bytes.fromhex("8022fa52900098"))
    write(0x7e3283a9, bytes.fromhex("f0614208") + J(0x7e3283ad, "HCAP", 6), "captions", bytes.fromhex("f061fcdd20f3627e4208"))      # d0 = cell, as stock ; list and count in HCAP (stock shares the count with white balance)

    # ---- tables of the grid ----
    P = {"up": 1, "down": 2, "left": 3, "right": 4, "next": 5, "prev": 6}; tab = [list(ro(CELLT + 14 * i, "7H")) for i in range(34)]
    assert [tab[i][0] for i in (18, 19, 20)] == [0xf1, 0x3c, 0x1b6]; rows = {}
    for c in cells + [BUTTONS]: rows[c["cell"]] = [c["item"], *c["go"]]
    for n, e in G["NEIGHBOURS"].items():
        r = list(tab[n])
        for k, v in e.items(): r[P[k]] = v
        assert n not in rows; rows[n] = r
    for n, r in sorted(rows.items()): write(CELLT + 14 * n, struct.pack("<7H", *r), "cell %d" % n)
    write(0x7e30485d, struct.pack("<I", lab["SKIP"]), "skip rules, moved", struct.pack("<I", SKIPT)); write(DIALT, rules(DIALT, 8, G["SKIP_DIAL"]), "skip rules of the dial")
    write(0x7e303f7b, struct.pack("<I", lab["LAST"]), "last cell: items with a line of their own", struct.pack("<I", LASTT)); assert at(0x7e303f8e, 2) == b"\xaa\x03"; write(0x7e303f8f, bytes([len(last)]), "last cell: their number")
    write(0x7e303f93, b"\xa0\x16\xc9\x03", "last cell: 22 = not found", b"\xa0\x15\xc3\x03")                       # cmp 21,d0 ; ble -> cmp 22,d0 ; bne: cells 34 and 35 are good, too
    for s in (0x7e397430, 0x7e397480, 0x7e397553): write(s, struct.pack("<I", lab["TOUCH"]), "touch areas", struct.pack("<I", TOUCHT))
    for s in (0x7e39744c, 0x7e39749c, 0x7e39757e): assert at(s, 2) == b"\xaf\x16"; write(s + 1, b"\x18", "touch areas: 24")

    # ---- elements of the panel: 88-byte start values {.., rectangle +4, .., style +8, .., pictures +56} ----
    rec = lambda e: ro(ELEMENTS + 4 * e, "I")[0]; rect = lambda e: ro(rec(e) + 4, "I")[0]; pics = lambda e: ro(rec(e) + 56, "I")[0]
    ids = list(ro(FRAMES, "27H")); assert ids[17:27] == [31, 32, 33, 33, 34, 34, 35, 36, 37, 37]; write(FRAMES + 34, struct.pack("<8H", *[FRAME] * 8), "one selection frame for the small cells")
    def place_(e, b, what):
        a = rect(e); assert at(a, 8) == at(a + 8, 8), e
        for k in range(G["RECTS"]): write(a + 8 * k, b, what)
    assert ro(rect(14), "4H") == ro(rect(14) + 8, "4H") == (LEFT, ROW1, 240, 138)
    for e, x, y in ((22, 290, 139), (25, 290, 185), (24, 290, 277)): assert ro(rect(e), "2H") == ro(rect(e) + 8, "2H") == (x, y) and e not in ids[17:]
    for c in own:
        if "dot" in c: e = c["dot"]; assert ro(rec(e) + 52, "I")[0] == 0x102; place_(e, struct.pack("<4H", c["at"][0] + DOT_AT[0], c["at"][1] + DOT_AT[1], *DOT_AT[2:]), "%s: dot" % c["name"]); write(pics(e) + 12, struct.pack("<I", DOT), "%s: picture of the dot" % c["name"]); write(rec(e) + 8, struct.pack("<I", 0x50009), "%s: style of the dot" % c["name"])
    box = lambda c: struct.pack("<4H", c["at"][0] + 16, c["at"][1] + 7, 88, 32)
    assert ro(rect(61), "4H") == (406, 238, 88, 32) and ro(rect(62), "4H") == (526, 238, 88, 32) and ro(rect(37), "4H") == (390, 277, 240, 92)
    for c in cells:
        e = c["element"]; place_(e, box(c), "cell %d: place of its picture" % c["cell"])
        if "do" not in c: continue
        n = {62: 2, 61: 5}.get(e, 1); assert n >= 2 or not {"dim", "on"} & set(c); assert ro(rec(e) + 52, "I")[0] == n << 8 | 2
        for i in range(n): assert ro(pics(e) + 16 * i, "HHHHHH") == (0xffff, 0, 7, 0, 7, 0); write(pics(e) + 16 * i + 12, struct.pack("<I", c.get("dim", c.get("on", c["picture"])) if i == 1 else c["picture"]), "%s: picture" % c["name"])
        if e not in (61, 62): assert ro(rec(e) + 8, "I")[0] == 0x50008; write(rec(e) + 8, struct.pack("<I", 0x50009), "%s: style of a label" % c["name"])
    bx, by = BUTTONS["at"]; assert ro(pics(37) + 12, "I")[0] == 0x3ee and ro(pics(30) + 12, "I")[0] == 0x3ef
    place_(37, struct.pack("<4H", bx, by, 240, 46), "Button Function: frame"); write(pics(37) + 12, struct.pack("<I", 0x3ef), "Button Function: frame of half the height (that of Picture Mode)")
    for e, x, w in ((133, 2, 104), (134, 106, 132), (135, 106, 132)): assert ro(rect(e), "4H")[2:] == (236, 32); place_(e, struct.pack("<4H", bx + x, by + 7, w, 32), "Button Function: element %d" % e)

    # ---- the tray of Channel Swap: that of Face Priority, which nothing opens any more, gets our item. Its lists lie in the camera's touch table, which has moved ----
    assert ro(KIND18 + 24 * 96, "6I") == (0xf1, 0x1b, 0xf1, 0x3c, 0x1b, 0); write(KIND18 + 24 * 96, struct.pack("<5I", SWAP, 0x1b, SWAP, 0x3c, TNO), "tray: screen")
    N = len(SWAPS); old = at(TOUCHT, 440); blob = bytearray(); assert not [i for i in range(46) if ro(0x7e62e1a8 + 52 * i, "I")[0] == TNO]
    lists = [TOUCHT + 12 * N * k for k in range(3)]; ids_ = [p["picture"] for p in tray["pictures"]]
    for k in range(2): blob += b"".join(struct.pack("<I2HI", v, 3, ids_[2 * v + k], SHOWPIC) for v in range(N))
    blob += b"".join(struct.pack("<I2HI", v, 4, CAPTIONS["swap"][0], SHOWTEXT) for v in range(N)); assert TREC == TOUCHT + len(blob); blob += struct.pack("<13I", TNO, lists[0], lists[1], N, *[0] * 5, lists[2], N, 0, 0)
    assert len(blob) <= 440; write(TOUCHT, blob, "tray: pictures, caption", old[:len(blob)])
    site = 0x7e323199; assert at(site, 2) == b"\x9c\xcd" and site + 1 + struct.unpack("<h", at(site + 2, 2))[0] == 0x7e323cdc, at(site, 6).hex()
    write(site, J(site, "SCAP", 6), "tray: its record", at(site, 6))

    # the wheel's colours: eight empty entries of the two palettes of this panel (over live view, and without) get the colours that the H/S/L Wheel uses
    for k in (12, 45):
        t = ro(ro(PALETTES + 4 * k, "I")[0], "2I"); assert t[0] == 256; write(t[1] + 4 * W.PAL0, struct.pack("<8I", *[0xff000000 | c for c, n in zip(W.RGB, W.COLN) if n >= W.PAL0]), "palette %d: colours of the wheel picture" % k, struct.pack("<I", 0x01010101) * 8)
    # OK in a value list waits for event 0x9ac6 (a timer's, 10 ms) and takes no key until it comes. The small menu did not get it (its own pages have no value lists): the camera seemed to hang (30 Dec 2026, v0.2.04a)
    row = next(ro(EVENTS + 8 * i + 4, "I")[0] for i in range(72) if ro(EVENTS + 8 * i, "I")[0] == 0x9ac6); keys = [ro(EVENTS + 8 * i + 4, "I")[0] for i in range(72) if ro(EVENTS + 8 * i, "I")[0] in (0x9004, 0x900c, 0x900e, 0x971d)]
    f = {at(HANDLERS + 18 * i + 8, 1) for i in keys}; assert len(keys) == 4 and len(f) == 1 and at(HANDLERS + 18 * row + 8, 1) == b"\x01"
    if G["EVENT"]: write(HANDLERS + 18 * row + 8, f.pop(), "small menu: gets the event that closes a value list")

    for k, (i, text) in CAPTIONS.items():
        if text is None: assert i in [s["id"] for s in cv["extra_strings"]]; continue
        assert i not in [s["id"] for s in cv["extra_strings"]] and len(text) <= 32
        cv["extra_strings"] = cv["extra_strings"] + [{"id": i, "text": text, "stock_sha256": BR.V.string_sha(i), "what": "%s: \"%s\" (string %d, help for a lever this camera does not have)" % (tag, text, i)}]
    cv["panel"] = {"doc": "136", "labels": {k: hex(v) for k, v in list(lab.items()) + [(k, a.addr(k)) for k in ("ROW", "WHICH", "HOK", "OPEN", "HPG", "HBK", "HLIST", "HTAP", "HSEL", "HCAP", "DRAW", "OURS")]}, "ram": {"PEND": hex(PEND), "SEEN": hex(SEEN)},
                   "names": [{"text": PICTURES.get(i, c["name"]), "picture": i, "stock_sha256": label_sha(p1, i)} for c in own for i in (c["picture"], *(c[k] for k in ("dim", "on") if k in c))], "tray": tray, "background": {"picture": 0x3ea, "stock_sha256": label_sha(p1, 0x3ea)}}
    dl["tags"].update(TAGS)
    cv["edits"] = ["%s: Super Control Panel: G&H, H&S, H/S/L, Face Priority, Button Function (doc 136)" % tag] + cv["edits"]
    json.dump(cv, open(os.path.join(HERE, "dev", "caves", out_name), "w"), indent=1)
    print("%s: code %d of %d bytes, data %d of %d" % (out_name, len(c_), LIMIT - OFF, used, DLIMIT - DOFF))


if __name__ == "__main__":
    main()
