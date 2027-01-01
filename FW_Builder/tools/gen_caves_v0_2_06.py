#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
# Copyright (C) 2026 ClockworkIdiot
"""gen_caves_v0_2_06.py - writes caves_epl8_v0.2.06b.json = v0.2.05c + the drive mode Silent from 1/10 s to 5 s (project doc 149, "Longer times").

The code of Silent (gen_caves_v0_2_03.py) is assembled again with the changes below, in its old place ; what does not fit goes to EXT, a free piece of block HSLM.

1/10 to 0.8 s: as before (command 0x13 restarts the row-by-row reset, the read-out ends the exposure), only the arithmetic goes further. The frame of 0x13 lasts about 0.9 s.
1 to 5 s (GAP >= LONGT): the sensor sleeps through the exposure, as in the camera's own long photos with the electronic first curtain.
  - Command 0x12 resets the rows one after the other, about 98 ms. The camera puts the sensor to sleep at line 355 of 0x12's frame, which its curtain-speed reset has passed by then, ours not:
    B12L moves that line to 3700, behind the last row (about line 3570).
  - SLEEP and WAKE leave the camera's own sleep and waking alone (short times of a silent photo: no sleep, clocks restarted). The reset is not started again (build D).
    The camera has two sleep routines, for short and for long photos (0x7dba5d46, 0x7dba5dca) ; the long one also sets the sensor to low power, which only command 0x14 ends. The program for short
    times calls the short one, and ends with 0x13. v0.2.06a went from it into the long one: the camera froze at 0.5 s (31 Dec 2026).
  - Exposure = from the reset of a row (0x12 + 16.7 ms for the first) to its read-out. So 'closed' comes GAP + LATE after the start of the shutter command, and 0x13, which wakes the sensor, TAIL before.
The mark for long times. The camera marks times of 1/10 s and slower (option bit 0x10000) and then waits for a report of the shutter driver that Silent does not give: the shot would hang.
  ARM takes the mark off in phase Ready, LONGM does not let it be set in the later phases of a silent photo.
Limits: slower than 5 s (time code TC_LONG and below), Bulb, Time: ordinary shutter, as before.
Log: 0x0c00 now holds the time in microseconds only (older builds: time code << 20 | microseconds ; never below 0x35600000).
Usage: normally through build_caves.py
"""
import json, os, struct, sys
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, os.path.join(HERE, "tools"))
from mn103asm import TextAsm, roundtrip
import gen_caves_v0_2_03 as G
B = G.B
EXT, EXT_END = 0xeed88, 0xeee2c                              # free piece inside block HSLM
TC_LONG = -620                                              # time codes 256 x log2(1/t): 5 s = -594 or -597 ; 6 s in half steps = -640
LONGT = 860000                                              # microseconds: from here on the sensor sleeps (0.8 s = 795000 to 801100 with OFFS ; the frame of 0x13 lasts 32767 x 27.8 us = 910000)
SLEEPLINE = 3700                                            # line of 0x12's frame, 27.8 us each
LATE, TAIL = 16800, 10000                                   # microseconds
LINEFIELD, OLDLINE = 172, 355
MARKSITE = 0x7dbd7161
CHANGES = {
    "        and 0x1919f,d0\n        cmp 0x8001,d0                   ; first curtain electronic ; no sequence, no bulb / time, not longer than 1/10 s\n":
    "        and 0x919f,d0\n        cmp 0x8001,d0                   ; first curtain electronic ; no sequence, no bulb / time\n",
    "        mov d1,d0\n        or MARK,d0\n        mov d0,(WANT)\n": "        mov d1,d0\n        exthu d0\n        or MARK,d0\n        mov d0,(WANT)\n",
    "        call TIME,[d2,d3],12\n": "        exth d1\n        call TIME,[d2,d3],12\n",
    "        mov S1,d1\n        mov d1,(SIL)\n        exthu d2                        ; the time code\n        asl 20,d2\n        or d2,d0\n":
    "        mov S1,d1\n        mov d1,(SIL)\n        mov (88,a3),d1\n        and 0xfffeffff,d1               ; not a long time for the shot engine\n        mov d1,(88,a3)\n",
    "        lsr 8,d2                        ; whole stops\n": "        asr 8,d2                        ; whole stops, below 0 for times over 1 s\n        add 3,d2\n",
    "        lsr d2,d0\n        add OFFS,d0\n": "        asl 3,d0\n        lsr d2,d0\n        add OFFS,d0\n",
    "sh_4:   mov 9,d0 ": "sh_4:   cmp LONGT,d0\n        bcs sh_9\n        jmp SHUTL\nsh_9:   mov 9,d0 ",
    "        mov TM1A,a1\n        call MS,[a2],24\n": "SHORTS: mov TM1A,a1\n        call MS,[a2],24\n",
    "        mov 8389,d0                     ; / 1000, exact enough up to 262 ms\n        mul d0,d1\n        lsr 23,d1\n": "        call THOU,[],0\n",
    "        mov (GAP),d1\n        mov TM2,a1\n": "        mov (GAP),d1\n        cmp LONGT,d1\n        bcs ta_3\n        mov TAIL,d1\nta_3:   mov TM2,a1\n",
    "        mov 0x02000fa0,d0\n        mov d0,(124,a1)\n": "        mov 0x02000fa0,d0\n        mov d0,(124,a1)\n        jmp B12L\n",
    "sl_1:   mov SLEEPEND,a1 ": "sl_1:   mov (GAP),a1\n        cmp LONGT,a1\n        bcs sl_2\n        jmp PINS\nsl_2:   mov SLEEPEND,a1 ",
    "        bne wk_1\n        add -4,sp\n        mov 5,d0\n": "        bne wk_1\n        mov (GAP),a1\n        cmp LONGT,a1\n        bcc wk_1\n        add -4,sp\n        mov 5,d0\n",
}
EXTRA = """
; ---- THOU(d1 = microseconds, up to 16 million) -> d1 / 1000. Uses d0. call [],0 ----
THOU:   lsr 5,d1
        mov 8389,d0
        mul d0,d1
        lsr 18,d1
        ret [],0                        ; not retf: mul has used mdr

; ---- SHUTL(d0 = GAP, a2 = command): a long exposure: milliseconds to the wake-up command, then on as for a short one. Jumped to from SHUT ----
SHUTL:  mov d0,d1
        add LEAD,d1
        call THOU,[],0
        jmp SHORTS

; ---- B12L(a1 = settings of command 0x12 or 0x13, a0 = its record): 0x12 is the one with a line for the sleep. Jumped to from B12, no calls ----
B12L:   mov (GAP),d0
        cmp LONGT,d0
        bcs bl_x
        movhu (LINEFIELD,a1),d0
        cmp OLDLINE,d0
        bne bl_x
        mov SLEEPLINE,d0
        movhu d0,(LINEFIELD,a1)
bl_x:   jmp B12END

; ---- LONGM(d0 = options, a0 = their place, d1 = request): the camera sets the mark for long times, in every phase. Not in Take and Mirror Down of a silent photo ;
;      in Ready SIL may still be set from a photo that was given up, so there the mark is set, and ARM takes it off. Jumped to ; d1, a1 are free ----
LONGM:  mov (SIL),a1
        add NS1,a1
        cmp 0,a1
        bne lm_1
        mov d1,a1
        mov (76,a1),a1
        movhu (a1),d1                   ; kind of phase: 0 = Ready
        cmp 0,d1
        bne lm_2
lm_1:   or 0x10000,d0
lm_2:   jmp MARKBACK
"""
LEAD = LATE - TAIL + 500                                    # added to GAP before the division by 1000 ; 500 = rounding
SYMS = dict(TC_LONG=TC_LONG, LONGT=LONGT, TAIL=TAIL)
EXTSYMS = dict(LEAD=LEAD, LINEFIELD=LINEFIELD, OLDLINE=OLDLINE, SLEEPLINE=SLEEPLINE, LONGT=LONGT, MARKBACK=MARKSITE + 6, **{k: G.SYMS[k] for k in ("GAP", "SIL", "NS1", "B12END")})
TAGS = {"0x0c00": "silent photo: exposure + 1100, microseconds (up to v0.2.05c: time code << 20 | the same)"}


