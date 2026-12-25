#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
# Copyright (C) 2026 ClockworkIdiot
"""v31b = v31a + DLOG log points in the existing features (doc 118; CLAUDE.md "every feature logs").

Each log point is a detour: a few whole instructions inside an existing cave are replaced by `jmp stub` (+ nops); the
stub logs with PUTB / PUTV (doc 118 sec. 6: d0 = value, d1 = tag; all registers and PSW kept) and replays the
replaced instructions, then jumps back. No feature code moves; the replaced instructions are absolute or sp-relative
(no PC-relative operands) and no branch lands inside a replaced range (scanned over the whole of P0 for branches and stored pointers when built; independent review).
Stubs live in block DLOGR at file 0x3d000 (VA 0x7d9ae020), free 0xFF in stock (boot-loaded head run, EXTRA_REGIONS).

Log points (Basic = once per menu action or photo; Verbose = steps):
  0x0101 B  Grain row stored (SAVE, item 0x2e1 on-change)       value = GUI mode index << 8 | level 0..4
  0x0102 B  grain combiner set up for a still (GG)              value = combiner id (0x70 + level; 0x70 = Halation only)
  0x0103 B  Grain store initialised (first use or lost)         value = the old magic found (normally 'PL8H'; never that value here)
  0x0201 B  Halation row stored (HSAVE, item 0x2e2 on-change)   value = GUI mode index << 8 | level 0..4
  0x0202 B  halation combiner set up for a still (HALC)         value = combiner (11 Monotone base, 12 colour) << 8 | level
  0x0203 B  Halation store initialised                          value = the old magic found (normally 'PL8A'; never that value here)
  0x0301 B  picture mode selected (LOADC, item 0x6f on-change)  value = GUI mode index (Vivid 0, Natural 1, Muted 2,
                                                                Monotone 3, Portrait 5, looks 28 + slot)
  0x0401 B  toning / filter strength up (SCP strip)             value = changed << 16 | 0xc4 toning / 0xc5 filter << 8 | level 0..10 (5 = 0)
  0x0402 B  toning / filter strength down                       same
  0x0403 B  toning / filter store initialised                   value = the old magic found (normally 'PL8S'; never that value here)
  0x0501 B  Right/OK on the Picture Mode list (VLOAD)           value = highlighted GUI mode index
  0x8502 V  menu transition (Right / OK) seen by hook V         value = controller page id (3 = Picture Mode list)
Not logged on purpose: the look colour-matrix hooks and the toning / filter matrix (they run per live-view frame).
"""
import json, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import gen_caves_v27e as V      # noqa: E402

B = V.B
OFF = 0x3d000                     # DLOGR block (VA 0x7d9ae020); 0x3c000-0x3d000 stays GTYPE's (grain-type branch)
LIMIT = 0x3e000                   # DLOG block starts here

# (name, site VA, replaced bytes, tag, value loader, replay first?)
# value loaders run inside the log site with the caller's d0 / d1 / a0 at (4,sp) / (8,sp) / (12,sp) and must leave the
# value in d0 (they may use d1). Empty = the caller's d0.
L_IDX_LEVEL = bytes.fromhex("5804" "f8c008" "5908" "f214")             # d0 = (d0 << 8) | d1
L_TONE = bytes.fromhex("f1d5" "f8e1ff" "f8c108" "f041" "f214" "5904" "f8c110" "f214")
#        mov a1,d1 ; and 255,d1 ; asl 8,d1 ; movbu (a1),d0 ; or d1,d0 ; mov (4,sp),d1 ; asl 16,d1 ; or d1,d0
L_HALC = bytes.fromhex("88" "f8c008" "5904" "f214")                    # d0 = d2 << 8 | caller d0
L_D1 = bytes.fromhex("5808")                                           # d0 = caller d1
SITES = [
    ("SAVE",   0x7d9ab5b0, "fcdc049ba160",       0x0101, L_IDX_LEVEL, False),
    ("SAVEI",  0x7d9ab545, "00fcdc049ba160",     0x0103, b"",         False),
    ("HSAVE",  0x7d9ab680, "fcdc449ba160",       0x0201, L_IDX_LEVEL, False),
    ("HSAVEI", 0x7d9ab615, "00fcdc449ba160",     0x0203, b"",         False),
    ("LOADC",  0x7d9ab6c9, "4204f1e104",         0x0301, b"",         False),
    ("VLOAD",  0x7d9ab741, "f1e18304fca4009ba160", 0x0501, b"",       False),
    ("VIEWH",  0x7d9ab799, "42145c10f80448",     0x8502, L_D1,        True),
    ("HALC",   0x7d9ab86f, "f8c005fcdcb8b79a7d", 0x0202, L_HALC,      False),
    ("GG",     0x7d9b7b61, "82f8030826a817",     0x0102, b"",         False),
    ("TU",     0x7d9b76c0, "f8fef84204",         0x0401, L_TONE,      False),
    ("TD",     0x7d9b779d, "f8fef84204",         0x0402, L_TONE,      False),
    ("TUI",    0x7d9b7653, "8005fc82c49aa160",   0x0403, b"",         False),
    ("TDI",    0x7d9b772f, "8005fc82c49aa160",   0x0403, b"",         False),
]
TAGS = {
    "0x0101": "Grain row stored, value = GUI mode index << 8 | level 0..4",
    "0x0102": "grain combiner set up for a still, value = combiner id (0x70 + Grain level; 0x70 = Halation only)",
    "0x0103": "Grain store initialised (first use or lost), value = old magic found (not the valid one)",
    "0x0201": "Halation row stored, value = GUI mode index << 8 | level 0..4",
    "0x0202": "halation combiner set up for a still, value = combiner (11 Monotone base / 12 colour) << 8 | level",
    "0x0203": "Halation store initialised (first use or lost), value = old magic found (not the valid one)",
    "0x0301": "picture mode selected, value = GUI mode index",
    "0x0401": "toning / filter strength up, value = changed << 16 | 0xc4 toning or 0xc5 filter << 8 | level 0..10",
    "0x0402": "toning / filter strength down, value = changed << 16 | 0xc4 toning or 0xc5 filter << 8 | level 0..10",
    "0x0403": "toning / filter store initialised (first use or lost), value = old magic found (not the valid one)",
    "0x0501": "Right/OK on the Picture Mode list (settings page load), value = highlighted GUI mode index",
    "0x8502": "menu transition (Right / OK), value = controller page id (3 = Picture Mode list)",
}


