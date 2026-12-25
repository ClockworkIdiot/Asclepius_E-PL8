#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
# Copyright (C) 2026 ClockworkIdiot
"""dlog_install.py: put the DLOG module (doc 118) into a caves JSON with one call.

    import dlog_install as DI
    labels = DI.install(cv, p0, ga_va)      # cv = caves JSON (dict) to extend, p0 = stock P0, ga_va = v29d's GA

What it adds (all camera-proven by the dlog2..dlog2g test builds, doc 118 sec. 7):
- DLOG block (file 0x3e000, VA 0x7d9af020): PUTB / PUTV record routines, FLUSH (FILEFGND loop-head hook, flush
  fixes on), LEVCB (item 0x2e0 on-change: the new level applies at once, so the next photo is logged), STUBR (release
  log points at site A, below), the J menu data (row record copies, 14 variant lists, value list, allowed list,
  both transition tables) and the log file name C:\\EPL8LOG.DAT.
- DLOGSCR block (file 0xe6ff0, VA 0x7da58010, doc-68 free run): the type-8 screen table and the explanation table,
  relocated with one entry each for the Diagnostic Log page (title, Off / Basic / Verbose, help lines).
- Extra writes: FILEFGND hook, site A jump -> STUBR (instead of GA), item 0x2e0 record +24 -> LEVCB, attribute
  0..2, J page count / records, J variant entries, J transition tables, type-8 table pointer / count,
  explanation-table base and bound, and string 1694 "Diagnostic Log".

Release log points (STUBR, before GA at the job constructor; still jobs = GA's own type test):
  0x8002 Verbose  every job               value = job type word
  0x0001 Basic    still job               value = job type word
  0x0010 Basic    applied, per still job  value = mode word << 16 | look slot << 8 | Grain level << 4 | Halation level
                                          (mode word = the job's; Grain / Halation via v29d's LEVEL / HLEVEL;
                                           look slot = setting 40249)
Tag ranges and the calling contract: doc 118 sec. 6 and dlog.py.
"""
import os, struct, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import gen_caves_v27e as V        # noqa: E402  (Asm, B, string_sha)
import gen_caves_dlog2 as G       # noqa: E402  (camera-proven menu constants and checks)
import dlog as D                  # noqa: E402

B = V.B
TAG_STILL, TAG_JOB, TAG_APPLIED = 0x0001, 0x8002, 0x0010
REC_ITEM = 0x7dc60fe8              # item record of 0x2e0 (record 108, 60 B, empty in stock)
SETTING_SLOT = 40249               # look slot 0..18 (doc 105)


