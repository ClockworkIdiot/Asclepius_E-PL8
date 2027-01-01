#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
# Copyright (C) 2026 ClockworkIdiot
"""gen_caves_v0_2_03_reset.py - writes caves_epl8_v0.2.03h.json = v0.2.03g + "Reset Picture Modes" on the camera's page Reset/Myset (project doc 150). New block RPM, table in block DLOGSCR.

The page (user, 30 Dec 2026): Myset1 to Myset4, "Reset Camera Settings" (stock's row "Reset", its function unchanged), "Reset Picture Modes" (new).
The new row opens a page of its own, No / Yes, as Diagnostic Log does. Yes and OK: every look and the five stock modes go back to their defaults.
What the reset does was all there: RALLB2, the reset after flashing (build option), which clears
  - Contrast, Sharpness, Saturation, Gradation, Color Filter, Monochrome Color (a look with a default toning gets that one) and the two strengths,
  - Grain Intensity, Grain Type, Halation,
  - split toning, Blacks, Whites, Base Curve, Channel Swap (Z67H) and the 12 colours of the H/S/L Wheel (HZ67).
It leaves "no entry loaded" behind, for the picture-mode change that follows it after flashing. Here nothing follows, so the camera's own on-change routine of the
picture mode (record 27, +24, with all our additions) is called once: it loads the entry of the mode that is set, and live view and the panel follow.
Not touched: the picture mode that is set, Mysets, everything else of the camera.
A first version of this row was in v35f to v35t (Custom Menu J, tested on the camera) ; its screen record 0x1e3 {item 0x2fb, explanation key 0x33} is still in the table.
Item 0x2fb is taken out of every list for Myset, Reset and mode dial, so that only this page can set it.
Log: Basic 0x060e (from the reset itself), 0x0634 (done).
Usage: normally through build_caves.py
"""
import json, os, struct, sys
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, os.path.join(HERE, "tools"))
from mn103asm import TextAsm, roundtrip
import gen_caves_v35a as S2
import gen_caves_v35t_bootreset as BR
V, G2 = S2.V, __import__("gen_caves_dlog2")
B = 0x7d971020
OFF, LIMIT = 0x3f3e8, 0x3f868                               # free since the look engine of v44a
XOFF, XLIMIT = 0xe6ff0, 0xe7800                             # inside block DLOGSCR: the first part of the old copy of the camera's screen table ; the table of explanation pages goes there
ITEM, REC, SCREEN, KEY = S2.RA_ITEM, S2.RA_REC, S2.RA_SCR, S2.RA_KEY          # 0x2fb, 131, 0x1e3, 0x33
CAMERA, MODES = (2361, "Reset Camera Settings"), (2362, "Reset Picture Modes")   # strings: help for a lever that this camera does not have
VALUES, HELP = ("No", "Yes"), ("Keep all settings.", "All looks and modes to default.")
ROWS, TITLE_R = 0x7e650620, 0x7e64c820                      # the page's five rows, 36 bytes each ; the renderer in them
KEYS, KEYS_AT = (0x7e553de4, 0x7e553e5c), 0x7e5577b8        # what Right and OK open, 24 bytes per row ; the two pointers and counts in the page's controller record
LIST, LIST_AT = 0x7e610534, 0x7e6107b4                      # the page's items, in the order of the screen ; pointer and count
ORDER = (1000, 1001, 1002, 1003, 10003, ITEM)               # Myset1 to 4, Reset, ours
TAGS = {"0x0634": "Reset Picture Modes (page Reset/Myset): done, value = entry loaded again (0-4 stock modes, 5-22 look slots 1-18, 255 outside P/A/S/M)"}

CODE = """
; ---- RPM: item 0x2fb has changed (record +24, entered by calls) ----
RPM:    add -8,sp
        call RPM1,[d2,d3,a2,a3],20
        clr d0
        ret [],8

RPM1:   mov ITEM,d0
        call GET,[d2,d3,a2,a3],20
        exth d0
        cmp 1,d0
        bne rp_x
        mov ITEM,d0                     ; back to No first: a Yes that stays would reset again at the next sweep of the settings
        clr d1
        call GUISET,[d2,d3],16
        call RALLB2,[d2,d3,a2,a3],20
        mov (ONMODE),a1                 ; the on-change routine of the picture mode: loads the entry of the mode that is set
        cmp 0,a1
        beq rp_l
        calls (a1)
rp_l:   movbu (ACTIVE),d0
        mov 0x0634,d1
        call PUTB,[],0
rp_x:   ret [d2,d3,a2,a3],20
"""