def silent(tag, objdump, mutate):
    """Silent assembled again on the version it was made for ; -> that complete list, the code of EXT and its labels"""
    keep = dict(G.SYMS); folder = os.path.join(HERE, "dev", "caves"); tmp = "caves_epl8_silent_tmp.json"; ext = {k: B + EXT for k in ("THOU", "SHUTL", "B12L")}; main_, extra = dict(CHANGES), EXTRA
    for x, y in (mutate or {}).items():
        hit = [k for k in main_ if x in main_[k]]; assert len(hit) + (x in extra) == 1 and (extra + "".join(main_.values())).count(x) == 1, (x, len(hit))
        if hit: main_[hit[0]] = main_[hit[0]].replace(x, y)
        else: extra = extra.replace(x, y)
    try:
        for n in range(6):
            G.SYMS.update(SYMS, **ext); G.main(out_name=tmp, tag=tag, objdump=objdump if n else None, mutate=main_); cv = json.load(open(os.path.join(folder, tmp)))
            a = TextAsm(B + EXT, dict(EXTSYMS, SHORTS=int(cv["silent"]["labels"]["SHORTS"], 16)), tight=True); a.text(extra); c = a.done(); new = {k: a.addr(k) for k in ext}
            if new == ext and n: break
            ext = new
        else: raise ValueError("the two pieces do not settle")
    finally:
        G.SYMS.clear(); G.SYMS.update(keep)
        if os.path.exists(os.path.join(folder, tmp)): os.remove(os.path.join(folder, tmp))
    if objdump: print("round trip of EXT: %d instructions" % roundtrip(a, objdump))
    return cv, c, a.lab


