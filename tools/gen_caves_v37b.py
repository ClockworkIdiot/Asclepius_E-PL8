#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
# Copyright (C) 2026 ClockworkIdiot
"""gen_caves_v37b.py: v37b = v36d + the look's name in EXIF and in the playback information (docs 123, 124). Release chain: gen_caves_release.py.
v37a (camera: names right in shots and playback) set the name in RAW Data Edit too early: the camera then copies the RAW's own EXIF tags,
ImageDescription included, over it, so a RAW shot with one look and developed with another kept the old name. v37b sets it after that copy.

EXIF: ImageDescription (IFD0 0x010e, 32 bytes) = "Look: <name>", padded with spaces, NUL at the end, exactly like the stock
"OLYMPUS DIGITAL CAMERA". The maker note's PictureMode still holds the base mode.
Block LNAME, file 0x3c400..0x3d000 (free after GTYPE).

Writing. Every photo has its own EXIF structure (19768 bytes): +1448 ImageDescription, +18187 picture-mode byte.
  NAMER(a0 = structure, d0 = mode just stored there, d1 = site)  always writes all 32 bytes: slot s = setting 40249 in 1..18, RAW[s] (the
        look's base mode word) == mode and setting 38017 == mode -> FLD[s], else the stock text. The picture code itself only asks for a
        slot and MODE == the frame's mode, so NAMER is stricter: it needs the look's own base mode too (review v37a, finding 2; 0x8704
        shows a case that differs). Returns d0 = mode.
  CAP   0x7db8bffa  shot parameters filled in (every frame): the mode has just been read from setting 38017
  BRK   0x7de1873d  ART bracket: a frame's mode is replaced
  RDE   0x7dd2f6b1  RAW Data Edit, every setting choice (also RAW loads for display, which write no file): the end of play_exif_get_default_raw,
        just after 0x7dd2e95f copied the RAW's tags (table 0x7def71c0 holds ImageDescription) and setting 38017 is back to its own value
  FLD (18 x 32) and RAW (18) are filled in by epl8mods.py (caves key "look_name").
Playback. get_still_info calls StillInfo at 0x7e1b4055 -> PLAY: stock call, then if the colour tone is 1..5 (Vivid, Natural, Muted,
  Portrait, Monotone) and ImageDescription starts with "Look: ", the name (from the FILE, so it survives a changed look set) goes
  to one of two RAM buffers as UTF-16 and the colour tone becomes 24. The two switches on the colour tone get an entry for 24:
  0x7e1b482d (component; table 0x7e47b014, 24 -> 25 entries) and 0x7e272546 (text; table 0x7e4c8ff0, 23 -> 24 entries), which
  returns string id 2360 (help text of the lever, which this camera does not have).
  STR   string lookup 0x7e25f47b, in front of block TONE's H: id 2360 -> the buffer. Two buffers in turn, so that a new name
        never has the same address as the one on screen (doc 92).
RAM (never-loaded gap, uncached): 0xbda61400 pointer to the current buffer, 0xbda61420 / 0xbda61460 buffers (64 bytes each).
No setting, store or P1 text is changed. Log tags 0x07xx.
"""
import json, os, struct, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from gen_caves_v27e import Asm, D2, D3, A2, A3
import gen_caves_v27e as V

