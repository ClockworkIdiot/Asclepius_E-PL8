#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
# Copyright (C) 2026 ClockworkIdiot
"""dlog2 = DLOG stage 2 test build (doc 118): release v29d + DLOG (tools/dlog.py) + a J. Utility menu row.

Diagnostic only, not for release.
- Menu: "Diagnostic Log" row (Off / Basic / Verbose) appended to Custom Menu J. Utility (page 0x84f, page entry
  0x7e62832c: count 10 -> 11, records relocated from 0x7e628074). Item 0x2e0 (element 4 of setting 0x84f9, spare
  WB compensation, doc 105), attribute record 0x7dcabeb4 allowed list -> s16 0..2. Label and help: donor string
  1694 (PictBridge panorama paper name) -> "Diagnostic Log". Values are ASCII (type 5, as Warning Level's list).
- FILEFGND loop-head hook 0x7de7e06e -> FLUSH (dlog.py): reads the level, clears the buffer on a change, writes
  C:\\EPL8LOG.BIN (48-byte header + records) when there are new records (every 4th such pass; max 8 failed fopens).
- Test logger at site A (job constructor, 0x7ddbf38b; v29d jumps to GA there): STUBA logs, then jumps to GA with
  every register as it was.
    tag 0x0001 Basic   "still job"  value = job type word, only for still jobs (type & 0xf0 == 0, (type & 0xf00) != 0x100,
                                    the same test as GA)
    tag 0x8002 Verbose "any job"    value = job type word, every job (live view included: fills the buffer in about a minute)
"""
import json, os, struct, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import gen_caves_v27e as V   # noqa: E402  (Asm, B, HERE, stock_p0, string_sha)
import dlog as D             # noqa: E402

B, HERE = V.B, V.HERE
OFF, LIMIT = 0x3e000, 0x3e800
GA_SITE = 0x7ddbf38b
PAGE_J, RECS_J, RECS_J_OLD, NJ = 0x7e62832c, 0x7e628338, 0x7e628074, 10
ROW_TPL = 0x7e62814c                      # J row 6, Touch Screen Settings (two-value row) as template
ITEM, ATTR, LABEL = 0x2e0, 0x7dcabeb4, 1694
ATTR_OLD = struct.pack("<H", ITEM).hex() + "8000a8a7ca7d000000001e00020001040000"
NULLP = 0x7e625174                        # the "no data" pointer every type-4 field carries
VALUES = ((0, b"Off"), (1, b"Basic"), (2, b"Verbose"))
TAG_STILL, TAG_JOB = 0x0001, 0x8002
# dlog2b (camera result of dlog2, doc 118): the rows shown come from per-variant item-id lists, not the page records.
# Outer list table 0x7e6116cc {u16 list id, u16 n, ptr}; J = list 0x49 -> 14 variant entries at 0x7e61165c
# {u16 variant, u16 count, ptr to u16 item ids (RAM .data copy 0x604a0e4c.., init image + 0x1d685ac0)}.
# The list init 0x7e2fd201 takes the variant with field 0 == 0 and sizes its buffers by the count.
# dlog2c (camera result of dlog2b: row shown, OK / Right do nothing): Right/OK open a value list only for items in the
# controller page's popup list (doc 105). J's controller page entry 0x7e55805c {page 0x3c, 4, list 0x49, popups
# 0x7e557660 x3 ({1,0x800} {0,0x242} {0,0x115}), transitions ...} -> relocated popups + {0, 0x2e0, 0, 0}.
# dlog2d (diagnostic for the menu look): log every GUI list creation. List creator 0x7e2f8738 (d0 = list type,
# a0 = descriptor, (a0) = argument; all 68 callers use `call ...,[d2,d3,a2],16`, so the return address is at (16,sp)).
# Its first 10 bytes `92 9000 04 fc8114054a60`... are replayed by LISTH, which resumes at 0x7e2f8742.
LC_SITE, LC_OLD, LC_BACK = 0x7e2f8738, "92900004fc8014054a60", 0x7e2f8742
TAG_LIST, TAG_LISTCALLER = 0x8101, 0x8102
# dlog2e (dlog2d camera log: opening Touch Screen Settings created no list through 0x7e2f8738): also log the other
# GUI creators, and give our row Touch's transition {1, item, 0, 8, 0x52, 0} to see what screen 0x52 shows for it.
#   (site, replayed bytes, resume, return-address offset at entry, value kind, tags)
EXTRA_CREATORS = ((0x7e2f86f0, "93829a0000", 0x7e2f86f5, 16, "d0a0", 0x8103, 0x8104),       # 40-type table 0x7e60d31c
                  (0x7e2f8775, "4704938683", 0x7e2f877a, 24, "d0d1", 0x8105, 0x8106),       # 4-type table 0x7e60d4b4
                  (0x7e2f87b6, "93f897049000", 0x7e2f87bc, 24, "d0d1", 0x8107, 0x8108))     # 5-type table 0x7e60d4d4
