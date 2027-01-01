#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
# Copyright (C) 2026 ClockworkIdiot
"""gen_caves_v0_2_02.py - writes caves_epl8_v0.2.02a.json = v44a + two fixes from the review of v0.1 (project docs 143, 144). New code: block FIX.

1. A look slot that does not belong to the picture mode. The official firmware changes the picture mode (setting 38017) but knows nothing of the look slot
   (setting 40249, item 0x316). Back on this firmware the old slot was still there: its look on another mode, ART14 in the menu. The slot is now set to 0,
   the stock mode itself, wherever such a pair can arise:
     BFIX   at every power-on, behind BOOT2 (memory only, no calls into the camera's code; its return code is replayed)
     HFIX   at every change of the picture mode, before everything else that hangs on item 0x6f. The dial memory and Mysets come through here too.
            Stock writes all three items of the picture-mode group first (0x7dbe2a69) and calls this afterwards, so a good pair is never seen half written.
   A slot belongs to a mode if its look's base mode (table RAW, block LNAME, written by epl8mods.py; 0xff = empty slot) is that mode.
2. 0x8302 and 0x8906 filled a Verbose log when the camera processed two kinds of frames in turn. LPUT now lets each value through once: no look, each
   look, and each luma path. A photo (LPHO, at its record 0x0001) and a change of the picture mode (HFIX) allow them again.
Log: Basic 0x0303.
Usage: EPL8_OBJDUMP=<objdump> python tools/gen_caves_v0_2_02.py (normally through build_caves.py)
"""
import json, os, struct, sys
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, os.path.join(HERE, "tools"))
from mn103asm import TextAsm, roundtrip
import gen_caves_v35t_bootreset as BR
B = 0x7d971020
OFF, LIMIT = 0x46e14, 0x46fe0                       # behind block C, up to the camera's own code
LMASK, NOTE = 0xbda61524, 0xbda61528                # gap RAM, both set by BFIX at power-on: looks and paths already logged ; pair corrected at power-on (slot << 16 | mode)
TAIL = "5f1458045a085b0c5e10f8fe201cdf0030"         # end of BOOT2: mov (20,sp),a3 and BOOT's own return code
TAGS = {"0x0303": "look slot did not belong to the picture mode (as after a visit to the official firmware) and was set to 0, value = slot << 16 | "
                  "picture mode word ; logged at the first change of picture mode if it was found at power-on"}
