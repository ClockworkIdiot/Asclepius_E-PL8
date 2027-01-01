#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
# Copyright (C) 2026 ClockworkIdiot
"""gen_caves_v0_2_10.py - writes caves_epl8_v0.2.10d.json = v0.2.09a + Custom Menu E > "ISO-Auto Min. Shutter" (project doc 162).

The camera works out time, aperture and ISO in 0x7dea1c2b, for live view and photos. A table record per mode says at which time the ISO starts to rise; for P, A and the art filters that is
"the limit": focal length, 1/30 s and # Slow Limit, never faster than the flash sync limit. Hook MINS (7 bytes at 0x7dea2649) gives another time there, and only there:
  - if the row is not Off, the ISO is on Auto, no flash is in use, and the mode is P, A or an art filter (MODES: the camera's own numbers; movie, SCN, iAUTO, S and M have others);
  - otherwise, and always when Off, the limit as stock worked it out. The limit itself (control block +50), # Slow Limit, sync limit and the flash decision are never touched.
The camera's own code behind it keeps the time between the fastest and slowest of the mode, and goes below it when the highest ISO is reached.
Value: item 0x2fe, a spare the camera stores itself (setting 0x9679, element 12): 0 Off, 1 to 8 = 1/15 to 1/2000 s. Time = (value + 3) * 256. Camera Reset -> 0, Mysets hold it, SCN and iAUTO set it to 0.
On the ART dial position the spare was set to 0, too ; there it now follows # Slow Limit: taken off 15 preset lists, kept in the same bank (3 lists).
Menu: page E gets a 16th row (rows, item lists and pop-ups copied with one more entry). The pop-up looks and turns as Bulb/Time Timer's since v0.2.10c: one value at a time (STYT: look of each item's
pop-up, 0 ; an item that is not in it gets the -2 to +2 scale) and the dial's direction (DIAL). Up = faster, Off below 1/15: ALLOW holds the values from top to bottom. Texts 2358 (name, full in Chinese) and 2359 (help): help for a lever this camera does not have.
Greyed out when ISO-Auto is (video, SCN, iAUTO ...; since v0.2.10d): LOOK gives the camera's check the conditions of item 0xef for our item. It decides nothing itself, so it logs nothing.
Place: code of the service command `exp`, part A, which only prints on the serial port. Both STUBs must stay: with them nothing leads into the three parts any more (doc 161, section 6).
RAM: LAST 0xbda6154c (what was logged), bit 31 of LMASK (cleared at every photo, change of picture mode and power-on). Log: 0x0e00.
Usage: normally through build_caves.py
"""
import hashlib, json, os, struct, sys
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, os.path.join(HERE, "tools"))
import gen_caves_v27e as V
from mn103asm import TextAsm, roundtrip
B, TAG = V.B, "v0.2.10d"
SHOWN = "Asclepius " + TAG                                  # the version on the Firmware screen: the newest step sets it ; a public release needs its own text
ITEM, SETTING, ELEMENT, FILLER = 0x2fe, 0x9679, 12, 0x2fc
AREA, AREA_END, STUB2 = 0x7deac915, 0x7dead5f6, 0x7deaf801
SITE, SITE_OLD = 0x7dea2649, "f86220f0641819"
LAST = 0xbda6154c
NAME, HELP = (2358, "ISO-Auto Min. Shutter"), (2359, "Slowest time before ISO rises.")
TIMES = ("1/15", "1/30", "1/60", "1/125", "1/250", "1/500", "1/1000", "1/2000")
# the camera's numbers for P, A and the art filters: those its own code treats alike at 0x7dea25f0 and 0x7dea2b31
MODES = (3, 4, 69, 70, 71, 72, 73, 74, 85, 86, 91, 96, 145, 163, 181, 194, 196)
PAGE, ROWS, NROW = 0x7e6282c8, 0x7e627ad4, 15               # menu page E
VARS, NVAR = 0x7e61142c, 14                                 # its item lists
CTRL, POPS, NPOP = 0x7e557fa8, 0x7e55751c, 10               # its keys: table of the rows with a pop-up
ATTR, NULLP, OFF_TEXT, RAMINIT = 0x7dcac094, 0x7e625174, 1503, 0x1d685ac0
STYLE, NSTYLE, STYLE_PTR, STYLE_N = 0x7e6283c8, 70, 0x7e3222b2, 0x7e3222ce   # look of the pop-up by item {item, look}: 0 one value, 1 list, 2 and 3 scales ; its reader (pointer, count)
DIAL_PTR, DIAL_N, BULB = 0x7e2fd9d9, 0x7e2fd9ee, 0xad       # items whose dial always turns the same way (a longer copy of the mod since v35u)
GREY, GREY_OLD, GREY_TABLE, NGREY, ISOAUTO = 0x7e050906, "9500040c1c", 0x7e40af5c, 479, 0xef   # the camera's lookup of an item's conditions ; 12 bytes each {u32 item, conditions, count}
BANKS = (0x7dc8fe48, 0x7dc90588, 0x7dc90cc8)                # item 0x2fe in the lists of the ART dial position
PRESETS = (0x7dc7e5e4, 0x7dc7e97c, 0x7dc7ed14, 0x7dc7f0ac, 0x7dc7f444, 0x7dc7f7dc, 0x7dc7fb7c, 0x7dc7ff14, 0x7dc802ac, 0x7dc80644, 0x7dc809dc, 0x7dc80d74, 0x7dc8110c, 0x7dc814a4, 0x7dc8183c)
TAGS = {"0x0e00": "ISO-Auto Min. Shutter: what decides the time at which the ISO rises, value = result << 16 | mode << 8 | row (0 Off, 1 to 8 = 1/15 to 1/2000) ; result 0 the camera's rule (Off), 1 our time, "
                  "2 the camera's rule because of a flash, 3 ISO not on Auto ; each once per photo or change (mode: 3 P, 4 A, 69 and up art filters)"}
