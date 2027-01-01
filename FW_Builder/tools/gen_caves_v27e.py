#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
# Copyright (C) 2026 ClockworkIdiot
"""v27e = v27c + the row follows the PAGE you opened (v27c camera test 2026-12-11: every row showed one value; user:
Right on the Picture Mode list only opens the highlighted mode's page, OK selects it. Stock pages edit per-mode items
without selecting the mode; v27d's store-1 hooks were reviewed as redundant and are not used).
- Hook V at 0x7e2b8ed1 in the menu transition matcher 0x7e2b8eab (called on Right / OK etc.): just after the list's
  vtable +16 returns the highlighted entry's value ((20,sp)); if the controller's page (obj+72) is 3 = the Picture Mode
  list, that value is the GUI picture-mode value: VLOAD records it as VIEW (PB3+0x34, valid byte 0x5a at +0x35) and sets
  the Grain row to PB3[VIEW] through the GUI set API 0x7dbdfbe8 (d0 item, d1 value; [d2,d3],16), before the page opens.
- SAVE keys on VIEW (if valid), else item 0x6f. LOADC (item 0x6f +24, i.e. OK selected a mode / sweeps) sets VIEW to the
  current mode before loading the row, so a later save can never land in a stale page's slot.
- LEVEL (grain engine) unchanged: always the CURRENT mode's PB3 byte.

v27c = v27b re-keyed on the PICTURE MODE (v27b camera test 2026-12-10: row shown on all five bases, labels right,
kept across power-off, drives the grain; BUT one value shared by every mode, and the user wants stock modes to take
grain too). Cause: v27b's LOAD sat on the look-slot item 0x316, but the plumbing writes the slot (setting 40249) through
the picture-mode service group, never through the item setter, so LOAD never ran.
- Store PB3 = MODE store tail image + 0x1F040: u32 MAGIC 'PL8H', then 48 level bytes indexed by the GUI picture-mode
  value (item 0x6f: Vivid 0, Natural 1, Muted 2, Monotone 3, Portrait 5, ..., looks 28 + slot = 29..46).
- LEVEL (grain engine, now in block LUI): the job's mode word must be get(38017) (current mode); GUI value = 28 + slot if
  get(40249) is 1..18, else RAW2GUI[raw word 1..5]; level = PB3 byte (MAGIC, <= 4) else 0. Uses only the setting getter,
  as before. Stock modes on the five bases now take grain; every other mode reads 0 (no row writes its byte).
- SAVE (item 0x2e1 on-change): index = item 0x6f (Right on the Picture Mode list selects the mode - user camera check);
  first use zeroes all 48 bytes then writes MAGIC.
- LOADC (item 0x6f on-change, record 27 +24, was stock 0x7dbe6ffd): calls the stock routine first (call 0x7dbe7000,[],4),
  then item 0x2e1 := PB3[index] through the item setter, so the row shows the mode's own value.
- v27b's renumbering of record 107 is dropped (record 107 stays stock). The old PB2 block (+0x1F010) is no longer used.

v27b = v27a + two review fixes: SAVE initialises all 18 level bytes to 0 (Off) the first time it writes MAGIC (a stale
byte 1..4 in the tail can never give grain to a look nobody set), and the longest label is "X-Heavy" (7 characters;
the longest stock type-5 value label is 9).

v27a = v26s made per look, on every look base (doc 105; v26s camera test: row shown, 0..4, kept across power-off, drives
the grain; popup has no title):
- The Grain row (item 0x2e1, label string 1056 "Grain", values Off / Light / Medium / Heavy / Extra Heavy as ASCII labels
  in our own value list, no help text) is added to the settings pages of all five look bases: Vivid (controller page 5,
  item list 2, view page 3), Natural (6, 3, 4), Muted (7, 4, 5), Portrait (8, 5, 6), Monotone (9, 6, 7). For each: view
  rows copied + Grain row (template = the page's Sharpness row), popups copied + {0, 0x2e1, 0, 0}, item list copied +
  0x2e1. Stock modes on those bases show the row too; on them it has no effect (look-only pages come later).
- Per look: block PB2 in the MODE store tail (image + 0x1F010, after v24a's PB): u32 MAGIC 'PL8G', then 18 level bytes.
  SAVE (item 0x2e1's on-change, record 109 +24): slot = get(40249); if 1..18 and the value is 0..4, write MAGIC and
  PB2+4+slot-1 (cached and uncached). LOAD (on-change of the look-slot item 0x316 = setting 40249; it has no record, so
  the empty record of spare item 0x2df (record 107) is renumbered 0x316): slot = get(40249); if 1..18, level =
  PB2[slot-1] if MAGIC and 0..4 else 0, then item 0x2e1 := level through the item setter (whose on-change SAVE writes
  it back unchanged). The item setter calls the on-change field after storing the value (0x7dbe3139 -> 0x7dbe3194).
- LEVEL still reads item 0x2e1, so the grain follows what the row shows.
- New code and data live in block LUI at file 0x3a400 (VA 0x7d9ab420), in the boot-loaded head run 0x7d9ab340..0x7d9b0000
  (doc 68: no references, never used before). v26s's GROW / GPOP / GITM blocks are gone (the Natural page is rebuilt here).

v26s = v26r + the CURSOR item list and a 0..4 value range (independent review of v26r: the cursor rows come from the
controller page's item list, not the popups; popups are matched by item id, n only bounds the scan; om10mi v94 extends
the item list too). Natural's controller page 6 is list type 3, arg 3: item-list table 0x7e6107b0 (58 x 12 B {id, u16
items ptr, count}), entry 0x7e6107d4 = {3, 0x7e610550, 4} -> {3, GITM, 5} with GITM = [0x78, 0x79, 0x7a, 0x139, 0x2e1]
(only page 6 uses list 3). Item 0x2e1's attribute record 0x7dcabec8 (allowed list 0x7dcaa7a8 = -7..+7, byte count 0x1e)
-> GVAL = [0, 1, 2, 3, 4] (byte count 10, the same form as Contrast / Sharpness), so the popup offers exactly the five
grain levels and the view never needs a label outside 0..4.

v26r = v26p + the menu CONTROLLER side of the Grain row (v26p camera test: the row did not appear; the cursor
wrapped after Gradation). The menu has two halves (doc 105): the view draws rows from the page descriptors (v26p's
change), but the cursor rows come from the controller page's POPUP list (page table 0x7e5577..: 36 B {page, list type,
list arg, popups, n, right, n, ok, n}). Natural's Right transition (kind 0xE, arg 4; kind-0xE records 0x7e6214b8)
opens controller page 6 (entry 0x7e557834; popups 0x7e556cd0, n = 4) with view page 4. Meghnus' om10mi v94 adds rows
on the E-M10 exactly so: relocated popups with a larger n, plus relocated view rows; it leaves the item-list table alone.
v26r: popups copied to block GPOP with a 5th entry {0, 0x2e1, 0}, n = 5; the Grain view row also carries its value list
in +28/+32 as v94's rows do. Everything else as v26p.

v26p = v25b + PROBE of the in-camera grain control (doc 105): a "Grain" row (values 0..4) on the NATURAL settings page
(page 4; so Natural and every Natural-based look shows it), bound to the spare item 0x2e1 (= element 5 of setting 0x84f9,
the WB A-B compensation array; element 5 is a WB preset the E-PL8 does not have and stock never reads it; range -7..+7,
stored and saved like any setting). ONE value shared by all looks (probe): LEVEL = get(0x84f9, element 5) for any look
(slot 1..18 with get(38017) == mode word), 0 for stock modes; values outside 0..4 -> 0. The build-time table GTAB is gone.
Row label: P1 string 1056 (an unused panorama print-size text, same donor family as the look names) rewritten "Grain"
in all 34 languages. Page 4's rows are copied to block GROW (file 0x46e14) with the Grain row appended; the page
descriptor (0x7e652d4c) gets the new rows pointer and count 5. Value labels: stock list 0x7e64c450 ("0".."4").

v25b = v25a + an EXTRA HEAVY grain level (gain 768, combiner id 0x74; user 2026-12-10, v25a camera test all passed).

v25a = v24a + FILM GRAIN on chosen looks, done by the image processor's own grain stage (TEST BUILD, docs 99-102).

Route (the E-M5 II Caduceus port's, mapped to the E-PL8 in doc 102): a still taken in a look that has a grain level is
promoted into the art-filter pipeline (job[12] = 1) at job construction, so that the stock Grainy Film machinery
allocates its grain tile, queues the grain pass and blends it in. The blend uses OUR combiner (ids 0x71..0x73) instead of
the stock grain combiner 1, because combiner 1 drops colour (Grainy Film is black and white). The arrangement (Y = A + B, Cb = A,
Cr = A; B = grain minus its mean) was found through the E-M5 II port (its combiner 36). The values are also in the stock E-PL8
firmware: combiner 29, set up at 0x7dddc717, has the same operation, the same -26 offset and limit and the same picture weights. Different here: the low half of the control word (0x2011, stock 0x0013), the format of input B (0x002a0000 as in
combiner 1, stock 29 has 0x00150000), both as in the port, and the gain, from GAIN[level] (stock 1024). The picture keeps its own picture-mode word everywhere (request copy hook), so colour, tone and the
look itself are developed exactly as before.

Sites (stock bytes checked):
  A 0x7ddbf38b job ctor gate (job[12] == 1 ?)   -> GA: promote a full-size still of a grain look, if pool mode == 1
  B 0x7ddc0320 request mode copy REQ[8..9] = job[12..13] -> GB: 0 for promoted jobs (job[12..13] == 0x0001)
  C 0x7ddc33ed grain tile alloc mode test       -> GC: promoted jobs take the Grainy Film branch
  D 0x7ddc246a work-list 1 mode dispatch        -> GD: promoted jobs -> Grainy Film handler 0x7ddc24b6
  E 0x7ddc27b3 work-list 2 mode dispatch        -> GE: promoted jobs -> Grainy Film handler 0x7ddc27fe
  F 0x7ddea74a combiner selector                -> GF: plain picture mode + grain stage (REQ+12 == 256) -> 0x70 + level
  G 0x7dddc595 combiner setup dispatch          -> GG: ids 0x71..0x73 -> our colour-keeping grain combiner
  H 0x7de2026f SDRAM pool choice                -> GH: a grain look gets pool 1 (the art pool), like i-Enhance / art filters
LEVEL(d0 = mode word): slot = get(40249) if get(38017) == mode word (the looks' own rule, docs 10/24); level = GTAB[slot-1].
A real art job never has job[12..13] == 0x0001 (its variant byte job[13] is 1..3), so that value marks our promoted jobs.
Promotion is refused (no grain, stock picture) unless pool mode (0xa0ac3b0c) is 1, so a pool that is too small can
never stall a capture (learnt from the E-M5 II port). Live view, small and thumbnail jobs and video are never promoted.
GA was written anew for v0.2.09 (project doc 158): it only decides, and hands the photo to the camera's own art filter path.
Not in v25a: grain-aware noise filter, user control of the level (build-time table only).
"""
import json, os, struct

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
B = 0x7d971020
OFF, LIMIT = 0x46a00, 0x46c00     # free in v24a: TONE ends at 0x46a00, block C starts at 0x46c00
GETTER = 0x7d9c6c18               # get(d0 = id, a0 = 0, d1 = 0), call target (after its prologue), frame [d2,d3],12
ID_MODE, ID_SLOT = 38017, 40249   # picture-mode word, look slot (docs 10, 24)
POOL_MODE = 0xa0ac3b0c            # u16 current SDRAM pool mode (set by 0x7de305c5)
GF1 = 0x01010068                  # Grainy Film I mode word
COMB_INIT = 0x7dddc26f            # combiner block defaults, call [d2,d3],8, a0 = block
ID_GRAIN, EL_GRAIN = 0x84f9, 5   # item 0x2e1 = registry {5 << 16 | 0x84f9}
ID0 = 0x70                        # our combiner ids 0x71..0x74 (< 128: same path as combiner 1 in 0x7dda8814)
GAIN = (256, 384, 512, 768)       # light, medium, heavy, extra heavy: 1/4, 3/8, 1/2, 3/4 of the stock gain 1024 (the E-M5 II port uses 1/4 and 1/2)

