#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
# Copyright (C) 2026 ClockworkIdiot
"""gen_caves_v40d.py: v40d = v40c + the camera's noise stage for stills with Grain / Pseudo-Halation (doc 132 section 4, doc 135).
Writes dev/caves/caves_epl8_v40d.json.

The grain chain (0x7ddc5072, also used for stills with only Pseudo-Halation) marks its RAW passes with stage word 0x100 (request +12). Gate
0x7dda87b8 answers "no noise stage" for 0x100, so set-up 0x7ddde8d6 and routing 0x7ddad64b were skipped in the main pass and in the first
high-ISO pre-pass. Olympus wants that for Grainy Film; our stills (mode word below 256) lost their noise reduction by it.
Fix: the last test of the gate (0x7dda87e9, cmp 256,d1 / bne) becomes a jump to NRG. Stage word 0x100 with a mode word (context +48) below
256 keeps the answer of the tests before it; every other case is answered as in stock (Grainy Film and all art filters: no noise stage).
The clr d0 at 0x7dda87ef stays in place: the three tests above branch to it.
NRG logs Verbose 0x8004 in passing. The gate is called with no frame and ends in retf, so MDR is saved around the call.
Space: NRG follows CALOG in DLOG's own block DLOGA (limit 0xea400). No new RAM, item, string or screen.
"""
import json, os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import gen_caves_v27e as V
from mn103asm import TextAsm, roundtrip

B = V.B
LIMIT = 0xea400
SITE, SITE_END = 0x7dda87e9, 0x7dda87ef
SITE_OLD = "fac90001" "c903"
TAGS = {"0x8004": "RAW pass of a still with Grain or Halation: the camera's noise stage now runs, value = request type << 8 | picture mode word"}

NRG = """
NRG: cmp 256,d1
 bne back
 mov (44,a0),d1          ; a0 = context + 4: mode word
 cmp 255,d1
 bhi none
 cmp 0,d0
 beq back
 add -16,sp
 mov d0,(4,sp)
 mov mdr,d0
 mov d0,(12,sp)
 movbu (16,a1),d0        ; a1 = request: type
 asl 8,d0
 add d1,d0
 mov 0x8004,d1
 call PUTV,[],0
 mov (12,sp),d0
 mov d0,mdr
 mov (4,sp),d0
 add 16,sp
back: jmp GO             ; d1 is loaded again there
none: clr d0
 bra back
"""


def main(src="caves_epl8_v40c.json", out_name="caves_epl8_v40d.json", tag="v40d", objdump=os.environ.get("EPL8_OBJDUMP")):
    p0 = V.stock_p0()
    cv = json.load(open(os.path.join(V.HERE, "dev", "caves", src)))
    ew, dl, blk = cv["extra_writes"], cv["dlog"]["labels"], cv["blocks"]["DLOGA"]
    vai = lambda w: int(w["va"], 16) if isinstance(w["va"], str) else w["va"]
    assert p0[SITE - B:SITE_END - B].hex() == SITE_OLD
    assert all(vai(w) + len(w["old"]) // 2 <= 0x7dda87b8 or vai(w) >= 0x7dda8814 for w in ew), "0x7dda87b8 already patched"
    off = (blk["file_off"] + len(blk["hex"]) // 2 + 3) & ~3
    assert all(x == 0xff for x in p0[off:LIMIT]) and not set(TAGS) & set(cv["dlog"]["tags"])
    for k, b in cv["blocks"].items():
        assert k == "DLOGA" or b["file_off"] + len(b["hex"]) // 2 <= blk["file_off"] or b["file_off"] >= LIMIT, k
    a = TextAsm(B + off, dict(PUTV=int(dl["PUTV"], 16), GO=0x7dda87f0), tight=True); a.text(NRG); code = a.done()
    g = TextAsm(SITE, dict(NRG=a.addr("NRG"))); g.text("\n jmp NRG\n"); gate = g.done()
    assert off + len(code) <= LIMIT and len(gate) <= SITE_END - SITE
    if objdump: print("round trip:", roundtrip(a, objdump), "+", roundtrip(g, objdump), "instructions")
    blk["hex"] = bytes.fromhex(blk["hex"]).ljust(off - blk["file_off"], b"\xcb").hex() + code.hex()
    ew.append({"va": SITE, "old": SITE_OLD, "new": gate.ljust(SITE_END - SITE, b"\xcb").hex(),
               "what": "%s: stills with Grain / Pseudo-Halation keep the camera's noise stage" % tag})
    cv["dlog"]["tags"].update(TAGS); dl["NRG"] = hex(a.addr("NRG"))
    cv["edits"] = cv["edits"] + ["%s: the camera's noise stage runs for stills with Grain / Pseudo-Halation (docs 132, 135)" % tag]
    json.dump(cv, open(os.path.join(V.HERE, "dev", "caves", out_name), "w"), indent=1)
    print("%s: NRG %d bytes at file 0x%x..0x%x, site %d bytes" % (out_name, len(code), off, off + len(code), len(gate)))


if __name__ == "__main__":
    main()