def site(a, tag, load, putb, putv):
    a.e(0xf8, 0xfe, 0xf0)                                  # add -16,sp
    a.e(0x42, 0x04); a.e(0x46, 0x08); a.e(0x43, 0x0c)       # save d0, d1, a0
    a.e(*load)
    a.imm(0xcd, tag)                                       # mov tag,d1
    a.call(putv if tag & 0x8000 else putb, 0x00, 0x00)    # call PUTx,[],0
    a.e(0x58, 0x04); a.e(0x59, 0x08); a.e(0x5c, 0x0c)       # restore d0, d1, a0
    a.e(0xf8, 0xfe, 0x10)                                  # add 16,sp


def block_of(cv, va):
    for k, b in cv["blocks"].items():
        s = B + b["file_off"]; n = len(bytes.fromhex(b["hex"]))
        if s <= va < s + n:
            return k, va - s
    raise SystemExit("no block holds 0x%x" % va)


def install(cv):
    lab = {k: int(v, 16) if isinstance(v, str) else v for k, v in cv["dlog"]["labels"].items()}
    putb, putv = lab["PUTB"], lab["PUTV"]
    a = V.Asm(B + OFF)
    patches = []
    for name, va, old, tag, load, replay_first in SITES:
        old = bytes.fromhex(old)
        assert len(old) >= 5
        k, o = block_of(cv, va)
        hb = bytes.fromhex(cv["blocks"][k]["hex"])
        assert hb[o:o + len(old)] == old, (name, hb[o:o + len(old)].hex())
        a.L(name)
        if replay_first:
            a.e(*old)
        site(a, tag, load, putb, putv)
        if not replay_first:
            a.e(*old)
        a.jmp(va + len(old))
        patches.append((k, o, va, len(old), a.addr(name)))
        a.align(2)
    code = a.done()
    assert OFF + len(code) <= LIMIT
    for k, o, va, n, stub in patches:
        hb = bytearray.fromhex(cv["blocks"][k]["hex"])
        j = stub - va
        hb[o:o + n] = bytes([0xdc]) + j.to_bytes(4, "little", signed=True) + b"\xcb" * (n - 5)
        cv["blocks"][k]["hex"] = hb.hex()
    cv["blocks"]["DLOGR"] = {"file_off": OFF, "hex": code.hex()}
    cv["dlog"]["tags"].update(TAGS)
    cv["dlog"]["retrofit"] = {n: {"site": hex(va), "stub": hex(a.addr(n)), "tag": hex(t), "replaced": o}
                              for n, va, o, t, _, _ in SITES}
    return code


if __name__ == "__main__":
    src = os.path.join(V.HERE, "patch", "caves_epl8_v31a.json")
    cv = json.load(open(src))
    code = install(cv)
    cv["edits"] = cv["edits"] + ["v31b: DLOG log points in Grain, Halation, picture mode, toning / filter strength, menus "
                                 "(13 detours, block DLOGR %d B at file 0x%x)" % (len(code), OFF)]
    out = os.path.join(V.HERE, "dev", "caves", "caves_epl8_v31b.json")
    json.dump(cv, open(out, "w"), indent=1)
    print("wrote", out, "DLOGR", len(code), "B")