SITES = {
    "A": (0x7ddbf38b, "f042a001c805cc5401"),
    "B": (0x7ddc0320, "f0639a08f176f072"),
    "C": (0x7ddc33ed, "fcc868000101c815"),
    "D": (0x7ddc246a, "fcc968000101c605"),
    "E": (0x7ddc27b3, "fcc968000101c605"),
    "F": (0x7ddea74a, "fcc868000101c82c"),
    "G": (0x7dddc595, "14a001c205cc3406"),
    "H": (0x7de2026f, "ba08c8335904"),
}
A_ART, A_SKIP = 0x7ddbf394, 0x7ddbf4e5
B_RESUME = 0x7ddc0328
C_HIT, C_NEXT = 0x7ddc3408, 0x7ddc33f5
D_HASH, D_GRAIN, D_DEF = 0x7ddc2475, 0x7ddc24b6, 0x7ddc27a1
E_HASH, E_GRAIN, E_DEF = 0x7ddc27be, 0x7ddc27fe, 0x7ddc2b69
F_GF, F_NEXT, F_ZERO = 0x7ddea77c, 0x7ddea752, 0x7ddea8bc
G_RANGE, G_DEFAULT = 0x7dddc59d, 0x7dddcbce
H_NEXT, H_POOL1 = 0x7de20275, 0x7de202a4


