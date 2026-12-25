#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
# Copyright (C) 2026 ClockworkIdiot
"""gen_caves_v38c.py: v38c = v37b + looks in RAW Data Edit, Custom1 / Custom2 (doc 125). Last step of gen_caves_release.py.
v38b = v38a (never flashed) + review finding 2: nothing is restored if the picture mode was changed while the picture was being developed.
v38c: the camera develops a RAW twice, for the preview (requests 146-148) and again for the file (request 144, play_save_raw). v38b only covered
the preview (camera, 2026-12-22: saved files had the strength and the colours of the active entry). SAVE covers the second one.

Choosing. The picture modes of Custom1 / Custom2 are items 505 / 506 (setting 57137, element 0 / 1). Each has a second member, 507 / 508
(setting 57153): Monotone 1, all others 0. No stock code uses it to make the picture; the GUI (0x7e178a7e / 0x7e178b8b) copies its low byte
into the 18-byte record of the current edit and develops the RAW again only if that record changed, so each look needs its own value. A look's row is {base mode word,
0x10 + slot}, so the slot is stored, saved and reset together with the mode. Tables and on-screen lists: plumbing step 15
(lib/epl8_plumbing.py, caves key "raw_edit_looks"); no cave space.
Developing. Block RDLK, file 0x3c980..0x3d000 (after LNAME). play_edit_main calls play_edit_raw_edit at one place, 0x7dd2d8e5 (requests 146 Current,
147 Custom1, 148 Custom2). The call returns only when the picture has been developed (queue write, then read, in 0x7d9bd250).
  SITE  -> WRAP(a0 = request). 146: the stock call, nothing else. 147 / 148:
        slot = second member - 0x10 if 1..18 and RAW[slot] == the bank's mode word, else 0 (stock mode)
        settings 40249 (slot) := slot; 38017 (mode) := the bank's mode word if it is 1..5 (else left alone)
        PL8S (toning / filter strengths) := those of the look / base mode (LDS), neutral for anything else
        OV := valid, entry; stock call; OV cleared; all three restored (also when the stock call reports an error: it has one exit),
        but only if slot, mode and the ACTIVE entry are still as WRAP left them: the screen task keeps running, and a mode chosen meanwhile stays.
        So the colours, Grain, Halation, Grain Type and the EXIF name need no change: they all read 40249 / 38017.
        The stock code changes 38017 for Photo Story in the same way, but restores it before the development (0x7dd2ea39 / 0x7dd2ee5d).
  SAVE  0x7dd2d934, the call of play_save_raw (0x7dd3b7a6; only for a picture of type 1280 = RAW). After a Current edit (LAST not set): the stock call.
        After a Custom1 / 2 edit: mode word and look are taken from the picture's own EXIF structure (+18187, and the name in +1448 against
        LNAME's FLD / RAW), so they are those of the picture being saved; then the same switch, stock call and restore as WRAP. The structure
        still holds the settings that APPLY put there: the save does not build it again.
  RDS   in front of LNAME's RDE (0x7dd2f6b1, end of play_exif_get_default_raw): OV valid -> APPLY(a0 = EXIF structure)
        The banks share Contrast / Sharpness / Saturation / filter / toning with the per-mode items, which hold the ACTIVE entry's values
        (per-look settings). APPLY puts the chosen entry's stored values into the structure: +18158 contrast, +18154 sharpness,
        +18184 saturation (not Monotone), +18188 filter and +18189 toning (Monotone). Entry == ACTIVE: the items are right already.
        White balance, exposure, Gradation etc. stay the bank's own.
RAM (never-loaded gap, uncached): 0xbda614a0 OV magic, +4 entry, +8 LAST (magic: the last edit was Custom1 / 2). Only the PLAY_IMAGE task uses it.
Fixes on the way: a stock mode in Custom1 / 2 with the same mode word as the active look got that look.
Log tags 0x08xx.
"""
import json, os, struct, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from gen_caves_v27e import Asm, D2, D3, A2, A3
import gen_caves_v27e as V
import gen_caves_v36a as S3
import gen_caves_v37b as LN