CODE = """
; ---- LPUT(d0 = value, d1 = 0x8302 or 0x8906): PUTV, but each look and each path only once until LMASK is cleared. Keeps all registers. call [],0 ----
LPUT:   add -16,sp
        mov d2,(4,sp)
        mov d3,(8,sp)
        mov 0x8302,d3
        cmp d3,d1
        bne lp_1
        mov d0,d3
        lsr 16,d3               ; 0x8302: bit 0 no look, bits 1 to 18 the look's slot
        bra lp_2
lp_1:   mov d0,d3
        add 20,d3               ; 0x8906: bits 20 to 22 for path 0 to 2
lp_2:   mov 1,d2
        asl d3,d2
        mov (LMASK),d3
        and d2,d3
        bne lp_x
        mov (LMASK),d3
        or d2,d3
        mov d3,(LMASK)
        call PUTV,[],0
lp_x:   mov (4,sp),d2
        mov (8,sp),d3
        add 16,sp
        ret [],0

; ---- LPHO: the photo record's call of PUTB. a0 is free there ----
LPHO:   mov 0,a0
        mov a0,(LMASK)
        jmp PUTB

; ---- BAD(d2 = slot, d3 = picture mode) -> d0 = 0 if they belong together or the slot is 0, else slot << 16 | mode. Uses a0. call [],0 ----
BAD:    cmp 0,d2
        beq ba_0
        mov d2,d0
        add -1,d0
        cmp 17,d0
        bhi ba_1
        mov RAW,a0
        add d0,a0
        movbu (a0),d0
        cmp d3,d0
        beq ba_0
ba_1:   mov d2,d0
        asl 16,d0
        or d3,d0
        ret [],0
ba_0:   clr d0
        ret [],0

; ---- HFIX: in place of PRB4's call of EMIT. call [d2,d3,a2,a3],20 ----
HFIX:   clr d0
        mov d0,(LMASK)
        mov (NOTE),d0
        cmp 0,d0
        beq hf_1
        clr d1
        mov d1,(NOTE)
        mov 0x0303,d1
        call PUTB,[],0
hf_1:   mov 38017,d0
        mov 0,a0
        clr d1
        call SETTING,[d2,d3],12
        extbu d0
        mov d0,d3
        mov 40249,d0
        mov 0,a0
        clr d1
        call SETTING,[d2,d3],12
        extbu d0
        mov d0,d2
        call BAD,[],0
        cmp 0,d0
        beq hf_x
        mov 0x0303,d1
        call PUTB,[],0
        mov 0x316,d0
        clr d1
        call STORE,[d2,d3],12
hf_x:   jmp EMIT

; ---- CELL(a2 = CMODE / CSLOT) -> a0 = address of the setting's byte in the MODE image, or 0. As WEL in block S3. Uses d0, d1. call [],0 ----
CELL:   movhu (DFLAG),d0
        cmp 0,d0
        beq ce_a
        mov (4,a2),a0
        mov (a0),d0
        cmp 0,d0
        bne ce_p
ce_a:   mov (a2),a0
        mov (a0),d0
ce_p:   movhu (8,a2),d1
        add d1,d0
        mov d0,a0
        cmp LOW,d0
        bcs ce_0
        cmp HIGH,d0
        bcc ce_0
        ret [],0
ce_0:   mov 0,a0
        ret [],0

; ---- BFIX: end of BOOT2, inside BOOT's 32-byte frame: d2, d3, a2 are saved at (8), (12), (16,sp), a3 at (20,sp) ----
BFIX:   clr d0
        mov d0,(LMASK)
        mov d0,(NOTE)
        mov CMODE,a2
        call CELL,[],0
        cmp 0,a0
        beq bf_x
        movbu (a0),d3
        mov CSLOT,a2
        call CELL,[],0
        cmp 0,a0
        beq bf_x
        movbu (a0),d2
        call BAD,[],0
        cmp 0,d0
        beq bf_x
        mov d0,(NOTE)
        clr d1
        call WEL,[d3],8         ; the setting itself (a2 = CSLOT) ...
        mov 0x316,d2
        clr d1
        call WTB,[d3,a2],12     ; ... and its two copies by item number
bf_x:   .byte %s
        .align 4
CMODE:  .word DTAB_A+%d,DTAB_C+%d
        .half %d,1
CSLOT:  .word DTAB_A+%d,DTAB_C+%d
        .half %d,1
"""