def _code(va0, p0, ga, level_va, hlevel_va, addrs):
    a = V.Asm(va0)
    D.emit_put_routines(a)
    D.emit_flush_hook(a, addrs.get("PATH", 0), addrs.get("MODE", 0), fixes=True)
    # ---- LEVCB: item 0x2e0 on-change (record +24, called with `calls`, no arguments, as Grain's SAVE) ----
    a.L("LEVCB")
    a.e(0xf8, 0xfe, 0xf8)                                          # add -8,sp
    a.imm(0xcc, D.LEVEL_SETTING); a.e(0x85, D.LEVEL_ELEMENT); a.e(0x90, 0x00)
    a.call(D.GETTER, 0xc0, 12)                                     # d0 = item 0x2e0
    a.e(0xa0, 0x03); a.br(0xc4, "lc_ok"); a.e(0x00)                # 0..2 only
    a.L("lc_ok")
    a.imm(0xdc, D.ST)
    a.e(0xf0, 0x04); a.imm(0xd9, D.MAGIC); a.br(0xc9, "lc_x")      # header not set up yet: FLUSH will do it
    a.e(0xf8, 0x04, 0x10); a.e(0xa1); a.br(0xc8, "lc_x")           # same level: nothing
    a.e(0x04)
    for o in (8, 12, 20, 24, 28):
        a.e(0xf8, 0x14, o)                                         # clear index, dropped, flushed, seq, passes / fails
    a.e(0xf8, 0x10, 0x10)                                          # level last
    a.L("lc_x")
    a.e(0x00); a.e(0xdf, 0x00, 0x08)                               # clr d0 ; ret [],8
    # ---- STUBR: release log points at site A, then GA with every register as it was ----
    # entry: a2 = job+12, a3 = job, d3 = job+20 (type), (16,sp) = &job mode word; flags dead
    a.L("STUBR")
    a.e(0xf8, 0xfe, 0xdc)                                          # add -36,sp
    a.e(0x42, 0x04); a.e(0x46, 0x08); a.e(0x43, 0x0c); a.e(0x47, 0x10)   # save d0, d1, a0, a1
    a.e(0xf1, 0xec); a.e(0xf0, 0x60)                               # mov d3,a0 ; movhu (a0),d0   (job type)
    a.imm(0xcd, TAG_JOB); a.calll("PUTV", 0x00, 0x00)              # every job (PUT keeps all registers)
    a.e(0x81); a.e(0xf8, 0xe1, 0xf0); a.br(0xc9, "sr_out")        # mov d0,d1 ; and 240,d1 ; bne   (live view / small)
    a.e(0x81); a.e(0xfa, 0xe1, 0x00, 0x0f)                        # mov d0,d1 ; and 3840,d1
    a.e(0xfa, 0xc9, 0x00, 0x01); a.br(0xc8, "sr_out")             # cmp 256,d1 ; beq   (thumbnail)
    a.imm(0xcd, TAG_STILL); a.calll("PUTB", 0x00, 0x00)            # still marker
    a.e(0x5c, 0x34); a.e(0x70); a.e(0x42, 0x14)                    # mov (52,sp),a0 ; mov (a0),d0 ; mov d0,(20,sp)  mode
    a.call(level_va, 0x80, 8); a.e(0x42, 0x18)                     # Grain level -> (24,sp)
    a.e(0x58, 0x14); a.call(hlevel_va, 0x80, 8); a.e(0x42, 0x1c)   # Halation level -> (28,sp)
    a.imm(0xcc, SETTING_SLOT); a.e(0x04); a.e(0x90, 0x00)
    a.call(D.GETTER, 0xc0, 12); a.e(0x42, 0x20)                    # look slot -> (32,sp)
    a.e(0x58, 0x14); a.e(0xf8, 0xc0, 0x10)                         # d0 = mode << 16
    a.e(0x59, 0x20); a.e(0xfa, 0xe1, 0xff, 0x00); a.e(0xf8, 0xc1, 0x08); a.e(0xe4)   # + (slot & 0xff) << 8
    a.e(0x59, 0x18); a.e(0xf8, 0xe1, 0x0f); a.e(0xf8, 0xc1, 0x04); a.e(0xe4)         # + (grain & 15) << 4
    a.e(0x59, 0x1c); a.e(0xf8, 0xe1, 0x0f); a.e(0xe4)                                # + (halation & 15)
    a.imm(0xcd, TAG_APPLIED); a.calll("PUTB", 0x00, 0x00)
    a.L("sr_out")
    a.e(0x58, 0x04); a.e(0x59, 0x08); a.e(0x5c, 0x0c); a.e(0x5d, 0x10)   # restore d0, d1, a0, a1
    a.e(0xf8, 0xfe, 0x24)                                          # add 36,sp
    a.jmp(ga)
    # ---- data ----
    a.align(4); a.L("VALS"); vals_at = len(a.c); a.e(*bytes(12 * len(G.VALUES)))
    strs = []
    for v, s in G.VALUES:
        strs.append(len(a.c)); a.e(*(s + b"\0"))
    a.align(2); a.L("ALLOWED"); a.e(*struct.pack("<3h", 0, 1, 2))
    a.align(4); a.L("RECS"); recs_at = len(a.c)
    a.e(*p0[G.RECS_J_OLD - B:G.RECS_J_OLD - B + 36 * G.NJ])
    row = bytearray(p0[G.ROW_TPL - B:G.ROW_TPL - B + 36])
    struct.pack_into("<IIHHIHHI", row, 0, len(G.VALUES) << 16 | G.ITEM, len(G.VALUES), 4, G.LABEL, G.NULLP, 4, G.LABEL, G.NULLP)
    a.e(*row)
    for k in range(G.NVAR):
        vid, cnt, ptr = struct.unpack_from("<HHI", p0, G.VAR_J + 8 * k - B)
        ids = p0[ptr + G.DATA_DELTA - B:ptr + G.DATA_DELTA - B + 2 * cnt]
        a.align(2); a.L("JV%d" % k); a.e(*(ids + struct.pack("<H", G.ITEM)))
    new = struct.pack("<6I", 1, G.ITEM, 0, 8, G.SCR_ID, 0)
    a.align(4); a.L("TRANS1"); a.e(*(p0[G.TR_J - B:G.TR_J - B + 24 * G.NTR_J] + new))
    a.align(4); a.L("TRANS2"); a.e(*(p0[G.TR2_J - B:G.TR2_J - B + 24 * G.NTR2_J] + new))
    a.L("PATH"); a.e(*D.PATH)
    a.L("MODE"); a.e(*D.MODE)
    code = bytearray(a.done())
    for i, (v, s) in enumerate(G.VALUES):
        struct.pack_into("<iHHI", code, vals_at + 12 * i, v, 5, 0, va0 + strs[i])
    r = recs_at + 36 * G.NJ
    struct.pack_into("<III", code, r + 24, va0 + vals_at, 0, va0 + vals_at)
    return bytes(code), a