class Asm:
    def __init__(s, va): s.va, s.c, s.lab, s.fix = va, bytearray(), {}, []
    def e(s, *b): s.c.extend(b)
    def L(s, n): assert n not in s.lab, n; s.lab[n] = len(s.c)
    def br(s, op, n): s.fix.append((len(s.c), n)); s.e(op, 0)          # 8-bit branch, relative to its own address
    def jmp(s, t): j = s.va + len(s.c); s.e(0xdc, *struct.pack("<i", t - j))
    def call(s, t, regs, fr): j = s.va + len(s.c); s.e(0xdd, *struct.pack("<i", t - j), regs, fr)
    def calll(s, n, regs, fr): s.fix.append((len(s.c), ("call", n))); s.e(0xdd, 0, 0, 0, 0, regs, fr)
    def imm(s, op2, v): s.e(0xfc, op2, *struct.pack("<I", v & 0xffffffff))
    def align(s, n=4):
        while len(s.c) % n: s.e(0xcb)
    def addr(s, n): return s.va + s.lab[n]
    def done(s):
        for pos, n in s.fix:
            if isinstance(n, tuple):
                struct.pack_into("<i", s.c, pos + 1, s.lab[n[1]] - pos)
            else:
                rel = s.lab[n] - pos; assert -128 <= rel <= 127, n; s.c[pos + 1] = rel & 0xff
        return bytes(s.c)


D2, D3, A2, A3 = 0x80, 0x40, 0x20, 0x10


ROWS4, DESC4, ROW_TPL = 0x7e650ba8, 0x7e652d48, 0x7e650bcc   # Natural rows (4), page-4 descriptor, Sharpness row
ROWS_OFF, ROWS_LIMIT = 0x46e14, 0x46fe0
CPAGE6, POPS6 = 0x7e557834, 0x7e556cd0
ILIST3, ITEMS3, ATTR = 0x7e6107d4, 0x7e610550, 0x7dcabec8   # item-list entry 3, its items, attribute record of 0x2e1          # controller page 6 (Natural), its popups
GRAIN_ITEM, LABEL_ID, VLIST = 0x2e1, 1056, 0x7e64c450


def stock_p0():
    import sys
    sys.path.insert(0, HERE); import epl8mods
    d = open(os.environ["EPL8_STOCK"], "rb").read()
    return epl8mods.split(d)[0][1]


def string_sha(sid):
    """SHA-256 of a P1 string's stock text in all 34 languages (as epl8mods.py checks it)."""
    import sys, hashlib
    sys.path[:0] = [HERE, os.path.join(HERE, "lib"), os.path.join(HERE, "looktool")]
    import epl8mods, epl8_plumbing as EP
    d = open(os.environ["EPL8_STOCK"], "rb").read()
    T = EP._string_tables(epl8mods.split(d)[1][1])
    return hashlib.sha256(b"\0\0".join((T[lang][sid][1] or "").encode("utf-16-le") for lang in range(1, 35))).hexdigest()