TR_J, NTR_J = 0x7e555e24, 9                 # J controller page entry +20 / +24
# dlog2f (dlog2e camera log: Touch's page = screen request (8, 0x52) -> screen entry {0x52, view 5, item 0x1aa, 0x1b,
# 0x18, 0} in the type-8 screen table -> creator 86f0 type 5 on item 0x1aa). Our own page: the type-8 table
# (table of tables 0x7e6230a8 entry 0 = {8, 0x7e61fe38, 240}, linear search by id, bound = count) relocated to the
# boot-loaded free run 0x7da58010.. (doc 68) with {0x1e0, 5, 0x2e0, 0x1b, 0x18, 0} appended (Touch's other fields), and
# {1, 0x2e0, 0, 8, 0x1e0, 0} appended to BOTH J transition tables (+20/+24 for 0x7e2b7d73, +28/+32 for 0x7e2b8204 OK,
# 0x7e2b7f55, 0x7e2b8063). No popup (both keys open the page, user 01:00). Flush fixes on, EPL8LOG.DAT.
TR2_J, NTR2_J = 0x7e555efc, 8               # J controller page entry +28 / +32
# dlog2g (dlog2f review): the page's text comes from field 4 = viewKind in explanation_tbl 0x7e65bcf8 (50 x 24 B
# {u16 key, u16 0, title rec ptr, count, labels ptr, help ptr, guide ptr}; only reader 0x7e377b4b `add imm32,a2`, bound
# `cmp 50,d3` at 0x7e377b74). Touch = key 0x18 (title "Touch Screen Settings", Off/On, Touch help). dlog2g relocates the
# table into DLOGSCR with key 0x32 appended: title {4, 1694, null}, count 3, labels = VALS (type-5 ASCII), help = 3
# type-5 ASCII lines, Touch's guide (Back / Set); the screen entry's field 4 -> 0x32.
EXPL, NEXPL, EXPL_SITE, EXPL_BOUND, EXPL_KEY = 0x7e65bcf8, 50, 0x7e377b4b, 0x7e377b74, 0x32
EXPL_NULL = 0x7e65a7f8                      # the "no data" pointer explanation records carry
# Help lines: at most 32 characters (the viewer widens type-5 text into 66-byte buffers); user 01:13: Basic/Verbose
# must remind that the log is raw data and needs decoding.
HELP = ((0, b"No diagnostic log."), (1, b"Basic log (raw, needs decoding)"), (2, b"Full log (raw, needs decoding)"))
assert all(len(t) <= 32 for v, t in HELP)
TT, SCR8, NSCR8, SCR_ID = 0x7e6230a8, 0x7e61fe38, 240, 0x1e0
SCR_OFF, SCR_LIMIT = 0xe6ff0, 0xeefe0       # VA 0x7da58010 .. 0x7da60000 (doc 68: main load, unreferenced)
CPE_J, POPS_J, NPOP_J = 0x7e55805c, 0x7e557660, 3
VAR_J, NVAR, DATA_DELTA = 0x7e61165c, 14, 0x7db26c9c - 0x604a11dc