def install(cv, p0, ga, off=G.OFF, limit=G.LIMIT):
    """Extend caves JSON cv (in place) with DLOG; returns {label: VA}. ga = the VA site A jumps to (v29d: GA)."""
    va0 = B + off
    lab = cv["film_grain"]["labels"]
    level_va, hlevel_va = int(lab["LEVEL"], 16), int(lab["HLEVEL"], 16)
    _, a = _code(va0, p0, ga, level_va, hlevel_va, {})
    addrs = {"PATH": a.addr("PATH"), "MODE": a.addr("MODE")}
    code, a = _code(va0, p0, ga, level_va, hlevel_va, addrs)
    assert (a.addr("PATH"), a.addr("MODE")) == (addrs["PATH"], addrs["MODE"])
    assert off + len(code) <= limit and all(x == 0xff for x in p0[off:limit]), len(code)
    u32 = lambda v: struct.pack("<I", v).hex()
    vai = lambda w: int(w["va"], 16) if isinstance(w["va"], str) else w["va"]
    ew = cv["extra_writes"]
    for k, b in cv["blocks"].items():
        e = b["file_off"] + len(bytes.fromhex(b["hex"]))
        assert (e <= off or b["file_off"] >= limit) and (e <= G.SCR_OFF or b["file_off"] >= G.SCR_LIMIT), k
    # --- stock checks (the same as the camera-tested generator) ---
    assert p0[D.SITE - B:D.SITE - B + 7].hex() == D.SITE_OLD
    assert struct.unpack_from("<5I", p0, G.PAGE_J - B) == (G.NJ << 16 | 0x84f, 4 | 1846 << 16, G.NULLP, G.RECS_J_OLD, 0x7e6281dc)
    assert struct.unpack_from("<9I", p0, G.ROW_TPL - B)[:2] == (2 << 16 | 0x1aa, 2)
    assert p0[G.ATTR - B:G.ATTR - B + 20].hex() == G.ATTR_OLD
    assert struct.unpack_from("<I", p0, 0x7dcbefd0 - B + 4 * G.ITEM)[0] == D.LEVEL_ELEMENT << 16 | D.LEVEL_SETTING
    assert p0[REC_ITEM - B:REC_ITEM - B + 60] == struct.pack("<I", G.ITEM) + bytes(56), "record 108 not empty"
    assert struct.unpack_from("<HHI", p0, 0x7e6116cc + 8 * 9 - B) == (0x49, G.NVAR, G.VAR_J)
    c = struct.unpack_from("<9I", p0, G.CPE_J - B)
    assert c == (0x3c, 4, 0x49, G.POPS_J, G.NPOP_J, G.TR_J, G.NTR_J, G.TR2_J, G.NTR2_J), [hex(x) for x in c]
    assert struct.unpack_from("<3I", p0, G.TT - B) == (8, G.SCR8, G.NSCR8)
    assert p0[G.EXPL_SITE - B:G.EXPL_SITE - B + 6].hex() == "fcd2" + struct.pack("<I", G.EXPL).hex()
    assert p0[G.EXPL_BOUND - B:G.EXPL_BOUND - B + 2].hex() == "af32"
    assert all(s["id"] != G.LABEL for s in cv["extra_strings"])
    touched = {D.SITE: 7, G.PAGE_J: 4, G.RECS_J: 4, G.ATTR + 4: 4, G.ATTR + 12: 2, REC_ITEM + 24: 4,
               G.CPE_J + 20: 16, G.TT + 4: 8, G.EXPL_SITE + 2: 4, G.EXPL_BOUND + 1: 1, G.VAR_J: 8 * G.NVAR}
    for w in ew:
        if vai(w) == G.GA_SITE:
            continue
        lo, hi = vai(w), vai(w) + len(bytes.fromhex(w["old"]))
        for t, n in touched.items():
            assert hi <= t or lo >= t + n, "already written: 0x%x" % t
    # --- site A: v29d's jmp GA -> jmp STUBR ---
    wa = [w for w in ew if vai(w) == G.GA_SITE]
    assert len(wa) == 1 and wa[0]["new"] == (bytes([0xdc]) + struct.pack("<i", ga - G.GA_SITE) + b"\xcb" * 4).hex()
    wa[0]["new"] = (bytes([0xdc]) + struct.pack("<i", a.addr("STUBR") - G.GA_SITE) + b"\xcb" * 4).hex()
    wa[0]["what"] += "; DLOG: -> STUBR (release log points, then GA)"
    # --- DLOGSCR: screen + explanation tables ---
    scr = bytearray(p0[G.SCR8 - B:G.SCR8 - B + 24 * G.NSCR8])
    ids = [struct.unpack_from("<I", scr, 24 * k)[0] for k in range(G.NSCR8)]
    assert struct.unpack_from("<6I", scr, 24 * ids.index(0x52)) == (0x52, 5, 0x1aa, 0x1b, 0x18, 0) and G.SCR_ID not in ids
    scr += struct.pack("<6I", G.SCR_ID, 5, G.ITEM, 0x1b, G.EXPL_KEY, 0)
    base = B + G.SCR_OFF

    def put(b, align=4):
        scr.extend(b"\0" * (-len(scr) % align)); o = len(scr); scr.extend(b); return base + o
    ex = p0[G.EXPL - B:G.EXPL - B + 24 * G.NEXPL]
    keys = [struct.unpack_from("<H", ex, 24 * k)[0] for k in range(G.NEXPL)]
    assert G.EXPL_KEY not in keys and 0x18 in keys
    touch_e = struct.unpack_from("<HH5I", ex, 24 * keys.index(0x18))
    strs = [put(t + b"\0", 1) for v, t in G.HELP]
    help_va = put(b"".join(struct.pack("<iHHI", v, 5, 0, sv) for (v, t), sv in zip(G.HELP, strs)))
    title_va = put(struct.pack("<HHI", 4, G.LABEL, G.EXPL_NULL))
    expl_va = put(ex + struct.pack("<HH5I", G.EXPL_KEY, 0, title_va, 3, a.addr("VALS"), help_va, touch_e[6]))
    assert G.SCR_OFF + len(scr) <= G.SCR_LIMIT and all(x == 0xff for x in p0[G.SCR_OFF:G.SCR_LIMIT])
    cv["blocks"]["DLOG"] = {"file_off": off, "hex": code.hex()}
    cv["blocks"]["DLOGSCR"] = {"file_off": G.SCR_OFF, "hex": bytes(scr).hex()}
    # --- extra writes ---
    ew.append({"va": D.SITE, "old": D.SITE_OLD,
               "new": (bytes([0xdc]) + struct.pack("<i", a.addr("FLUSH") - D.SITE) + b"\xcb\xcb").hex(),
               "what": "DLOG: FILEFGND loop head -> FLUSH (writes C:\\EPL8LOG.DAT when there are new records)"})
    ew.append({"va": REC_ITEM + 24, "old": u32(0), "new": u32(a.addr("LEVCB")),
               "what": "DLOG: item 0x2e0 on-change -> LEVCB (new level applies at once)"})
    ew.append({"va": G.PAGE_J, "old": u32(G.NJ << 16 | 0x84f), "new": u32((G.NJ + 1) << 16 | 0x84f),
               "what": "DLOG: J. Utility page count 10 -> 11"})
    ew.append({"va": G.RECS_J, "old": u32(G.RECS_J_OLD), "new": u32(a.addr("RECS")), "what": "DLOG: J. Utility rows + Diagnostic Log"})
    ew.append({"va": G.ATTR + 4, "old": u32(0x7dcaa7a8), "new": u32(a.addr("ALLOWED")), "what": "DLOG: item 0x2e0 allowed values 0..2"})
    ew.append({"va": G.ATTR + 12, "old": "1e00", "new": "0600", "what": "DLOG: item 0x2e0 allowed-value byte count 30 -> 6"})
    for k in range(G.NVAR):
        vid, cnt, ptr = struct.unpack_from("<HHI", p0, G.VAR_J + 8 * k - B)
        assert vid == k
        ew.append({"va": G.VAR_J + 8 * k + 2, "old": struct.pack("<HI", cnt, ptr).hex(),
                   "new": struct.pack("<HI", cnt + 1, a.addr("JV%d" % k)).hex(), "what": "DLOG: J variant %d + 0x2e0" % k})
    ew.append({"va": G.CPE_J + 20, "old": u32(G.TR_J) + u32(G.NTR_J) + u32(G.TR2_J) + u32(G.NTR2_J),
               "new": u32(a.addr("TRANS1")) + u32(G.NTR_J + 1) + u32(a.addr("TRANS2")) + u32(G.NTR2_J + 1),
               "what": "DLOG: J transitions (both tables) + {Diagnostic Log -> screen 0x1e0}"})
    ew.append({"va": G.TT + 4, "old": u32(G.SCR8) + u32(G.NSCR8), "new": u32(base) + u32(G.NSCR8 + 1),
               "what": "DLOG: type-8 screen table relocated + screen 0x1e0"})
    ew.append({"va": G.EXPL_SITE + 2, "old": u32(G.EXPL), "new": u32(expl_va),
               "what": "DLOG: explanation_tbl relocated + key 0x32 (Diagnostic Log page text)"})
    ew.append({"va": G.EXPL_BOUND + 1, "old": "32", "new": "33", "what": "DLOG: explanation_tbl bound 50 -> 51"})
    cv["extra_strings"] = cv["extra_strings"] + [{"id": G.LABEL, "text": "Diagnostic Log", "stock_sha256": V.string_sha(G.LABEL),
                                                  "what": "DLOG: Diagnostic Log row and page title (donor: panorama print size)"}]
    labels = {k: hex(a.addr(k)) for k in ("PUTB", "PUTV", "FLUSH", "LEVCB", "STUBR", "VALS", "RECS", "PATH")}
    cv["dlog"] = {"doc": "118", "version": D.VERSION, "labels": labels, "state": hex(D.ST), "header": D.HDR,
                  "capacity": D.CAP, "magic": hex(D.MAGIC), "file": "EPL8LOG.DAT", "level_item": hex(G.ITEM),
                  "menu": "Custom Menu J. Utility > Diagnostic Log (Off / Basic / Verbose)",
                  "tags": {"0x0001": "still job (Basic), value = job type word",
                           "0x0010": "applied per still (Basic), value = mode word (low 16 bits; exact for picture modes, art filters may share) << 16 | look slot << 8 | grain << 4 | halation",
                           "0x8002": "any job (Verbose), value = job type word"}}
    return {k: a.addr(k) for k in ("PUTB", "PUTV", "FLUSH", "LEVCB", "STUBR")}