GA_SRC = """
; ---- GA, at the point where the camera asks whether this is an art filter picture (job[12] == 1). A photo of a look with grain or halation is
; made to answer yes, and the camera's own art filter path (from 0x7ddbf394) does the rest: it clears its flags, finds no art filter for a plain
; picture mode and goes on to its own check for small pictures. In: a2 = job + 12, a3 = job, d3 -> job type, (16,sp) -> picture-mode word ----
GA:     movbu (a2),d0
        cmp 1,d0
        beq ga_art                      ; a real art filter
        mov d3,a0                       ; photos only: 0x1000 yes ; live view, small pictures (0xf0), video (0x2000) and thumbnails (0x1xx) no
        movhu (a0),d0
        mov d0,d1
        and TYPES,d0
        bne ga_stock
        and 0xf00,d1
        cmp 0x100,d1
        beq ga_stock
        mov (16,sp),a0                  ; a plain picture mode
        mov (a0),d0
        cmp 256,d0
        bcc ga_stock
%s        movhu (POOL),d1                 ; without the large picture memory the photo would never be finished: leave it alone
        cmp 1,d1
        bne ga_stock
        mov (16,a3),d1                  ; bit 0x80 = make the blurred copy as well (Soft Focus' own flag): with halation only
        and 0xffffff7f,d1
%s        mov d1,(16,a3)
        mov 1,d0
        movbu d0,(a2)
ga_art: jmp ART
ga_stock: jmp STOCK
"""
GRAIN_ONLY = ("        call LEVEL,[d2],8\n        cmp 0,d0\n        beq ga_stock\n", "")
WITH_HALATION = ("""        add -12,sp                      ; (0,sp) belongs to the calls
        mov d0,(8,sp)
        call LEVEL,[d2],8
        mov d0,(4,sp)
        mov (8,sp),d0
        call HLEVEL,[d2],8
        mov (4,sp),d1
        add 12,sp
        or d0,d1                        ; d0 = halation, d1 = either of the two
        beq ga_stock
""", """        cmp 0,d0
        beq ga_put
        or 0x80,d1
ga_put:
""")
GA_ROOM = 122                         # bytes kept for GA, so that what follows stays in its place


def grain_route(a, level_va, hlevel_va=None, types=0x20f0):
    from mn103asm import TextAsm
    a.L("GA"); va = a.va + len(a.c)
    t = TextAsm(va, dict(LEVEL=level_va, HLEVEL=hlevel_va, POOL=POOL_MODE, ART=A_ART, STOCK=A_SKIP, TYPES=types), tight=True)
    t.text(GA_SRC % (WITH_HALATION if hlevel_va else GRAIN_ONLY)); code = t.done(); assert len(code) <= GA_ROOM, len(code)
    a.e(*code.ljust(GA_ROOM, b"\xcb"))


