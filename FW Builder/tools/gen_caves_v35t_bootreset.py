#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
# Copyright (C) 2026 ClockworkIdiot
"""gen_caves_v35t_bootreset.py: v35t = v35q base (v35k + RCHK reloads all five bases) + the one-shot look reset at power-on.
No probes. Design and camera evidence: doc 121 (v35l..v35s).

Build option: epl8mods.py --reset-looks-on-flash yes|no (default no). The build stamp (block RALL's first word) is 0 for
"no", which switches every part of this off (BOOT does nothing, FLASHCHK does nothing).

BOOT (site S1 0x7d9c6476: the load-all command at the end of the boot store setup 0x7d9c621e, before the OS starts; the
MODE image is in RAM, the settings DB and item registry are not built yet). Makes the stock call, then, only if PL8P is
valid and STAMP != 0 and STAMP != PL8P +0xE8 (plain memory writes, both aliases, no calls):
  1. every PL8P entry (bases and looks) bytes 0..5 := defaults; Grain / Halation / Grain Type stores (if valid) := 0;
  2. each listed item's own setting element := 0 (the stored default of all of them, camera log v35r): the 21 engine
     items of the five base pages (C / S / Sat / Gradation, Monotone filter and toning) and the Grain / Halation /
     Grain Type row items 0x2e1 / 0x2e2 / 0x2e3 (setting 0x84f9 elements 5 / 7 / 8; element 4 = DLOG level is not touched).
     Pointer resolved as 0x7d9c6128 does; written only if pointer + offset lies in the MODE image below PB3 (0x60a19b00);
  3. setting 35684 bank-0 words of the 21 engine items := 0 (the copy the Super Control Panel shows, camera v35s);
     pointer in the MODE image and + 0x500 below PB3;
  4. ACTIVE / base := none, +7 := RESET_PEND (RCHK completes the reset at the first P/A/S/M picture-mode change: BULK := 0,
     LOADE for all five bases, entry loaded), stamp stored, BRST := 'BRST' + stamp + count of elements written (step 2)
     + 0x10000 if step 3 ran.
Base (v35u, menu row removed): gen_caves_v35a.main("caves_epl8_v35u_base.json", "v35u", rchk_reload=True, ra_menu=False).
PRB4 (record 27 +24 -> PRB4 -> LOADC4): once per power-on, if BRST is valid, logs Basic 0x0621 (stamp) and 0x0622 (count).
"""
import json, os, struct, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from gen_caves_v27e import Asm, D2, D3, A2, A3
import gen_caves_v27e as V
import gen_caves_v35a as S2

B = 0x7d971020
ALL = D2 | D3 | A2 | A3
UNC = S2.UNC
PRB_OFF, PRB_LIMIT = 0xe9600, 0xea000
S1_SITE, S1_OLD, DISPATCH = 0x7d9c6476, "cdd30ca00c", 0x7d9c7149
PL, PLMAGIC, RESET_PEND, STAMP_AT, STORES, NIDX = S2.PL, 0x50384c50, S2.RESET_PEND, S2.STAMP_AT, S2.STORES, S2.NIDX
DEFT = bytes([0, 0, 0, 1, 0, 0])
BRST, BRST_MAGIC = 0xbda613c0, 0x54535242       # 'BRST', +4 stamp, +8 count (gap RAM next to GUARD 0xbda613b4)
DFLAG, DTAB_C, DTAB_A = 0xa0a84424, 0xa0a8c428, 0xa0a84428
IMAP = 0x7dcbefd0                               # item -> {u16 setting, u16 element}
MODE_LO, PB3_AT = 0x609faac0, 0x609faac0 + 0x1F040
SET_TBL = 35684
EITEMS = [it for eng in S2.ENGINE.values() for it in eng.values()]
ROWS = [0x2e1, 0x2e2, 0x2e3]
TAGS = {"0x0621": "looks reset at power-on (one-shot after flashing a build with --reset-looks-on-flash yes): every look's and "
                  "base's settings, Grain, Halation, Grain Type to default; completed at the first P/A/S/M picture-mode change "
                  "(0x060f), value = build stamp",
        "0x0622": "looks reset at power-on: setting elements zeroed (of 24) + 0x10000 if the Super Control Panel copy was zeroed"}