def main(src="caves_epl8_v0.2.03g.json", out_name="caves_epl8_v0.2.03h.json", tag="v0.2.03h", objdump=os.environ.get("EPL8_OBJDUMP"), mutate=None, order=ORDER, lists=True):
    cv = json.load(open(os.path.join(HERE, "dev", "caves", src))); bl, dl, ew = cv["blocks"], cv["dlog"], cv["extra_writes"]
    p0 = BR.V.stock_p0(); at = lambda a, n: p0[a - B:a - B + n]; u32 = lambda a: struct.unpack_from("<I", p0, a - B)[0]
    find = lambda f: [w for w in ew if f(w)]; one = lambda va: (lambda l: l[0] if len(l) == 1 else sys.exit("no single write at %x" % va))(find(lambda w: w["va"] == va))
    s3 = cv["per_look"]["strengths"]["labels"]
    code = CODE
    for x, y in (mutate or {}).items(): assert code.count(x) == 1, (code.count(x), x); code = code.replace(x, y)
    a = TextAsm(B + OFF, dict(ITEM=ITEM, GET=V.ITEM_GET, GUISET=V.GUI_SET, RALLB2=int(s3["RALLB2"], 16), ONMODE=V.REC0 + 60 * 27 + 24, ACTIVE=S2.PL + 4, PUTB=int(dl["labels"]["PUTB"], 16)), tight=True)
    a.text(code); c = bytearray(a.done())
    if objdump: print("round trip: %d instructions" % roundtrip(a, objdump))
    assert not set(TAGS) & set(dl["tags"])

    def write(va, new, what):
        assert not find(lambda x: x["va"] < va + len(new) and va < x["va"] + len(x["new"]) // 2), hex(va)
        ew.append({"va": va, "old": at(va, len(new)).hex(), "new": bytes(new).hex(), "what": "%s Reset Picture Modes: %s" % (tag, what)})

    def put(data, align=4):
        c.extend(b"\xcb" * (-len(c) % align)); v = B + OFF + len(c); c.extend(data); return v
    # ---- the page Reset/Myset ----
    rows = [at(ROWS + 36 * i, 36) for i in range(5)]; by = {struct.unpack_from("<I", r)[0]: r for r in rows}
    assert list(by) == [10003, 1000, 1001, 1002, 1003] and all(struct.unpack_from("<I", r, 8)[0] == TITLE_R for r in rows) and struct.unpack_from("<HH", by[10003], 4) == (4, 223)
    by[10003] = by[10003][:4] + struct.pack("<HH", 4, CAMERA[0]) + by[10003][8:]
    blank = put(struct.pack("<iIIiII", 0, 0, TITLE_R, 1, 0, TITLE_R))                                            # the row shows no value
    by[ITEM] = struct.pack("<IHHIIIIIII", ITEM, 4, MODES[0], TITLE_R, blank, 2, 0, TITLE_R, 0, 0)
    assert sorted(order) == sorted(by); newrows = put(b"".join(by[i] for i in order))
    vt = bytearray.fromhex(cv["look_pages"]["view_table"]); assert struct.unpack_from("<III", vt) == (0, ROWS, 5)                    # the copy of the page table that the camera reads
    struct.pack_into("<II", vt, 4, newrows, len(order)); cv["look_pages"]["view_table"] = vt.hex()
    assert struct.unpack("<5H", at(LIST, 10)) == (10003, 1000, 1001, 1002, 1003) and struct.unpack("<3I", at(LIST_AT - 4, 12)) == (0, LIST, 5)
    write(LIST_AT, struct.pack("<II", put(struct.pack("<%dH" % len(order), *order), 2), len(order)), "items of the page, in the user's order")
    assert struct.unpack("<4I", at(KEYS_AT, 16)) == (KEYS[0], 5, KEYS[1], 5) and struct.unpack("<5I", at(KEYS_AT - 20, 20)) == (2, 3, 0, 0, 0)
    for t in KEYS: assert [struct.unpack_from("<II", p0, t - B + 24 * i) for i in range(5)] == [(1, i) for i in (10003, 1000, 1001, 1002, 1003)]
    new = [put(at(t, 24 * 5) + struct.pack("<6I", 1, ITEM, 0, 8, SCREEN, 0)) for t in KEYS]                      # Right and OK: both open our page
    write(KEYS_AT, struct.pack("<4I", new[0], 6, new[1], 6), "what Right and OK open")

    # ---- our page: No / Yes with a line of help each ----
    d = bl["DLOGSCR"]; h = bytearray.fromhex(d["hex"]); assert d["file_off"] == XOFF and h[:XLIMIT - XOFF] == at(0x7e61fe38, XLIMIT - XOFF), "the old copy of the screen table is not where it was"
    ps2 = bl["PS2"]; scr = struct.pack("<6I", SCREEN, 5, ITEM, 0x1b, KEY, 0); assert bytes.fromhex(ps2["hex"]).count(scr) == 1
    text = lambda s: put(s.encode() + b"\0", 1)
    assert all(len(s) <= 32 for s in HELP + VALUES + (CAMERA[1], MODES[1]))
    vs, hs = [text(s) for s in VALUES], [text(s) for s in HELP]
    vals = put(b"".join(struct.pack("<iHHI", i, 5, 0, v) for i, v in enumerate(vs))); helps = put(b"".join(struct.pack("<iHHI", i, 5, 0, v) for i, v in enumerate(hs)))
    title = put(struct.pack("<HHI", 4, MODES[0], G2.EXPL_NULL))
    w, wb = one(G2.EXPL_SITE + 2), one(G2.EXPL_BOUND + 1); n = int(wb["new"], 16); assert n == G2.NEXPL + 1 == KEY
    old = struct.unpack("<I", bytes.fromhex(w["new"]))[0]; host = [x for x in bl.values() if x["file_off"] <= old - B < x["file_off"] + len(x["hex"]) // 2]; assert len(host) == 1
    o = old - B - host[0]["file_off"]; ex = bytes.fromhex(host[0]["hex"])[o:o + 24 * n]
    keys = [struct.unpack_from("<H", ex, 24 * i)[0] for i in range(n)]; assert len(ex) == 24 * n and keys[-1] == G2.EXPL_KEY and KEY not in keys
    last = struct.unpack_from("<HH5I", ex, 24 * (n - 1)); ex += struct.pack("<HH5I", KEY, 0, title, len(VALUES), vals, helps, last[6]); assert len(ex) <= XLIMIT - XOFF
    h[:len(ex)] = ex; d["hex"] = h.hex()
    w["new"] = struct.pack("<I", B + XOFF).hex(); w["what"] += " ; %s: + key 0x33 (page Reset Picture Modes)" % tag
    wb["new"] = "%02x" % (n + 1); wb["what"] += " ; %s: bound -> %d" % (tag, n + 1)

    # ---- the item ----
    rec = V.REC0 + 60 * REC; assert at(rec, 60) == struct.pack("<I", ITEM) + bytes(56); at_ = S2.attr_of(p0, ITEM)
    assert at(at_, 20).hex() == struct.pack("<H", ITEM).hex() + "8000a8a7ca7d000000001e00020001040000"
    allowed = put(struct.pack("<2h", 0, 1), 2)
    write(rec + 24, struct.pack("<I", a.addr("RPM")), "item 0x2fb: on-change routine"); write(at_ + 4, struct.pack("<I", allowed), "item 0x2fb: values 0 and 1"); write(at_ + 12, struct.pack("<H", 4), "item 0x2fb: length of that list")
    spots = []
    for tbl, stride in ((0x7dc988c8, 4), (0x7dc8c1e4, 8)):                                                       # lists per mode-dial position, and their presets
        k = 0; seen = set()
        while struct.unpack_from("<H", p0, tbl - B + 12 * k)[0]:
            ptr, cnt = struct.unpack_from("<IH", p0, tbl - B + 12 * k + 4); k += 1
            if ptr in seen: continue
            seen.add(ptr); its = [struct.unpack_from("<H", p0, ptr - B + stride * j)[0] for j in range(cnt)]; assert its.count(ITEM) <= 1 and (ITEM not in its or 0x2fc in its)
            if ITEM in its: spots.append(ptr + stride * its.index(ITEM))
    for l, cnt in ((0x7dc9a89a, 462), (0x7dc9ac36, 452)):                                                        # Mysets
        its = struct.unpack_from("<%dH" % cnt, p0, l - B); assert its.count(ITEM) == 1 and 0x2fc in its; spots.append(l + 2 * its.index(ITEM))
    assert len(spots) == 85
    for s in spots if lists else (): write(s, struct.pack("<H", 0x2fc), "item 0x2fb out of a list for Myset / mode dial (spare 0x2fc)")

    for i, t in (CAMERA, MODES):
        assert i not in [s["id"] for s in cv["extra_strings"]]
        cv["extra_strings"] = cv["extra_strings"] + [{"id": i, "text": t, "stock_sha256": BR.V.string_sha(i), "what": "%s: \"%s\" (string %d, help for a lever this camera does not have)" % (tag, t, i)}]
    for k_, b_ in bl.items(): assert b_["file_off"] + len(b_["hex"]) // 2 <= OFF or b_["file_off"] >= OFF + len(c), k_
    assert OFF + len(c) <= LIMIT and at(B + OFF, len(c)) == b"\xff" * len(c); bl["RPM"] = {"file_off": OFF, "hex": bytes(c).hex()}
    dl["tags"].update(TAGS); dl["tags"]["0x060e"] = dl["tags"]["0x060e"].replace("Reset All Looks (Custom Menu J)", "Reset Picture Modes, or the reset after flashing")
    cv["reset_modes"] = {"doc": "150", "labels": {k: hex(a.addr(k)) for k in ("RPM", "RPM1")}, "rows": hex(newrows), "order": list(order), "explanations": hex(B + XOFF)}
    cv["edits"] = ["%s: page Reset/Myset: Reset Camera Settings, Reset Picture Modes (doc 150)" % tag] + cv["edits"]
    json.dump(cv, open(os.path.join(HERE, "dev", "caves", out_name), "w"), indent=1)
    print("%s: block RPM %d of %d bytes, explanation table %d of %d" % (out_name, len(c), LIMIT - OFF, len(ex), XLIMIT - XOFF))


if __name__ == "__main__":
    main()