def build(va0, level_va):
    a = Asm(va0)
    a.L("GAIN"); a.e(*b"".join(struct.pack("<H", g) for g in GAIN))

    grain_route(a, level_va)

    # ---- GB (request mode copy). a3 = job+12, a1 = REQ ----
    a.L("GB")
    a.e(0xf0, 0x63); a.e(0xa0, 0x01); a.br(0xc9, "gb_1")   # movhu (a3),d0 ; cmp 1,d0 ; bne
    a.e(0x00)                                              # clr d0   (promoted: keep the picture-mode word)
    a.L("gb_1")
    a.e(0x9a, 0x08); a.e(0xf1, 0x76); a.e(0xf0, 0x72)      # mov 8,a2 ; add a1,a2 ; movhu d0,(a2)
    a.jmp(B_RESUME)

    # ---- GC (tile alloc). d0 = mode word, (4,sp) = job ----
    a.L("GC")
    a.imm(0xc8, GF1); a.br(0xc8, "gc_hit")
    a.e(0x5c, 0x04); a.e(0xf8, 0x64, 0x0c)            # mov (4,sp),a0 ; movhu (12,a0),d1
    a.e(0xa5, 0x01); a.br(0xc9, "gc_next")
    a.L("gc_hit"); a.jmp(C_HIT)
    a.L("gc_next"); a.jmp(C_NEXT)

    # ---- GD / GE (work-lists). d1 = mode word, a0 = job ----
    for n, (hsh, grn, dfl) in (("GD", (D_HASH, D_GRAIN, D_DEF)), ("GE", (E_HASH, E_GRAIN, E_DEF))):
        a.L(n)
        a.imm(0xc9, GF1); a.br(0xc6, n + "_h")            # cmp GF1,d1 ; bcc hash
        a.e(0xf8, 0x60, 0x0c); a.e(0xa0, 0x01); a.br(0xc9, n + "_d")   # movhu (12,a0),d0 ; cmp 1,d0 ; bne default
        a.jmp(grn)
        a.L(n + "_h"); a.jmp(hsh)
        a.L(n + "_d"); a.jmp(dfl)

    # ---- GF (combiner selector). a0 = ctx, d0 = ctx mode word, a2 = ctx+4 (-> REQ) ----
    a.L("GF")
    a.imm(0xc8, GF1); a.br(0xc8, "gf_gf")
    a.e(0xfa, 0xc8, 0x00, 0x01); a.br(0xc6, "gf_next")     # cmp 256,d0 ; bcc next   (art / other)
    a.e(0xf0, 0x06); a.e(0xf8, 0x65, 0x0c)                 # mov (a2),a1 ; movhu (12,a1),d1   (stage)
    a.e(0xfa, 0xc9, 0x00, 0x01); a.br(0xc9, "gf_next")     # cmp 256,d1 ; bne next   (only the grain pass)
    a.e(0xf8, 0x45, 0x10); a.e(0xa5, 0x00); a.br(0xc9, "gf_2")       # movbu (16,a1),d1 ; cmp 0 ; bne
    a.e(0xfa, 0x45, 0x22, 0x04); a.e(0xa5, 0x02); a.br(0xc9, "gf_2")  # movbu (1058,a1),d1 ; cmp 2 ; bne
    a.jmp(F_ZERO)                                          # as stock Grainy Film: no combiner for that request
    a.L("gf_2")
    a.call(level_va, D2, 8)
    a.e(0xa0, 0x00); a.br(0xc9, "gf_3"); a.e(0x80, 0x01)  # level 0 now (mode changed meanwhile) -> light
    a.L("gf_3")
    a.e(0x28, ID0); a.e(0xdf, 0x20, 0x08)             # add 0x70,d0 ; ret [a2],8
    a.L("gf_gf"); a.jmp(F_GF)
    a.L("gf_next"); a.jmp(F_NEXT)

    # ---- GG (combiner setup). d0 = id (byte), a3 = ctx, d3 = 1024; frame [d2,d3,a2,a3],20 ----
    a.L("GG")
    a.e(0x14)                                         # extbu d0
    a.e(0xa0, ID0 + 1); a.br(0xc4, "gg_s")            # cmp 0x71,d0 ; bcs stock
    a.e(0xa0, ID0 + len(GAIN)); a.br(0xc5, "gg_s")    # cmp 0x74,d0 ; bhi stock
    a.e(0x82)                                         # mov d0,d2   (id)
    a.e(0xf8, 0x03, 0x08); a.e(0x26, 0xa8, 0x17); a.e(0xf1, 0x62)   # mov (8,a3),d0 ; mov 6056,a2 ; add d0,a2
    a.e(0x98); a.call(COMB_INIT, D2 | D3, 8)          # mov a2,a0 ; call init,[d2,d3],8
    a.imm(0xcc, 0x00022011); a.e(0xf8, 0x12, 0x04)            # (4)   Y = A + B, Cb = A, Cr = A
    a.imm(0xcc, 0x002a0000); a.e(0xf8, 0x12, 0x40); a.e(0xf8, 0x12, 0x6c)   # (64), (108)
    a.imm(0xcc, 0x04000400); a.e(0xf8, 0x12, 0x44)            # (68)  A: Y 1024, Cb 1024
    a.e(0xf8, 0x1e, 0x48)                                     # (72)  A: Cr 1024 (d3)
    a.imm(0xcc, 0x0000ffe6); a.e(0xf8, 0x12, 0x64)            # (100) B: minus the grain mean (-26)
    a.imm(0xcc, 0xff80ffe6); a.e(0xf8, 0x12, 0x7c)            # (124)
    a.e(0x88); a.e(0x28, (-(ID0 + 1)) & 0xff); a.e(0xe0)      # mov d2,d0 ; add -0x71,d0 ; add d0,d0
    a.imm(0xdc, a.addr("GAIN")); a.e(0xf1, 0x60); a.e(0xf0, 0x60)   # mov GAIN,a0 ; add d0,a0 ; movhu (a0),d0
    a.e(0xf8, 0x12, 0x70)                                     # (112) B: Y gain, Cb gain 0
    a.e(0x00); a.e(0xf8, 0x12, 0x74)                          # (116) B: Cr gain 0
    a.e(0xdf, 0xf0, 0x14)                                     # ret [d2,d3,a2,a3],20
    a.L("gg_s")
    a.e(0xa0, 0x01); a.br(0xc2, "gg_r")               # cmp 1,d0 ; bge range
    a.jmp(G_DEFAULT)
    a.L("gg_r"); a.jmp(G_RANGE)

    # ---- GH (pool choice). a2 = get(38017); d0, d2, a3 and the stack must survive ----
    a.L("GH")
    a.e(0xba, 0x08); a.br(0xc8, "gh_p1")              # cmp 8,a2 ; beq pool 1   (stock: i-Enhance)
    a.e(0xf8, 0xfe, 0xf8); a.e(0x42, 0x04)            # add -8,sp ; mov d0,(4,sp)
    a.e(0xf1, 0xd8)                                   # mov a2,d0
    a.call(level_va, D2, 8)
    a.e(0x81); a.e(0x58, 0x04); a.e(0xf8, 0xfe, 0x08) # mov d0,d1 ; mov (4,sp),d0 ; add 8,sp
    a.e(0xa5, 0x00); a.br(0xc9, "gh_p1")              # grain look -> pool 1
    a.e(0x59, 0x04); a.jmp(H_NEXT)                    # stock: mov (4,sp),d1 ; continue
    a.L("gh_p1"); a.jmp(H_POOL1)
    code = a.done()
    return code, {k: va0 + a.lab[k] for k in ("GAIN", "GA", "GB", "GC", "GD", "GE", "GF", "GG", "GH")}



UI_OFF, UI_LIMIT = 0x3a400, 0x3efe0
PAGES = {   # name: (controller page entry, view descriptor, item-list entry)
    "Vivid": (0x7e557810, 0x7e652d34, 0x7e6107c8),
    "Natural": (0x7e557834, 0x7e652d48, 0x7e6107d4),
    "Muted": (0x7e557858, 0x7e652d5c, 0x7e6107e0),
    "Portrait": (0x7e55787c, 0x7e652d70, 0x7e6107ec),
    "Monotone": (0x7e5578a0, 0x7e652d84, 0x7e6107f8),
}
LABELS = ("Off", "Light", "Medium", "Heavy", "X-Heavy")
PB3, UNC, MAGIC3, NIDX = 0x609faac0 + 0x1F040, 0x40000000, 0x48384c50, 48   # 'PL8H', one byte per GUI picture-mode value
ITEM_GET = 0x7dbe284d             # item getter call target, [d2,d3,a2,a3],20, d0 = item -> d0
ID_PM_ITEM, PM_CB = 0x6f, 0x7dbe6ffd   # picture-mode item and its stock on-change (prologue add -4,sp)
VIEW, VALID = PB3 + 0x34, 0x5a       # last Picture Mode list entry opened / selected (byte), valid byte at VIEW+1
GUI_SET = 0x7dbdfbe8                 # GUI set API, call [d2,d3],16, d0 = item, d1 = value
V_SITE, V_OLD, V_RESUME = 0x7e2b8ed1, "42145c103d2130f1d8", 0x7e2b8eda
PM_LIST_PAGE = 3
RAW2GUI = bytes([0xff, 0, 1, 2, 5, 3, 0xff, 0xff])   # raw picture-mode word 1..5 -> GUI value (lib/epl8_plumbing GUI_OF_RAW)
ITEM_SETTER = 0x7dbe28ce          # item setter call target, [d2,d3,a2],16, d0 = item, d1 = value
REC0 = 0x7dc5f698                 # item records, 60 B
REC_PM, REC_GRAIN = 27, 109       # item 0x6f's record, 0x2e1's record


