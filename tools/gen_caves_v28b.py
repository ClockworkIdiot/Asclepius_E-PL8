#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
# Copyright (C) 2026 ClockworkIdiot
"""v28b = v28a + the HALATION ROW on the Picture Mode settings pages, per picture mode, kept across power-off (doc 104;
exactly the Grain row's scheme: doc 105 recipe, doc 106 per-mode store and page hook).

- Item 0x2e2 (element 7 of setting 0x84f9, a WB-compensation element for a preset the E-PL8 does not have; spare, doc
  105 section 2; not in the settings-listener filter 0x7e04fb86). Attribute record 0x7dcabef0: allowed list -> the Grain
  row's [0..4] (byte count 10). Record 111 (empty) +24 -> HSAVE.
- Row label: P1 string 1698 (unused panorama print size, >= 19 characters in every language) -> "Halation". Value labels:
  the Grain row's list (Off / Light / Medium / Heavy / X-Heavy). Help 0.
- Pages: the five base pages (Vivid, Natural, Muted, Portrait, Monotone) get the stock rows + Grain + Halation (view
  rows, popups, cursor item list relocated into LUI, as v27e did for Grain).
- Store PB4 = MODE store image + 0x1F080 (uncached alias +0x40000000): u32 MAGIC 'PL8A' then 48 level bytes indexed by the
  GUI picture-mode value; VIEW stays at PB3 + 0x34 (shared with Grain).
- HLEVEL (engine): current mode's PB4 byte (MAGIC and <= 4) else 0. Replaces v28a's build-time table.
- HSAVE (item 0x2e2 on-change): index = VIEW if valid else item 0x6f; first use zeroes the 48 bytes, then MAGIC.
- VLOAD (page hook) and LOADC (item 0x6f on-change) load BOTH rows (Grain then Halation).
- Weights 70 % of v28a's blur share (user, X-Heavy was too much): w = 967 / 916 / 860 / 797.
- Everything else v28a (engine: GA/GF/GG/GH, HALC weights, gain-0 grain pass for halation-only stills).
"""
import json, os, struct, sys

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(HERE, "tools"))
import gen_caves_v27e as V   # noqa: E402
import gen_caves_v28a as W   # noqa: E402

B, OFF, LIMIT = V.B, V.OFF, V.LIMIT
Asm, D2, D3, A2, A3 = V.Asm, V.D2, V.D3, V.A2, V.A3
UNC, NIDX, VALID, VIEW = V.UNC, V.NIDX, V.VALID, V.VIEW
PB3, MAGIC3 = V.PB3, V.MAGIC3
PB4, MAGIC4 = 0x609faac0 + 0x1F080, 0x41384c50          # 'PL8A'
HAL_ITEM, HAL_EL, HAL_REC, HAL_ATTR = 0x2e2, 7, 111, 0x7dcabef0
HAL_LABEL = 1698
# Weights (user 2026-12-11 after the v28a test: X-Heavy too strong -> 70 % of the v28a blur share, others scaled alike):
# blur b = 57 / 108 / 164 / 227 (v28a 82 / 154 / 234 / 324), sharp w = 1024 - b
W.HW = HW = (967, 916, 860, 797)
assert PB4 >= VIEW + 2 and PB4 + 4 + NIDX <= 0x609faac0 + 0x20000