def build(va0, p0, ga, addrs, variants=False, popup=False, listlog=False, touchtest=False, page=False):
    a = V.Asm(va0)
    D.emit_put_routines(a)
    D.emit_flush_hook(a, addrs.get("PATH", 0), addrs.get("MODE", 0), fixes=page)   # dlog2..2e: as camera-tested
    # ---- STUBA: test logger in front of GA ----
    a.L("STUBA")
    a.e(0xf8, 0xfe, 0xf4); a.e(0x42, 0x04); a.e(0x43, 0x08)    # add -12,sp ; mov d0,(4,sp) ; mov a0,(8,sp)
    a.e(0xf1, 0xec); a.e(0xf0, 0x60)                           # mov d3,a0 ; movhu (a0),d0   job type
    a.e(0xf8, 0xe0, 0xf0); a.br(0xc9, "s_notstill")            # and 240,d0 ; bne
    a.e(0xf0, 0x60); a.e(0xfa, 0xe0, 0x00, 0x0f)               # movhu (a0),d0 ; and 3840,d0
    a.e(0xfa, 0xc8, 0x00, 0x01); a.br(0xc8, "s_notstill")      # cmp 256,d0 ; beq   (thumbnail)
    a.e(0x58, 0x04); a.e(0x5c, 0x08); a.e(0xf8, 0xfe, 0x0c)    # restore d0, a0 ; add 12,sp
    D.put(a, TAG_STILL, bytes([0xf1, 0xec, 0xf0, 0x60]))       # value = movhu (d3)
    a.br(0xca, "s_any")
    a.L("s_notstill")
    a.e(0x58, 0x04); a.e(0x5c, 0x08); a.e(0xf8, 0xfe, 0x0c)
    a.L("s_any")
    D.put(a, TAG_JOB, bytes([0xf1, 0xec, 0xf0, 0x60]))
    a.jmp(ga)
    if listlog:
        a.L("LISTH")
        # value = type << 16 | arg
        # clr d0 ; mov (12,sp),a0 ; cmp 0,a0 ; beq +4 (skip the read if a0 is 0) ; movhu (a0),d0 ;
        # mov (4,sp),d1 ; asl 16,d1 ; add d1,d0
        D.put(a, TAG_LIST, bytes([0x00, 0x5c, 0x0c, 0xb0, 0x00, 0xc8, 0x04, 0xf0, 0x60,
                                  0x59, 0x04, 0xf8, 0xc1, 0x10, 0xe4]))
        D.put(a, TAG_LISTCALLER, bytes([0x58, 0x20]))       # mov (32,sp),d0   (return address: (16,sp) at entry)
        a.e(*bytes.fromhex(LC_OLD))                          # replayed stock instructions
        a.jmp(LC_BACK)
    if touchtest:
        for k, (site, old, back, ra, kind, t1, t2) in enumerate(EXTRA_CREATORS):
            a.L("CRH%d" % k)
            if kind == "d0a0":    # value = d0 << 16 | movhu (a0) (skipped if a0 = 0)
                load = bytes([0x00, 0x5c, 0x0c, 0xb0, 0x00, 0xc8, 0x04, 0xf0, 0x60, 0x59, 0x04, 0xf8, 0xc1, 0x10, 0xe4])
            else:                 # value = d0 << 16 | (d1 & 0xffff): mov (8,sp),d0 ; exthu d0 ; mov (4,sp),d1 ; asl 16,d1 ; add d1,d0
                load = bytes([0x58, 0x08, 0x1c, 0x59, 0x04, 0xf8, 0xc1, 0x10, 0xe4])
            D.put(a, t1, load)
            D.put(a, t2, bytes([0x58, ra + 16]))             # caller: return address at (ra,sp) on entry
            a.e(*bytes.fromhex(old))
            a.jmp(back)
    # ---- data ----
    a.align(4)
    a.L("VALS")
    vals_at = len(a.c)
    a.e(*bytes(12 * len(VALUES)))                              # patched below
    strs = []
    for v, s in VALUES:
        strs.append(len(a.c)); a.e(*(s + b"\0"))
    a.align(2)
    a.L("ALLOWED"); a.e(*struct.pack("<3h", 0, 1, 2))
    a.align(4)
    a.L("RECS")
    recs_at = len(a.c)
    a.e(*p0[RECS_J_OLD - B:RECS_J_OLD - B + 36 * NJ])          # the ten stock J rows, unchanged
    row = bytearray(p0[ROW_TPL - B:ROW_TPL - B + 36])
    struct.pack_into("<IIHHIHHI", row, 0, len(VALUES) << 16 | ITEM, len(VALUES), 4, LABEL, NULLP, 4, LABEL, NULLP)
    a.e(*row)                                                  # +24 / +32 lists patched below
    if variants:                                               # J item lists + 0x2e0, one per variant
        for k in range(NVAR):
            vid, cnt, ptr = struct.unpack_from("<HHI", p0, VAR_J + 8 * k - B)
            ids = p0[ptr + DATA_DELTA - B:ptr + DATA_DELTA - B + 2 * cnt]
            a.align(2); a.L("JV%d" % k); a.e(*(ids + struct.pack("<H", ITEM)))
    if page:
        new = struct.pack("<6I", 1, ITEM, 0, 8, SCR_ID, 0)
        a.align(4); a.L("TRANS1"); a.e(*(p0[TR_J - B:TR_J - B + 24 * NTR_J] + new))
        a.align(4); a.L("TRANS2"); a.e(*(p0[TR2_J - B:TR2_J - B + 24 * NTR2_J] + new))
    if touchtest:
        a.align(4); a.L("TRANS")
        a.e(*(p0[TR_J - B:TR_J - B + 24 * NTR_J] + struct.pack("<6I", 1, ITEM, 0, 8, 0x52, 0)))
    if popup:
        a.align(4); a.L("POPS")
        a.e(*(p0[POPS_J - B:POPS_J - B + 12 * NPOP_J] + struct.pack("<IHHI", 0, ITEM, 0, 0)))
    a.L("PATH"); a.e(*(D.PATH if touchtest or page else D.PATH_V1))   # dlog2e on: EPL8LOG.DAT
    a.L("MODE"); a.e(*D.MODE)
    code = bytearray(a.done())
    vals_va = va0 + vals_at
    for i, (v, s) in enumerate(VALUES):
        struct.pack_into("<iHHI", code, vals_at + 12 * i, v, 5, 0, va0 + strs[i])
    r = recs_at + 36 * NJ
    struct.pack_into("<I", code, r + 24, vals_va); struct.pack_into("<I", code, r + 28, 0)
    struct.pack_into("<I", code, r + 32, vals_va)
    return bytes(code), a