def ui_code(va0, raw2gui):
    """LEVEL (call LEVEL,[d2],8; d0 = mode word -> level), SAVE and LOADC on-change routines (entered by `calls`, frame
    add -8 / ret [],8; use d0, d1, a0, a1 only)."""
    a = Asm(va0)
    def get(idv, el=None):
        a.imm(0xcc, idv); a.e(0x90, 0x00)
        if el is None: a.e(0x04)
        else: a.e(0x85, el)
        a.call(GETTER, D2 | D3, 12)
    def pm_index(tag):                            # d0 = GUI picture-mode value (item 0x6f), 0..NIDX-1, else branch to tag
        a.e(0x80, ID_PM_ITEM); a.call(ITEM_GET, D2 | D3 | A2 | A3, 20)
        a.e(0xa0, NIDX - 1); a.br(0xc5, tag)      # cmp 47,d0 ; bhi tag
    def set_view():                               # VIEW := d0 (both aliases), valid byte; uses a0, d1
        for base in (VIEW, VIEW + UNC):
            a.imm(0xdc, base); a.e(0xf0, 0x50)    # mov base,a0 ; movbu d0,(a0)
            a.e(0x85, VALID); a.e(0xf8, 0x54, 0x01)   # mov 0x5a,d1 ; movbu d1,(1,a0)  (positive imm8: compares equal after movbu)
    def view_index(tag):                          # d0 = VIEW if valid, else item 0x6f; 0..NIDX-1 else branch to tag
        a.imm(0xdc, VIEW); a.e(0xf8, 0x44, 0x01)  # mov VIEW,a0 ; movbu (1,a0),d1
        a.e(0xa5, VALID); a.br(0xc9, tag + "_pm") # cmp 0x5a,d1 ; bne -> item 0x6f
        a.e(0xf0, 0x40); a.br(0xca, tag + "_ck")  # movbu (a0),d0 ; bra check
        a.L(tag + "_pm"); a.e(0x80, ID_PM_ITEM); a.call(ITEM_GET, D2 | D3 | A2 | A3, 20)
        a.L(tag + "_ck"); a.e(0xa0, NIDX - 1); a.br(0xc5, tag)
    # ---- LEVEL ----
    a.L("LEVEL")
    a.e(0x82)                                     # mov d0,d2   (job mode word)
    get(ID_MODE); a.e(0xa8); a.br(0xc9, "lv_z")   # cmp d2,d0 ; bne zero   (not the current mode)
    get(ID_SLOT)
    a.e(0x28, 0xff); a.e(0xa0, 17); a.br(0xc5, "lv_raw")   # add -1 ; cmp 17 ; bhi -> stock mode
    a.e(0x28, 29); a.br(0xca, "lv_idx")           # add 29,d0 -> 28 + slot ; bra
    a.L("lv_raw")
    a.e(0xaa, 0x05); a.br(0xc5, "lv_z")           # cmp 5,d2 ; bhi zero
    a.imm(0xdc, raw2gui); a.e(0x88); a.e(0xf1, 0x60); a.e(0xf0, 0x40)   # mov RAW2GUI,a0 ; mov d2,d0 ; add d0,a0 ; movbu (a0),d0
    a.e(0xa0, NIDX - 1); a.br(0xc5, "lv_z")
    a.L("lv_idx")
    a.e(0xf1, 0xe1)                               # mov d0,a1
    a.e(0xfc, 0xa4, *struct.pack("<I", PB3))      # mov (PB3),d0
    a.imm(0xc8, MAGIC3); a.br(0xc9, "lv_z")
    a.imm(0xdc, PB3 + 4); a.e(0xf1, 0x74); a.e(0xf0, 0x40)   # mov PB3+4,a0 ; add a1,a0 ; movbu (a0),d0
    a.e(0xa0, 4); a.br(0xc5, "lv_z")
    a.e(0xdf, 0x80, 0x08)                         # ret [d2],8
    a.L("lv_z"); a.e(0x00); a.e(0xdf, 0x80, 0x08)
    a.align()
    # ---- SAVE (item 0x2e1 on-change) ----
    a.L("SAVE")
    a.e(0xf8, 0xfe, 0xf8)                         # add -8,sp
    view_index("sv_x"); a.e(0x42, 0x04)           # mov d0,(4,sp)
    get(ID_GRAIN, EL_GRAIN)                       # d0 = the row's value
    a.e(0xa0, 4); a.br(0xc5, "sv_x")
    a.e(0x81)                                     # mov d0,d1   (value)
    a.br(0xca, "sv_go")                           # bra (the exit sits here, in short-branch range)
    a.L("sv_x"); a.e(0x00); a.e(0xdf, 0x00, 0x08) # clr d0 ; ret [],8
    a.L("sv_go")
    a.e(0xfc, 0xa4, *struct.pack("<I", PB3))      # mov (PB3),d0
    a.imm(0xc8, MAGIC3); a.br(0xc8, "sv_m")
    a.e(0x00)                                     # first use: all levels Off (cached + uncached)
    for base in (PB3 + 4, PB3 + 4 + UNC):
        a.imm(0xdc, base)
        for k in range(0, NIDX, 4): a.e(0xf8, 0x10, k)   # mov d0,(k,a0)
    a.imm(0xcc, MAGIC3)
    a.imm(0xdc, PB3); a.e(0x60)
    a.imm(0xdc, PB3 + UNC); a.e(0x60)
    a.L("sv_m")
    a.e(0x58, 0x04)                               # mov (4,sp),d0   (index)
    a.imm(0xdc, PB3 + 4); a.e(0xf1, 0x60); a.e(0xf0, 0x54)        # movbu d1,(a0)
    a.imm(0xdc, PB3 + 4 + UNC); a.e(0xf1, 0x60); a.e(0xf0, 0x54)
    a.e(0x00); a.e(0xdf, 0x00, 0x08)
    # ---- LOADC (item 0x6f on-change): stock routine first, then show this mode's level ----
    a.L("LOADC")
    a.e(0xf8, 0xfe, 0xf8)
    a.call(PM_CB + 3, 0, 4)                       # call 0x7dbe7000,[],4  (stock 0x7dbe6ffd after its add -4,sp)
    pm_index("ld_x")
    set_view()                                    # OK / sweep: the row follows the current mode again
    a.e(0xf1, 0xe1)                               # mov d0,a1
    a.e(0x04)                                     # clr d1
    a.e(0xfc, 0xa4, *struct.pack("<I", PB3))
    a.imm(0xc8, MAGIC3); a.br(0xc9, "ld_set")
    a.imm(0xdc, PB3 + 4); a.e(0xf1, 0x74); a.e(0xf0, 0x44)        # add a1,a0 ; movbu (a0),d1
    a.e(0xa5, 0x04); a.br(0xc7, "ld_set"); a.e(0x04)              # cmp 4,d1 ; bls ; clr d1
    a.L("ld_set")
    a.e(0x2c, *struct.pack("<H", GRAIN_ITEM))
    a.call(ITEM_SETTER, D2 | D3 | A2, 16)
    a.L("ld_x"); a.e(0x00); a.e(0xdf, 0x00, 0x08)
    # ---- VLOAD: call VLOAD,[d2,d3,a2,a3],20 ; d0 = GUI picture-mode value of the page being opened ----
    a.L("VLOAD")
    a.e(0xa0, NIDX - 1); a.br(0xc5, "vl_x")
    set_view()
    a.e(0xf1, 0xe1); a.e(0x04)                    # mov d0,a1 ; clr d1
    a.e(0xfc, 0xa4, *struct.pack("<I", PB3))
    a.imm(0xc8, MAGIC3); a.br(0xc9, "vl_set")
    a.imm(0xdc, PB3 + 4); a.e(0xf1, 0x74); a.e(0xf0, 0x44)        # add a1,a0 ; movbu (a0),d1
    a.e(0xa5, 0x04); a.br(0xc7, "vl_set"); a.e(0x04)
    a.L("vl_set")
    a.e(0x2c, *struct.pack("<H", GRAIN_ITEM))     # mov 0x2e1,d0
    a.call(GUI_SET, D2 | D3, 16)
    a.L("vl_x"); a.e(0xdf, 0xf0, 0x14)            # ret [d2,d3,a2,a3],20
    # ---- VIEWH: hook V (menu matcher). d0 = highlighted value; d2, a2, a3 and the stack must survive ----
    a.L("VIEWH")
    a.e(0x42, 0x14)                               # mov d0,(20,sp)   (stock)
    a.e(0x5c, 0x10); a.e(0xf8, 0x04, 0x48)        # mov (16,sp),a0 ; mov (72,a0),d1   (controller page)
    a.e(0xa5, PM_LIST_PAGE); a.br(0xc9, "vh_r")   # cmp 3,d1 ; bne resume
    a.calll("VLOAD", D2 | D3 | A2 | A3, 20)
    a.L("vh_r")
    a.e(0x5c, 0x10); a.e(0x3d); a.e(0x21, 0x30); a.e(0xf1, 0xd8)   # stock: mov (16,sp),a0 ; mov sp,a1 ; add 48,a1 ; mov a2,d0
    a.jmp(V_RESUME)
    a.align()
    return a.done(), {k: va0 + a.lab[k] for k in ("LEVEL", "SAVE", "LOADC", "VLOAD", "VIEWH")}