B = 0x7d971020
OFF, LIMIT = 0x3c400, 0x3d000
ALL = D2 | D3 | A2 | A3
GETTER = 0x7d9c6c18                              # get(d0 setting, a0 = 0, d1 element) -> d0 ; [d2,d3],12
SLOT, MODE = 40249, 38017
DESC, MODEB = 1448, 18187
STILLINFO, ASCII = 0x7dc15c88, 0x7dc1251a        # [..],64 ; ASCII(d0 ifd, d1 tag, a0 = 0, a1 = 0) -> a0 = text in the header or 0 ; [..],52
TONE_ST, TONE = 108, 380                         # StillInfo result: colour tone status (0 = found) and value
NEW_TONE, STR_ID = 24, 2360
PTR, BUF0, BUF1 = 0xbda61400, 0xbda61420, 0xbda61460
PREFIX, MAXN = b"Look: ", 25                     # 6 + 25 + NUL = 32
STOCK_DESC = b"OLYMPUS DIGITAL CAMERA".ljust(31) + b"\0"
CAP, CAP_OLD, CAP_BACK = 0x7db8bffa, "fad20b47f052", 0x7db8c000
BRK, BRK_OLD, BRK_BACK = 0x7de1873d, "fa520b47f86002", 0x7de18744
RDE, RDE_OLD, RDE_BACK = 0x7dd2f6b1, "243611f17c", 0x7dd2f6b6
RDE_CTX = 0x7dd2f6a9, "9c5d28cdb3f2f014243611f17cf060"   # mov a3,a0 ; mov (40,sp),a1 ; call 0x7dd2e95f ; <site> ; movhu (a0),d0
PLAY, PLAY_OLD = 0x7e1b4055, "dd331ca6fff040"
SW1_N, SW1_T, SW1_TAB, SW1_BACK = 0x7e1b482e, 0x7e1b4834, 0x7e47b014, 0x7e1b4897
SW2_N, SW2_T, SW2_TAB, SW2_BACK = 0x7e272547, 0x7e27254f, 0x7e4c8ff0, 0x7e2725c7
STR, STR_STOCK = 0x7e25f47b, "82cd16000000"
TAGS = {
    "0x0701": "look name written to a photo's EXIF, value = site (1 shot, 2 ART bracket frame, 3 RAW Data Edit or a RAW loaded for display) << 16 | look slot (0 = none, stock text) << 8 | picture mode word",
    "0x0702": "playback: look name found in the photo, value = base mode shown before (1 Vivid, 2 Natural, 3 Muted, 4 Portrait, 5 Monotone) << 8 | name length",
    "0x8703": "playback: no look name in the photo, value = colour tone (base mode as 0x0702; art filters etc. not logged)",
    "0x8704": "look name not written although a slot is set, value = slot << 16 | current picture mode << 8 | mode of this photo",
}


