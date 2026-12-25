#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
# Copyright (C) 2026 ClockworkIdiot
"""gen_caves_v35v.py: v35v = v35u + the Grain Type row (item 0x2e3) greyed out while Grain Intensity (item 0x2e1) is Off,
on the five base pages and every look page, through the camera's own dependency-rule engine. Design and decode: doc 86/121.

Base: caves_epl8_v35u.json, unchanged (gen_caves_v35t_bootreset.py still writes it byte for byte).

Stock engine (all static): a row's state = 0x7dbdfba8(item, mode 2, 2000) -> 0x7dbe4d44 -> 0x7dbe483b, which finds the
item's rule with 0x7dbe4df6 (32-bucket hash) and takes the first group whose conditions all hold:
  rule 20 B  {u16 item, u16 alias (2000 = none), u32 groups ptr, u32 group count, u32 getter or 0, u32 setter or 0}
  group 16 B {u32 conditions ptr, u16 count, u16 0, u32 actions ptr, u16 count, u16 0}
  condition 8 B {u16 item (or a pseudo id 0x80c, 0x826, 0x8bd..), u16 value, u32 getter or 0 (0 = 0x7dc0bd55, raw value)}
  action 4 B {u16 from, u16 to}
Mode 2 (row) returns 256 = unavailable when every action has the same "to"; mode 0 (one value) returns 256 when the value
is no action's "to"; mode 1 APPLIES the mapping, i.e. writes the item.

Hook: 0x7dbe4e18, the exit of 0x7dbe4df6 (its only caller is 0x7dbe4853, `call ...,[],0`, so sp is still the evaluator's
and (32,sp) is the mode byte) -> LK. LK repeats the stock exit; only if stock found no rule AND item == 0x2e3 AND mode == 2
does it return our ROM rule (0x2e1 == 0 -> one action). So:
  - no RAM node (the stock nodes end at 0x6071f9e4, which the next module uses), no table move, no count patch;
  - the 155-rule sweep 0x7dbe4dc4 does not see the rule, and modes 0 and 1 behave as stock for 0x2e3: the stored
    Grain Type is never changed and comes back when Grain Intensity is switched on again.
An open page follows a change: the popup's OK writes 0x2e1 (synchronously), then closing the popup sends event 0x971d to
the page's list (0x7e2b7d62 / 0x7e2b8034 / 0x7e2b80bd), whose handler 0x7e2fd741 rebuilds its enable flags.

Log (one record per row check: page open, popup close, opening the Grain Type popup, and the controller events 0xf804 /
0x9624 that resend 0x971d; never per frame, but one menu action can give more than one): greyed -> Basic 0x0134, value =
GUI mode index << 8 | stored Grain Type; available -> Verbose 0x8134, value = GUI mode index << 8 | Grain Intensity.
While greyed, the stock step / list functions 0x7dbe2555, 0x7dbe26a2 and 0x7dbe27ee (mode 2) also treat 0x2e3 as
unavailable, as for any greyed item. Block GGREY (file 0xe9b00..0xe9c00) sits after BRST: a larger BRST must stay below it.
"""
import json, os, struct, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from gen_caves_v27e import Asm
import gen_caves_v27e as V

B = 0x7d971020
OFF, LIMIT = 0xe9b00, 0xe9c00                   # free in v35u: BRST ends at 0xe9a6c, DLOGA starts at 0xea000
SITE, SITE_OLD = 0x7dbe4e18, "b500c90394"      # cmp 0,a1 ; bne +3 ; mov a1,a0 (then retf [],0 at 0x7dbe4e1d)
LOOKUP_CALL = (0x7dbe4853, "cda3050000")     # the one caller: call 0x7dbe4df6,[],0
RAW_GET = 0x7dc0bd55                           # call [],4 : d0 = item -> d0 = raw value (what the evaluator itself uses)
GRAIN, GTYPE = 0x2e1, 0x2e3
VIEW = 0xa0a19b34                              # PB3 +0x34: GUI index of the settings page that is open (doc 106)
TAGS = {"0x0134": "Grain Type row greyed out (Grain Intensity is Off), value = GUI mode index << 8 | stored type 0..3 (kept); one or more records per menu action",
        "0x8134": "Grain Type row available, value = GUI mode index << 8 | Grain Intensity 1..4"}