B, UNC, ALL = 0x7d971020, V.UNC, D2 | D3 | A2 | A3
OFF, LIMIT = 0x3c980, 0x3d000
GETTER, SETTER = 0x7d9c6c18, 0x7d9c6cef          # get [d2,d3],12 ; set(d0 id, a0 = 0, d1 element, a1 value) [d2],28
SLOT, MODE, BMODE, BSEL = 40249, 38017, 57137, 57153
SELBASE = 0x10                                   # second member of a look's row = SELBASE + slot
RAWSAVE, SAVE_S, SAVE_OLD = 0x7dd3b7a6, 0x7dd2d934, "dd72de0000f018"
TAKEH, EXIFP = 0x7dd3d747, 0x7dd3c3ad            # play handle -> take handle [d2,d3],20 ; take handle -> a0 = EXIF structure [d2],8
DESC = LN.DESC
RAWEDIT, SITE, SITE_OLD, SITE_BACK = 0x7dd2d9e8, 0x7dd2d8e5, "cd0301f040", 0x7dd2d8ea
SITE_CTX = 0x7dd2d8e4, "98cd0301f040ca6f"
PL, PLM, NENT, PS, PSM, PEND = S3.PL, S3.PLM, S3.NENT, S3.PS, S3.PSM, S3.PEND
LAST = 0xbda614a8
OV, OV_M = 0xbda614a0, 0x4b4c4452                 # 'RDLK'
F_MODE, F_C, F_S, F_SAT, F_FIL, F_TON = 18187, 18158, 18154, 18184, 18188, 18189
TAGS = {
    "0x0801": "RAW Data Edit with Custom1 / Custom2: development starts, value = step (0 preview Custom1, 1 preview Custom2, 2 saving the file) << 16 | look slot (0 = stock mode) << 8 | picture mode word (low byte)",
    "0x0802": "RAW Data Edit with Custom1 / Custom2: development finished and the camera's own look restored, value = stock result (0 = done) << 16 | look slot now << 8 | picture mode now (low byte)",
    "0x0803": "RAW Data Edit: picture mode changed during the development, nothing restored, value = look slot now << 8 | picture mode now (low byte)",
    "0x8803": "RAW Data Edit: stored settings used, value = entry << 24 | Contrast << 16 | Sharpness << 8 | Saturation (signed bytes; entries 0-4 Vivid, Natural, Muted, Monotone, Portrait, 5.. = look slot 1..)",
    "0x8804": "RAW Data Edit: stored Monotone settings used, value = colour filter << 8 | toning",
    "0x8806": "RAW Data Edit: toning << 8 | colour filter strength in use (levels 0..10, 5 = 0)",
    "0x8805": "RAW Data Edit: chosen entry is the active one, or has no stored settings (255): the camera's current values are used, value = entry",
}