def main(src="caves_epl8_v44a.json", out_name="caves_epl8_v0.2.02a.json", tag="v0.2.02a", objdump=os.environ.get("EPL8_OBJDUMP"), mutate=None):
    cv = json.load(open(os.path.join(HERE, "dev", "caves", src))); bl, dl = cv["blocks"], cv["dlog"]; L_ = lambda v: int(v, 16)
    p0 = BR.V.stock_p0(); cells = []
    for item, setting in ((0x6f, 38017), (0x316, 40249)):
        st, el = struct.unpack_from("<HH", p0, BR.IMAP + 4 * item - B); assert (st, st & 7) == (setting, 1)
        cells += [(st >> 4) * 8 + 4] * 2 + [el]
    code = CODE
    for x, y in (mutate or {}).items(): assert code.count(x) == 1, x; code = code.replace(x, y)
    put = {k: L_(dl["labels"][k]) for k in ("PUTB", "PUTV")}; boot = {k: L_(v) for k, v in cv["per_look"]["boot_reset"]["labels"].items()}
    s3 = {k: L_(v) for k, v in cv["per_look"]["strengths"]["labels"].items()}
    a = TextAsm(B + OFF, dict(put, LMASK=LMASK, NOTE=NOTE, RAW=B + cv["look_name"]["raw_file_off"], EMIT=boot["EMIT"], WEL=s3["WEL"], WTB=s3["WTB"], SETTING=0x7d9c6c18, STORE=0x7dbe2825,
                              DFLAG=BR.DFLAG, DTAB_A=BR.DTAB_A, DTAB_C=BR.DTAB_C, LOW=BR.MODE_LO, HIGH=BR.PB3_AT - 4), tight=True)
    a.text(code % (",".join("0x" + TAIL[i:i + 2] for i in range(0, len(TAIL), 2)), *cells)); c = a.done(); A = a.addr
    assert OFF + len(c) <= LIMIT, len(c)
    assert p0[OFF:LIMIT] == b"\xff" * (LIMIT - OFF) and not set(TAGS) & set(dl["tags"])
    assert all(b["file_off"] + len(b["hex"]) // 2 <= OFF or b["file_off"] >= LIMIT for b in bl.values())
    if objdump: print("round trip: %d instructions" % roundtrip(a, objdump))

    def patch(block, at, old, new):
        b = bl[block]; h = bytearray.fromhex(b["hex"]); o = at - B - b["file_off"]; assert h[o:o + len(old)] == old, (block, hex(at)); h[o:o + len(new)] = new; b["hex"] = h.hex()
    def recall(block, old, new, near=None):
        """point the one call of `old` in a block (behind address `near`) to `new` ; the registers and the frame of the call stay"""
        b = bl[block]; h = bytes.fromhex(b["hex"]); va = B + b["file_off"]; o = near - va if near else 0
        at = [i for i in range(o, min(len(h) - 6, o + 60) if near else len(h) - 6) if h[i] == 0xdd and va + i + struct.unpack_from("<i", h, i + 1)[0] == old]
        assert len(at) == 1, (block, len(at)); patch(block, va + at[0], b"\xdd", b"\xdd" + struct.pack("<i", new - va - at[0]))
    engine, tone = ({k: L_(v) for k, v in cv[x]["labels"].items()} for x in ("look_engine", "tone_group"))
    recall("ENG", put["PUTV"], A("LPUT"), engine["TONE"] + 10)
    recall("TG", put["PUTV"], A("LPUT"), tone["LLOG"])
    recall("DLOG", put["PUTB"], A("LPHO"), L_(dl["labels"]["STUBR"]) + 30)
    recall("BRST", boot["EMIT"], A("HFIX"), boot["PRB4"])
    h = bytes.fromhex(bl["S3"]["hex"]); tail = bytes.fromhex(TAIL); assert h.count(tail) == 1
    at = B + bl["S3"]["file_off"] + h.find(tail); assert at > s3["BOOT2"]; patch("S3", at, tail, b"\xdc" + struct.pack("<i", A("BFIX") - at) + tail[5:])
    bl["FIX"] = {"file_off": OFF, "hex": c.hex()}
    dl["tags"].update(TAGS)
    for t, x in (("0x8302", "each look (and no look) once per photo or change of picture mode"), ("0x8906", "each path once per photo or change of picture mode")): dl["tags"][t] += " ; " + x
    cv["slot_check"] = {"doc": "143, 144", "labels": {k: hex(A(k)) for k in ("LPUT", "LPHO", "BAD", "HFIX", "CELL", "BFIX", "CMODE", "CSLOT")}, "ram": {"LMASK": hex(LMASK), "NOTE": hex(NOTE)}, "boot_tail": hex(at)}
    cv["edits"] = ["%s: a look slot that does not belong to the picture mode is set to 0; 0x8302 / 0x8906 no longer fill the log (docs 143, 144)" % tag] + cv["edits"]
    json.dump(cv, open(os.path.join(HERE, "dev", "caves", out_name), "w"), indent=1)
    print("%s: block FIX %d of %d bytes" % (out_name, len(c), LIMIT - OFF))


if __name__ == "__main__":
    main()
