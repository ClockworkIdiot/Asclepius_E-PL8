#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
# Copyright (C) 2026 ClockworkIdiot
"""gen_caves_v40c.py: v40c = v40b + two small fixes (doc 132). Writes dev/caves/caves_epl8_v40c.json.

1. COLOUR FRINGES. Function 0x7ddc11da puts a picture's lens colour-fringe correction block into the processor request (+932). On the art
   path (job byte 12 = 1) stock keeps it for the mode words 0x01010064..67, 0x01020064 and 0x01020066 only, so our looks and modes with
   Grain or Pseudo-Halation (promoted stills, mode word below 256) lost it. The test 0x7ddc1214..0x7ddc1249 (54 bytes) is rewritten in
   place, shorter, with the same answer for every other word; words below 256 go to 0x7ddc124e, the test of normal stills (Monotone: no
   block, as without Grain). Only job byte 12 = 1 gets here, so normal stills and live view run the stock code.
   CALOG: Verbose 0x8003 in passing. 0x7ddc11da ends in retf, so MDR is saved around the call.
2. DIAGNOSTIC LOG. FLUSH2 (FILEFGND loop head) gave up after 8 failed opens and took every write as done. Now: after 8 failures, or one
   failed write, it tries again on every RETRY-th file-task pass that finds new records; a short write leaves the records marked as not
   written; after a failure the first success logs Basic 0x0003. "written" is still set before the write (a level change during the write
   clears it) and put back only if it is unchanged. "written" ahead of the index counts as nothing to do (no negative length).
Space: all code in DLOG's own block DLOGA (file 0xea000, limit 0xea400). No new RAM, item, string or screen.
"""
import json, os, struct, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import dlog as D
import gen_caves_v27e as V
from mn103asm import TextAsm, roundtrip

B = V.B
OFF, LIMIT = 0xea000, 0xea400
SITE, SITE_END = 0x7ddc1214, 0x7ddc124a
SITE_OLD = ("fa08b02e" "fcca64000101c846" "fcca64000201c83e" "fcca65000101c836" "fcca66000101c82e" "fcca66000201c826" "fcca67000101" "c91b" "ca1c")
RETRY = 32
TAGS = {
    "0x0003": "log file written again after failures, value = failed writes << 12 | failed opens since the last success",
    "0x8003": "still with Grain or Halation: lens colour-fringe correction now decided as for a normal still, value = picture mode word (5 Monotone: left out)",
}

FLUSH = """
AB: .asciz "ab"
.align 4
FLUSH2: clr d0
 mov d0,(GLOBAL)
 mov ST,a0
 mov (a0),d0
 cmp MAGIC,d0
 beq init_ok
 clr d1
 mov d1,(4,a0)
 mov d1,(8,a0)
 mov d1,(12,a0)
 mov d1,(16,a0)
 mov d1,(20,a0)
 mov d1,(24,a0)
 mov d1,(28,a0)
 mov d1,(32,a0)
 mov d1,(36,a0)
 mov d1,(40,a0)
 mov d1,(44,a0)
 mov VERCAP,d0
 mov d0,(4,a0)
 mov MAGIC,d0
 mov d0,(a0)
init_ok: mov LSET,d0
 mov LELEM,d1
 mov 0,a0
 call GETTER,[d2,d3],12
 cmp 3,d0
 bcs lvok
 clr d0
lvok: mov ST,a0
 mov (16,a0),d1
 cmp d0,d1
 beq same
 clr d1
 mov d1,(8,a0)
 mov d1,(12,a0)
 mov d1,(20,a0)
 mov d1,(24,a0)
 mov d1,(28,a0)
 mov d0,(16,a0)
same: cmp 0,d0
 beq out
 mov (8,a0),d0
 mov (20,a0),d1
 cmp d0,d1
 bcc out                 ; written >= index: nothing new
 movhu (28,a0),d1
 add 1,d1
 movhu d1,(28,a0)        ; passes with something to write
 movhu (30,a0),d0
 cmp FAILS,d0
 bcs quick
 cmp RETRY,d1            ; many failures: try now and then
 bcs out
quick: cmp GAP,d1
 bcs out
 mov PATH,a0
 mov AB,a1
 call FOPEN,[],4
 mov a0,a1               ; handle
 mov ST,a0
 mov 1,d0
 cmp 0,a1
 beq bad                 ; open failed: failures += 1
 mov a1,(32,a0)
 mov (8,a0),d1           ; n
 cmp CAP1,d1
 bcs ncap
 mov CAP,d1
ncap: add -16,sp
 mov d1,(4,sp)           ; n
 mov (20,a0),d0          ; written so far
 mov d0,(8,sp)
 mov d1,(20,a0)
 sub d0,d1
 asl 3,d1                ; bytes of new records
 cmp 0,d0
 beq hdr
 asl 3,d0
 add 48,d0
 add d0,a0
 bra wr
hdr: add 48,d1           ; start of a session: header too
wr: mov d1,(12,sp)
 mov 1,d0
 call FWRITE,[d2,d3,a2,a3],24
 mov (12,sp),d1
 sub d0,d1
 mov d1,(12,sp)          ; bytes not written
 mov ST,a0
 mov (32,a0),a0
 call FCLOSE,[d2,a2,a3],16
 mov ST,a0
 mov (12,sp),d0
 cmp 0,d0
 beq good
 mov (20,a0),d1
 mov (4,sp),d0
 cmp d0,d1
 bne moved               ; level changed meanwhile: already cleared
 mov (8,sp),d0
 mov d0,(20,a0)
moved: add 16,sp
 mov 4096,d0             ; write failed: failures += 4096
bad: movhu (30,a0),d1
 add d0,d1
 movhu d1,(30,a0)
 clr d1
 movhu d1,(28,a0)
 bra out
good: add 16,sp
 movhu (30,a0),d0
 clr d1
 mov d1,(28,a0)          ; passes, failures := 0
 cmp 0,d0
 beq out
 mov 3,d1
 call PUTB,[],0
out: jmp BACK
"""