def code(va0, putb, putv, fld_va, raw_va, lds, rde):
    a = Asm(va0); fixes = []
    w32, w16 = (lambda v: struct.pack("<I", v & 0xffffffff)), (lambda v: struct.pack("<H", v))
    def adr(op, name): a.imm(op, 0); fixes.append((len(a.c) - 4, name))
    def put(tag): a.imm(0xcd, tag); a.call(putv if tag & 0x8000 else putb, 0, 0)      # d0 = value ; keeps everything but d1
    def ld(r, at): a.e(0xfc, 0xa4 + r, *w32(at))                     # mov (at),dr
    def ldb(r, at): a.e(0xfc, 0xa8 + r, *w32(at))                    # movbu (at),dr
    def st(at): a.e(0xfc, 0x81, *w32(at))                            # mov d0,(at)
    def stb2(at): a.e(0xfc, 0x82, *w32(at)); a.e(0xfc, 0x82, *w32(at + UNC))   # movbu d0,(at), both aliases
    def get(sid): a.imm(0xcc, sid); a.e(0x90, 0x00); a.call(GETTER, D2 | D3, 12)      # d1 = element, set before
    def put_set(sid): a.imm(0xcc, sid); a.e(0x90, 0x00); a.e(0x04); a.call(SETTER, D2, 28)     # a1 = value, set before
    def pend(): a.e(0x80, 4); a.e(0xfc, 0x82, *w32(PEND))
    def jmpl(n): a.fix.append((len(a.c), ("jmp", n))); a.e(0xdc, 0, 0, 0, 0)
    def skip(op, n, t): a.br(op, n); jmpl(t); a.L(n)                       # op = condition to go on, else jump to t

    a.L("BE"); a.e(0xff, 0, 1, 2, 4, 3); a.align()                        # mode word -> base entry (Portrait 4, Monotone 3)

    # ==== SITE: a0 = request ====
    a.L("SITE"); a.calll("WRAP", ALL, 56); a.jmp(SITE_BACK); a.align()

    # ==== WRAP(a0 request) -> d0 = result. call [d2,d3,a2,a3],56
    # a2 request, d3 bank, d2 mode word, a3 entry ; (8) old mode, (12) old slot, (16) old levels, (20) slot, (24) result, (4) ACTIVE, (28) mode set, (32) 1 = saving ====
    a.L("WRAP")
    a.e(0x92); a.e(0xf8, 0x62, 0x06)                                     # a2 = a0 ; d0 = request code
    a.e(0x83); a.e(0xfa, 0xc3, *w16((-147) & 0xffff))                     # d3 = code - 147
    a.e(0xaf, 1); a.br(0xc7, "w_go")                                     # unsigned <= 1
    a.e(0x00); st(OV); st(LAST); a.call(RAWEDIT, ALL, 64); a.e(0xdf, 0xf0, 56)      # Current (a0 still the request); OV off, whatever a crash left there
    a.L("w_go")
    a.e(0x00); a.e(0x42, 32); a.imm(0xcc, OV_M); st(LAST)
    a.e(0x8d); get(BMODE); a.e(0x1c); a.e(0x82)                          # d2 = the bank's mode word
    a.e(0x8d); get(BSEL); a.e(0x1c); a.e(0x28, (-SELBASE - 1) & 0xff)        # d0 = slot - 1
    a.e(0xa0, 17); a.br(0xc5, "w_st")
    a.imm(0xdc, raw_va); a.e(0xf1, 0x60); a.e(0xf0, 0x44); a.e(0xa9) ; a.br(0xc9, "w_st")   # RAW[slot - 1] == mode word ?
    a.e(0x40); a.e(0x42, 20); a.e(0x28, 4); a.br(0xca, "w_en")            # entry = slot + 4
    a.L("w_st")
    a.e(0x00); a.e(0x42, 20)
    a.imm(0xcc, 0xff); a.e(0xaa, 5); a.br(0xc5, "w_en")                    # not 0..5: no entry
    adr(0xdc, "BE"); a.e(0xf1, 0x68); a.e(0xf0, 0x40)                       # d0 = BE[d2]
    a.L("w_en")                                                       # d0 = entry, d2 = mode word, (20) = slot, (32) = kind
    a.e(0xf1, 0xe3)                                                    # a3 = d0 = entry
    a.e(0x04); get(MODE); a.e(0x42, 8); a.e(0x42, 28)
    ldb(0, PL + 4); a.e(0x42, 4)
    a.e(0x04); get(SLOT); a.e(0x42, 12)
    a.imm(0xcd, 0x505); ld(0, PS); a.imm(0xc8, PSM); a.br(0xc9, "w_lv")
    ldb(0, PS + 5); a.e(0x81); ldb(0, PS + 4); a.e(0xf8, 0xc0, 0x08); a.e(0xe1)     # d1 = toning << 8 | filter
    a.L("w_lv"); a.e(0x46, 16)
    a.e(0x5d, 20); put_set(SLOT)
    a.e(0x88); a.e(0x28, 0xff); a.e(0xa0, 4); a.br(0xc5, "w_nm")            # mode word 1..5 ?
    a.e(0x4a, 28); a.e(0xf1, 0xe9); put_set(MODE)
    a.L("w_nm")
    ld(0, PL); a.imm(0xc8, PLM); a.br(0xc9, "w_ne"); ldb(0, PL + 6); a.e(0xa0, S3.VER); a.br(0xc8, "w_ok")
    a.L("w_ne"); a.imm(0xdf, 0xff)                                       # no valid store: no entry
    a.L("w_ok")
    a.e(0xf1, 0xdc); a.call(lds, D2 | D3, 12); a.e(0xa0, 0); a.br(0xc8, "w_np"); pend()    # d0 = a3
    a.L("w_np")
    ldb(0, PS + 5); a.e(0x81); ldb(0, PS + 4); a.e(0xf8, 0xc0, 0x08); a.e(0xe4); put(0x8806)
    a.e(0x58, 32); a.e(0xa0, 0); a.br(0xc9, "w_sv")
    a.e(0xf1, 0xdc); st(OV + 4); a.imm(0xcc, OV_M); st(OV)
    a.L("w_sv")
    a.e(0x8c); a.e(0xf8, 0xc0, 0x08); a.e(0x59, 20); a.e(0xe4); a.e(0xf8, 0xc0, 0x08); a.e(0x89); a.e(0x15); a.e(0xe4); put(0x0801)
    a.e(0x58, 32); a.e(0xa0, 0); a.br(0xc9, "w_s2")
    a.e(0x98); a.call(RAWEDIT, ALL, 64); a.br(0xca, "w_s3")
    a.L("w_s2"); a.e(0x98); a.call(RAWSAVE, ALL, 24)
    a.L("w_s3"); a.e(0x42, 24)
    a.e(0x00); st(OV)
    ldb(0, PL + 4); a.e(0x59, 4); a.e(0xa4); a.br(0xc9, "w_ch")
    a.e(0x04); get(SLOT); a.e(0x59, 20); a.e(0xa4); a.br(0xc9, "w_ch")
    a.e(0x04); get(MODE); a.e(0x59, 28); a.e(0xa4); a.br(0xc8, "w_re")
    a.L("w_ch"); a.e(0x80, 1); a.br(0xca, "w_tg")
    a.L("w_re")
    a.e(0x5d, 12); put_set(SLOT)
    a.e(0x5d, 8); put_set(MODE)
    ldb(0, PS + 5); a.e(0x82); ldb(0, PS + 4); a.e(0xf8, 0xc0, 0x08); a.e(0xe8)     # d0 = levels now
    a.e(0x59, 16); a.e(0xa4); a.br(0xc8, "w_le")
    ld(0, PS); a.imm(0xc8, PSM); a.br(0xc9, "w_le")
    a.e(0x84); a.e(0xf8, 0xc4, 0x08); stb2(PS + 4); a.e(0x84); stb2(PS + 5); pend()
    a.L("w_le"); a.e(0x00)
    a.L("w_tg"); a.e(0x42, 4)                                         # (4) = 1: changed meanwhile
    a.e(0x04); get(SLOT); a.e(0x14); a.e(0x82); a.e(0x04); get(MODE); a.e(0x14)
    a.e(0xf8, 0xc2, 0x08); a.e(0xe2)                                     # d2 = slot << 8 + mode
    a.e(0x58, 24); a.e(0x1c); a.e(0xf8, 0xc0, 0x10); a.e(0xe8); put(0x0802)
    a.e(0x58, 4); a.e(0xa0, 0); a.br(0xc8, "w_x"); a.e(0x88); put(0x0803)
    a.L("w_x")
    a.e(0x58, 24); a.e(0xdf, 0xf0, 56); a.align()

    # ==== SAVE(a0 request) -> d0 = result. call [d2,d3,a2,a3],56 ; joins WRAP at w_en (same frame) ====
    a.L("SAVE")
    a.e(0x92)
    ld(0, LAST); a.imm(0xc8, OV_M); a.br(0xc8, "v_go")
    a.L("v_st"); a.e(0x98); a.call(RAWSAVE, ALL, 24); a.e(0xdf, 0xf0, 56)
    a.L("v_go")
    a.e(0xf8, 0x02, 8); a.call(TAKEH, D2 | D3, 20); a.call(EXIFP, D2, 8)      # a0 = structure
    a.e(0xb0, 0); a.br(0xc8, "v_st")
    a.e(0x93)                                                        # a3 = structure
    a.e(0x80, 1); a.e(0x42, 32); a.e(0x00); a.e(0x42, 20)
    a.e(0xfa, 0x43, *w16(F_MODE)); a.e(0x82)                              # d2 = its mode word
    a.e(0x0c)                                                        # d3 = slot - 1
    a.L("v_l")
    a.imm(0xdc, raw_va); a.e(0xf1, 0x6c); a.e(0xf0, 0x40); a.e(0xa8); a.br(0xc9, "v_n")   # RAW[d3] == mode word ?
    a.e(0x8c); a.e(0xf8, 0xc0, 0x05); a.imm(0xdc, fld_va); a.e(0xf1, 0x60)     # a0 = FLD + 32 * d3
    a.e(0x9d); a.e(0xfa, 0xd1, *w16(DESC)); a.e(0x80, 32); a.e(0x42, 36)     # a1 = the picture's name field ; (36) = count
    a.L("v_c")
    a.e(0xf0, 0x40); a.e(0xf0, 0x45); a.e(0xa1); a.br(0xc9, "v_n")
    a.e(0x41); a.e(0x45); a.e(0x58, 36); a.e(0x28, 0xff); a.e(0x42, 36); a.e(0xa0, 0); a.br(0xc9, "v_c")
    a.e(0x8c); a.e(0x40); a.e(0x42, 20); a.e(0x28, 4); a.br(0xca, "v_e")      # entry = slot + 4
    a.L("v_n"); a.e(0x4c); a.e(0xaf, 18); a.br(0xc9, "v_l")
    a.imm(0xcc, 0xff); a.e(0xaa, 5); a.br(0xc5, "v_e")
    adr(0xdc, "BE"); a.e(0xf1, 0x68); a.e(0xf0, 0x40)
    a.L("v_e"); a.e(0x8f, 2); jmpl("w_en"); a.align()                       # d3 = 2 (log)

    # ==== RDS: a3 = EXIF structure ; d0, d1, a0, a1 dead ; then LNAME's RDE ====
    a.L("RDS")
    ld(0, OV); a.imm(0xc8, OV_M); a.br(0xc9, "r_o")
    a.e(0x9c); a.calll("APPLY", ALL, 24)
    a.L("r_o"); a.jmp(rde); a.align()

    # ==== APPLY(a0 structure). call [d2,d3,a2,a3],24 ; (4,sp) log value ====
    a.L("APPLY")
    a.e(0x93); ld(0, OV + 4); a.e(0x82)                                  # a3 = structure ; d2 = entry
    a.e(0xaa, NENT); skip(0xc4, "a_p1", "a_no")
    ldb(0, PL + 4); a.e(0xa8); skip(0xc9, "a_p2", "a_no")                         # ACTIVE
    a.e(0xfa, 0x43, *w16(F_MODE)); a.e(0x28, 0xff); a.e(0xa0, 4); skip(0xc7, "a_go", "a_no")
    a.imm(0xde, PL + 8); a.e(0x88); a.e(0xf8, 0xc0, 0x03); a.e(0xf1, 0x62)    # a2 = entry's bytes
    a.e(0x88); a.e(0x83)                                                          # d3 = log value, starts with the entry
    for k, f in ((0, F_C), (1, F_S), (2, F_SAT)):
        a.e(0xf8, 0x42, k); a.e(0x28, 2); a.e(0x14); a.e(0xa0, 4); a.br(0xc7, "a_%d" % k); a.e(0x80, 2)      # (byte + 2) & 255 <= 4, else 0
        a.L("a_%d" % k); a.e(0x28, 0xfe)
        if k == 2: a.e(0xfa, 0x47, *w16(F_MODE)); a.e(0xa5, 5); a.br(0xc8, "a_ns")          # Monotone has no saturation
        a.e(0xfa, 0x73, *w16(f))
        if k == 2: a.L("a_ns")
        a.e(0x14); a.e(0xf8, 0xc3, 0x08); a.e(0xe3)                       # d3 = d3 << 8 + byte
    a.e(0x8c); put(0x8803)
    a.e(0xfa, 0x43, *w16(F_MODE)); a.e(0xa0, 5); skip(0xc8, "a_m", "a_x")
    a.e(0xf8, 0x42, 4); a.e(0xa0, 4); a.br(0xc7, "a_f"); a.e(0x00)
    a.L("a_f"); a.e(0xfa, 0x53, *w16(F_FIL)); a.e(0x83)
    a.e(0xf8, 0x42, 5); a.e(0xa0, 4); a.br(0xc7, "a_t"); a.e(0x00)
    a.L("a_t"); a.e(0xfa, 0x53, *w16(F_TON))
    a.e(0xf8, 0xc3, 0x08); a.e(0xec); put(0x8804)
    jmpl("a_x")
    a.L("a_no"); a.e(0x88); put(0x8805)
    a.L("a_x"); a.e(0xdf, 0xf0, 24); a.align()
    for pos, nm in fixes: struct.pack_into("<I", a.c, pos, a.addr(nm))
    return a, bytes(a.done())