def main(src="caves_epl8_v0.2.05c.json", out_name="caves_epl8_v0.2.06b.json", tag="v0.2.06b", objdump=os.environ.get("EPL8_OBJDUMP"), mutate=None):
    folder = os.path.join(HERE, "dev", "caves"); cv = json.load(open(os.path.join(folder, src))); was = json.load(open(os.path.join(folder, "caves_epl8_v0.2.03g.json")))
    new, c, lab = silent(tag, objdump, mutate); assert len(c) <= EXT_END - EXT, len(c); p0 = G.BR.V.stock_p0()
    ours = lambda q, t: {x["va"]: x for x in q["extra_writes"] if x["what"].startswith(t + " Silent: ")}
    old, now, have = ours(was, "v0.2.03g"), ours(new, tag), {x["va"]: x for x in cv["extra_writes"]}
    assert set(old) == set(now) and all(have[v] == old[v] and old[v]["old"] == now[v]["old"] for v in old), "a later version has changed one of Silent's places"
    cv["extra_writes"] = [now.get(x["va"], x) for x in cv["extra_writes"]]
    va, b = MARKSITE, p0[MARKSITE - B:MARKSITE - B + 6]; assert b.hex() == "fce400000100" and not any(x["va"] < va + 6 and va < x["va"] + len(x["new"]) // 2 for x in cv["extra_writes"])
    cv["extra_writes"].append({"va": va, "old": b.hex(), "new": (b"\xdc" + struct.pack("<i", lab["LONGM"] - va) + b"\xcb").hex(), "what": "%s Silent: mark for long times" % tag})
    d, dn, do = (bytearray.fromhex(q["blocks"]["DLOGSCR"]["hex"]) for q in (cv, new, was)); o = cv["blocks"]["DLOGSCR"]["file_off"]; i, j = G.OFF - o, G.LIMIT - o
    assert d[i:j] == do[i:j], "a later version has changed Silent's code"; d[i:j] = dn[i:j]; cv["blocks"]["DLOGSCR"]["hex"] = d.hex()
    h = cv["blocks"]["HSLM"]; e = bytearray.fromhex(h["hex"]); i = EXT - h["file_off"]; assert e[i:i + EXT_END - EXT] == b"\xff" * (EXT_END - EXT); e[i:i + len(c)] = c; h["hex"] = e.hex()
    cv["dlog"]["tags"].update(TAGS); s = new["silent"]; s["labels"].update({k: hex(v) for k, v in lab.items() if k.isupper()})
    s.update(ext={"file_off": EXT, "size": len(c)}, tc_long=TC_LONG, long_from=LONGT, late=LATE, tail=TAIL, line=SLEEPLINE); cv["silent"] = s
    cv["edits"] = ["%s: drive mode Silent from 1/10 s to 5 s (doc 149)" % tag] + cv["edits"]
    json.dump(cv, open(os.path.join(folder, out_name), "w"), indent=1)
    print("%s: part SIL %d of %d, EXT %d of %d" % (out_name, s["size"], G.LIMIT - G.OFF, len(c), EXT_END - EXT))


if __name__ == "__main__":
    main()