CODE = """
STUB:   ret [d2,d3,a2,a3],96            ; the first routine of `exp`: back at once
        .align 4
; ---- MINS: a2 = record of the mode, a0 -> the limit ; out d0 = the record's entry, d1 = the limit or our time. call [d2,d3],28
;      the caller's stack: (4) exposure inputs, (12) set values ----
MINS:   movhu (32,a2),d0                ; what stock did here
        movhu (a0),d1
        exth d0
        exth d1
        cmp 0x6300,d0                   ; the mark for the limit?
        bne mi_x
        mov d0,(4,sp)
        mov d1,(8,sp)
        mov (32,sp),a1
        movbu (3,a1),d2                 ; mode
        mov MODES,a0
        mov MODES+NMODE,d3
mi_m:   movbu (a0),d0
        cmp d2,d0
        beq mi_1
        inc a0
        cmp d3,a0
        bne mi_m
        bra mi_s
mi_1:   mov SETTING,d0
        mov ELEMENT,d1
        mov 0,a0
        call GET,[d2,d3],12
        extbu d0
        asl 8,d2
        cmp 8,d0
        bhi mi_s                        ; not a value of ours: as Off
        or d0,d2                        ; mode << 8 | row
        cmp 0,d0
        beq mi_l
        mov (32,sp),a1
        movbu (6,a1),d1                 ; flash in use
        cmp 1,d1
        bne mi_2
        or 0x20000,d2
        bra mi_l
mi_2:   mov (40,sp),a1
        movhu (2,a1),d1                 ; ISO, 0 = Auto
        cmp 0,d1
        beq mi_3
        or 0x30000,d2
        bra mi_l
mi_3:   or 0x10000,d2
        add 3,d0
        asl 8,d0
        mov d0,(8,sp)
mi_l:   mov d2,d0                       ; log: each result once until a photo or a change
        lsr 16,d0
        mov 1,d1
        asl d0,d1
        asl 16,d1                       ; bit of this result
        mov d2,d3
        and 0xffff,d3                   ; mode and row
        mov (LMASK),d0
        btst 0x80000000,d0
        bne mi_5
        or 0x80000000,d0
        mov d0,(LMASK)
        bra mi_6
mi_5:   mov (LAST),d0
        mov d0,a1
        and 0xffff,d0
        cmp d3,d0
        bne mi_6
        mov a1,d3
        mov d3,d0
        and d1,d0
        bne mi_s                        ; written already
mi_6:   or d1,d3
        mov d3,(LAST)
        mov d2,d0
        mov 0x0e00,d1
        call PUTB,[],0
mi_s:   mov (4,sp),d0
        mov (8,sp),d1
mi_x:   ret [d2,d3],28
; ---- LOOK: lookup of the conditions that grey an item out, d0 = item -> a0 = entry or 0. Jumped to from its first five bytes ; frame [d2,d3],8 ----
LOOK:   mov 0,a1                        ; what stood there
        clr d1
        clr d3
        exthu d0
        cmp ITEM,d0
        bne lk_x
        mov COND,a0
        retf [d2,d3],8
lk_x:   jmp GREYGO
"""