def main(src="caves_epl8_v37b.json", out_name="caves_epl8_v38c.json", tag="v38c"):
    p0 = V.stock_p0()
    cv = json.load(open(os.path.join(V.HERE, "dev", "caves", src)))
    ew, dl, ln = cv["extra_writes"], cv["dlog"]["labels"], cv["look_name"]
    assert all(x == 0xff for x in p0[OFF:LIMIT]) and not set(TAGS) & set(cv["dlog"]["tags"])
    for k, b in cv["blocks"].items():
        assert b["file_off"] + len(b["hex"]) // 2 <= OFF or b["file_off"] >= LIMIT, k
    rd = lambda va, n: p0[va - B:va - B + n]
    assert rd(SITE_CTX[0], len(SITE_CTX[1]) // 2).hex() == SITE_CTX[1]
    lds = int(cv["per_look"]["strengths"]["labels"]["LDS"], 16)
    rde = int(ln["labels"]["RDE"], 16)
    a, c = code(B + OFF, int(dl["PUTB"], 16), int(dl["PUTV"], 16), B + ln["field_file_off"], B + ln["raw_file_off"], lds, rde); assert OFF + len(c) <= LIMIT
    L = {k: a.addr(k) for k in ("BE", "SITE", "WRAP", "SAVE", "RDS", "APPLY")}
    rel = lambda va, t: struct.pack("<i", t - va).hex()
    s = [w for w in ew if w["va"] == LN.RDE]; assert len(s) == 1 and s[0]["new"] == "dc" + rel(LN.RDE, rde)
    s[0]["new"] = "dc" + rel(LN.RDE, L["RDS"]); s[0]["what"] += "; v38c: -> RDS first (stored settings of the chosen look)"
    assert not [x for x in ew if x["va"] < SITE + 5 and SITE < x["va"] + len(x["new"]) // 2]
    ew.append({"va": SITE, "old": SITE_OLD, "new": "dc" + rel(SITE, L["SITE"]), "what": "v38c: RAW Data Edit request -> SITE / WRAP (looks in Custom1 / Custom2)"})
    assert rd(SAVE_S - 1, 10).hex() == "98" + SAVE_OLD + "ca1e" and not [x for x in ew if x["va"] < SAVE_S + 7 and SAVE_S < x["va"] + len(x["new"]) // 2]
    ew.append({"va": SAVE_S, "old": SAVE_OLD, "new": "dd" + rel(SAVE_S, L["SAVE"]) + "f038", "what": "v38c: RAW Data Edit, saving the file -> SAVE (develops with the chosen look again)"})
    cv["blocks"]["RDLK"] = {"file_off": OFF, "hex": c.hex()}
    cv["dlog"]["tags"].update(TAGS)
    cv["raw_edit_looks"] = {"doc": "125", "sel_base": SELBASE, "labels": {k: "0x%08x" % v for k, v in L.items()}, "ram": {"OV": hex(OV)}}
    json.dump(cv, open(os.path.join(V.HERE, "dev", "caves", out_name), "w"), indent=1)
    print("%s: RDLK %d bytes, file 0x%x..0x%x; labels %s" % (tag, len(c), OFF, OFF + len(c), {k: hex(v) for k, v in L.items()}))


if __name__ == "__main__":
    main()