def main():
    va0 = B + OFF
    cv = json.load(open(os.path.join(HERE, "patch", "caves_epl8_v24a.json")))
    p0 = stock_p0()
    assert "GRAIN" not in cv["blocks"] and "LUI" not in cv["blocks"]
    for k, b in cv["blocks"].items():
        e = b["file_off"] + len(bytes.fromhex(b["hex"]))
        assert e <= OFF or b["file_off"] >= LIMIT, "overlaps base block %s" % k
        assert e <= UI_OFF or b["file_off"] >= UI_LIMIT, "base block %s in the UI run" % k
    ew = list(cv["extra_writes"])
    u32 = lambda v: struct.pack("<I", v).hex()
    VA_UI = B + UI_OFF
    blob = bytearray()
    def put(data, align=4):
        while len(blob) % align: blob.append(0)
        o = len(blob); blob.extend(data); return VA_UI + o
    # RAW2GUI table, then code (their addresses do not depend on the rest)
    r2g = put(RAW2GUI)
    ucode, UL = ui_code(VA_UI + len(blob), r2g)
    assert put(ucode) == UL["LEVEL"]
    code, L = build(va0, UL["LEVEL"])
    assert OFF + len(code) <= LIMIT, len(code)
    # labels and value list
    txt = [put(s.encode() + b"\0", 1) for s in LABELS]
    vlist = put(b"".join(struct.pack("<IIi", v, 5, t) if False else struct.pack("<iII", v, 5, t) for v, t in enumerate(txt)))
    gval = put(struct.pack("<5h", 0, 1, 2, 3, 4), 2)
    cv["blocks"]["GRAIN"] = {"file_off": OFF, "hex": code.hex()}
    for k, (site, old) in SITES.items():
        n = len(bytes.fromhex(old))
        new = bytes([0xdc]) + struct.pack("<i", L["G" + k] - site) + b"\xcb" * (n - 5)
        ew.append({"va": site, "old": old, "new": new.hex(), "what": "v27e grain: site %s -> G%s" % (k, k)})
    for name, (cpe, vde, ile) in PAGES.items():
        c = struct.unpack_from("<9I", p0, cpe - B); v = struct.unpack_from("<5I", p0, vde - B); il = struct.unpack_from("<3I", p0, ile - B)
        assert c[1] == 3 and c[2] == il[0], name
        rows_old, nrow = v[1], v[2]; pops_old, npop = c[3], c[4]; items_old, nitem = il[1], il[2]
        items = list(struct.unpack_from("<%dH" % nitem, p0, items_old - B))
        rows = bytearray(p0[rows_old - B:rows_old - B + 36 * nrow])
        assert [struct.unpack_from("<I", rows, 36 * i)[0] for i in range(nrow)] == items, name
        g = bytearray(rows[36:72])                          # the page's Sharpness row as template
        struct.pack_into("<I", g, 0, GRAIN_ITEM); struct.pack_into("<HH", g, 4, 4, LABEL_ID)
        struct.pack_into("<II", g, 12, vlist, 5); struct.pack_into("<I", g, 20, 0)   # no help text
        struct.pack_into("<II", g, 28, vlist, 5)
        rows_new = put(rows + g)
        pops_new = put(p0[pops_old - B:pops_old - B + 12 * npop] + struct.pack("<IHHI", 0, GRAIN_ITEM, 0, 0))
        items_new = put(struct.pack("<%dH" % (nitem + 1), *(items + [GRAIN_ITEM])), 2)
        ew.append({"va": vde + 4, "old": u32(rows_old) + u32(nrow), "new": u32(rows_new) + u32(nrow + 1), "what": "v27e: %s view rows + Grain" % name})
        ew.append({"va": cpe + 12, "old": u32(pops_old) + u32(npop), "new": u32(pops_new) + u32(npop + 1), "what": "v27e: %s popups + Grain" % name})
        ew.append({"va": ile + 4, "old": u32(items_old) + u32(nitem), "new": u32(items_new) + u32(nitem + 1), "what": "v27e: %s cursor items + Grain" % name})
    assert UI_OFF + len(blob) <= UI_LIMIT and all(b == 0xff for b in p0[UI_OFF:UI_OFF + len(blob)])
    cv["blocks"]["LUI"] = {"file_off": UI_OFF, "hex": bytes(blob).hex()}
    # 0x2e1: allowed values 0..4 ; on-change SAVE.  Item 0x6f on-change -> LOADC (stock routine first).
    assert p0[ATTR - B:ATTR - B + 20].hex() == "e1028000a8a7ca7d000000001e00020001040000"
    ew.append({"va": ATTR + 4, "old": u32(0x7dcaa7a8), "new": u32(gval), "what": "v27e: item 0x2e1 allowed values -> 0..4"})
    ew.append({"va": ATTR + 12, "old": "1e00", "new": "0a00", "what": "v27e: item 0x2e1 allowed-value byte count 30 -> 10"})
    r109, r27 = REC0 + 60 * REC_GRAIN, REC0 + 60 * REC_PM
    assert p0[r109 - B:r109 - B + 60] == struct.pack("<I", 0x2e1) + bytes(56)
    assert struct.unpack_from("<I", p0, r27 - B)[0] == ID_PM_ITEM and struct.unpack_from("<I", p0, r27 + 24 - B)[0] == PM_CB
    assert p0[PM_CB - B:PM_CB - B + 5].hex() == "f8fefc806f"          # add -4,sp ; mov 111,d0
    ew.append({"va": r109 + 24, "old": u32(0), "new": u32(UL["SAVE"]), "what": "v27e: item 0x2e1 on-change -> SAVE"})
    vnew = bytes([0xdc]) + struct.pack("<i", UL["VIEWH"] - V_SITE) + b"\xcb" * 4
    assert p0[V_SITE - B:V_SITE - B + 9].hex() == V_OLD
    ew.append({"va": V_SITE, "old": V_OLD, "new": vnew.hex(), "what": "v27e: menu matcher -> VIEWH (Picture Mode list: row follows the opened page)"})
    ew.append({"va": r27 + 24, "old": u32(PM_CB), "new": u32(UL["LOADC"]), "what": "v27e: item 0x6f on-change -> LOADC (calls stock 0x7dbe6ffd first)"})
    cv["extra_writes"] = ew
    cv["extra_strings"] = [{"id": LABEL_ID, "text": "Grain", "stock_sha256": string_sha(LABEL_ID),
                            "what": "v27e: Grain row label (donor: panorama print size)"}]
    cv["film_grain"] = {"doc": "102/105", "row": {"item": hex(GRAIN_ITEM), "pages": list(PAGES)}, "gain": GAIN,
                        "per_mode": {"block": hex(PB3), "magic": hex(MAGIC3), "index": "GUI picture-mode value"},
                        "labels": dict({k: hex(v) for k, v in L.items()}, **{k: hex(v) for k, v in UL.items()})}
    cv["edits"] = cv["edits"] + ["v27e grain per picture mode: block GRAIN (%d B) at file 0x%x, 8 hook sites; block LUI (%d B) at file 0x%x" % (len(code), OFF, len(blob), UI_OFF)]
    out = os.path.join(HERE, "dev", "caves", "caves_epl8_v27e.json")
    json.dump(cv, open(out, "w"), indent=1)
    print("wrote", out, "GRAIN", len(code), "LUI", len(blob), " ".join("%s=%s" % (k, hex(v)) for k, v in list(L.items()) + list(UL.items())))


if __name__ == "__main__":
    main()
