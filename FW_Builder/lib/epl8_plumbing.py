# SPDX-License-Identifier: GPL-3.0-only
# Copyright (C) 2026 ClockworkIdiot
"""epl8_plumbing.py - Picture Mode entries for looks on the E-PL8 v1.1, computed at build time from the user's own firmware.

Run by epl8mods.py (end-user side). Same Picture Mode entries as the earlier dev-time generator (withdrawn from the repository) gave for the default look set and order,
plus: any set of 1..18 looks (slot s -> GUI value 28 + s), any base mode per look, and a custom Picture Mode order.

Each look gets its own GUI picture-mode value whose rows are copies of its base mode's rows (doc 23/29), its own name string
(donor text the PEN never shows, doc 36) and a shared COLOUR or B+W icon (doc 38/42). Mirrors om10mi-mods on the E-M10.
Order-bearing lists (as om10mi-mods' order88): service map tblA/tblB, menu, SCP A/B, Live Control A/B + text, enable, title, labels.
Value-keyed lists keep their own order (info, LV image/ordinal, PM-cell, scf, jump tables, rules, detail page).
Licence: GPL-3.0-only. The idea (own Picture Mode entries copied from the base mode) is from om10mi-mods by Meghnus.
"""
import hashlib, json, os, struct

HERE = os.path.dirname(os.path.abspath(__file__))
B = 0x7d971020
CAVE0, CAVE_END = 0x42f00, 0x46fe0           # look data (DATA 0x3f900) reserves 18 x (T3 0x100 + T2 0x200) up to 0x42f00
GUI_OF_RAW = {1: 0, 2: 1, 3: 2, 4: 5, 5: 3}  # raw picture-mode word -> GUI value
MONO_BASES = {3}
STOCK_ITEMS = dict(zip(("Vivid", "Natural", "Muted", "Monotone"), range(4)))            # name in a look set's order -> GUI value
for name_, value_ in (("Portrait", 5), ("Custom", 6), ("e-Portrait", 20), ("Color Creator", 21)): STOCK_ITEMS[name_] = value_
for n_ in range(1, 15): STOCK_ITEMS["ART%d" % n_] = n_ + (7 if n_ < 13 else 13)          # ART13 and ART14 came later: 26, 27
IENHANCE = 7
# Donor texts the PEN never shows: lever help (no lever), AVCHD (no AVCHD), panorama print sizes (printer-dependent, rare).
# v13: no EVF texts any more - the E-PL8 takes the VF-2/3/4 viewfinders on its accessory port (doc 50).
NAME_DONOR = {1: 2233, 2: 1057, 3: 2232, 4: 1053, 5: 1054, 6: 2234, 7: 1055, 8: 1695, 9: 591, 10: 1101,
              11: 2235, 12: 1099, 13: 1100, 14: 1016, 15: 2231, 16: 1699, 17: 1696, 18: 1697}
ICON_DONOR = {"colour": (2916, 2917), "mono": (2918, 2919)}       # 44x32: info screen uses the first
BIG_RUNS = {("colour", "A"): (2920, 2921), ("mono", "A"): (2922, 2923),
            ("colour", "B"): (2924, 2925, 2926), ("mono", "B"): (3378, 3379, 3380)}
BIG_SIZE = {"A": (50, 38), "B": (64, 48)}
SILENT_RUNS = {("info", "U"): ((2927,), 28, 32), ("cell", "U"): ((2929, 2930, 2931), 134, 32), ("strip", "U"): ((3381, 3382), 50, 38), ("selected", "S"): ((3383, 3384, 3385), 64, 48)}       # drive mode Silent (v0.2.03)
WRAP_RANGE = (29, 46)
NONE_SHA = "4b7cb9b093509337ae2aadef91008ada85d534e9b22b0370ca3353cbbd7eeeb5"   # 545-byte stream of the stock "NONE" placeholder
IMG_TABLE, IMG_ARENAS = 0x453514, ((0xbf04a000, 0x7e0, 0x47ae00 - 0x380), (0xbf54a000, 0xa2f9e0, 0x3b6a00 - 0x380))


class PlumbError(ValueError):
    pass


def die(m):
    raise PlumbError(m)


def looks_from_set(looks):
    """look-set entries {slot, name, base_mode_word, [icon]} -> plumbing look records sorted by slot"""
    out = []
    for l in sorted(looks, key=lambda l: l["slot"]):
        s = l["slot"]
        if not 1 <= s <= 18: die("slot %d" % s)
        if l["base_mode_word"] not in GUI_OF_RAW: die("look %r: base mode word %r" % (l.get("name"), l["base_mode_word"]))
        base = GUI_OF_RAW[l["base_mode_word"]]
        icon = l.get("icon") or ("mono" if base in MONO_BASES else "colour")
        if icon not in ICON_DONOR: die("look %r: icon %r" % (l.get("name"), icon))
        out.append({"value": 28 + s, "base": base, "slot": s, "name": l["name"], "name_id": NAME_DONOR[s], "icon": icon,
                    "icon_I": ICON_DONOR[icon][0], "icon_U": BIG_RUNS[(icon, "A")][-1], "icon_S": BIG_RUNS[(icon, "B")][-1]})
    if len({l["slot"] for l in out}) != len(out): die("duplicate slot")
    return out