def u32(v): return struct.pack("<I", v).hex()


def main(src="caves_epl8_v35u_base.json", out_name="caves_epl8_v35u.json", tag="v35u"):
    p0 = V.stock_p0()
    cv = json.load(open(os.path.join(V.HERE, "dev", "caves", src)))
    ew = cv["extra_writes"]
    PUTB = int(cv["dlog"]["labels"]["PUTB"], 16)
    LOADC4 = int(cv["per_look"]["labels"]["LOADC4"], 16)
    STAMP = cv["per_look"]["flash_reset"]["stamp_file_off"] + B
    find = lambda pred: [w for w in ew if pred(w)]
    assert all(x == 0xff for x in p0[PRB_OFF:PRB_LIMIT])
    for k, b in cv["blocks"].items():
        e = b["file_off"] + len(bytes.fromhex(b["hex"])); assert e <= PRB_OFF or b["file_off"] >= PRB_LIMIT, k
    assert p0[S1_SITE - B:S1_SITE - B + 9].hex() == S1_OLD + "1cdf0030"
    assert not find(lambda w: w["va"] - 8 < S1_SITE + 9 and S1_SITE - 8 < w["va"] + len(bytes.fromhex(w["new"])))
    assert not set(TAGS) & set(cv["dlog"]["tags"])
    r27 = V.REC0 + 60 * V.REC_PM + 24
    lw = find(lambda w: w["va"] == r27); assert len(lw) == 1 and lw[0]["new"] == u32(LOADC4)
    rtbl = []
    for it in EITEMS + ROWS:
        st_, el = struct.unpack_from("<HH", p0, IMAP + 4 * it - B)
        sz = 2 if st_ & 7 == 2 else 4 if st_ & 7 == 4 else 1
        if it in ROWS: assert st_ == 0x84f9 and el in (5, 7, 8)
        idx = (st_ >> 4) * 8 + 4
        rtbl.append(struct.pack("<IIHBB", DTAB_A + idx, DTAB_C + idx, el * sz, sz, 0))

    a = Asm(B + PRB_OFF)
    n = [0]
    def jmpl(t):
        a.fix.append((len(a.c), ("j", t))); a.e(0xdc, 0, 0, 0, 0)
    def skip(op, t):                                                # branch-if-op to t (long)
        n[0] += 1; s = "_k%d" % n[0]; a.br(op ^ (0x01 if op in (0xc8, 0xc9) else 0x02), s); jmpl(t); a.L(s)
    def ld(at): a.e(0xfc, 0xa4, *struct.pack("<I", at))
    def st(at): a.e(0xfc, 0x81, *struct.pack("<I", at))
    def put(tag): a.imm(0xcd, tag); a.call(PUTB, 0x00, 0x00)
    def resolve(tag, use_a2):                                       # d0 = data pointer as 0x7d9c6128 (a2 entry / setting 35684)
        a.e(0xfc, 0xac, *struct.pack("<I", DFLAG)); a.e(0xa0, 0x00); a.br(0xc8, tag + "a")
        if use_a2: a.e(0xf8, 0x22, 0x04)                            # mov (4,a2),a0  (&table C entry)
        else: a.imm(0xdc, DTAB_C + (SET_TBL >> 4) * 8 + 4)
        a.e(0x70); a.e(0xa0, 0x00); a.br(0xc9, tag + "p")
        a.L(tag + "a")
        if use_a2: a.e(0xf0, 0x02)                                  # mov (a2),a0  (&table A entry)
        else: a.imm(0xdc, DTAB_A + (SET_TBL >> 4) * 8 + 4)
        a.e(0x70)
        a.L(tag + "p")

    # ---- EMIT. call [d2,d3,a2,a3],20 ----
    a.L("EMIT")
    ld(BRST); a.imm(0xc8, BRST_MAGIC); a.br(0xc9, "em_x")
    a.e(0x00); st(BRST)
    ld(BRST + 4); put(0x0621)
    ld(BRST + 8); put(0x0622)
    a.L("em_x")
    a.e(0xdf, 0xf0, 0x14)
    a.align()
    # ---- PRB4: record 27 +24 -> EMIT, then LOADC4 (registers as entered) ----
    a.L("PRB4")
    a.e(0xf8, 0xfe, 0xe8)
    a.e(0x42, 0x08); a.e(0x46, 0x0c); a.e(0x43, 0x10); a.e(0x47, 0x14)
    a.calll("EMIT", ALL, 20)
    a.e(0x58, 0x08); a.e(0x59, 0x0c); a.e(0x5c, 0x10); a.e(0x5d, 0x14)
    a.e(0xf8, 0xfe, 0x18)
    a.jmp(LOADC4)
    a.align()
    # ---- BOOT (S1) ----
    a.L("BOOT")
    a.call(DISPATCH, D2 | A2, 12)
    a.e(0xf8, 0xfe, 0xe0)                                           # add -32,sp
    a.e(0x42, 0x04); a.e(0x4a, 0x08); a.e(0x4e, 0x0c); a.e(0x4b, 0x10)   # save d0 (load result), d2, d3, a2
    a.e(0x00); st(BRST)                                             # no reset this boot (yet)
    ld(PL); a.imm(0xc8, PLMAGIC); skip(0xc9, "bt_x")                # PL8P valid?
    ld(STAMP); a.e(0xa0, 0x00); skip(0xc8, "bt_x")                  # option on?
    a.e(0xfc, 0xa5, *struct.pack("<I", STAMP_AT)); a.e(0xa4); skip(0xc8, "bt_x")   # new build?
    # 1. entries and stores
    for ali in (0, UNC):
        a.imm(0xdc, PL + 8 + ali); a.e(0x85, 23)
        a.L("bt_e%x" % ali)
        for f in range(6):
            a.e(0x80, DEFT[f]); a.e(0xf8, 0x50, f)
        a.e(0x20, 0x08); a.e(0x29, 0xff); a.br(0xc9, "bt_e%x" % ali)
    for k, (pb, mg) in enumerate(STORES):
        ld(pb); a.imm(0xc8, mg); a.br(0xc9, "bt_s%d" % k)
        for ali in (0, UNC):
            a.imm(0xdc, pb + 4 + ali); a.e(0x85, NIDX); a.e(0x00)
            a.L("bt_z%d%x" % (k, ali))
            a.e(0xf8, 0x50, 0x00); a.e(0x20, 0x01); a.e(0x29, 0xff); a.br(0xc9, "bt_z%d%x" % (k, ali))
        a.L("bt_s%d" % k)
    # 2. each item's own setting element := 0 ; d2 = count
    a.e(0x08)                                                       # clr d2
    a.imm(0xde, 0); rt_fix = len(a.c) - 4                           # a2 = RTBL (patched)
    a.e(0x8f, len(rtbl))
    a.L("bt_l")
    resolve("bt_r", True)
    a.e(0xf8, 0x66, 0x08); a.e(0xe4); a.e(0xf1, 0xe0)               # a0 = pointer + offset (d0 too)
    a.imm(0xc8, MODE_LO); a.br(0xc4, "bt_n")                        # below the MODE image -> skip
    a.imm(0xc8, PB3_AT - 4); a.br(0xc6, "bt_n")                     # at / past PB3 - 4 -> skip
    a.e(0xf8, 0x46, 0x0a); a.e(0x00)                                # d1 = size ; d0 = 0
    a.e(0xa5, 0x02); a.br(0xc8, "bt_h")
    a.e(0xf0, 0x50); a.imm(0xd0, UNC); a.e(0xf0, 0x50); a.br(0xca, "bt_c")   # movbu, both aliases
    a.L("bt_h"); a.e(0xf0, 0x70); a.imm(0xd0, UNC); a.e(0xf0, 0x70)          # movhu, both aliases
    a.L("bt_c"); a.e(0x48)                                          # count++
    a.L("bt_n")
    a.e(0x22, 0x0c); a.e(0x2b, 0xff); a.br(0xc9, "bt_l")
    # 3. setting 35684 bank-0 words of the engine items := 0 (the Super Control Panel copy)
    resolve("bt_t", False)
    a.imm(0xc8, MODE_LO); skip(0xc4, "bt_tx")
    a.imm(0xc8, PB3_AT - 0x500); skip(0xc6, "bt_tx")
    a.e(0xf1, 0xe0)                                                 # mov d0,a0
    a.e(0xf8, 0xe0, 0x03); skip(0xc9, "bt_tx")                      # aligned?
    a.e(0x04)                                                       # clr d1
    for ali in (0, UNC):
        if ali: a.imm(0xd0, UNC)
        for it in EITEMS:
            a.e(0xfa, 0x14, *struct.pack("<H", 4 * it))             # mov d1,(4*item,a0)
    a.imm(0xc0 + 2, 0x10000)                                        # add 0x10000,d2 (fc c2 imm32)
    a.L("bt_tx")
    # 4. header, stamp, BRST
    for ali in (0, UNC):
        a.imm(0xdc, PL + ali); a.e(0x80, 0xff); a.e(0xf8, 0x50, 0x04); a.e(0xf8, 0x50, 0x05)
        a.e(0x80, RESET_PEND); a.e(0xf8, 0x50, 0x07)
    a.e(0x88); st(BRST + 8)                                         # mov d2,d0 ; count
    ld(STAMP); st(STAMP_AT); st(STAMP_AT + UNC); st(BRST + 4)
    a.imm(0xcc, BRST_MAGIC); st(BRST)
    a.L("bt_x")
    a.e(0x58, 0x04); a.e(0x5a, 0x08); a.e(0x5b, 0x0c); a.e(0x5e, 0x10)
    a.e(0xf8, 0xfe, 0x20)                                           # add 32,sp
    a.e(0x1c); a.e(0xdf, 0x00, 0x30)                                # exthu d0 ; ret [],48 (the stock tail)
    a.align()
    a.L("RTBL"); a.e(*b"".join(rtbl)); a.align()
    struct.pack_into("<I", a.c, rt_fix, a.addr("RTBL"))
    for i, (pos, nm) in enumerate(a.fix):
        if isinstance(nm, tuple) and nm[0] == "call":
            a.fix[i] = (pos, ("j", nm[1]))
    code = bytes(a.done())
    assert PRB_OFF + len(code) <= PRB_LIMIT
    cv["blocks"]["BRST"] = {"file_off": PRB_OFF, "hex": code.hex()}
    ew.append({"va": S1_SITE, "old": S1_OLD, "new": (bytes([0xdc]) + struct.pack("<i", a.addr("BOOT") - S1_SITE)).hex(),
               "what": "%s: load-all call at the end of the boot store setup -> BOOT (looks reset at power-on)" % tag})
    lw[0]["new"] = u32(a.addr("PRB4")); lw[0]["what"] += "; %s: -> PRB4 (log 0x0621/0x0622 once) -> LOADC4" % tag
    cv["dlog"]["tags"].update(TAGS)
    cv["per_look"]["boot_reset"] = {"doc": "121", "flag": hex(BRST), "labels": {k: hex(a.addr(k)) for k in ("EMIT", "PRB4", "BOOT", "RTBL")},
                                    "items": [hex(x) for x in EITEMS + ROWS]}
    cv["edits"] = cv["edits"] + ["%s: looks reset at power-on (memory only, at the boot store setup) when built with "
                                 "--reset-looks-on-flash yes; completed at the first P/A/S/M picture-mode change" % tag]
    out = os.path.join(V.HERE, "dev", "caves", out_name)
    json.dump(cv, open(out, "w"), indent=1)
    print("wrote", out, "BRST", len(code), " ".join("%s=%s" % (k, hex(a.addr(k))) for k in ("EMIT", "PRB4", "BOOT", "RTBL")))


if __name__ == "__main__":
    main()