def code(va0, putb, putv, h_old, tab1, tab2):
    a = Asm(va0); fixes = []
    w32 = lambda v: struct.pack("<I", v & 0xffffffff)
    def adr(op, name): a.imm(op, 0); fixes.append((len(a.c) - 4, name))
    def put(tag): a.imm(0xcd, tag); a.call(putv if tag & 0x8000 else putb, 0, 0)      # d0 = value ; keeps everything but d1

    def jmpl(n): a.fix.append((len(a.c), ("jmp", n))); a.e(0xdc, 0, 0, 0, 0)
    def skip(op, n, t): a.br(op, n); jmpl(t); a.L(n)                       # op = condition to go on, else jump to t

    # ---- data (FLD and RAW filled in by epl8mods.py) ----
    a.L("FLD"); a.e(*bytes(18 * 32))
    a.L("RAW"); a.e(*bytes(18)); a.align()
    a.L("STK"); a.e(*STOCK_DESC)
    a.L("PFX"); a.e(*PREFIX); a.align()
    a.L("TAB1"); a.e(*tab1); fixes.append((len(a.c), "TONE1")); a.e(0, 0, 0, 0)
    a.L("TAB2"); a.e(*tab2); fixes.append((len(a.c), "TONE2")); a.e(0, 0, 0, 0)

    # ==== NAMER(a0 structure, d0 mode, d1 site) -> d0 = mode. call [d2,d3,a2,a3],28 ; (4,sp) site, (8,sp) slot ====
    a.L("NAMER")
    a.e(0x82); a.e(0x16)                                              # d2 = mode (byte)
    a.e(0x92); a.e(0xfa, 0xd2, *struct.pack("<H", DESC))                 # a2 = field
    a.e(0x46, 0x04); a.e(0x00); a.e(0x42, 0x08)
    a.imm(0xcc, SLOT); a.e(0x90, 0x00); a.e(0x04); a.call(GETTER, D2 | D3, 12)
    a.e(0x83); a.e(0x2b, 0xff)                                         # d3 = slot - 1
    a.e(0xaf, 17); a.br(0xc5, "n_stk")                                  # unsigned > 17: no look
    a.imm(0xcc, MODE); a.e(0x90, 0x00); a.e(0x04); a.call(GETTER, D2 | D3, 12)
    a.e(0x14); a.e(0xa8); a.br(0xc9, "n_mis")                            # current mode != this photo's
    adr(0xdc, "RAW"); a.e(0xf1, 0x6c); a.e(0xf0, 0x44); a.e(0xa9); a.br(0xc9, "n_mis")   # RAW[d3] != mode
    a.e(0x8c); a.e(0x40); a.e(0x42, 0x08)                               # (8,sp) = slot
    a.e(0x8c); a.e(0xf8, 0xc0, 0x05); adr(0xdd, "FLD"); a.e(0xf1, 0x61)     # a1 = FLD + 32 * d3
    a.br(0xca, "n_cp")
    a.L("n_mis")                                                      # d0 = current mode or (RAW differs) the same
    a.e(0xf8, 0xc0, 0x08); a.e(0xe8); a.e(0x8d); a.e(0x44); a.e(0xf8, 0xc1, 0x10); a.e(0xe4)   # d0 = d0 << 8 + d2 + (slot << 16)
    put(0x8704)
    a.L("n_stk"); adr(0xdd, "STK")
    a.L("n_cp"); a.e(0x98); a.e(0x85, 32)
    a.L("n_l"); a.e(0xf0, 0x41); a.e(0xf0, 0x50); a.e(0x45); a.e(0x41); a.e(0x29, 0xff); a.br(0xc9, "n_l")
    a.e(0x58, 0x04); a.e(0xf8, 0xc0, 0x08); a.e(0x59, 0x08); a.e(0xe4); a.e(0xf8, 0xc0, 0x08); a.e(0xe8)    # (site << 8 + slot) << 8 + mode
    put(0x0701)
    a.e(0x88); a.e(0xdf, 0xf0, 28); a.align()

    # ==== CAP: a2 = structure, d0 = mode. d1, a0, a1 are dead (a firmware call has just returned) ====
    a.L("CAP")
    a.e(0x98)                                                        # mov a2,a0
    a.e(*bytes.fromhex(CAP_OLD))                                       # add 18187,a2 ; movbu d0,(a2)
    a.e(0x85, 1); a.calll("NAMER", ALL, 28)
    a.jmp(CAP_BACK); a.align()
    # ==== BRK: a2 = structure, a0 = bracket entry (kept), d0 = mode ====
    a.L("BRK")
    a.e(*bytes.fromhex(BRK_OLD[:8]))                                   # movbu d0,(18187,a2)
    a.e(0xf8, 0xfe, 0xf8); a.e(0x43, 0x04)                              # add -8,sp ; mov a0,(4,sp)
    a.e(0x98); a.e(0x85, 2); a.calll("NAMER", ALL, 28)
    a.e(0x5c, 0x04); a.e(0xf8, 0xfe, 0x08)
    a.e(*bytes.fromhex(BRK_OLD[8:]))                                   # movhu (2,a0),d0
    a.jmp(BRK_BACK); a.align()
    # ==== RDE: a3 = structure (its final mode byte). d0, d1, a0, a1 are dead (a firmware call has just returned) ====
    a.L("RDE")
    a.e(0x9c); a.e(0xfa, 0x43, *struct.pack("<H", MODEB)); a.e(0x85, 3)    # a0 = structure ; d0 = mode ; d1 = site
    a.calll("NAMER", ALL, 28)
    a.e(*bytes.fromhex(RDE_OLD))                                       # mov 4406,a0 ; add a3,a0
    a.jmp(RDE_BACK); a.align()

    # ==== PLAY(d0 = 0, a0 = result structure): StillInfo + look name. call [d2,d3,a2,a3],24 ; (4,sp) buffer ====
    a.L("PLAY")
    a.e(0x92); a.call(STILLINFO, ALL, 64); a.e(0x83)                     # a2 = result ; d3 = return value
    a.e(0xf8, 0x02, TONE_ST); a.e(0xa0, 0); skip(0xc8, "p_1", "p_x")
    a.e(0xfa, 0x02, *struct.pack("<H", TONE)); a.e(0x28, 0xff); a.e(0xa0, 4); skip(0xc7, "p_2", "p_x")     # tone - 1 > 4
    a.e(0x80, 1); a.e(0x2d, 0x0e, 0x01); a.e(0x90, 0x00); a.e(0x91); a.call(ASCII, ALL, 52)
    a.e(0xb0, 0); skip(0xc9, "p_3", "p_no")
    a.e(0x93); adr(0xdc, "PFX"); a.e(0x85, len(PREFIX))                  # a3 = text
    a.L("p_p"); a.e(0xf0, 0x43); a.e(0xf0, 0x48); a.e(0xa8); a.br(0xc9, "p_no")
    a.e(0x4d); a.e(0x41); a.e(0x29, 0xff); a.br(0xc9, "p_p")
    a.e(0xfc, 0xa0, *w32(PTR)); a.imm(0xdd, BUF0); a.imm(0xd8, BUF0); a.br(0xc9, "p_b"); a.imm(0xdd, BUF1)
    a.L("p_b"); a.e(0x47, 0x04); a.e(0x00); a.e(0xf8, 0x71, 2 * MAXN); a.e(0x08); a.e(0x04)                    # d2 = characters ; d1 = length without trailing spaces
    a.L("p_l")
    a.e(0xf0, 0x43); a.e(0x4d)
    a.e(0xa0, 0x20); a.br(0xc4, "p_e"); a.e(0xa0, 0x7e); a.br(0xc5, "p_e")  # end at NUL or anything not printable
    a.e(0xa0, 0x40); a.br(0xc8, "p_no")                                  # '@' starts a glyph code
    a.e(0xf0, 0x71); a.e(0x21, 0x02); a.e(0x48)
    a.e(0xa0, 0x20); a.br(0xc8, "p_s"); a.e(0x89)
    a.L("p_s"); a.e(0xaa, MAXN); a.br(0xc9, "p_l")
    a.L("p_e")
    a.e(0xa5, 0); a.br(0xc8, "p_no")
    a.e(0x5c, 0x04); a.e(0x84); a.e(0xe0); a.e(0xf1, 0x60); a.e(0x00); a.e(0xf0, 0x70)     # NUL after the name
    a.e(0x5c, 0x04); a.e(0xfc, 0x80, *w32(PTR))
    a.e(0xfa, 0x0a, *struct.pack("<H", TONE)); a.e(0xf8, 0xc2, 0x08); a.e(0xe6)          # d2 = old tone << 8 + length
    a.e(0x80, NEW_TONE); a.e(0xfa, 0x12, *struct.pack("<H", TONE))
    a.e(0x88); put(0x0702); a.br(0xca, "p_x")
    a.L("p_no"); a.e(0xfa, 0x02, *struct.pack("<H", TONE)); put(0x8703)
    a.L("p_x"); a.e(0x8c); a.e(0xdf, 0xf0, 24); a.align()

    a.L("TONE1"); a.e(0x80, NEW_TONE); a.jmp(SW1_BACK)                     # component switch: 24 stays 24
    a.L("TONE2"); a.e(0x2f, *struct.pack("<H", STR_ID)); a.jmp(SW2_BACK); a.align()   # text switch: d3 = string id

    # ==== STR: string lookup entry (d0 = id ; frame [d2],8 ; d1, a0, a1 scratch) ====
    a.L("STR")
    a.e(0x81); a.e(0x1d); a.e(0xfa, 0xc9, *struct.pack("<H", STR_ID)); a.br(0xc9, "s_o")
    a.e(0xfc, 0xa0, *w32(PTR)); a.imm(0xd8, BUF0); a.br(0xc8, "s_h"); a.imm(0xd8, BUF1); a.br(0xc8, "s_h")
    a.L("s_o"); a.jmp(h_old)
    a.L("s_h"); a.e(0xdf, 0x80, 0x08)
    a.align()
    for pos, nm in fixes: struct.pack_into("<I", a.c, pos, a.addr(nm))
    return a, bytes(a.done())


