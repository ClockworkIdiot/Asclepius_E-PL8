#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
# Copyright (C) 2026 ClockworkIdiot
"""gen_caves_v0_2_08.py - (first in v0.2.08a) writes caves_epl8_<TAG>.json = v0.2.06b + the version on the Firmware screen + a shorter Verbose log. Both behind the code of block FIX.

1. Setup Menu > Firmware shows "Asclepius <version>" at the bottom left, beside "Back". Data only, no code. The screen's viewer (constructor 0x7e321266, drawing 0x7e32137c) has
   a list of six texts for the bar at the bottom (0x7e624e68, 8 bytes each: {kind, text number, pointer}). The camera uses the last one ("Back", right). The fourth is the
   left one, empty in stock, 680 wide. Kind 5 = the ASCII text at the pointer (writer 0x7e31c6b4, at most 32 characters: 66-byte field, no length check).
   All languages keep their own texts, and Body, Lens, Flash and Acc stay as they are.
   **SHOWN is the one place with the version on the camera's screen: a public release needs its own text there (and so a new build).**
2. 0x8303 (a look answered as its base mode) came at every check of the camera's menus: 286 of 763 records. It now goes through the same filter as 0x8302 and 0x8906
   (LPUT, v0.2.02): once per base mode until a photo or a change of the picture mode. As a change of look is a change of picture mode, that is once per look.
Log: no new tags (the screen's text is fixed data).
Usage: normally through build_caves.py
"""
import json, os, struct, sys
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, os.path.join(HERE, "tools"))
from mn103asm import TextAsm, roundtrip
import gen_caves_v0_2_02 as F
B = F.B
TAG = "v0.2.09a"
SHOWN = "Asclepius " + TAG
LEFT = 0x7e624e68 + 3 * 8                                   # the left text of the Firmware screen's bar
EMPTY = 0x7e624e3c                                          # what stock's empty texts point to
CODE = """
; ---- LPUM(d0 = look << 8 | base mode, d1 = 0x8303): PUTV, once per base mode until LMASK is cleared: bits 23 to 30. Keeps all registers. call [],0 ----
LPUM:   add -16,sp
        mov d2,(4,sp)
        mov d3,(8,sp)
        mov d0,d3
        and 7,d3
        add 23,d3
        jmp LPUTBIT                     ; the common part of LPUT: bit d3, same frame
"""


def main(src="caves_epl8_v0.2.06b.json", out_name="caves_epl8_v0.2.09a.json", tag=TAG, shown=SHOWN, objdump=os.environ.get("EPL8_OBJDUMP"), mutate=None):
    folder = os.path.join(HERE, "dev", "caves"); cv = json.load(open(os.path.join(folder, src))); p0 = F.BR.V.stock_p0(); L_ = lambda v: int(v, 16)
    assert 1 <= len(shown) <= 32 and shown.isascii() and shown.isprintable() and "@" not in shown, shown
    fix, code = cv["blocks"]["FIX"], CODE
    for x, y in (mutate or {}).items(): assert code.count(x) == 1, x; code = code.replace(x, y)
    old = bytes.fromhex(fix["hex"]); at = (fix["file_off"] + len(old) + 3) & ~3; lput = L_(cv["slot_check"]["labels"]["LPUT"]); o = lput - B - fix["file_off"]
    # LPUTBIT = lp_2 of LPUT: assemble LPUT's source again and take the label from there
    a = TextAsm(lput, dict(PUTV=L_(cv["dlog"]["labels"]["PUTV"]), LMASK=F.LMASK), tight=True); a.text(F.CODE[F.CODE.index("LPUT:"):F.CODE.index("; ---- LPHO")]); c = a.done()
    assert old[o:o + len(c)] == c, "LPUT is not where it was"; bit = a.addr("lp_2")
    a = TextAsm(B + at, dict(LPUTBIT=bit), tight=True); a.text(code); c = a.done()
    if objdump: print("round trip: %d instructions" % roundtrip(a, objdump))
    text = B + at + len(c); new = c + shown.encode() + b"\0"; assert at + len(new) <= F.LIMIT, at + len(new) - F.LIMIT
    assert all(b is fix or b["file_off"] + len(b["hex"]) // 2 <= at or b["file_off"] >= F.LIMIT for b in cv["blocks"].values()) and p0[at:F.LIMIT] == b"\xff" * (F.LIMIT - at)
    fix["hex"] = (old + b"\xff" * (at - fix["file_off"] - len(old)) + new).hex()
    # the one call of PUTV that is left in the look engine is that of 0x8303
    eng = cv["blocks"]["ENG"]; h = bytearray.fromhex(eng["hex"]); va = B + eng["file_off"]; putv = L_(cv["dlog"]["labels"]["PUTV"])
    hit = [k for k in range(len(h) - 6) if h[k] == 0xdd and va + k + struct.unpack_from("<i", h, k + 1)[0] == putv]; assert len(hit) == 1 and h[hit[0] - 6:hit[0]] == bytes.fromhex("fccd03830000"), hit
    struct.pack_into("<i", h, hit[0] + 1, a.addr("LPUM") - va - hit[0]); eng["hex"] = h.hex()
    was = struct.pack("<HHI", 0, 0, EMPTY); assert p0[LEFT - B:LEFT - B + 8] == was and not any(x["va"] < LEFT + 8 and LEFT < x["va"] + len(x["new"]) // 2 for x in cv["extra_writes"])
    cv["extra_writes"].append({"va": LEFT, "old": was.hex(), "new": struct.pack("<HHI", 5, 0, text).hex(), "what": "%s Firmware screen: version" % tag})
    cv["dlog"]["tags"]["0x8303"] += " ; once per look until a photo or change of picture mode"
    cv["firmware_screen"] = {"text": shown, "text_va": hex(text), "record": hex(LEFT)}; cv["slot_check"]["labels"].update(LPUM=hex(a.addr("LPUM")), LPUTBIT=hex(bit))
    cv["edits"] = ["%s: the version on the Firmware screen ; 0x8303 no longer fills the log" % tag] + cv["edits"]
    json.dump(cv, open(os.path.join(folder, out_name), "w"), indent=1)
    print("%s: behind FIX %d bytes, %d left" % (out_name, len(new), F.LIMIT - at - len(new)))


if __name__ == "__main__":
    main()