CALOG = """
CALOG: add -16,sp
 mov d0,(4,sp)
 mov d1,(8,sp)
 mov mdr,d1
 mov d1,(12,sp)
 mov d2,d0
 mov 0x8003,d1
 call PUTV,[],0
 mov (12,sp),d1
 mov d1,mdr
 mov (4,sp),d0
 mov (8,sp),d1
 add 16,sp
 jmp NORMAL
"""

GATE = """
 mov (11952,a0),d2
 cmp 255,d2
 bls ours
 cmp 0x01010064,d2
 bcs DROP
 cmp 0x01010067,d2
 bls KEEP
 cmp 0x01020064,d2
 beq KEEP
 cmp 0x01020066,d2
 beq KEEP
 bra DROP
ours: jmp CALOG
"""


def main(src="caves_epl8_v40b.json", out_name="caves_epl8_v40c.json", tag="v40c", objdump=os.environ.get("EPL8_OBJDUMP")):
    p0 = V.stock_p0()
    cv = json.load(open(os.path.join(V.HERE, "dev", "caves", src)))
    ew, dl = cv["extra_writes"], {k: int(v, 16) for k, v in cv["dlog"]["labels"].items()}
    vai = lambda w: int(w["va"], 16) if isinstance(w["va"], str) else w["va"]
    assert p0[SITE - B:SITE_END - B].hex() == SITE_OLD and len(SITE_OLD) == 2 * (SITE_END - SITE)
    assert all(vai(w) + len(w["old"]) // 2 <= SITE - 0x3a or vai(w) >= SITE_END + 0x7e for w in ew), "0x7ddc11da already patched"
    assert cv["blocks"]["DLOGA"]["file_off"] == OFF and all(x == 0xff for x in p0[OFF:LIMIT])
    for k, b in cv["blocks"].items():
        assert k == "DLOGA" or b["file_off"] + len(b["hex"]) // 2 <= OFF or b["file_off"] >= LIMIT, k
    assert not set(TAGS) & set(cv["dlog"]["tags"])
    a = TextAsm(B + OFF, dict(ST=D.ST, MAGIC=D.MAGIC, GLOBAL=D.GLOBAL, VERCAP=D.VERSION | D.CAP << 16, LSET=D.LEVEL_SETTING, LELEM=D.LEVEL_ELEMENT,
                              GETTER=D.GETTER, FOPEN=D.FOPEN, FWRITE=D.FWRITE, FCLOSE=D.FCLOSE, PATH=dl["PATH"], BACK=D.BACK, CAP=D.CAP, CAP1=D.CAP + 1,
                              FAILS=D.FAIL_CAP, GAP=D.FLUSH_GAP, RETRY=RETRY, PUTB=dl["PUTB"], PUTV=dl["PUTV"], NORMAL=0x7ddc124e), tight=True)
    a.text(FLUSH + CALOG); code = a.done()
    assert OFF + len(code) <= LIMIT and a.addr("FLUSH2") == dl["FLUSH2"]          # the hook at 0x7de7e06e stays as it is
    g = TextAsm(SITE, dict(CALOG=a.addr("CALOG"), DROP=0x7ddc1261, KEEP=0x7ddc1264)); g.text(GATE); gate = g.done()
    assert len(gate) <= SITE_END - SITE, len(gate)
    if objdump: print("round trip:", roundtrip(a, objdump), "+", roundtrip(g, objdump), "instructions")
    cv["blocks"]["DLOGA"] = {"file_off": OFF, "hex": code.hex()}
    ew.append({"va": SITE, "old": SITE_OLD, "new": gate.ljust(SITE_END - SITE, b"\xcb").hex(),
               "what": "%s: stills with Grain / Pseudo-Halation keep the lens colour-fringe correction (Monotone: none, as stock)" % tag})
    cv["dlog"]["tags"].update(TAGS)
    cv["dlog"]["labels"]["CALOG"] = hex(a.addr("CALOG"))
    cv["dlog"]["retry_passes"] = RETRY
    cv["firmware"] = cv["firmware"].replace("v40b", tag) if isinstance(cv["firmware"], str) else cv["firmware"]
    cv["edits"] = cv["edits"] + ["%s: colour-fringe correction kept with Grain / Pseudo-Halation; the diagnostic log retries and checks its writes (doc 132)" % tag]
    out = os.path.join(V.HERE, "dev", "caves", out_name)
    json.dump(cv, open(out, "w"), indent=1)
    print("%s: DLOGA %d bytes (0x%x..0x%x), gate %d of %d bytes" % (out_name, len(code), OFF, OFF + len(code), len(gate), SITE_END - SITE))


if __name__ == "__main__":
    main()