def ui_code(va0, raw2gui):
    """LEVEL / HLEVEL (engine, call [d2],8), SAVE / HSAVE / LOADC (on-change, entered by `calls`, frame add -8 / ret [],8;
    d0, d1, a0, a1 only), VLOAD (call [d2,d3,a2,a3],20), VIEWH (hook V)."""
    a = Asm(va0)
    def get(idv, el=None):
        a.imm(0xcc, idv); a.e(0x90, 0x00)
        if el is None: a.e(0x04)
        else: a.e(0x85, el)
        a.call(V.GETTER, D2 | D3, 12)
    def pm_index(tag):                            # d0 = GUI picture-mode value (item 0x6f), 0..NIDX-1, else branch to tag
        a.e(0x80, V.ID_PM_ITEM); a.call(V.ITEM_GET, D2 | D3 | A2 | A3, 20)
        a.e(0xa0, NIDX - 1); a.br(0xc5, tag)
    def set_view():                               # VIEW := d0 (both aliases), valid byte; uses a0, d1
        for base in (VIEW, VIEW + UNC):
            a.imm(0xdc, base); a.e(0xf0, 0x50)
            a.e(0x85, VALID); a.e(0xf8, 0x54, 0x01)
    def view_index(tag):                          # d0 = VIEW if valid, else item 0x6f; 0..NIDX-1 else branch to tag
        a.imm(0xdc, VIEW); a.e(0xf8, 0x44, 0x01)
        a.e(0xa5, VALID); a.br(0xc9, tag + "_pm")
        a.e(0xf0, 0x40); a.br(0xca, tag + "_ck")
        a.L(tag + "_pm"); a.e(0x80, V.ID_PM_ITEM); a.call(V.ITEM_GET, D2 | D3 | A2 | A3, 20)
        a.L(tag + "_ck"); a.e(0xa0, NIDX - 1); a.br(0xc5, tag)
    def level_fn(name, pb, magic):                # d0 = job mode word -> level 0..4 of the current mode (pb byte)
        t = name.lower()
        a.L(name)
        a.e(0x82)                                 # mov d0,d2
        get(V.ID_MODE); a.e(0xa8); a.br(0xc9, t + "_z")
        get(V.ID_SLOT)
        a.e(0x28, 0xff); a.e(0xa0, 17); a.br(0xc5, t + "_raw")
        a.e(0x28, 29); a.br(0xca, t + "_idx")
        a.L(t + "_raw")
        a.e(0xaa, 0x05); a.br(0xc5, t + "_z")
        a.imm(0xdc, raw2gui); a.e(0x88); a.e(0xf1, 0x60); a.e(0xf0, 0x40)
        a.e(0xa0, NIDX - 1); a.br(0xc5, t + "_z")
        a.L(t + "_idx")
        a.e(0xf1, 0xe1)                           # mov d0,a1
        a.e(0xfc, 0xa4, *struct.pack("<I", pb))   # mov (pb),d0
        a.imm(0xc8, magic); a.br(0xc9, t + "_z")
        a.imm(0xdc, pb + 4); a.e(0xf1, 0x74); a.e(0xf0, 0x40)   # mov pb+4,a0 ; add a1,a0 ; movbu (a0),d0
        a.e(0xa0, 4); a.br(0xc5, t + "_z")
        a.e(0xdf, 0x80, 0x08)
        a.L(t + "_z"); a.e(0x00); a.e(0xdf, 0x80, 0x08)
        a.align()
    def save_fn(name, pb, magic, el):             # on-change of a row: PB[index] := row value
        t = name.lower()
        a.L(name)
        a.e(0xf8, 0xfe, 0xf8)                     # add -8,sp
        view_index(t + "_x"); a.e(0x42, 0x04)     # mov d0,(4,sp)
        get(0x84f9, el)                           # d0 = the row's value
        a.e(0xa0, 4); a.br(0xc5, t + "_x")
        a.e(0x81)                                 # mov d0,d1
        a.br(0xca, t + "_go")
        a.L(t + "_x"); a.e(0x00); a.e(0xdf, 0x00, 0x08)
        a.L(t + "_go")
        a.e(0xfc, 0xa4, *struct.pack("<I", pb))
        a.imm(0xc8, magic); a.br(0xc8, t + "_m")
        a.e(0x00)                                 # first use: all levels Off (cached + uncached)
        for base in (pb + 4, pb + 4 + UNC):
            a.imm(0xdc, base)
            for k in range(0, NIDX, 4): a.e(0xf8, 0x10, k)
        a.imm(0xcc, magic)
        a.imm(0xdc, pb); a.e(0x60)
        a.imm(0xdc, pb + UNC); a.e(0x60)
        a.L(t + "_m")
        a.e(0x58, 0x04)                           # mov (4,sp),d0   (index)
        a.imm(0xdc, pb + 4); a.e(0xf1, 0x60); a.e(0xf0, 0x54)
        a.imm(0xdc, pb + 4 + UNC); a.e(0xf1, 0x60); a.e(0xf0, 0x54)
        a.e(0x00); a.e(0xdf, 0x00, 0x08)
    def load_level(pb, magic, tag):               # d1 := PB[a1] if MAGIC and <= 4 else 0 ; uses d0, a0 ; a1 = index
        a.e(0x04)                                 # clr d1
        a.e(0xfc, 0xa4, *struct.pack("<I", pb))
        a.imm(0xc8, magic); a.br(0xc9, tag)
        a.imm(0xdc, pb + 4); a.e(0xf1, 0x74); a.e(0xf0, 0x44)   # add a1,a0 ; movbu (a0),d1
        a.e(0xa5, 0x04); a.br(0xc7, tag); a.e(0x04)              # cmp 4,d1 ; bls ; clr d1
        a.L(tag)

    level_fn("LEVEL", PB3, MAGIC3)
    level_fn("HLEVEL", PB4, MAGIC4)
    save_fn("SAVE", PB3, MAGIC3, V.EL_GRAIN)
    a.align()
    save_fn("HSAVE", PB4, MAGIC4, HAL_EL)
    # ---- LOADC (item 0x6f on-change): stock routine first, then both rows show this mode's levels ----
    a.L("LOADC")
    a.e(0xf8, 0xfe, 0xf8)                         # add -8,sp
    a.call(V.PM_CB + 3, 0, 4)                     # call 0x7dbe7000,[],4  (stock 0x7dbe6ffd after its add -4,sp)
    pm_index("ld_x")
    set_view()
    a.e(0x42, 0x04)                               # mov d0,(4,sp)   (index)
    a.e(0xf1, 0xe1)                               # mov d0,a1
    load_level(PB3, MAGIC3, "ld_g")
    a.e(0x2c, *struct.pack("<H", V.GRAIN_ITEM))
    a.call(V.ITEM_SETTER, D2 | D3 | A2, 16)
    a.e(0x5d, 0x04)                               # mov (4,sp),a1   (index)
    load_level(PB4, MAGIC4, "ld_h")
    a.e(0x2c, *struct.pack("<H", HAL_ITEM))
    a.call(V.ITEM_SETTER, D2 | D3 | A2, 16)
    a.L("ld_x"); a.e(0x00); a.e(0xdf, 0x00, 0x08)
    # ---- VLOAD: call VLOAD,[d2,d3,a2,a3],20 ; d0 = GUI picture-mode value of the page being opened ----
    a.L("VLOAD")
    a.e(0xa0, NIDX - 1); a.br(0xc5, "vl_x")
    set_view()
    a.e(0xf1, 0xe1)                               # mov d0,a1
    a.e(0x83)                                     # mov d0,d3   (index; d3 is saved by our frame and by GUI_SET's)
    load_level(PB3, MAGIC3, "vl_g")
    a.e(0x2c, *struct.pack("<H", V.GRAIN_ITEM))   # mov 0x2e1,d0
    a.call(V.GUI_SET, D2 | D3, 16)
    a.e(0xf1, 0xed)                               # mov d3,a1
    load_level(PB4, MAGIC4, "vl_h")
    a.e(0x2c, *struct.pack("<H", HAL_ITEM))       # mov 0x2e2,d0
    a.call(V.GUI_SET, D2 | D3, 16)
    a.L("vl_x"); a.e(0xdf, 0xf0, 0x14)            # ret [d2,d3,a2,a3],20
    # ---- VIEWH: hook V (menu matcher) ----   (v27e unchanged)
    a.L("VIEWH")
    a.e(0x42, 0x14)
    a.e(0x5c, 0x10); a.e(0xf8, 0x04, 0x48)
    a.e(0xa5, V.PM_LIST_PAGE); a.br(0xc9, "vh_r")
    a.calll("VLOAD", D2 | D3 | A2 | A3, 20)
    a.L("vh_r")
    a.e(0x5c, 0x10); a.e(0x3d); a.e(0x21, 0x30); a.e(0xf1, 0xd8)
    a.jmp(V.V_RESUME)
    a.align()
    return a.done(), {k: va0 + a.lab[k] for k in ("LEVEL", "HLEVEL", "SAVE", "HSAVE", "LOADC", "VLOAD", "VIEWH")}