def main(src="caves_epl8_v36d.json", out_name="caves_epl8_v37b.json", tag="v37b"):
    p0 = V.stock_p0()
    cv = json.load(open(os.path.join(V.HERE, "dev", "caves", src)))
    ew = cv["extra_writes"]
    dl = cv["dlog"]["labels"]
    assert all(x == 0xff for x in p0[OFF:LIMIT]) and not set(TAGS) & set(cv["dlog"]["tags"])
    for k, b in cv["blocks"].items():
        assert b["file_off"] + len(b["hex"]) // 2 <= OFF or b["file_off"] >= LIMIT, k
    assert STR_ID not in [s["id"] for s in cv["extra_strings"]]
    rd = lambda va, n: p0[va - B:va - B + n]
    assert rd(RDE_CTX[0], len(RDE_CTX[1]) // 2).hex() == RDE_CTX[1]
    tab1, tab2 = rd(SW1_TAB, 24 * 4), rd(SW2_TAB, 23 * 4)
    assert all(SW1_TAB - 0x300000 < x < SW1_TAB for x in struct.unpack("<24I", tab1)) and struct.unpack("<23I", tab2)[22] == 0x7e2725b5
    s = [w for w in ew if w["va"] == STR]; assert len(s) == 1 and s[0]["old"] == STR_STOCK and s[0]["new"][:2] == "dc"
    h_old = STR + struct.unpack("<i", bytes.fromhex(s[0]["new"])[1:5])[0]
    a, c = code(B + OFF, int(dl["PUTB"], 16), int(dl["PUTV"], 16), h_old, tab1, tab2); assert OFF + len(c) <= LIMIT
    L = {k: a.addr(k) for k in ("FLD", "RAW", "NAMER", "CAP", "BRK", "RDE", "PLAY", "TAB1", "TAB2", "TONE1", "TONE2", "STR")}
    rel = lambda va, t: struct.pack("<i", t - va).hex()
    new = [
        {"va": CAP, "old": CAP_OLD, "new": "dc" + rel(CAP, L["CAP"]) + "cb", "what": "v37a: shot parameters, picture mode stored -> CAP (look name in EXIF)"},
        {"va": BRK, "old": BRK_OLD, "new": "dc" + rel(BRK, L["BRK"]) + "cbcb", "what": "v37a: ART bracket frame mode stored -> BRK (look name in EXIF)"},
        {"va": RDE, "old": RDE_OLD, "new": "dc" + rel(RDE, L["RDE"]), "what": "v37b: RAW Data Edit, after the RAW's EXIF tags were copied -> RDE (look name in EXIF)"},
        {"va": PLAY, "old": PLAY_OLD, "new": "dd" + rel(PLAY, L["PLAY"]) + "f018", "what": "v37a: playback still info -> PLAY (look name from the file)"},
        {"va": SW1_N, "old": "17", "new": "%02x" % NEW_TONE, "what": "v37a: component colour-tone switch bound 23 -> 24"},
        {"va": SW1_T, "old": struct.pack("<I", SW1_TAB).hex(), "new": struct.pack("<I", L["TAB1"]).hex(), "what": "v37a: component colour-tone switch table"},
        {"va": SW2_N, "old": "17", "new": "%02x" % NEW_TONE, "what": "v37a: playback text switch bound 23 -> 24"},
        {"va": SW2_T, "old": struct.pack("<I", SW2_TAB).hex(), "new": struct.pack("<I", L["TAB2"]).hex(), "what": "v37a: playback text switch table"},
    ]
    for w in new:
        n = len(w["old"]) // 2; assert rd(w["va"], n).hex() == w["old"], hex(w["va"]); assert len(w["new"]) == len(w["old"])
        assert not [x for x in ew if x["va"] < w["va"] + n and w["va"] < x["va"] + len(x["new"]) // 2], hex(w["va"])
    ew += new
    s[0]["new"] = "dc" + rel(STR, L["STR"]) + "cb"; s[0]["what"] += "; v37a: -> STR first (string 2360 = look name in playback)"
    cv["blocks"]["LNAME"] = {"file_off": OFF, "hex": c.hex()}
    cv["dlog"]["tags"].update(TAGS)
    cv["look_name"] = {"field_file_off": L["FLD"] - B, "raw_file_off": L["RAW"] - B, "prefix": PREFIX.decode(),
                       "labels": {k: "0x%08x" % v for k, v in L.items()}, "string_id": STR_ID,
                       "ram": {"PTR": hex(PTR), "BUF0": hex(BUF0), "BUF1": hex(BUF1)}}
    json.dump(cv, open(os.path.join(V.HERE, "dev", "caves", out_name), "w"), indent=1)
    print("%s: LNAME %d bytes, file 0x%x..0x%x; labels %s" % (tag, len(c), OFF, OFF + len(c), {k: hex(v) for k, v in L.items()}))


if __name__ == "__main__":
    main()