def main(src="caves_epl8_v0.2.09a.json", out_name="caves_epl8_v0.2.10d.json", tag=TAG, shown=SHOWN, objdump=os.environ.get("EPL8_OBJDUMP"), mutate=None):
    folder = os.path.join(HERE, "dev", "caves"); cv = json.load(open(os.path.join(folder, src))); p0 = V.stock_p0(); L = {k: int(v, 16) for k, v in cv["dlog"]["labels"].items()}
    vai = lambda w: int(w["va"], 16) if isinstance(w["va"], str) else w["va"]; raw = lambda va, n: p0[va - B:va - B + n]; U = lambda va, n: struct.unpack("<%dI" % n, raw(va, 4 * n)); H = lambda va, n: struct.unpack("<%dH" % n, raw(va, 2 * n))
    assert "0x0e00" not in cv["dlog"]["tags"] and len(MODES) == 17
    # ---- stock as expected ----
    page = U(PAGE, 5); ctrl = U(CTRL, 9); rows = [raw(ROWS + 36 * k, 36) for k in range(NROW)]; items = [struct.unpack_from("<H", r)[0] for r in rows]
    assert page[:1] == (NROW << 16 | 0x84a,) and page[3] == ROWS and ctrl[:5] == (0x37, 4, 0x44, POPS, NPOP) and 0xef in items and ITEM not in items
    assert U(ATTR, 5) == (0x80 << 16 | ITEM, 0x7dcaa7a8, 0, 0x2001e, 0x401) and U(0x7dcbefd0 + 4 * ITEM, 1)[0] == ELEMENT << 16 | SETTING and H(0x7e6116cc + 8 * 4, 2) == (0x44, NVAR)
    lists = [struct.unpack("<HHI", raw(VARS + 8 * k, 8)) for k in range(NVAR)]; lists = [(v, n, p, H(p + RAMINIT, n)) for v, n, p in lists]
    grown = sorted({x for *_, x in lists if 0xef in x}, key=len); assert len(grown) == 2 and sum(0xef in x for *_, x in lists) == 11
    # ---- code and data, one piece from the start of part A ----
    code = CODE
    for x, y in (mutate or {}).items():
        if x in code: assert code.count(x) == 1, x; code = code.replace(x, y)
    data = "MODES:  .byte %s\n        .align 4\n" % ",".join(map(str, MODES))
    cond = [U(GREY_TABLE + 12 * k, 3) for k in range(NGREY)]; assert ITEM not in [x[0] for x in cond]; cond = next(x for x in cond if x[0] == ISOAUTO); assert cond[2] == 12
    data += "COND:   .word %d,%d,%d\n" % (ITEM, cond[1], cond[2])
    data += "ALLOW:  .half %s\n        .align 4\n" % ",".join(map(str, range(8, -1, -1)))
    for k, x in enumerate(grown): i = x.index(0xef) + 1; data += "LIST%d:  .half %s\n        .align 4\n" % (k, ",".join(map(str, x[:i] + (ITEM,) + x[i:])))
    look = H(STYLE, 2 * NSTYLE); assert look[look.index(BULB) + 1] == 0 and ITEM not in look[::2] and raw(STYLE_N, 1)[0] == NSTYLE
    data += "STYT:   .half %s\n" % ",".join(map(str, look + (ITEM, 0)))
    dial = [next(w for w in cv["extra_writes"] if vai(w) == x) for x in (DIAL_PTR, DIAL_N)]; dva, dn = struct.unpack("<I", bytes.fromhex(dial[0]["new"]))[0], int(dial[1]["new"], 16)
    blk = next(b for b in cv["blocks"].values() if 0 <= dva - B - b["file_off"] < len(b["hex"]) // 2); turn = struct.unpack_from("<%dH" % dn, bytes.fromhex(blk["hex"]), dva - B - blk["file_off"]); assert BULB in turn and ITEM not in turn
    data += "DIAL:   .half %s\n        .align 4\n" % ",".join(map(str, turn + (ITEM,)))
    data += "POPT:   .word %s\n" % ",".join(map(str, U(POPS, 3 * NPOP) + (0, ITEM, 0)))
    data += "VALS:   .word 0,%d,%d\n" % (4 | OFF_TEXT << 16, NULLP) + "".join("        .word %d,5,T%d\n" % (k + 1, k) for k in range(8))
    at = items.index(0xef) + 1; new = (9 << 16 | ITEM, 9, 4 | NAME[0] << 16, NULLP, 4 | HELP[0] << 16, NULLP, "VALS", 0, "VALS")
    data += "ROWT:   " + "\n        ".join(".word " + ",".join(map(str, r)) for r in [struct.unpack("<9I", r) for r in rows[:at]] + [new] + [struct.unpack("<9I", r) for r in rows[at:]]) + "\n"
    data += "".join("T%d:     .asciz \"%s\"\n" % (k, t) for k, t in enumerate(TIMES))
    a = TextAsm(AREA, dict(SETTING=SETTING, ELEMENT=ELEMENT, NMODE=len(MODES), GET=0x7d9c6c18, PUTB=L["PUTB"], LAST=LAST, LMASK=int(cv["slot_check"]["ram"]["LMASK"], 16), ITEM=ITEM, GREYGO=GREY + 5), tight=True)
    a.text(code + "        .align 4\n" + data); c = a.done(); assert c[:3] == bytes.fromhex("dff060") and AREA + len(c) <= AREA_END and all(a.addr(k) % 4 == 0 for k in ("COND", "STYT", "DIAL", "LIST0", "LIST1", "POPT", "VALS", "ROWT"))
    if objdump:                                             # the code alone: data is no code
        t = TextAsm(AREA, dict(a.sym, MODES=a.addr("MODES"), COND=a.addr("COND")), tight=True); t.text(code); assert c.startswith(t.done()); print("round trip: %d instructions" % roundtrip(t, objdump))
    # ---- writes ----
    def write(va, new, what, old=None):
        hit = [w for w in cv["extra_writes"] if vai(w) < va + len(new) and va < vai(w) + len(w["new"]) // 2] + [k for k, b in cv["blocks"].items() if b["file_off"] + B < va + len(new) and va < b["file_off"] + B + len(b["hex"]) // 2]
        assert not hit, (hex(va), hit); now = raw(va, len(new)); assert old is None or now == old, hex(va)
        cv["extra_writes"].append(dict({"va": va}, **({"old": now.hex()} if len(new) < 20 else {"old_sha256": hashlib.sha256(now).hexdigest()}), new=new.hex(), what="%s %s" % (tag, what)))
    w32 = lambda *v: struct.pack("<%dI" % len(v), *v)
    write(AREA, c, "ISO-Auto Min. Shutter: code and menu data (in `exp`, part A)"); write(STUB2, bytes.fromhex("df2008"), "`exp`: second way in closed")
    write(SITE, b"\xdd" + struct.pack("<i", a.addr("MINS") - SITE) + b"\xc0\x1c", "time at which the ISO rises -> MINS", bytes.fromhex(SITE_OLD))
    write(GREY, b"\xdc" + struct.pack("<i", a.addr("LOOK") - GREY), "conditions that grey an item out -> LOOK", bytes.fromhex(GREY_OLD))
    write(PAGE, w32(NROW + 1 << 16 | 0x84a), "menu page E: 16 rows"); write(PAGE + 12, w32(a.addr("ROWT")), "menu page E: rows")
    write(CTRL + 12, w32(a.addr("POPT"), NPOP + 1), "menu page E: pop-ups")
    write(STYLE_PTR, w32(a.addr("STYT")), "look of the pop-ups: table", w32(STYLE)); write(STYLE_N, bytes([NSTYLE + 1]), "look of the pop-ups: count", bytes([NSTYLE]))
    dial[0]["new"] = w32(a.addr("DIAL")).hex(); dial[1]["new"] = "%02x" % (dn + 1)
    for w in dial: w["what"] += " ; %s: + ISO-Auto Min. Shutter" % tag
    for k, (v, n, p, x) in enumerate(lists):
        if x in grown: write(VARS + 8 * k, struct.pack("<HHI", v, n + 1, a.addr("LIST%d" % grown.index(x))), "menu page E: item list %d" % k)
    write(ATTR + 4, w32(a.addr("ALLOW")), "item 0x2fe: values 0 to 8"); write(ATTR + 12, struct.pack("<H", 18), "item 0x2fe: 9 values")
    for va in BANKS: write(va + 2, b"\0\0", "item 0x2fe on the ART position: bank as # Slow Limit", b"\1\0"); assert H(va, 1)[0] == ITEM
    for va in PRESETS: write(va, struct.pack("<H", FILLER), "item 0x2fe off the presets of the ART position", struct.pack("<H", ITEM)); assert raw(va + 2, 6) == bytes(6)
    for i, t in (NAME, HELP):
        assert i not in [s["id"] for s in cv["extra_strings"]] and len(t) <= 32
        cv["extra_strings"] = cv["extra_strings"] + [{"id": i, "text": t, "stock_sha256": V.string_sha(i), "what": "%s: \"%s\" (string %d, help for a lever this camera does not have)" % (tag, t, i)}]
    fs = cv["firmware_screen"]; old = fs["text"]; assert len(old) >= len(shown); f = cv["blocks"]["FIX"]; h = bytearray.fromhex(f["hex"]); o = int(fs["text_va"], 16) - B - f["file_off"]
    assert bytes(h[o:o + len(old) + 1]) == old.encode() + b"\0"; h[o:o + len(old)] = shown.encode().ljust(len(old), b"\0"); f["hex"] = h.hex(); fs["text"] = shown
    cv["dlog"]["tags"].update(TAGS)
    cv["min_shutter"] = {"doc": "162", "item": ITEM, "labels": {k: hex(a.addr(k)) for k in ("STUB", "MINS", "LOOK", "MODES", "COND", "ALLOW", "LIST0", "LIST1", "STYT", "DIAL", "POPT", "VALS", "ROWT")}, "end": hex(AREA + len(c)), "ram": {"LAST": hex(LAST)}, "modes": list(MODES)}
    cv["edits"] = ["%s: Custom Menu E > ISO-Auto Min. Shutter" % tag] + cv["edits"]
    json.dump(cv, open(os.path.join(folder, out_name), "w"), indent=1)
    print("%s: %d bytes in part A (code %d), %d left ; %d writes" % (out_name, len(c), a.addr("MODES") - AREA, AREA_END - AREA - len(c), len([w for w in cv["extra_writes"] if w["what"].startswith(tag)])))


if __name__ == "__main__":
    main()