def main(src="caves_epl8_v35u.json", out_name="caves_epl8_v35v.json", tag="v35v"):
    p0 = V.stock_p0()
    cv = json.load(open(os.path.join(V.HERE, "dev", "caves", src)))
    ew = cv["extra_writes"]
    PUTB, PUTV = (int(cv["dlog"]["labels"][k], 16) for k in ("PUTB", "PUTV"))
    assert all(x == 0xff for x in p0[OFF:LIMIT])
    for k, b in cv["blocks"].items():
        assert b["file_off"] + len(b["hex"]) // 2 <= OFF or b["file_off"] >= LIMIT, k
    assert p0[SITE - B:SITE - B + 8].hex() == SITE_OLD + "de0000"
    assert p0[LOOKUP_CALL[0] - B:LOOKUP_CALL[0] - B + 5].hex() == LOOKUP_CALL[1]
    assert not [w for w in ew if w["va"] < SITE + 8 and SITE - 0x5dd < w["va"] + len(w["new"]) // 2]   # evaluator..lookup stock
    assert not set(TAGS) & set(cv["dlog"]["tags"])

    a = Asm(B + OFF)
    a.L("LK")
    a.e(0xb5, 0x00); a.br(0xc9, "x")                    # stock: cmp 0,a1 ; bne -> found, a0 = rule
    a.e(0x94)                                           # stock: mov a1,a0 (a0 = 0: no rule)
    a.e(0xfa, 0xc8, *struct.pack("<H", GTYPE)); a.br(0xc9, "x")
    a.e(0xf8, 0xb9, 0x20); a.e(0xa5, 0x02); a.br(0xc9, "x")   # movbu (32,sp),d1 : the evaluator's mode ; row query only
    a.e(0xf8, 0xfe, 0xec)                               # add -20,sp
    a.e(0xf2, 0xe0); a.e(0x42, 0x08)                    # MDR saved: the exit is a retf
    a.e(0x2c, *struct.pack("<H", GRAIN)); a.call(RAW_GET, 0x00, 4)
    a.e(0xfc, 0xa9, *struct.pack("<I", VIEW))           # movbu (VIEW),d1
    a.e(0x46, 0x0c)
    a.e(0xa0, 0x00); a.br(0xc9, "on")
    a.e(0x2c, *struct.pack("<H", GTYPE)); a.call(RAW_GET, 0x00, 4)
    a.e(0x59, 0x0c); a.e(0xf8, 0xc1, 0x08); a.e(0xe4)   # d0 := mode index << 8 + type
    a.imm(0xcd, 0x0134); a.call(PUTB, 0x00, 0x00); a.br(0xca, "j")
    a.L("on")
    a.e(0x59, 0x0c); a.e(0xf8, 0xc1, 0x08); a.e(0xe4)   # d0 := mode index << 8 + level
    a.imm(0xcd, 0x8134); a.call(PUTV, 0x00, 0x00)
    a.L("j")
    a.e(0x58, 0x08); a.e(0xf2, 0xf2)                    # MDR restored
    a.e(0xf8, 0xfe, 0x14)                               # add 20,sp
    a.imm(0xdc, 0); rule_fix = len(a.c) - 4             # mov RULE,a0
    a.L("x")
    a.e(0xde, 0x00, 0x00)                               # retf [],0
    a.align()
    a.L("RULE"); a.e(*bytes(20)); a.L("GROUP"); a.e(*bytes(16))
    a.L("COND"); a.e(*struct.pack("<HHI", GRAIN, 0, 0)); a.L("ACT"); a.e(*struct.pack("<HH", 0, 0))
    struct.pack_into("<HHIIII", a.c, a.lab["RULE"], GTYPE, 2000, a.addr("GROUP"), 1, 0, 0)
    struct.pack_into("<IHHIHH", a.c, a.lab["GROUP"], a.addr("COND"), 1, 0, a.addr("ACT"), 1, 0)
    struct.pack_into("<I", a.c, rule_fix, a.addr("RULE"))
    code = a.done(); assert OFF + len(code) <= LIMIT

    cv["blocks"]["GGREY"] = {"file_off": OFF, "hex": code.hex()}
    ew.append({"va": SITE, "old": SITE_OLD, "new": (b"\xdc" + struct.pack("<i", a.addr("LK") - SITE)).hex(),
               "what": "%s: rule lookup exit -> LK (rule for the Grain Type row: greyed while Grain Intensity is Off)" % tag})
    cv["dlog"]["tags"].update(TAGS)
    cv["grain_type"]["grey_out"] = {"doc": "86, 121", "labels": {k: hex(a.addr(k)) for k in ("LK", "RULE", "GROUP", "COND", "ACT")}}
    cv["edits"] = cv["edits"] + ["%s: Grain Type row greyed out while Grain Intensity is Off (stock rule engine, row query only; "
                                 "the stored type is kept)" % tag]
    out = os.path.join(V.HERE, "dev", "caves", out_name)
    json.dump(cv, open(out, "w"), indent=1)
    print("wrote", out, "GGREY", len(code), " ".join("%s=%s" % (k, hex(a.addr(k))) for k in ("LK", "RULE")))


if __name__ == "__main__":
    main()