def build(p0_stock, p1_stock, looks, order=None, scp_mono_fix=False, scp_caption_fix=False, wb_caption_fix=False, myset_slot_fix=False,
          reserved=(), look_pages=None, raw_edit_looks=None, wheel_tip=None, mode_checks=None, silent=False, panel=None):
    """-> dict(writes=[{off,old,new,what}] (P0), names={slot: {...}}, icons=[...] (P1), cave_used, order_values)"""
    if not mode_checks: die("this caves file is older than v44a: build it with the version of this repository it came from")
    LOOKS = looks_from_set(looks)
    if not LOOKS: die("no looks")
    stock = bytes(p0_stock)
    writes = []
    st = {"cur": CAVE0}
    NL = len(LOOKS)
    lo_v, hi_v = min(l["value"] for l in LOOKS), max(l["value"] for l in LOOKS)
    if lo_v < WRAP_RANGE[0] or hi_v > WRAP_RANGE[1]: die("look values outside 29..46")

    def off(va): return va - B
    def u32(va): return struct.unpack_from("<I", stock, off(va))[0]
    def put(o, new, what): writes.append({"off": o, "old": stock[o:o + len(new)].hex(), "new": bytes(new).hex(), "what": what})
    def alloc(data, what, align=4):
        # `reserved`: P0 file-offset spans [start, end) already used by the caves code blocks (e.g. Y2 at 0x46200); skipped over
        cur = (st["cur"] + align - 1) // align * align
        for r0, r1 in sorted(reserved):
            if cur < r1 and r0 < cur + len(data): cur = (r1 + align - 1) // align * align
        if cur + len(data) > CAVE_END: die("cave full")
        if stock[cur:cur + len(data)] != b"\xff" * len(data): die("cave not blank at %x" % cur)
        put(cur, data, what); st["cur"] = cur + len(data); return B + cur
    def set_u32(va, new, expect, what):
        if u32(va) != expect: die("%s: expected %x at %x, found %x" % (what, expect, va, u32(va)))
        put(off(va), struct.pack("<I", new), what)
    def set_bytes(va, expect, new, what):
        if stock[off(va):off(va) + len(expect)] != expect: die("%s: stock bytes differ at %x" % (what, va))
        put(off(va), new, what)
    def set_imm8(va, new, expect, what): set_bytes(va, bytes([expect]), bytes([new]), what)

    # ---- the display order (GUI values): stock service order with the looks after Portrait (slot order), then `order` items first ----
    D = 0x7dcab888
    if u32(D) != 0x80006f: die("descriptor 111")
    TA, TB, X = u32(D + 4), u32(D + 8), u32(D + 12)
    stride, size = X >> 16, X & 0xffff
    nA = size // stride
    order_stock = list(struct.unpack_from("<%dI" % nA, stock, off(TB)))
    if IENHANCE != order_stock[0]: die("service order does not start with i-Enhance")
    pos5 = order_stock.index(5) + 1
    default_order = order_stock[:pos5] + [l["value"] for l in LOOKS] + order_stock[pos5:]
    if order:
        first = []
        for it in order:
            if isinstance(it, int):
                v = next((l["value"] for l in LOOKS if l["slot"] == it), None)
                if v is None: die("order: look slot %d is not in the look set" % it)
            elif it in STOCK_ITEMS: v = STOCK_ITEMS[it]
            else: die("order: unknown item %r" % (it,))
            if v == IENHANCE or v in first: die("order: %r twice or i-Enhance" % (it,))
            if v not in default_order: die("order: %r is not in the Picture Mode list" % (it,))
            first.append(v)
        ORDER = [IENHANCE] + first + [v for v in default_order if v != IENHANCE and v not in first]
    else:
        ORDER = default_order
    rank = {v: i for i, v in enumerate(ORDER)}

    def look_row(body, keys, l, name, keyfmt, keyoff, name_at):
        if keys.count(l["base"]) != 1: die("%s: base %d occurs %d times" % (name, l["base"], keys.count(l["base"])))
        r = bytearray(body[keys.index(l["base"])]); struct.pack_into(keyfmt, r, keyoff, l["value"])
        if name_at:
            o_, kind = name_at
            val = l["name_id"] if kind in ("t4", "u32") else l["icon_" + kind[-1]]
            if kind in ("t4", "t3U", "t3S", "t3I"):
                want = 4 if kind == "t4" else 3
                if struct.unpack_from("<H", r, o_ - 2)[0] != want: die("%s: base row has no type-%d field at +%d" % (name, want, o_))
                struct.pack_into("<H", r, o_, val)
            else:
                struct.pack_into("<I", r, o_, val)
        return bytes(r)

    def extend_list(name, va, stride_, n, after_value, trailer=0, keyfmt="<I", name_at=None, keyoff=0, ordered=False, at=None):
        rows = [stock[off(va) + stride_ * k: off(va) + stride_ * (k + 1)] for k in range(n + trailer)]
        body, tail = rows[:n], rows[n:]
        keys = [struct.unpack_from(keyfmt, r, keyoff)[0] for r in body]
        new = [look_row(body, keys, l, name, keyfmt, keyoff, name_at) for l in LOOKS]
        pos = len(body) if after_value is None else keys.index(after_value) + 1
        out = body[:pos] + new + body[pos:]
        if ordered and order:
            # rows whose value is not in the service order (e.g. 21 Color Creator, menu only) stay right after their stock predecessor
            ok = [struct.unpack_from(keyfmt, r, keyoff)[0] for r in out]
            rk, prev = [], -1.0
            for k_ in ok:
                prev = float(rank[k_]) if k_ in rank else prev + 0.001
                rk.append(prev)
            out = [r for _, r in sorted(zip(rk, out), key=lambda t: t[0])]
        if at is not None:                     # step 15: into stock table space that is no longer used
            put(off(at), b"".join(out + tail), "list %s (%d -> %d rows)" % (name, n, n + NL)); return at, n + NL
        return alloc(b"".join(out + tail), "list %s (%d -> %d rows)" % (name, n, n + NL)), n + NL

    # 1. display / value lists with pointer + count in a data record
    va, cnt = extend_list("menu", 0x7e650704, 36, 24, 5, name_at=(6, "t4"), ordered=True)
    set_u32(0x7e652d10, va, 0x7e650704, "menu ptr"); set_u32(0x7e652d14, cnt, 24, "menu count")
    menu_va = va
    va, cnt = extend_list("lcA", 0x7e62c750, 12, 24, 5, name_at=(6, "t3U"), ordered=True); set_u32(0x7e62e6c0, va, 0x7e62c750, "lcA ptr")
    va, cnt = extend_list("lcB", 0x7e62c870, 12, 24, 5, name_at=(6, "t3S"), ordered=True); set_u32(0x7e62e6c4, va, 0x7e62c870, "lcB ptr")
    set_u32(0x7e62e6c8, cnt, 24, "lcA/B count")
    va, cnt = extend_list("lctext", 0x7e62c99c, 12, 24, 5, name_at=(6, "t4"), ordered=True)
    set_u32(0x7e62e6e0, va, 0x7e62c99c, "lctext ptr"); set_u32(0x7e62e6e4, cnt, 24, "lctext count")
    va, cnt = extend_list("scpA", 0x7e6341b8, 12, 24, 5, name_at=(6, "t3U"), ordered=True); set_u32(0x7e6357dc, va, 0x7e6341b8, "scpA ptr")
    va, cnt = extend_list("scpB", 0x7e6342d8, 12, 24, 5, name_at=(6, "t3S"), ordered=True); set_u32(0x7e6357e0, va, 0x7e6342d8, "scpB ptr")
    set_u32(0x7e6357d8, (cnt << 16) | 0x6f, 0x0018006f, "scp count/service")
    va, cnt = extend_list("info", 0x7e637c54, 12, 24, 21, name_at=(6, "t3I"))
    set_u32(0x7e638204, va, 0x7e637c54, "info ptr"); set_u32(0x7e638200, (cnt << 16) | 0x6f, 0x0018006f, "info count/service")
    # 2. lists referenced from code
    va, cnt = extend_list("enable", 0x7dc7a03c, 8, 24, 5, ordered=True)
    set_u32(0x7dbe7bb0, va, 0x7dc7a03c, "enable ptr"); set_imm8(0x7dbe7bc2, cnt, 24, "enable bound")
    va, cnt = extend_list("title", 0x7e62f078, 8, 24, 5, ordered=True)
    if wb_caption_fix:
        title_pending = (va, cnt)       # (v18, #24) patched at the end (step 12) so every earlier address stays as in v17
    else:
        set_u32(0x7e3282f3, va, 0x7e62f078, "title ptr"); set_imm8(0x7e3282f8, cnt, 24, "title count")
    va, cnt = extend_list("lvimg", 0x7e639f70, 8, 24, None, name_at=(4, "u32U")); set_u32(0x7e338c6e, va, 0x7e639f70, "lvimg ptr")
    va, cnt = extend_list("lvord", 0x7e63a030, 8, 24, None); set_u32(0x7e338c74, va, 0x7e63a030, "lvord ptr")
    set_imm8(0x7e338c79, cnt, 24, "lv count")
    set_imm8(0x7e338ca8, cnt, 24, "lv ordinal count (2nd user, as mod 0x7e2fa7aa)")
    va, cnt = extend_list("pmt1", 0x7e630150, 8, 24, 5, trailer=2, keyfmt="<H", name_at=(4, "u32"))
    set_u32(0x7e328cbd, va, 0x7e630150, "pmt1 ptr"); set_imm8(0x7e328cc2, cnt, 24, "pmt1 count")
    va, cnt = extend_list("pmt2", 0x7e632050, 8, 22, 5, trailer=2, keyfmt="<H", name_at=(4, "u32"))
    set_u32(0x7e32cb06, va, 0x7e632050, "pmt2 ptr"); set_imm8(0x7e32cb0b, cnt, 22, "pmt2 count")
    for tva, immva in ((0x7e613460, 0x7e304385), (0x7e6134c0, 0x7e3043ac), (0x7e613520, 0x7e3043d3), (0x7e613580, 0x7e3043fa)):
        va, cnt = extend_list("scf@%x" % tva, tva, 8, 6, None)
        set_u32(immva, va, tva, "scf ptr %x" % tva)
    for cmpva in (0x7e304397, 0x7e3043be, 0x7e3043e5, 0x7e30440c):
        set_imm8(cmpva, 6 + NL, 6, "scf count @%x" % cmpva)
    # 3. value-indexed jump tables
    def extend_jt(name, tva, n, bound_imm, ptr_imm, old_bound):
        ent = list(struct.unpack_from("<%dI" % n, stock, off(tva)))
        top = hi_v
        if top < n: die("%s: look value inside stock range" % name)
        default = ent[22] if n > 23 else None
        ent += [default] * (top + 1 - n)
        for l in LOOKS: ent[l["value"]] = ent[l["base"]]
        va_ = alloc(struct.pack("<%dI" % len(ent), *ent), "%s (%d -> %d entries)" % (name, n, len(ent)))
        set_imm8(bound_imm, top, old_bound, name + " bound"); set_u32(ptr_imm, va_, tva, name + " ptr")
    extend_jt("loader jt", 0x7dc7a2a0, 29, 0x7dbe9be7, 0x7dbe9bf0, 28)
    extend_jt("jump-S", 0x7e4d3000, 29, 0x7e297738, 0x7e297741, 28)
    # 4. rules arrays
    RT = 0x7dc674cc
    words = list(struct.unpack_from("<52I", stock, off(RT)))
    if struct.unpack_from("<I", stock, off(RT) + 52 * 4)[0] != 0x102ca: die("rules table end marker not where expected")
    newarr = {}
    for i in range(4, 52, 2):
        p, c = words[i], words[i + 1]
        if c != 0x17: continue
        if p not in newarr:
            pairs = [struct.unpack_from("<HH", stock, off(p) + 4 * k) for k in range(c)]
            vals = [a for a, _ in pairs]
            add = []
            for l in LOOKS:
                if vals.count(l["base"]) != 1: die("rules %x: base %d" % (p, l["base"]))
                f = pairs[vals.index(l["base"])][1]
                add.append((l["value"], l["value"] if f == l["base"] else f))
            newarr[p] = alloc(b"".join(struct.pack("<HH", a, f) for a, f in pairs + add), "rules array %x (%d -> %d)" % (p, c, c + NL))
        set_u32(RT + 4 * i, newarr[p], p, "rules ptr %d" % i)
        set_u32(RT + 4 * (i + 1), c + NL, c, "rules count %d" % i)
    # 5. service tables (descriptor 111)
    rowsA = [stock[off(TA) + stride * k: off(TA) + stride * (k + 1)] for k in range(nA)]
    newA, newB = [], []
    for l in LOOKS:
        r = bytearray(rowsA[order_stock.index(l["base"])])
        if struct.unpack_from("<I", r, 8)[0] != 0: die("base row selector not 0")
        struct.pack_into("<I", r, 8, l["slot"]); newA.append(bytes(r)); newB.append(l["value"])
    A2 = rowsA[:pos5] + newA + rowsA[pos5:]; B2 = order_stock[:pos5] + newB + order_stock[pos5:]
    if order:
        pairs = sorted(zip(B2, A2), key=lambda t: rank[t[0]])
        B2, A2 = [p[0] for p in pairs], [p[1] for p in pairs]
    vaA = alloc(b"".join(A2), "tblA (%d -> %d rows)" % (nA, len(A2)), align=4)
    vaB = alloc(struct.pack("<%dI" % len(B2), *B2), "tblB (%d -> %d)" % (nA, len(B2)))
    set_u32(D + 4, vaA, TA, "descriptor tblA"); set_u32(D + 8, vaB, TB, "descriptor tblB")
    set_u32(D + 12, (stride << 16) | (stride * len(A2)), X, "descriptor size")
    # 6. settings group 111 += 40249
    set_bytes(0x7dc5ef50, bytes.fromhex("d0070000"), bytes.fromhex("1603d007"), "settings group 111 += 40249")
    # 7. ten checks "is the picture mode X?" (change callbacks of the base modes, two families of five) ask through MODEA / MODEB of block ENG
    #    (tools/gen_caves_v44a.py), which answer for a look's base mode. The table look -> base mode is BASEOF, filled in by epl8mods.py.
    lo, hi = WRAP_RANGE
    MODEA, MODEB = (int(mode_checks[k], 16) for k in ("MODEA", "MODEB"))
    va_map = B + mode_checks["map_file_off"]
    CHECKED = (0, 1, 2, 5, 3)                                    # the base mode each check of a family asks for
    def near_call(site, target, regs, frame): return b"\xcd" + struct.pack("<h", target - site) + bytes([regs, frame])
    def far_call(site, target): return b"\xdd" + struct.pack("<i", target - site) + b"\x00\x04"
    for site, base in zip((0x7dbe7035, 0x7dbe704e, 0x7dbe7067, 0x7dbe7080, 0x7dbe7099), CHECKED):      # mov 111,d0 ; call 0x7dbe284d
        set_bytes(site, b"\x80\x6f" + near_call(site + 2, 0x7dbe284d, 0xf0, 20), far_call(site, MODEA), "mode check A (value %d)" % base)
        if stock[off(site + 7):off(site + 10)] != bytes([0x81, 0xa5, base]): die("mode check at %x" % site)
    for site, base in zip((0x7dbe8caf, 0x7dbe8ccd, 0x7dbe8ceb, 0x7dbe8d09, 0x7dbe8d27), CHECKED):      # d0 = 1, d1 = 2 stay ; mov 111,a0 ; call 0x7dbe3e6b
        set_bytes(site + 4, b"\x90\x6f" + near_call(site + 6, 0x7dbe3e6b, 0x80, 8), far_call(site + 4, MODEB), "mode check B (value %d)" % base)
        if stock[off(site):off(site + 4)] != b"\x80\x01\x85\x02" or stock[off(site + 11):off(site + 14)] != bytes([0x81, 0xa5, base]): die("mode check at %x" % site)
    va, cnt = extend_list("detail page", 0x7e553ed4, 24, 21, 5, keyoff=4)
    set_u32(0x7e5577dc, va, 0x7e553ed4, "detail page ptr"); set_imm8(0x7e5577e0, cnt, 21, "detail page count")
    # 8. six places compare the picture mode (d0) with 7, 0, 1, 2, 5, 3, 6 one by one and go on only for these (27 + 1 bytes, the last jump is the
    #    way out). Rewritten in the same space: 0 to 7 except 4, or one of the looks. d1 is free there (just back from a call).
    chain = b"".join(bytes([0xa0, v, 0xc8, 26 - 4 * k]) for k, v in enumerate((7, 0, 1, 2, 5, 3))) + b"\xa0\x06\xc9"
    for site in (0x7e328c9b, 0x7e328da2, 0x7e328e5d, 0x7e32cae4, 0x7e32cbea, 0x7e32cc97):
        if stock[off(site):off(site + 27)] != chain: die("picture-mode comparison at %x" % site)
        go, out = 28, 26 + stock[off(site + 27)]                  # offsets from the site: go on / way out
        code = bytearray()
        def jump(op, to): code.extend((op, to - len(code)))
        code += b"\xa0\x07"; jump(0xc7, 13)                       # cmp 7,d0 ; bls a stock mode
        code += bytes([0x81, 0x29, -lo_v & 0xff, 0xa5, hi_v - lo_v]); jump(0xc7, go)      # mov d0,d1 ; add -first look,d1 ; cmp number - 1,d1 ; bls go on
        jump(0xca, out)
        assert len(code) == 13
        code += b"\xa0\x04"; jump(0xc8, out); jump(0xca, go)       # cmp 4,d0 ; beq out ; bra go on
        put(off(site), bytes(code).ljust(go, b"\xcb"), "picture-mode comparison %x: 0-7 except 4, %d-%d" % (site, lo_v, hi_v))
    # 8b. (v15, optional) SCP / Live Control cell builders that test "picture mode == Monotone (3)" directly:
    #     saturation (setting 59) / colour filter (130) / gradation (105) / mono colour (131), two families.
    #     Each site 'add N,a1; mov 111,d0; calls (a2); call 0x7e026552,[],4' (13 bytes) -> call a helper that does the same
    #     and then maps a look value (lo..hi) to its base GUI value in the caller's slot, so B+W looks get the mono cells.
    if scp_mono_fix:
        MONO_SITES = (0x7e328f10, 0x7e328fc7, 0x7e32905d, 0x7e3290f8, 0x7e32cd3c, 0x7e32cde5, 0x7e32ce6d, 0x7e32cefa)
        GETOBJ = 0x7e026552
        helpers = {}
        for site in MONO_SITES:
            o = off(site); n = stock[o + 1]
            exp = bytes([0x21, n, 0x80, 0x6f, 0xf0, 0xf2, 0xdd])
            if stock[o:o + 7] != exp or n not in (8, 12, 16) or site + 6 + struct.unpack_from("<i", stock, o + 7)[0] != GETOBJ \
               or stock[o + 11:o + 13] != b"\x00\x04":
                die("SCP mono site %x differs" % site)
            if n not in helpers:
                h = bytearray()
                h += bytes([0x21, n, 0x47, 0x08, 0x80, 0x6f, 0xf0, 0xf2, 0x5c, 0x08, 0x70])   # add n,a1; mov a1,(8,sp); mov 111,d0; calls (a2); mov (8,sp),a0; mov (a0),d0
                h += bytes([0xa0, lo, 0xc0, 0x00])            # cmp lo,d0 ; blt done   (patched below)
                h += bytes([0xa0, hi + 1, 0xc2, 0x00])        # cmp hi+1,d0 ; bge done
                h += b"\xfc\xdd" + struct.pack("<I", (va_map - lo) & 0xffffffff)   # mov map-lo,a1
                h += bytes([0xf1, 0x61, 0xf8, 0x41, 0x00, 0x60])   # add d0,a1 ; movbu (0,a1),d0 ; mov d0,(a0)
                done = len(h)
                h[14] = done - 13; h[18] = done - 17             # branch displacements (relative to the branch opcode)
                va_h = B + (st["cur"] + 3) // 4 * 4
                call_at = done
                h += b"\xdd" + struct.pack("<i", GETOBJ - (va_h + call_at)) + b"\x00\x04"   # call 0x7e026552,[],4
                h += bytes([0xdf, 0x00, 0x0c])                   # ret [],12
                if alloc(bytes(h), "SCP mono-cell helper (slot +%d)" % n) != va_h: die("helper address moved")
                helpers[n] = va_h
            put(o, b"\xdd" + struct.pack("<i", helpers[n] - site) + b"\x00\x0c" + b"\xcb" * 6,
                "SCP/LC mono-cell check %x -> helper (looks use their base mode)" % site)
    # 9. labels (u16 per menu row, index = row + 1), in the menu's order
    LBL = 0x7e55eab8
    lab = list(struct.unpack_from("<25H", stock, off(LBL)))
    menu_keys_stock = [struct.unpack_from("<I", stock, off(0x7e650704) + 36 * k)[0] for k in range(24)]
    label_of = {v: lab[1 + k] for k, v in enumerate(menu_keys_stock)}
    label_of.update({l["value"]: l["name_id"] for l in LOOKS})
    menu_new = [struct.unpack_from("<I", bytes.fromhex(next(w_["new"] for w_ in writes if w_["what"].startswith("list menu"))), 36 * k)[0]
                for k in range(24 + NL)]
    lab2 = [lab[0]] + [label_of[v] for v in menu_new] + lab[25:]
    va = alloc(struct.pack("<%dH" % len(lab2), *lab2), "labels (24 -> %d rows)" % (len(lab2) - 1), align=4)
    set_u32(0x7e2bcc72, va, LBL, "labels ptr"); set_imm8(0x7e2bcc66, len(lab2) - 1, 24, "labels bound")
    # 11. (v17, optional) SCP top-left caption of cells 3 and 4 (known issue #18). The caption switch 0x7e328259 (jump table
    #     0x7e63084c, by selected cell 1356) looks the picture mode up in two value-keyed lists {u32 value, u32 string id}:
    #     cell 16 -> 0x7e62f138 (Saturation 227 / Monotone: Color Filter 585), cell 17 -> 0x7e62f168 (Gradation 584 /
    #     Monotone: Monochrome Color 586), one shared count 'mov 6,d1' at 0x7e32836a. Looks missed the lookup, so the caption
    #     kept the previous cell's text. Each look gets its base mode's row; allocated last so all earlier addresses are unchanged.
    if scp_caption_fix:
        va3, c3 = extend_list("scp caption cell 3", 0x7e62f138, 8, 6, None)
        set_u32(0x7e32832e, va3, 0x7e62f138, "scp caption cell 3 ptr")
        va4, c4 = extend_list("scp caption cell 4", 0x7e62f168, 8, 6, None)
        set_u32(0x7e328366, va4, 0x7e62f168, "scp caption cell 4 ptr")
        if c3 != c4 or c3 > 127: die("scp caption lists: counts %d / %d" % (c3, c4))
        set_bytes(0x7e32836a, b"\x85\x06", bytes([0x85, c3]), "scp caption count (mov %d,d1)" % c3)
    # 12. (v18, optional, known issue #24) the title lookup gets its own count. Stock shares `mov 24,d1` (0x7e3282f7)
    #     between the Picture Mode title list and the white-balance caption list 0x7e62f000 (its case bra's to 0x7e3282f7),
    #     so v16/v17's count 42 also lengthened the white-balance scan. The title case's `mov title,a1` (0x7e3282f1,
    #     6 bytes) becomes `jmp stub` + nop; stub = mov title,a1 ; mov cnt,d1 ; jmp 0x7e3283b5 (the common tail).
    #     0x7e3282f7 keeps the stock count 24 for white balance. Allocated last so all earlier addresses are unchanged.
    if wb_caption_fix:
        va, cnt = title_pending
        if cnt > 127: die("title count %d does not fit mov imm8" % cnt)
        vs = alloc(b"\0" * 13, "title stub (own count %d)" % cnt)
        stub = b"\xfc\xdd" + struct.pack("<I", va) + bytes([0x85, cnt]) + b"\xdc" + struct.pack("<i", 0x7e3283b5 - (vs + 8))
        writes[-1]["new"] = stub.hex()
        set_bytes(0x7e3282f1, b"\xfc\xdd" + struct.pack("<I", 0x7e62f078),
                  b"\xdc" + struct.pack("<i", vs - 0x7e3282f1) + b"\xcb", "title case: jmp to own-count stub")
    # 13. (v33d, optional, doc 119) Myset keeps the look slot. A Myset save / recall moves the items of one list between the
    #     live per-item array (setting 35668) and the Myset working banks (35684), then copies 35684 to / from the Myset bank
    #     (34260; 0x7dc0c14c save, 0x7dc0c110 recall). The list is chosen by 0x7dbe3d48(Myset no.): 1..4 -> MYSET_LIST
    #     (462 u16 item ids at 0x7dc9a89a; used only by 0x7dbea9f6 (recall) and 0x7dbeaad6 (save)). It holds the
    #     picture-mode item 0x6f but not the look-slot item 0x316 (setting 40249, which the plumbing added to settings
    #     group 111), so a recall restored the base mode but kept the current slot -> no tblA row matched -> ART14.
    #     Fix: entry 414 (spare item 0x2fe) of that list becomes 0x316 (one u16, no count or pointer change).
    if myset_slot_fix:
        # The plumbing cave has no room for a relocated 463-entry copy, so one entry is replaced in place: 0x2fe
        # (element 12 of setting 0x9679, WB A-B/G-M compensation for a preset the E-PL8 lacks; no stock reader, doc 105)
        # becomes 0x316. Count, pointers and every other entry stay stock; 0x2fe is no longer kept by a Myset.
        ML, MN, IDX = 0x7dc9a89a, 462, 414
        items = list(struct.unpack_from("<%dH" % MN, stock, off(ML)))
        if 0x6f not in items or 0x316 in items or items[IDX] != 0x2fe: die("Myset list: unexpected contents")
        set_bytes(ML + 2 * IDX, struct.pack("<H", 0x2fe), struct.pack("<H", 0x316), "Myset item list: entry %d 0x2fe -> look slot 0x316" % IDX)
    # 14. (v35a, optional, doc 116-per-look section 5 / doc 121) look-only settings pages titled with the look's name.
    #     Right on a look in the Picture Mode list opened its base's page (detail page list: {1, value, 0, 0xe, record, 0}).
    #     Now each look gets its own kind-0xE record {0x80 + slot - 1, 0x16, base's controller page, 0x2f, own view, 0} and
    #     its own view descriptor = the base's (rows as the caves file leaves them: the S2 window rows) with the title
    #     {4, the look's name string}. Tables (relocated, extended): the view descriptors searched by id at 0x7e370fe4
    #     (only reference; count cmp imm8 at 0x7e370ffc) and the kind-0xE records (table of tables 0x7e6230a8, entry 1,
    #     read only through it). Written into a region the caves file leaves blank (look_pages["region"]), allocated
    #     after everything else, so all earlier addresses are unchanged.
    if look_pages:
        LP = look_pages
        r0, r1 = LP["region"]
        cur = [r0]
        def lalloc(data, what):
            o = (cur[0] + 3) // 4 * 4
            if o + len(data) > r1: die("look pages: region full")
            if stock[o:o + len(data)] != b"\xff" * len(data): die("look pages: region not blank at %x" % o)
            put(o, data, what); cur[0] = o + len(data); return B + o
        VT0, (V_TBL, V_CNT) = 0x7e652cf8, LP["view_lookup"]
        vt = bytearray(bytes.fromhex(LP["view_table"])); NV = len(vt) // 20
        def overlay(buf, va0):              # (review v35a #1) earlier plumbing writes into a table being copied
            hit = 0
            for w_ in writes:
                nb = bytes.fromhex(w_["new"])
                for i, x in enumerate(nb):
                    o_ = B + w_["off"] + i - va0
                    if 0 <= o_ < len(buf): buf[o_] = x; hit += 1
            return hit
        if len(vt) != 20 * NV or NV != stock[off(V_CNT)] or NV + NL > 127: die("look pages: view table size")
        vids = [struct.unpack_from("<I", vt, 20 * k)[0] for k in range(NV)]
        if vids != [struct.unpack_from("<I", stock, off(VT0) + 20 * k)[0] for k in range(NV)]: die("look pages: view ids differ")
        TOT1 = 0x7e6230b4
        ty, kptr, kn = struct.unpack_from("<3I", stock, off(TOT1))
        if ty != 0xe: die("look pages: kind-0xE table entry")
        overlay(vt, VT0)
        if struct.unpack_from("<II", vt, 24) != struct.unpack_from("<II", bytes.fromhex(next(w_["new"] for w_ in writes if w_["what"] == "menu ptr")) + bytes.fromhex(next(w_["new"] for w_ in writes if w_["what"] == "menu count")), 0):
            die("look pages: view 1 (Picture Mode menu list) not carried over")
        vt = bytes(vt)
        krec = bytearray(stock[off(kptr):off(kptr) + 24 * kn]); overlay(krec, kptr); krec = bytes(krec)
        kids = [struct.unpack_from("<I", krec, 24 * k)[0] for k in range(kn)]
        det = [struct.unpack_from("<6I", stock, off(0x7e553ed4) + 24 * k) for k in range(21)]
        arg_of = {r[1]: r[4] for r in det if r[0] == 1 and r[3] == 0xe}
        titles, descs, recs, subs_v = b"", [], b"", b""
        for i, l in enumerate(LOOKS):
            bb = LP["bases"][str(l["base"])]
            vid, rid = LP["view_id0"] + l["slot"] - 1, LP["rec_id0"] + l["slot"] - 1
            if vid in vids or rid in kids or vid > 0xffff: die("look pages: id clash for slot %d" % l["slot"])
            bd = bytearray(vt[20 * vids.index(bb["view"]):20 * vids.index(bb["view"]) + 20])
            if LP.get("look_rows"): struct.pack_into("<II", bd, 4, *LP["look_rows"][str(bb["view"])])   # (v39b) more rows than the base's page
            tv = struct.unpack_from("<I", bd, 12)[0]
            t_type, t_id, rend = struct.unpack_from("<HHI", stock, off(tv))
            if t_type != 4: die("look pages: base title is not a string")
            titles += struct.pack("<HHI", 4, l["name_id"], rend)
            struct.pack_into("<I", bd, 0, vid); descs.append(bd)
            k = kids.index(arg_of[l["base"]])
            rr = bytearray(krec[24 * k:24 * k + 24])
            if struct.unpack_from("<I", rr, 8)[0] != bb["ctrl"] or struct.unpack_from("<I", rr, 16)[0] != bb["view"]:
                die("look pages: base record for %d differs" % l["base"])
            struct.pack_into("<I", rr, 0, rid); struct.pack_into("<I", rr, 16, vid); recs += bytes(rr)
        for sp in LP.get("sub_pages", []):      # (v40a) page behind the row "Tone & Tint": own rows, title text, controller page (caves file)
            if sp["view"] in vids or sp["rec"] in kids or any(sp["rec"] == LP["rec_id0"] + l["slot"] - 1 or sp["view"] == LP["view_id0"] + l["slot"] - 1 for l in LOOKS):
                die("look pages: sub page id clash")
            foot = struct.unpack_from("<I", vt, 20 * vids.index(sp["like"]) + 16)[0]
            subs_v += struct.pack("<5I", sp["view"], sp["rows"], sp["n"], sp["title"], foot)
            recs += struct.pack("<6I", sp["rec"], *sp["raw"]) if sp.get("raw") else struct.pack("<6I", sp["rec"], 0x16, sp["ctrl"], 0x2f, sp["view"], 0)   # raw (v43a): a screen that is not a list page
        NS = len(subs_v) // 20
        if NV + NL + NS > 127: die("look pages: view table size")
        ta = lalloc(titles, "look page titles (%d)" % NL)
        for i, bd in enumerate(descs): struct.pack_into("<I", bd, 12, ta + 8 * i)
        vta = lalloc(vt + b"".join(descs) + subs_v, "view descriptors (%d -> %d)" % (NV, NV + NL + NS))
        set_u32(V_TBL, vta, VT0, "view descriptor search table"); set_imm8(V_CNT, NV + NL + NS, NV, "view descriptor count")
        ka = lalloc(krec + recs, "kind-0xE records (%d -> %d)" % (kn, kn + NL + NS))
        set_u32(TOT1 + 4, ka, kptr, "kind-0xE records ptr"); set_u32(TOT1 + 8, kn + NL + NS, kn, "kind-0xE records count")
        dw = [w_ for w_ in writes if w_["what"].startswith("list detail page ")]
        if len(dw) != 1: die("look pages: detail page list")
        rows = bytearray(bytes.fromhex(dw[0]["new"]))
        lv = {l["value"]: LP["rec_id0"] + l["slot"] - 1 for l in LOOKS}
        nfix = 0
        for k in range(len(rows) // 24):
            r = struct.unpack_from("<6I", rows, 24 * k)
            if r[1] in lv:
                if r[0] != 1 or r[3] != 0xe: die("look pages: detail row")
                struct.pack_into("<I", rows, 24 * k + 16, lv[r[1]]); nfix += 1
        if nfix != NL: die("look pages: %d detail rows for %d looks" % (nfix, NL))
        dw[0]["new"] = rows.hex(); dw[0]["what"] += "; looks -> own pages (step 14)"
    # 15. (v38c, optional, doc 125) looks in RAW Data Edit, Custom1 / Custom2 (items 505 / 506). Value map rows {mode word, second
    #     member (item 507 / 508)}: stock 0 / 1, looks sel_base + slot, read by block RDLK (tools/gen_caves_v38c.py). Rows of 16
    #     instead of 64 bytes (only 8 are used), so one shared table fits in 505's own space; 506's space then takes the three on-screen
    #     lists (small icons, large icons, names), which stock holds twice with equal contents. The order is that of the Picture Mode list.
    if raw_edit_looks:
        D5, D6, SB = 0x7dcabaf4, 0x7dcabb08, raw_edit_looks["sel_base"]
        T5, T6 = u32(D5 + 4), u32(D6 + 4)
        AREA = 64 * nA
        if (u32(D5), u32(D6), T6 - T5, u32(D5 + 12), u32(D6 + 12)) != (0x8001f9, 0x8001fa, AREA, X, X): die("RAW edit: descriptors")
        if stock[off(T5):off(T5) + AREA] != stock[off(T6):off(T6) + AREA]: die("RAW edit: the two maps differ")
        for d in (D5, D6):
            if list(struct.unpack_from("<%dI" % nA, stock, off(u32(d + 8)))) != order_stock: die("RAW edit: order differs")
        if stock[off(0x7dc5f368):off(0x7dc5f368) + 8] != struct.pack("<4H", 505, 505, 507, 2000) or \
           stock[off(0x7dc5f38a):off(0x7dc5f38a) + 8] != struct.pack("<4H", 506, 506, 508, 2000): die("RAW edit: settings groups")
        rows5 = {v: struct.unpack_from("<16I", stock, off(T5) + 64 * k) for k, v in enumerate(order_stock)}
        if any(any(r[2:]) or r[1] > 1 for r in rows5.values()): die("RAW edit: stock rows")
        sl = {l["value"]: l for l in LOOKS}
        t = b"".join(struct.pack("<4I", *((rows5[sl[v]["base"]][0], SB + sl[v]["slot"]) if v in sl else rows5[v][:2]), 0, 0) for v in B2)
        if len(t) > AREA: die("RAW edit: map too long")
        put(off(T5), t, "RAW edit map 505 / 506 (%d -> %d rows of 16)" % (nA, len(B2)))
        for d, tx in ((D5, T5), (D6, T6)):
            set_u32(d + 4, T5, tx, "RAW edit map ptr"); set_u32(d + 8, vaB, u32(d + 8), "RAW edit order ptr")
            set_u32(d + 12, (16 << 16) | len(t), X, "RAW edit map size")
        at = T6
        for nm, src, twin, na, sites in (
                ("RAW small icons", 0x7e68d1e4, 0x7e68dcec, (4, "u32U"), ((0x7e68d518, 0, 8), (0x7e68d5a8, 0, 8), (0x7e68e088, 1, 8), (0x7e68e13c, 1, 8))),
                ("RAW large icons", 0x7e68d2a4, 0x7e68ddac, (4, "u32S"), ((0x7e68d51c, 0, 4), (0x7e68d5ac, 0, 4), (0x7e68e08c, 1, 4), (0x7e68e140, 1, 4))),
                ("RAW names", 0x7e68d600, 0x7e68d600, (4, "u32"), ((0x7e68dfe0, 0, 4), (0x7e68e028, 0, 4)))):
            if stock[off(src):off(src) + 192] != stock[off(twin):off(twin) + 192]: die("RAW edit: list copies differ")
            _, cnt = extend_list(nm, src, 8, 24, 5, name_at=na, ordered=True, at=at)
            for site, tw, cd in sites:
                set_u32(site, at, twin if tw else src, nm + " ptr")
                if cd == 4: set_u32(site + 4, cnt, 24, nm + " count")      # small and large icons share one count
            at += 8 * cnt
        if at > T6 + AREA: die("RAW edit: lists too long")
    # 16. (v42f, optional, doc 139) tip on the Picture Mode strip (Super Control Panel, Live Control): list {value, type 4 | text id, renderer} of record 25,
    #     stock one row (27 Partial Color). A row for every colour look, in the place the caves file names.
    if wheel_tip:
        if (u32(0x7e62e6bc), u32(0x7e62e6d8), u32(0x7e62e6dc), u32(0x7e62c990)) != (25, 0x7e62c990, 1, 27): die("strip tip: stock list")
        row = stock[off(0x7e62c990):off(0x7e62c990) + 12]
        if struct.unpack_from("<H", row, 4)[0] != 4: die("strip tip: stock row is not a text")
        tl = [l for l in LOOKS if l["base"] != 3]                # 3 = Monotone: no colour wheel
        data = row + b"".join(struct.pack("<IHH", l["value"], 4, wheel_tip["string"]) + row[8:] for l in tl); o = wheel_tip["file"]
        if o + len(data) > wheel_tip["end"]: die("strip tip: too long")
        if stock[o:o + len(data)] != b"\xff" * len(data): die("strip tip: place not blank")
        put(o, data, "strip tip list (1 -> %d rows)" % (1 + len(tl)))
        set_u32(0x7e62e6d8, B + o, 0x7e62c990, "strip tip ptr"); set_u32(0x7e62e6dc, 1 + len(tl), 1, "strip tip count")
    spans = sorted((w_["off"], w_["off"] + len(w_["new"]) // 2, w_["what"]) for w_ in writes)
    for (a1, e1, n1), (a2, e2, n2) in zip(spans, spans[1:]):
        if a2 < e1: die("overlap %s / %s" % (n1, n2))
    names = {str(l["slot"]): {"string_id": l["name_id"]} for l in LOOKS}
    icons = icon_writes(p1_stock, {l["icon"] for l in LOOKS}, silent)
    if panel:                                          # table entries that the icons turned to a neighbour, and the tray now uses
        pw = panel_writes(p1_stock, panel); again = {x["off"] for x in pw if "table entry" in x["what"]}
        if len([x for x in icons if x["off"] in again and "table entry" in x["what"]]) != len(again): die("tray: table entries")
        icons = [x for x in icons if x["off"] not in again] + pw; spans = sorted((x["off"], x["off"] + len(x["new"]) // 2) for x in icons)
        if any(b[0] < a[1] for a, b in zip(spans, spans[1:])): die("picture writes overlap")
    return dict(writes=writes, names=names, icons=icons, cave_used=[CAVE0, st["cur"]], order_values=ORDER,
                looks=LOOKS)


def _string_tables(p1):
    import gui_texts
    return {lang: gui_texts.texts(p1, lang) for lang in range(1, 35)}


NAME_MAX = 20                                  # characters of a look's name, the same in every slot


def name_writes(p1, looks):
    """[(P1 file offset, old bytes, new bytes, what)]: the name of every look, in all 34 languages.

    A name takes the place of a text the camera never shows (NAME_DONOR). Some of these texts are shorter than a
    long name (16 characters). Such a name goes into the unused rest of the others, and the pointer to its text is turned to it. If the rests are too
    small, all names of that language are set anew, one behind the other; the texts of empty slots are used only if that is not enough. Together the 18 texts hold at least 23 names of NAME_MAX
    characters in every language (stock 1.1), so there is always room. A language in which every name fits in its own place has no
    pointer changed."""
    import gui_texts
    p1, out = bytes(p1), []
    for lang in range(1, gui_texts.LANGUAGES + 1):
        table, texts = gui_texts.text_table(p1, lang), gui_texts.texts(p1, lang)
        site = {s: (texts[d][0], len(texts[d][1].encode("utf-16-le")) + 2) for s, d in NAME_DONOR.items()}      # start, length with the zero
        blob = {l["slot"]: l["name"].encode("utf-16-le") + b"\0\0" for l in looks}
        what = lambda l: "name %r slot %d lang %d" % (l["name"], l["slot"], lang)
        long = [s for s in blob if len(blob[s]) > site[s][1]]
        if not long:
            out += [(site[l["slot"]][0], p1[site[l["slot"]][0]:sum(site[l["slot"]])], blob[l["slot"]].ljust(site[l["slot"]][1], b"\0"), what(l)) for l in looks]
            continue
        keep = {s: site[s][0] for s in blob if s not in long}
        for slots, fixed in ((blob, keep), (blob, {}), (site, keep), (site, {})):
            areas = []                                                       # the places of these slots' texts, neighbours joined
            for a, n in sorted(site[s] for s in slots):
                if areas and areas[-1][1] == a: areas[-1][1] = a + n
                else: areas.append([a, a + n])
            place = _pack(areas, blob, fixed)
            if place: break
        else: die("no room for the names in language %d" % lang)
        for a, e in areas:
            new = bytearray(e - a)
            for s, at in place.items():
                if a <= at < e: new[at - a:at - a + len(blob[s])] = blob[s]
            out.append((a, p1[a:e], bytes(new), "names lang %d" % lang))
        for l in looks:
            s = l["slot"]; pointer, old = table[NAME_DONOR[s]]
            if place[s] != old: out.append((pointer, p1[pointer:pointer + 4], struct.pack("<I", struct.unpack_from("<I", p1, pointer)[0] + place[s] - old), what(l) + ": pointer"))
    return out


def _pack(areas, blob, fixed):
    """{slot: place} for every text in blob; those in fixed stay where they are. None: no room"""
    place, taken = dict(fixed), sorted((at, at + len(blob[s])) for s, at in fixed.items())
    for s in sorted((s for s in blob if s not in fixed), key=lambda s: (-len(blob[s]), s)):
        for a, e in areas:
            for a1, e1 in [t for t in taken if a <= t[0] < e] + [(e, e)]:
                if a1 - a >= len(blob[s]): break
                a = e1
            else: continue
            place[s] = a; taken = sorted(taken + [(a, a + len(blob[s]))]); break
        else: return None
    return place


IMG_HEAD = struct.Struct("<6HIII")        # type, width, height, bits, flags, 0, stored size, data address, colour key

def _arena_off(va):
    return next((va - start + off for start, off, length in IMG_ARENAS if 0 <= va - start < length), None)


def _img_header(p1, iid):
    """Picture iid: where its head and data lie in P1 (hf, df), the head's fixed part (look) and the stored size."""
    where = _arena_off(int.from_bytes(p1[IMG_TABLE + 4 * iid:][:4], "little"))
    if where is None: die("picture %d is not in the picture memory" % iid)
    *look, _, size, data_at, key = IMG_HEAD.unpack_from(p1, where)
    return {"hf": where, "df": _arena_off(data_at), "look": (*look, key), "size": size}


def _arena_va(f):
    for b_, f_, ln in IMG_ARENAS:
        if f_ <= f < f_ + ln: return b_ + f - f_
    die("offset not in an arena")


def icon_writes(p1, kinds, silent=False):
    import icons_epl8 as IC
    import picture_stream as PS
    p1 = bytes(p1)
    def none_check(iid):
        h = _img_header(p1, iid)
        if h["look"] != (14, 44, 32, 8, 0, 0) or h["size"] != 545: die("icon donor %d header" % iid)
        if hashlib.sha256(p1[h["df"]:h["df"] + 545]).hexdigest() != NONE_SHA: die("icon donor %d is not the NONE placeholder" % iid)
        return h
    icons = []
    for kind, (u, s_) in ICON_DONOR.items():          # always both kinds: the small icons are cheap and keep builds comparable
        for stt, iid in (("U", u), ("S", s_)):
            h = none_check(iid)
            px = IC.design(stt, kind == "mono")
            data, used = PS.pack(px, IC.W, IC.H, h["size"])
            if PS.unpack(data) != (px, IC.W, IC.H): die("icon %d does not decode to the design" % iid)
            icons.append({"id": iid, "kind": kind, "state": stt, "off": h["df"], "old": p1[h["df"]:h["df"] + h["size"]].hex(), "new": data.hex(), "stream": used})
    safe_hdr = struct.unpack_from("<I", p1, IMG_TABLE + 4 * ICON_DONOR["colour"][0])[0]
    for (kind, ab), run in BIG_RUNS.items():
        hs = [none_check(i) for i in run]
        for h0, h1 in zip(hs, hs[1:]):
            if h0["hf"] != h0["df"] + 548 or h1["df"] != h0["hf"] + 24: die("run %s not contiguous" % (run,))
        start, end = hs[0]["df"], hs[-1]["df"] + 545; cap = end - start
        w_, h_ = BIG_SIZE[ab]; stt = "U" if ab == "A" else "S"
        px = IC.design_sized(stt, kind == "mono", w_, h_)
        data, used = PS.pack(px, w_, h_, cap)
        if PS.unpack(data) != (px, w_, h_): die("big icon %s %s does not decode" % (kind, ab))
        last = hs[-1]
        icons.append({"id": run[-1], "kind": kind, "state": stt, "off": start, "old": p1[start:end].hex(), "new": data.hex(), "stream": used,
                      "what": "%dx%d data over NONE %d-%d" % (w_, h_, run[0], run[-1])})
        oldh = p1[last["hf"]:last["hf"] + 24]
        newh = struct.pack("<6HIII", 14, w_, h_, 8, 0, 0, cap, _arena_va(start), 0)
        icons.append({"id": run[-1], "kind": kind, "state": stt, "off": last["hf"], "old": oldh.hex(), "new": newh.hex(), "stream": 0,
                      "what": "header %d -> %dx%d, %d B" % (run[-1], w_, h_, cap)})
        for i in run[:-1]:
            o_ = IMG_TABLE + 4 * i
            icons.append({"id": i, "kind": kind, "state": stt, "off": o_, "old": p1[o_:o_ + 4].hex(), "new": struct.pack("<I", safe_hdr).hex(),
                          "stream": 0, "what": "table entry %d -> header of %d (its own header is now icon data)" % (i, ICON_DONOR["colour"][0])})
    for (name, stt), (run, w_, h_) in SILENT_RUNS.items() if silent else ():
        hs = [none_check(i) for i in run]; last = hs[-1]
        for h0, h1 in zip(hs, hs[1:]):
            if h0["hf"] != h0["df"] + 548 or h1["df"] != h0["hf"] + 24: die("run %s not contiguous" % (run,))
        start, end = hs[0]["df"], last["df"] + 545; px = IC.silent(stt, w_, h_)
        data, used = PS.pack(px, w_, h_, end - start)
        if PS.unpack(data) != (px, w_, h_): die("picture Silent (%s) does not decode" % name)
        put = lambda i, off, new, stream, what: icons.append({"id": i, "kind": "silent", "state": stt, "off": off, "old": p1[off:off + len(new)].hex(), "new": bytes(new).hex(), "stream": stream, "what": what})
        put(run[-1], start, data, used, "%dx%d data over NONE %d-%d" % (w_, h_, run[0], run[-1]))
        if (w_, h_) != (44, 32):
            put(run[-1], last["hf"], struct.pack("<6HIII", 14, w_, h_, 8, 0, 0, end - start, _arena_va(start), 0), 0, "header %d -> %dx%d" % (run[-1], w_, h_))
            for i in run[:-1]: put(i, IMG_TABLE + 4 * i, struct.pack("<I", safe_hdr), 0, "table entry %d -> header of %d" % (i, ICON_DONOR["colour"][0]))
    spans = sorted((a_["off"], a_["off"] + len(a_["new"]) // 2) for a_ in icons)
    for (s1, e1), (s2, e2) in zip(spans, spans[1:]):
        if s2 < e1: die("icon P1 writes overlap")
    return icons


def panel_writes(p1, panel):
    """Pictures of the Super Control Panel (v0.2.04): names of our cells in pictures that nothing shows any more, and the background made from the camera's own."""
    import icons_epl8 as IC
    import picture_stream as PS
    p1 = bytes(p1); out = []
    def stock(p):
        h = _img_header(p1, p["picture"]); old = p1[h["df"]:h["df"] + h["size"]]
        if hashlib.sha256(old).hexdigest() != p["stock_sha256"]: die("picture %d is not the camera's own" % p["picture"])
        return h, old
    def put(p, off, old, new, stream, what): out.append({"id": p["picture"], "kind": "panel", "state": "-", "off": off, "old": old.hex(), "new": bytes(new).hex(), "stream": stream, "what": what})
    size = IMG_HEAD.size
    for p in panel["names"]:
        h, old = stock(p); room = min(h["size"], 1255); w, h_ = (32, 32) if p["text"].startswith("wheel") else (IC.LABEL_W, IC.LABEL_H)
        px = IC.panel_wheel(p["text"] != "wheel") if p["text"].startswith("wheel") else IC.panel_swap(p["text"] != "swap") if p["text"].startswith("swap") else IC.panel_label(p["text"]); data, used = PS.pack(px, w, h_, room)
        if PS.unpack(data) != (px, w, h_): die("picture %s does not decode" % p["text"])
        put(p, h["df"], old[:room], data, used, "control panel: %s" % p["text"])
        head = bytearray(p1[h["hf"]:h["hf"] + size]); f = list(IMG_HEAD.unpack(head)); f[1], f[2], f[6] = w, h_, room
        if (h["look"][1], h["look"][2], h["size"]) != (w, h_, room): put(p, h["hf"], bytes(head), IMG_HEAD.pack(*f), 0, "control panel: header of %s" % p["text"])
    # the tray of Channel Swap: a picture goes into its own slot, or behind the wheel in the old frame picture, with a header of its own in front
    t = panel["tray"]; hold = _img_header(p1, t["holder"]); at_, end = hold["df"] + t["from"], hold["df"] + hold["size"]
    d = t["dot"]; w, h_ = d["size"][:2]; todo = [(p, *IC.tray_name(p["text"], p["chosen"]), None) for p in t["pictures"]]; todo.append((dict(d, text="dot", own=True, chosen=0), IC.panel_dot((0, d["top"], w, h_)), w, h_, None))
    for p, px, w, h_, _ in todo:
        h, old = stock(p); need = PS.needs(px, w)
        if p["own"]: room = h["size"]; start, head_at = h["df"], h["hf"]
        else:
            room = need; head_at = at_; start = at_ + size; at_ = start + need + (-need % 4)
            if start + need > end: die("control panel: no room for picture %s" % p["text"])
        data, used = PS.pack(px, w, h_, room)
        if PS.unpack(data) != (px, w, h_): die("picture %s does not decode" % p["text"])
        put(p, start, p1[start:start + room], data, used, "tray: %s%s" % (p["text"], ", chosen" if p["chosen"] else ""))
        new = IMG_HEAD.pack(14, w, h_, 8, 0, 0, room, _arena_va(start), 0); put(p, head_at, p1[head_at:head_at + size], new, 0, "tray: header of %s" % p["text"])
        if not p["own"]:
            o = IMG_TABLE + 4 * p["picture"]
            if h["look"] != (14, 44, 32, 8, 0, 0): die("picture %d is not a placeholder" % p["picture"])
            put(p, o, p1[o:o + 4], struct.pack("<I", _arena_va(head_at)), 0, "tray: table entry of %s" % p["text"])
    p = panel["background"]; h, old = stock(p); px, bw, bh = PS.unpack(old); new = IC.panel_background(px, bw, bh); data, used = PS.pack(new, bw, bh, h["size"])
    if PS.unpack(data) != (new, bw, bh): die("background of the control panel does not decode")
    put(p, h["df"], old, data, used, "control panel: background")
    return out