def main(variants=any(f in sys.argv for f in ("--variants", "--popup", "--listlog", "--touchtest")),
         popup=any(f in sys.argv for f in ("--popup", "--listlog", "--touchtest")),
         listlog="--listlog" in sys.argv or "--touchtest" in sys.argv, touchtest="--touchtest" in sys.argv,
         page="--page" in sys.argv or "--page2" in sys.argv, page2="--page2" in sys.argv):
    if page:
        variants, popup, listlog, touchtest = True, False, False, False
    va0 = B + OFF
    p0 = V.stock_p0()
    cv = json.load(open(os.path.join(HERE, "patch", "caves_epl8_v29d.json")))
    ga = int(cv["film_grain"]["labels"]["GA"], 16)
    _, a = build(va0, p0, ga, {}, variants, popup, listlog, touchtest, page)
    addrs = {"PATH": a.addr("PATH"), "MODE": a.addr("MODE")}
    code, a = build(va0, p0, ga, addrs, variants, popup, listlog, touchtest, page)
    assert (a.addr("PATH"), a.addr("MODE")) == (addrs["PATH"], addrs["MODE"])
    assert OFF + len(code) <= LIMIT, len(code)
    assert all(x == 0xff for x in p0[OFF:LIMIT]), "DLOG range not blank in stock"
    for k, b in cv["blocks"].items():
        e = b["file_off"] + len(bytes.fromhex(b["hex"]))
        assert e <= OFF or b["file_off"] >= LIMIT, "overlaps block %s" % k
    u32 = lambda v: struct.pack("<I", v).hex()
    vai = lambda w: int(w["va"], 16) if isinstance(w["va"], str) else w["va"]
    # stock checks
    assert p0[D.SITE - B:D.SITE - B + 7].hex() == D.SITE_OLD
    pj = struct.unpack_from("<5I", p0, PAGE_J - B)
    assert pj == (NJ << 16 | 0x84f, 4 | 1846 << 16, NULLP, RECS_J_OLD, 0x7e6281dc), [hex(x) for x in pj]
    tpl = struct.unpack_from("<9I", p0, ROW_TPL - B)
    assert tpl[0] == 2 << 16 | 0x1aa and tpl[1] == 2, "template row"
    assert p0[ATTR - B:ATTR - B + 20].hex() == ATTR_OLD
    assert struct.unpack_from("<I", p0, 0x7dcbefd0 - B + 4 * ITEM)[0] == D.LEVEL_ELEMENT << 16 | D.LEVEL_SETTING
    # nothing in v29d touches what we change
    touched = {D.SITE: 7, PAGE_J: 4, RECS_J: 4, ATTR + 4: 4, ATTR + 12: 2}
    for w in cv["extra_writes"]:
        lo, hi = vai(w), vai(w) + len(bytes.fromhex(w["old"]))
        for t, n in touched.items():
            assert hi <= t or lo >= t + n, "v29d already writes 0x%x" % t
    assert all(s["id"] != LABEL for s in cv["extra_strings"])
    # site A: v29d's jmp GA -> jmp STUBA
    wa = [w for w in cv["extra_writes"] if vai(w) == GA_SITE]
    assert len(wa) == 1
    old_new = bytes([0xdc]) + struct.pack("<i", ga - GA_SITE) + b"\xcb" * 4
    assert wa[0]["new"] == old_new.hex(), wa[0]["new"]
    wa[0]["new"] = (bytes([0xdc]) + struct.pack("<i", a.addr("STUBA") - GA_SITE) + b"\xcb" * 4).hex()
    wa[0]["what"] += "; dlog2: -> STUBA (logs, then GA)"
    ew = cv["extra_writes"]
    ew.append({"va": D.SITE, "old": D.SITE_OLD,
               "new": (bytes([0xdc]) + struct.pack("<i", a.addr("FLUSH") - D.SITE) + b"\xcb\xcb").hex(),
               "what": "dlog2: FILEFGND loop head -> FLUSH"})
    ew.append({"va": PAGE_J, "old": u32(NJ << 16 | 0x84f), "new": u32((NJ + 1) << 16 | 0x84f),
               "what": "dlog2: J. Utility page count 10 -> 11"})
    ew.append({"va": RECS_J, "old": u32(RECS_J_OLD), "new": u32(a.addr("RECS")),
               "what": "dlog2: J. Utility rows -> copy + Diagnostic Log"})
    ew.append({"va": ATTR + 4, "old": u32(0x7dcaa7a8), "new": u32(a.addr("ALLOWED")),
               "what": "dlog2: item 0x2e0 allowed values -> 0..2"})
    ew.append({"va": ATTR + 12, "old": "1e00", "new": "0600", "what": "dlog2: item 0x2e0 allowed-value byte count 30 -> 6"})
    if variants:
        assert struct.unpack_from("<HHI", p0, 0x7e6116cc + 8 * 9 - B) == (0x49, NVAR, VAR_J)
        for k in range(NVAR):
            vid, cnt, ptr = struct.unpack_from("<HHI", p0, VAR_J + 8 * k - B)
            assert vid == k and p0[ptr + DATA_DELTA - B:ptr + DATA_DELTA - B + 2] == b"\x00\x08", (k, hex(ptr))
            ew.append({"va": VAR_J + 8 * k + 2, "old": struct.pack("<HI", cnt, ptr).hex(),
                       "new": struct.pack("<HI", cnt + 1, a.addr("JV%d" % k)).hex(),
                       "what": "dlog2b: J variant %d item list + 0x2e0 (%d -> %d)" % (k, cnt, cnt + 1)})
        for w in cv["extra_writes"][:-NVAR]:
            assert vai(w) + len(bytes.fromhex(w["old"])) <= VAR_J or vai(w) >= VAR_J + 8 * NVAR, "v29d writes the J variants"
    if popup:
        c = struct.unpack_from("<9I", p0, CPE_J - B)
        assert c[:5] == (0x3c, 4, 0x49, POPS_J, NPOP_J), [hex(x) for x in c]
        assert [struct.unpack_from("<IHHI", p0, POPS_J + 12 * k - B)[:2] for k in range(NPOP_J)] == [(1, 0x800), (0, 0x242), (0, 0x115)]
        for w in cv["extra_writes"]:
            assert vai(w) + len(bytes.fromhex(w["old"])) <= CPE_J + 12 or vai(w) >= CPE_J + 20, "v29d writes J's page entry"
        ew.append({"va": CPE_J + 12, "old": u32(POPS_J) + u32(NPOP_J), "new": u32(a.addr("POPS")) + u32(NPOP_J + 1),
                   "what": "dlog2c: J controller page popups + Diagnostic Log (item 0x2e0)"})
    if page:
        c = struct.unpack_from("<9I", p0, CPE_J - B)
        assert c == (0x3c, 4, 0x49, POPS_J, NPOP_J, TR_J, NTR_J, TR2_J, NTR2_J), [hex(x) for x in c]
        assert struct.unpack_from("<6I", p0, TR_J + 24 * 4 - B) == (1, 0x1aa, 0, 8, 0x52, 0)
        assert struct.unpack_from("<3I", p0, TT - B) == (8, SCR8, NSCR8)
        scr = bytearray(p0[SCR8 - B:SCR8 - B + 24 * NSCR8])
        ids = [struct.unpack_from("<I", scr, 24 * k)[0] for k in range(NSCR8)]
        touch = struct.unpack_from("<6I", scr, 24 * ids.index(0x52))
        assert touch == (0x52, 5, 0x1aa, 0x1b, 0x18, 0) and SCR_ID not in ids
        scr += struct.pack("<6I", SCR_ID, 5, ITEM, 0x1b, EXPL_KEY if page2 else 0x18, 0)
        if page2:   # own explanation entry (title, Off / Basic / Verbose, help), table relocated after the screens
            base = B + SCR_OFF
            assert p0[EXPL_SITE - B:EXPL_SITE - B + 6].hex() == "fcd2" + struct.pack("<I", EXPL).hex()
            assert p0[EXPL_BOUND - B:EXPL_BOUND - B + 2].hex() == "af32"
            ex = p0[EXPL - B:EXPL - B + 24 * NEXPL]
            keys = [struct.unpack_from("<H", ex, 24 * k)[0] for k in range(NEXPL)]
            assert EXPL_KEY not in keys and 0x18 in keys
            touch_e = struct.unpack_from("<HH5I", ex, 24 * keys.index(0x18))
            assert touch_e[3] == 2, touch_e
            def put(b, align=4):
                nonlocal_scr.extend(b"\0" * (-len(nonlocal_scr) % align)); o = len(nonlocal_scr); nonlocal_scr.extend(b); return base + o
            nonlocal_scr = scr
            strs = [put(t + b"\0", 1) for v, t in HELP]
            help_va = put(b"".join(struct.pack("<iHHI", v, 5, 0, sv) for (v, t), sv in zip(HELP, strs)))
            title_va = put(struct.pack("<HHI", 4, LABEL, EXPL_NULL))
            entry = struct.pack("<HH5I", EXPL_KEY, 0, title_va, 3, a.addr("VALS"), help_va, touch_e[6])
            expl_va = put(ex + entry)
            ew.append({"va": EXPL_SITE + 2, "old": struct.pack("<I", EXPL).hex(), "new": struct.pack("<I", expl_va).hex(),
                       "what": "dlog2g: explanation_tbl relocated (+ key 0x32: Diagnostic Log title, Off / Basic / Verbose, help)"})
            ew.append({"va": EXPL_BOUND + 1, "old": "32", "new": "33", "what": "dlog2g: explanation_tbl bound 50 -> 51"})
        assert SCR_OFF + len(scr) <= SCR_LIMIT and all(x == 0xff for x in p0[SCR_OFF:SCR_LIMIT])
        for k, b in cv["blocks"].items():
            e = b["file_off"] + len(bytes.fromhex(b["hex"]))
            assert e <= SCR_OFF or b["file_off"] >= SCR_LIMIT, "overlaps block %s" % k
        for w in cv["extra_writes"]:
            assert vai(w) + len(bytes.fromhex(w["old"])) <= CPE_J + 20 or vai(w) >= CPE_J + 36, "v29d writes J's entry"
            assert vai(w) + len(bytes.fromhex(w["old"])) <= TT + 4 or vai(w) >= TT + 12, "v29d writes the type table"
        cv["blocks"]["DLOGSCR"] = {"file_off": SCR_OFF, "hex": bytes(scr).hex()}
        ew.append({"va": CPE_J + 20, "old": u32(TR_J) + u32(NTR_J) + u32(TR2_J) + u32(NTR2_J),
                   "new": u32(a.addr("TRANS1")) + u32(NTR_J + 1) + u32(a.addr("TRANS2")) + u32(NTR2_J + 1),
                   "what": "dlog2f: J transitions (both tables) + {Diagnostic Log -> screen 0x1e0}"})
        ew.append({"va": TT + 4, "old": u32(SCR8) + u32(NSCR8), "new": u32(B + SCR_OFF) + u32(NSCR8 + 1),
                   "what": "dlog2f: type-8 screen table relocated + {0x1e0, view 5, item 0x2e0} (Touch-style page)"})
    if touchtest:
        c = struct.unpack_from("<9I", p0, CPE_J - B)
        assert (c[5], c[6]) == (TR_J, NTR_J)
        assert struct.unpack_from("<6I", p0, TR_J + 24 * 4 - B) == (1, 0x1aa, 0, 8, 0x52, 0), "Touch transition"
        ew.append({"va": CPE_J + 20, "old": u32(TR_J) + u32(NTR_J), "new": u32(a.addr("TRANS")) + u32(NTR_J + 1),
                   "what": "dlog2e: J transitions + {Diagnostic Log -> action 8, 0x52} (Touch Screen's screen)"})
        for k, (site, old, back, ra, kind, t1, t2) in enumerate(EXTRA_CREATORS):
            n = len(bytes.fromhex(old))
            assert p0[site - B:site - B + n].hex() == old, hex(site)
            for w in cv["extra_writes"]:
                assert vai(w) + len(bytes.fromhex(w["old"])) <= site or vai(w) >= site + n, "v29d writes %x" % site
            ew.append({"va": site, "old": old, "new": (bytes([0xdc]) + struct.pack("<i", a.addr("CRH%d" % k) - site)
                                                       + b"\xcb" * (n - 5)).hex(),
                       "what": "dlog2e: GUI creator %x -> CRH%d (logs 0x%x / 0x%x, Verbose)" % (site, k, t1, t2)})
    if listlog:
        assert p0[LC_SITE - B:LC_SITE - B + 10].hex() == LC_OLD
        for w in cv["extra_writes"]:
            assert vai(w) + len(bytes.fromhex(w["old"])) <= LC_SITE or vai(w) >= LC_SITE + 10, "v29d writes the list creator"
        ew.append({"va": LC_SITE, "old": LC_OLD,
                   "new": (bytes([0xdc]) + struct.pack("<i", a.addr("LISTH") - LC_SITE) + b"\xcb" * 5).hex(),
                   "what": "dlog2d: GUI list creator -> LISTH (logs type/arg and caller, Verbose)"})
    cv["blocks"]["DLOG"] = {"file_off": OFF, "hex": code.hex()}
    cv["extra_strings"] = cv["extra_strings"] + [{"id": LABEL, "text": "Diagnostic Log", "stock_sha256": V.string_sha(LABEL),
                                                  "what": "dlog2: Diagnostic Log row label (donor: panorama print size)"}]
    labels = {k: hex(a.addr(k)) for k in ("PUTB", "PUTV", "FLUSH", "STUBA", "VALS", "ALLOWED", "RECS", "PATH", "MODE")}
    cv["dlog"] = {"doc": "118", "stage": 2, "labels": labels, "state": hex(D.ST), "header": D.HDR, "capacity": D.CAP,
                  "magic": hex(D.MAGIC), "file": "EPL8LOG.BIN", "level_item": hex(ITEM),
                  "tags": {"0x0001": "still job (Basic), value = job type", "0x8002": "any job (Verbose), value = job type"}}
    cv["edits"] = cv["edits"] + ["dlog2 test: DLOG block %d B, J. Utility Diagnostic Log row, site A logger (diagnostic only)" % len(code)]
    if variants:
        cv["dlog"]["menu_variants"] = "J list 0x49: 0x2e0 appended in all %d variants" % NVAR
        cv["edits"][-1] = cv["edits"][-1].replace("dlog2 test", "dlog2b test") + "; J variant item lists"
    if page:
        cv["dlog"]["menu_page"] = "Diagnostic Log opens its own Touch-style page: screen 0x1e0 (type-8 table relocated to 0x7da58010)"
        cv["dlog"]["file"] = "EPL8LOG.DAT"
        cv["edits"][-1] = cv["edits"][-1].replace("dlog2b test", "dlog2f test") + "; own Touch-style page (screen 0x1e0); flush fixes"
    if touchtest:
        cv["dlog"]["file"] = "EPL8LOG.DAT"
        cv["dlog"]["tags"].update({"0x8103": "creator 86f0 (Verbose): type << 16 | arg", "0x8104": "caller of creator 86f0",
                                   "0x8105": "creator 8775 (Verbose): d0 << 16 | d1", "0x8106": "caller of creator 8775",
                                   "0x8107": "creator 87b6 (Verbose): d0 << 16 | d1", "0x8108": "caller of creator 87b6"})
        cv["dlog"]["touch_test"] = "Diagnostic Log row has Touch Screen's transition (action 8, 0x52)"
    if listlog:
        cv["dlog"]["tags"].update({"0x8101": "GUI list created (Verbose), value = type << 16 | argument",
                                   "0x8102": "caller of that list creation (Verbose), value = return address"})
        cv["edits"][-1] = cv["edits"][-1].replace("dlog2b test", "dlog2e test" if touchtest else "dlog2d test") + \
            "; GUI list-creation log" + ("; other creators logged; Touch transition test" if touchtest else "")
    if popup:
        cv["dlog"]["menu_popup"] = "J controller page 0x7e55805c: popup {0, 0x2e0} added"
        cv["edits"][-1] = cv["edits"][-1].replace("dlog2b test", "dlog2c test") + "; J popup"
    if page2:
        cv["edits"][-1] = cv["edits"][-1].replace("dlog2f test", "dlog2g test") + "; own explanation entry 0x32"
        cv["dlog"]["menu_page"] += "; own explanation entry 0x32 (title Diagnostic Log, Off / Basic / Verbose, help)"
    name = "caves_epl8_dlog2g.json" if page2 else "caves_epl8_dlog2f.json" if page else "caves_epl8_dlog2e.json" if touchtest else "caves_epl8_dlog2d.json" if listlog else "caves_epl8_dlog2c.json" if popup else "caves_epl8_dlog2b.json" if variants else "caves_epl8_dlog2.json"
    out = os.path.join(HERE, "dev", "caves", name)
    json.dump(cv, open(out, "w"), indent=1)
    print("wrote", out, "DLOG", len(code), "B", " ".join("%s=%s" % kv for kv in labels.items()))


if __name__ == "__main__":
    main()