def main(out_name="caves_epl8_v28b.json", tag="v28b"):
    va0 = B + OFF
    cv = json.load(open(os.path.join(HERE, "patch", "caves_epl8_v24a.json")))
    p0 = V.stock_p0()
    assert "GRAIN" not in cv["blocks"] and "LUI" not in cv["blocks"]
    for k, b in cv["blocks"].items():
        e = b["file_off"] + len(bytes.fromhex(b["hex"]))
        assert e <= OFF or b["file_off"] >= LIMIT, "overlaps base block %s" % k
        assert e <= V.UI_OFF or b["file_off"] >= V.UI_LIMIT, "base block %s in the UI run" % k
    ew = list(cv["extra_writes"])
    u32 = lambda v: struct.pack("<I", v).hex()
    VA_UI = B + V.UI_OFF
    blob = bytearray()
    def put(data, align=4):
        while len(blob) % align: blob.append(0)
        o = len(blob); blob.extend(data); return VA_UI + o
    r2g = put(V.RAW2GUI)
    ucode, UL = ui_code(VA_UI + len(blob), r2g)
    assert put(ucode) == UL["LEVEL"]
    hrows = put(b"".join(struct.pack("<%dI" % len(r), *r) for r in W.hal_rows()))
    hva = VA_UI + ((len(blob) + 3) & ~3)
    hcode, HL = HAL_CODE(hva, UL["HLEVEL"], hrows)   # v28a's HALC, calling the store-based HLEVEL
    assert put(hcode) == HL["HALC"]
    txt = [put(s.encode() + b"\0", 1) for s in V.LABELS]
    vlist = put(b"".join(struct.pack("<iII", v, 5, t) for v, t in enumerate(txt)))
    gval = put(struct.pack("<5h", 0, 1, 2, 3, 4), 2)
    for name, (cpe, vde, ile) in V.PAGES.items():
        c = struct.unpack_from("<9I", p0, cpe - B); v = struct.unpack_from("<5I", p0, vde - B); il = struct.unpack_from("<3I", p0, ile - B)
        assert c[1] == 3 and c[2] == il[0], name
        rows_old, nrow = v[1], v[2]; pops_old, npop = c[3], c[4]; items_old, nitem = il[1], il[2]
        items = list(struct.unpack_from("<%dH" % nitem, p0, items_old - B))
        rows = bytearray(p0[rows_old - B:rows_old - B + 36 * nrow])
        assert [struct.unpack_from("<I", rows, 36 * i)[0] for i in range(nrow)] == items, name
        new_rows = bytearray(rows)
        for item, label in ((V.GRAIN_ITEM, V.LABEL_ID), (HAL_ITEM, HAL_LABEL)):
            g = bytearray(rows[36:72])                  # the page's Sharpness row as template
            struct.pack_into("<I", g, 0, item); struct.pack_into("<HH", g, 4, 4, label)
            struct.pack_into("<II", g, 12, vlist, 5); struct.pack_into("<I", g, 20, 0)
            struct.pack_into("<II", g, 28, vlist, 5)
            new_rows += g
        rows_new = put(new_rows)
        pops_new = put(p0[pops_old - B:pops_old - B + 12 * npop] + struct.pack("<IHHI", 0, V.GRAIN_ITEM, 0, 0)
                       + struct.pack("<IHHI", 0, HAL_ITEM, 0, 0))
        items_new = put(struct.pack("<%dH" % (nitem + 2), *(items + [V.GRAIN_ITEM, HAL_ITEM])), 2)
        ew.append({"va": vde + 4, "old": u32(rows_old) + u32(nrow), "new": u32(rows_new) + u32(nrow + 2), "what": "v28b: %s view rows + Grain + Halation" % name})
        ew.append({"va": cpe + 12, "old": u32(pops_old) + u32(npop), "new": u32(pops_new) + u32(npop + 2), "what": "v28b: %s popups + Grain + Halation" % name})
        ew.append({"va": ile + 4, "old": u32(items_old) + u32(nitem), "new": u32(items_new) + u32(nitem + 2), "what": "v28b: %s cursor items + Grain + Halation" % name})
    code, L = W.build(va0, UL["LEVEL"], UL["HLEVEL"], HL["HALC"])
    assert OFF + len(code) <= LIMIT, len(code)
    cv["blocks"]["GRAIN"] = {"file_off": OFF, "hex": code.hex()}
    for k, (site, old) in V.SITES.items():
        n = len(bytes.fromhex(old))
        new = bytes([0xdc]) + struct.pack("<i", L["G" + k] - site) + b"\xcb" * (n - 5)
        ew.append({"va": site, "old": old, "new": new.hex(), "what": "v28b grain+halation: site %s -> G%s" % (k, k)})
    assert V.UI_OFF + len(blob) <= V.UI_LIMIT and all(b == 0xff for b in p0[V.UI_OFF:V.UI_OFF + len(blob)])
    cv["blocks"]["LUI"] = {"file_off": V.UI_OFF, "hex": bytes(blob).hex()}
    # attributes: 0x2e1 and 0x2e2 allowed values 0..4
    for attr, item in ((V.ATTR, V.GRAIN_ITEM), (HAL_ATTR, HAL_ITEM)):
        assert p0[attr - B:attr - B + 20].hex() == struct.pack("<H", item).hex() + "8000a8a7ca7d000000001e00020001040000", hex(item)
        ew.append({"va": attr + 4, "old": u32(0x7dcaa7a8), "new": u32(gval), "what": "v28b: item %s allowed values -> 0..4" % hex(item)})
        ew.append({"va": attr + 12, "old": "1e00", "new": "0a00", "what": "v28b: item %s allowed-value byte count 30 -> 10" % hex(item)})
    # records: 0x2e1 +24 SAVE, 0x2e2 +24 HSAVE, 0x6f +24 LOADC; hook V
    r109, r111, r27 = V.REC0 + 60 * V.REC_GRAIN, V.REC0 + 60 * HAL_REC, V.REC0 + 60 * V.REC_PM
    assert p0[r109 - B:r109 - B + 60] == struct.pack("<I", V.GRAIN_ITEM) + bytes(56)
    assert p0[r111 - B:r111 - B + 60] == struct.pack("<I", HAL_ITEM) + bytes(56)
    assert struct.unpack_from("<I", p0, r27 - B)[0] == V.ID_PM_ITEM and struct.unpack_from("<I", p0, r27 + 24 - B)[0] == V.PM_CB
    assert p0[V.PM_CB - B:V.PM_CB - B + 5].hex() == "f8fefc806f"
    reg = 0x7dcbefd0
    assert struct.unpack_from("<I", p0, reg - B + 4 * HAL_ITEM)[0] == (HAL_EL << 16 | 0x84f9)
    ew.append({"va": r109 + 24, "old": u32(0), "new": u32(UL["SAVE"]), "what": "v28b: item 0x2e1 on-change -> SAVE"})
    ew.append({"va": r111 + 24, "old": u32(0), "new": u32(UL["HSAVE"]), "what": "v28b: item 0x2e2 on-change -> HSAVE"})
    vnew = bytes([0xdc]) + struct.pack("<i", UL["VIEWH"] - V.V_SITE) + b"\xcb" * 4
    assert p0[V.V_SITE - B:V.V_SITE - B + 9].hex() == V.V_OLD
    ew.append({"va": V.V_SITE, "old": V.V_OLD, "new": vnew.hex(), "what": "v28b: menu matcher -> VIEWH (Picture Mode list: rows follow the opened page)"})
    ew.append({"va": r27 + 24, "old": u32(V.PM_CB), "new": u32(UL["LOADC"]), "what": "v28b: item 0x6f on-change -> LOADC (calls stock 0x7dbe6ffd first)"})
    cv["extra_writes"] = ew
    cv["extra_strings"] = [{"id": V.LABEL_ID, "text": "Grain", "stock_sha256": V.string_sha(V.LABEL_ID),
                            "what": "v27e: Grain row label (donor: panorama print size)"},
                           {"id": HAL_LABEL, "text": "Halation", "stock_sha256": V.string_sha(HAL_LABEL),
                            "what": "v28b: Halation row label (donor: panorama print size)"}]
    ref = json.load(open(os.path.join(HERE, "patch", "caves_epl8_v27e.json")))
    lab = dict({k: hex(v) for k, v in L.items()}, **{k: hex(v) for k, v in UL.items()}, **{k: hex(v) for k, v in HL.items()})
    cv["film_grain"] = dict(ref["film_grain"], gain=W.GAIN, labels=lab)
    cv["halation"] = {"doc": "104/107", "row": {"item": hex(HAL_ITEM), "label": HAL_LABEL, "pages": list(V.PAGES)},
                      "per_mode": {"block": hex(PB4), "magic": hex(MAGIC4), "index": "GUI picture-mode value", "view": hex(VIEW)},
                      "weights": W.HW, "tint_eighths_cb_cr": W.TINT, "rows": [[hex(x) for x in r] for r in W.hal_rows()]}
    wtxt = "" if tag == "v28b" else ", weights %s" % (tuple(W.HW),)
    cv["edits"] = ref["edits"] + ["%s halation row per picture mode%s: GRAIN block %d B; LUI %d B" % (tag, wtxt, len(code), len(blob))]
    out = os.path.join(HERE, "dev", "caves", out_name)
    json.dump(cv, open(out, "w"), indent=1)
    print("wrote", out, "GRAIN", len(code), "LUI", len(blob), " ".join("%s=%s" % (k, v) for k, v in lab.items()))


def hal_code_store(va0, hlevel_va, hrows):
    """HALC only (v28a's, calling the store-based HLEVEL)."""
    a = Asm(va0)
    a.L("HALC")
    a.e(0x82)
    a.e(0xf8, 0x03, 0x30)
    a.e(0xfa, 0xc8, 0x00, 0x01); a.br(0xc6, "hc_s")
    a.call(hlevel_va, D2, 8)
    a.e(0xf8, 0xc0, 0x04)                         # row = level * 16 (row 0 = neutral)
    a.imm(0xdc, hrows); a.e(0xf1, 0x60)
    a.e(0xf1, 0xd3)
    a.e(0xf8, 0x03, 0x08); a.e(0x26, 0xa8, 0x17); a.e(0xf1, 0x62)
    a.e(0x98); a.call(V.COMB_INIT, D2 | D3, 8)
    a.imm(0xcc, W.COMB_SF_CTRL); a.e(0xf8, 0x12, 0x04)
    a.imm(0xcc, 0x002a0000); a.e(0xf8, 0x12, 0x40); a.e(0xf8, 0x12, 0x6c)
    a.e(0xf1, 0xec)
    a.e(0xaa, 12); a.br(0xc8, "hc_12")
    a.e(0x70); a.e(0xf8, 0x12, 0x44)
    a.e(0xf8, 0x00, 0x04); a.e(0xf8, 0x12, 0x48)
    a.e(0xf8, 0x00, 0x08); a.e(0xf8, 0x12, 0x70)
    a.e(0xf8, 0x00, 0x0c); a.e(0xf8, 0x12, 0x74)
    a.e(0xdf, 0xf0, 0x14)
    a.L("hc_12")
    a.e(0xf8, 0x00, 0x08); a.e(0xf8, 0x12, 0x44)
    a.e(0xf8, 0x00, 0x0c); a.e(0xf8, 0x12, 0x48)
    a.e(0x70); a.e(0xf8, 0x12, 0x70)
    a.e(0xf8, 0x00, 0x04); a.e(0xf8, 0x12, 0x74)
    a.e(0xdf, 0xf0, 0x14)
    a.L("hc_s")
    a.e(0x88)
    a.jmp(V.G_RANGE)
    a.align()
    return a.done(), {"HALC": va0}


HAL_CODE = hal_code_store      # v29a probe replaces this

if __name__ == "__main__":
    main()
