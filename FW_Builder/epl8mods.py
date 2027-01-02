#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
# Copyright (C) 2026 ClockworkIdiot
"""epl8mods.py - local look patcher for the Olympus PEN E-PL8, firmware v1.1 ONLY.

Usage: python epl8mods.py "Olympus E-PL8 v1.1.BIN" OUTDIR [--looks lookset.json]

- Reads YOUR OWN stock E-PL8 v1.1 firmware file; never modifies it; writes a new file.
- Refuses any other file: whole-file SHA-256, model id, container checksums and every byte it will change are checked.
- Adds the looks of a look set as their own Picture Mode entries (default: the 15 own looks of patch/looks_default.json), each shown with the name from the look set
  (written into spare E-PL8 texts: AVCHD / lever help and panorama print sizes; external-EVF texts are left alone),
  and a shared icon: one for colour looks, one for B&W looks (in unused "NONE" placeholder images).
- Prints a change report. Recomputes and re-verifies the container checksums before writing.

UNOFFICIAL. Flashing modified firmware can permanently brick a camera; recovery on the E-PL8 is unverified.
Licences: own code GPL-3.0-only; the default look set is the project's own, CC BY-NC-SA 4.0. See NOTICE.
"""
import argparse, hashlib, json, math, os, re, struct, sys

HERE = os.path.dirname(os.path.abspath(__file__))
LIB = os.path.join(HERE, "lib")
# v27: a second code/data region: the boot-loaded head run 0x7d9ab340..0x7d9b0000 (doc 68: blank in stock, no references)
EXTRA_REGIONS = [(0x3a320, 0x3efe0), (0xe6ff0, 0xeefe0)]   # 2nd: VA 0x7da58010..0x7da60000, boot-loaded, unreferenced (doc 68)

RELEASED = {"d27cf9da189e5d2fe25df524bf22e1025e049dfb1025646179b11b6b02f58d52": "v0.1",
            "7578d7634aa557dae5a1c25120dd2bb97b353c5132ec193caccb7e03cae713db": "v0.2.03h",
            "de4aeffda52ded850a2829ba0473a390f67e2aeb47e21af5ecd72a4d032def02": "v0.2.04c",
            "324f313b91f1aa63eee500ac07706336f98df63581130afc8dcc9d22058d4643": "v0.2.05c",
            "c67b159dbe01dbb3621c80d4c1651ffd90d2840b4763b07922c4de98505931f8": "v0.2.06b",
            "7ae011f98b2e02b710a36c7ddd91860a243fb8b04d7a195e0da6128ab0b79cf5": "v0.2.07c",
            "46929e3ba32f57927c072ed868ba853c34e219c0325544046d401d5562725303": "v0.2.08a",
            "9816a0297af36bd19b41f375e36f7ea35daacf97ea81a83d7d6f6f6adc0d2c36": "v0.2.09a",
            "147449cf1a8f7d5c59ca4d0cfee8e3cb141689af0cb18a3ee6b6e03c778c7951": "v0.2.10d",
            "46b0fb7eabaa4cb2d4dc2e601b31bb84e6d2f9eb807d10e0da4fdf36b9db6c6f": "v0.2"}   # SHA-256 of the released, camera-tested builds

def die(m): sys.exit("REFUSED: " + m)

sys.path.insert(0, LIB)
import firmware_file as FF   # noqa: E402
import matrix_range   # noqa: E402
import stock_parts   # noqa: E402

def split(data):
    """The partitions of a firmware file: [head, plain data] each."""
    try: return FF.read(data)
    except FF.FirmwareFileError as e: die(str(e))

join = FF.write

def bw_look(contrast=5.5, weights=(77, 150, 29)):
    """High-contrast B&W: equal matrix rows (luma weights, sum 256) + logistic S tone curve."""
    g = contrast
    s = lambda v: 1 / (1 + math.exp(-v))
    lo, hi = s(-g/2), s(g/2)
    t2 = [round(1023 * (s(g * (i/255 - 0.5)) - lo) / (hi - lo)) for i in range(256)]
    return {"name": "BW high contrast (g=%.2f)" % g, "matrix": [list(weights)] * 3, "t3": "identity", "t2": t2}

def t3_bytes(spec):
    chans = [[min(128*k, 1023) for k in range(9)]] * 3 if spec == "identity" else spec
    out = bytearray()
    for ys in chans:
        if len(ys) != 9: die("t3 channel needs 9 knots")
        for k in range(8):
            slope = ys[k+1] - ys[k]
            out += struct.pack("<II", (128*k) | (slope << 12), ys[k])
    return bytes(out)

def validate(look):
    m = look["matrix"]
    if len(m) != 3 or any(len(r) != 3 for r in m): die("matrix must be 3x3")
    for r in m:
        if any(not -32768 <= v <= 32767 for v in r): die("matrix value out of s16")
        if sum(abs(v) for v in r) > 768: die("matrix row too large (sum|v| > 768)")
    if not matrix_range.fits([v for r in m for v in r]): die("look %r: its colours are too strong for the camera (colour matrix out of range). They would come out wrong" % look.get("name"))
    t2 = look["t2"]
    if len(t2) != 256 or any(not 0 <= v <= 1023 for v in t2) or any(t2[i] > t2[i+1] for i in range(255)):
        die("t2 must be 256 values 0..1023, non-decreasing")
    if look["t3"] != "identity" and look["t3"] is not None:
        for ys in look["t3"]:
            if any(not 0 <= v <= 1023 for v in ys) or any(ys[i] > ys[i+1] for i in range(8)): die("bad t3 knots")

# ---------------- main ----------------
def read_file(path, what):
    try:
        with open(path, "rb") as f: return f.read()
    except FileNotFoundError: die("%s not found: %s" % (what, path))
    except IsADirectoryError: die("%s: this is a folder, not a file: %s" % (what, path))
    except OSError as e: die("%s cannot be read%s: %s (%s)" % (what, ", it is a folder" if os.path.isdir(path) else "", path, e.strerror))


def read_json(path, what):
    try: v = json.loads(read_file(path, what).decode("utf-8"))
    except (ValueError, RecursionError) as e: die("%s is damaged (%s): %s" % (what, e, path))
    if not isinstance(v, dict): die("%s is damaged (no table inside): %s" % (what, path))
    return v


def check_look_set(ls):
    """Types and lengths of everything the builder reads from a look set, so that a damaged one gives a clear message."""
    whole = lambda v: isinstance(v, int) and not isinstance(v, bool)
    numbers = lambda v, n: isinstance(v, list) and len(v) == n and all(whole(x) for x in v)
    if not isinstance(ls.get("looks"), list) or not all(isinstance(l, dict) for l in ls["looks"]): die('look set: no list "looks"')
    for k, l in enumerate(ls["looks"], 1):
        bad = lambda m: die("look set, look %d (%r): %s" % (k, l.get("name"), m))
        if not isinstance(l.get("name"), str): bad("name missing or not a text")
        if not whole(l.get("slot")) or not 1 <= l["slot"] <= 18: bad("slot must be a number from 1 to 18")
        if not whole(l.get("base_mode_word")) or l["base_mode_word"] not in GUI_OF_RAW: bad("base_mode_word must be a number from 1 to 5")
        if not numbers(l.get("matrix"), 9): bad("matrix must be 9 whole numbers")
        if l.get("icon") and l["icon"] not in ("colour", "mono"): bad("icon must be colour or mono")
        t = l.get("toning_default", "none")
        if not isinstance(t, str) or t not in TONING: bad("toning_default must be one of " + ", ".join(TONING))
        if TONING[t] and l["base_mode_word"] != 5: bad("toning_default needs the Monotone base")
        if "t3" not in l: bad("t3 missing")
        if l["t3"] not in (None, "identity") and not (isinstance(l["t3"], list) and len(l["t3"]) == 3 and all(numbers(c, 9) for c in l["t3"])):
            bad("t3 must be three lists of 9 whole numbers")
        if l.get("t2"):
            if not numbers(l["t2"], 256): bad("t2 must be 256 whole numbers")
        else:
            st = l.get("t2_stock")
            if not (isinstance(st, dict) and isinstance(st.get("sha256"), str) and re.fullmatch("0x[0-9a-fA-F]{8}", str(st.get("epl8_va")))): bad("t2 missing")
    o = ls.get("order")
    if o is not None and not (isinstance(o, list) and all(whole(x) or isinstance(x, str) for x in o)): die("look set: order must be a list of slots and mode names")
    import epl8_plumbing as PL
    for k, x in enumerate(o or []):
        if isinstance(x, str) and x not in PL.STOCK_ITEMS: die("look set: order has an unknown name: %r" % x)
        if x in o[:k]: die("look set: order has %s twice" % (x if isinstance(x, str) else "slot %d" % x))


def same_file(a, b):
    try: return os.path.samefile(a, b)                       # also through links and with other upper / lower case
    except OSError: return False


def write_checked(files):
    """[(path, data)]: write every file under a temporary name, read it back, and only when all are right give them their names."""
    parts = []
    try:
        for path, blob in files:
            part = path + ".part"; parts.append(part)
            os.makedirs(os.path.dirname(path), exist_ok=True)
            if os.path.lexists(part): os.remove(part)                       # left by a run that was cut off (or a link: never write through it)
            with open(part, "wb") as f: f.write(blob); f.flush(); os.fsync(f.fileno())
            with open(part, "rb") as f:
                if f.read() != blob: die("%s was not written completely. Is the disk full?" % path)
        for path, _ in files: os.replace(path + ".part", path)
    except OSError as e:
        die("cannot write %s: %s" % (e.filename or files[len(parts) - 1][0], e.strerror))
    finally:
        for part in parts:
            try: os.remove(part)
            except OSError: pass


GUI_OF_RAW = {1: 0, 2: 1, 3: 2, 4: 5, 5: 3}                  # raw picture-mode word -> number in the menus
TONING = {"none": 0, "sepia": 1, "blue": 2, "purple": 3, "green": 4}      # Monochrome Color values (item 0x81)


def slot_tables(looks, sl):
    """Per-look settings stage S3 (tools/gen_caves_v36a.py): file offset -> bytes of the three per-slot tables."""
    ids, ton, base = [0] * 18, bytearray(18), bytearray(b"\xff" * 18)
    for l in looks:
        k = l["slot"] - 1
        what = json.dumps([l[x] if x in l else None for x in ("name", "base_mode_word", "matrix", "t3", "t2", "t2_stock")], sort_keys=True)
        ids[k] = struct.unpack("<H", hashlib.sha256(what.encode()).digest()[:2])[0] or 1      # 0 = empty slot
        t = l.get("toning_default", "none")
        if not isinstance(t, str) or t not in TONING: die("look %r: toning_default must be one of %s" % (l["name"], ", ".join(TONING)))
        if TONING[t] and l["base_mode_word"] != 5: die("look %r: toning_default needs the Monotone base" % l["name"])
        ton[k] = TONING[t]
        base[k] = {1: 0, 2: 1, 3: 2, 4: 4, 5: 3}[l["base_mode_word"]]
    return {sl["id_file_off"]: struct.pack("<18H", *ids), sl["toning_file_off"]: bytes(ton), sl["base_file_off"]: bytes(base)}


def name_tables(looks, ln):
    """Look name in EXIF (tools/gen_caves_v37b.py): file offset -> bytes of the 18 ImageDescription fields and base mode words."""
    fld, raw = [bytes(32)] * 18, bytearray(b"\xff" * 18)       # 0xff: empty slot, never matches a mode
    for l in looks:
        t = (ln["prefix"] + l["name"]).encode("ascii", "replace")
        if len(t) > 31: die("look %r: name too long for the EXIF field" % l["name"])
        fld[l["slot"] - 1] = t.ljust(31) + b"\0"
        raw[l["slot"] - 1] = l["base_mode_word"]
    return {ln["field_file_off"]: b"".join(fld), ln["raw_file_off"]: bytes(raw)}


def swap_table(looks, tg):
    """Channel Swap per look (tools/gen_caves_v39a.py): file offset -> one byte per slot, bit k-1 = swap k keeps the camera's matrix in range."""
    if LIB not in sys.path: sys.path.insert(0, LIB)
    import matrix_range
    ok = bytearray(18)
    names = ("R-G", "G-B", "R-B", "GBR", "BRG")
    for l in looks:
        if not l["t3"]: print("note: look %r has no T3 curves: Shadow / Highlight Tint have no effect on it" % l["name"])
        if l["base_mode_word"] == 5: continue                # Monotone: no Channel Swap row
        m, bad = l["matrix"], []
        for k, pm in enumerate(tg["swap_perm"]):
            q = [0] * 9
            for r in range(3):
                for i in range(3): q[3 * r + pm[i]] = m[3 * r + i]
            if matrix_range.fits(q): ok[l["slot"] - 1] |= 1 << k
            else: bad.append(names[k])
        if bad: print("note: look %r: Channel Swap %s not available (the colour matrix would overflow)" % (l["name"], ", ".join(bad)))
    return {tg["swap_ok_file_off"]: bytes(ok)}


def main():
    """The build. If it is refused, say so when a file of an earlier build is still in the output folder."""
    for stream in (sys.stdout, sys.stderr):                  # a path with letters that the output cannot show must not stop the build
        if hasattr(stream, "reconfigure"): stream.reconfigure(errors="replace")
    a = arguments()
    try: build(a)
    except SystemExit as e:
        old = os.path.join(a.out, "DCOLYMP", "E1269999.BIN")
        if e.code and os.path.isfile(old) and not same_file(old, a.stock):
            sys.exit("%s\nNote: %s is from an earlier build. This run did not change it." % (e.code, old))
        raise


def arguments():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("stock"); ap.add_argument("out")
    ap.add_argument("--looks", default=os.path.join(HERE, "patch", "looks_default.json"),
                    help="look set: looks by slot (1-18), each tied to a base picture-mode word (Vivid 1, Natural 2, Muted 3, Portrait 4, Monotone 5)")
    ap.add_argument("--caves", default=os.path.join(HERE, "patch", "caves_epl8.json"))
    ap.add_argument("--reset-looks-on-flash", choices=("yes", "no"), default="no",
                    help="builds with per-look settings: reset every look's settings (and Grain, Halation, Grain Type) once "
                         "after flashing (yes) or keep them (no, default). The build stamp comes from the caves and look-set "
                         "files, so re-flashing the identical build does not reset again. With yes: after flashing, select a "
                         "picture mode once in P / A / S / M to complete the reset.")
    return ap.parse_args()


def build(a):
    data = read_file(a.stock, "firmware file")
    cv = read_json(a.caves, "caves file"); ls = read_json(a.looks, "look set"); check_look_set(ls)
    if hashlib.sha256(data).hexdigest() != cv["stock_file_sha256"]:
        die("not the analysed E-PL8 v1.1 firmware file (SHA-256 mismatch)")
    card = "E%s9999.BIN" % ("%04X" % cv["model_id"])[:3]
    target, restore = (os.path.join(a.out, *sub, card) for sub in (("DCOLYMP",), ("RESTORE", "DCOLYMP")))
    if same_file(target, a.stock): die("the new file would replace your official firmware file. Use another output folder")
    if os.path.realpath(target) == os.path.realpath(restore): die("%s is a link to the output folder itself, so both files would be the same one. Remove the link or use another output folder" % os.path.join(a.out, "RESTORE"))
    d = os.path.abspath(a.out)
    while not os.path.lexists(d): d = os.path.dirname(d)
    if not os.path.isdir(d): die("the output place is a file, not a folder: %s" % d)
    parts = split(data)
    for hdr, _ in parts:
        if struct.unpack_from(">H", hdr, 2)[0] != cv["model_id"]: die("model id is not E-PL8")
    p0 = bytearray(parts[0][1])
    if hashlib.sha256(p0).hexdigest() != cv["stock_p0_sha256"]: die("P0 differs from analysed stock")
    try: cv = stock_parts.expand(cv, bytes(p0))              # the menu tables that had to move come from the user's own file
    except stock_parts.PartsError as e: die("caves file: %s" % e)
    L, base = cv["layout"], cv["base"]
    va = lambda off: base + off
    looks = ls["looks"]
    table_sel = cv.get("selection") == "plumbing"
    if len({l["slot"] for l in looks}) != len(looks) or any(not 1 <= l["slot"] <= 18 for l in looks): die("look slots must be unique, 1-18")
    if table_sel:   # own Picture Mode entries: up to 18 looks, several may share a base mode
        if not 1 <= len(looks) <= 18: die("1 to 18 looks")
    else:
        if not 1 <= len(looks) <= 2: die("this build supports 1 or 2 looks")
        if len({l["base_mode_word"] for l in looks}) != len(looks): die("two looks on the same picture mode")
    writes = []
    for k, b in cv["blocks"].items():
        hb = bytes.fromhex(b["hex"])
        mc = cv.get("mode_checks")
        if mc and b["file_off"] <= mc["map_file_off"] < b["file_off"] + len(hb):
            so = mc["map_file_off"] - b["file_off"]; used = {l["slot"]: GUI_OF_RAW[l["base_mode_word"]] for l in looks}
            if hb[so:so + 18] != bytes(18): die("base mode table not blank")
            hb = hb[:so] + bytes(used.get(s_, 5) for s_ in range(1, 19)) + hb[so + 18:]
        fr = cv.get("per_look", {}).get("flash_reset")
        if fr and b["file_off"] <= fr["stamp_file_off"] < b["file_off"] + len(hb):
            so = fr["stamp_file_off"] - b["file_off"]
            if hb[so:so + 4] != bytes(4): die("flash-reset stamp slot not blank")
            stamp = 0
            if a.reset_looks_on_flash == "yes":
                h = hashlib.sha256(open(a.caves, "rb").read() + b"\0" + open(a.looks, "rb").read()).digest()
                stamp = struct.unpack("<I", h[:4])[0] or 1
            hb = hb[:so] + struct.pack("<I", stamp) + hb[so + 4:]
            print("reset looks after flashing: %s (stamp %08x)" % (a.reset_looks_on_flash, stamp))
            if stamp:
                print("IMPORTANT: after flashing, switch on, set the mode dial to P / A / S / M and select a picture mode once "
                      "(any mode, e.g. the one already in use). That completes the reset of every look's settings. If the camera "
                      "is first switched on in another dial position, the reset is completed the first time you do this in P / A / S / M.")
        sl = cv.get("per_look", {}).get("slot_tables")
        if sl and b["file_off"] <= sl["id_file_off"] < b["file_off"] + len(hb):
            for off_, tab in slot_tables(looks, sl).items():
                so = off_ - b["file_off"]
                if hb[so:so + len(tab)] != bytes(len(tab)): die("look slot table not blank")
                hb = hb[:so] + tab + hb[so + len(tab):]
        ln = cv.get("look_name")
        if ln and b["file_off"] <= ln["field_file_off"] < b["file_off"] + len(hb):
            for off_, tab in name_tables(looks, ln).items():
                so = off_ - b["file_off"]
                if hb[so:so + len(tab)] != bytes(len(tab)): die("look name table not blank")
                hb = hb[:so] + tab + hb[so + len(tab):]
        tg = cv.get("tone_group")
        if tg and b["file_off"] <= tg["swap_ok_file_off"] < b["file_off"] + len(hb):
            for off_, tab in swap_table(looks, tg).items():
                so = off_ - b["file_off"]
                if hb[so:so + len(tab)] != bytes(len(tab)): die("Channel Swap table not blank")
                hb = hb[:so] + tab + hb[so + len(tab):]
        writes.append((b["file_off"], hb, "code " + k))
    # v3: looks are chosen through the camera's own picture-mode table (service 111, tblA rows {raw, members, selector}):
    # the stock row of each look's base mode gets selector = slot; block ENG reads it back
    # through setting 40249 and compares setting 38017 with the mode word.
    T = cv["tblA"]; tbl_off = T["va"] - base
    plumbing = None
    if cv.get("selection") == "plumbing":
        if cv.get("plumbing") == "runtime":     # v12: Picture Mode entries computed from the look set (any slots, bases, order)
            sys.path.insert(0, LIB)
            import epl8_plumbing as PL
            try:
                plumbing = PL.build(parts[0][1], parts[1][1], looks, ls.get("order"), scp_mono_fix=bool(cv.get("scp_mono_fix")),
                                    scp_caption_fix=bool(cv.get("scp_caption_fix")),
                                    wb_caption_fix=bool(cv.get("wb_caption_fix")),
                                    myset_slot_fix=bool(cv.get("myset_slot_fix")), look_pages=cv.get("look_pages"),
                                    raw_edit_looks=cv.get("raw_edit_looks"), wheel_tip=(cv.get("wheel") or {}).get("tip"), mode_checks=cv.get("mode_checks"), silent=bool(cv.get("silent")), panel=cv.get("panel"),
                                    reserved=[(b["file_off"], b["file_off"] + len(bytes.fromhex(b["hex"]))) for b in cv["blocks"].values()])
            except PL.PlumbError as e:
                die("Picture Mode entries: %s" % e)
        else:
            plumbing = json.load(open(os.path.join(os.path.dirname(a.caves), cv["plumbing_file"])))
        if sorted(l["slot"] for l in plumbing["looks"]) != sorted(l["slot"] for l in looks):
            die("look set does not match the Picture Mode entries in the plumbing file")
        pb = {l["slot"]: l["base"] for l in plumbing["looks"]}
        for l in looks:
            if GUI_OF_RAW.get(l["base_mode_word"]) != pb[l["slot"]]:
                die("look %r: base mode differs from its Picture Mode entry in the plumbing file" % l["name"])
    rows = [struct.unpack_from("<3I", p0, tbl_off + T["stride"] * k) for k in range(T["rows"])]
    tbl_writes = []
    for l in ([] if plumbing else looks):
        cand = [k for k, r in enumerate(rows) if r[0] == l["base_mode_word"]]
        if len(cand) != 1: die("base mode %d: %d stock rows" % (l["base_mode_word"], len(cand)))
        k = cand[0]
        if rows[k][2] != 0: die("stock selector of row %d is not 0" % k)
        tbl_writes.append((tbl_off + T["stride"] * k + 8, struct.pack("<I", l["slot"]),
                           "tblA row %d (raw %d) selector -> slot %d" % (k, rows[k][0], l["slot"])))
    rows_, cur = [0] * 36, L["DATA"]                         # per slot {T3, T2}; 0, 0 = no look: the base mode stays as it is
    for l in looks:
        s = l["slot"]
        validate({"name": l["name"], "matrix": [l["matrix"][0:3], l["matrix"][3:6], l["matrix"][6:9]],
                  "t2": l.get("t2") or list(range(0, 1024, 4)), "t3": l["t3"]})
        writes.append((L["MATS"] + 18 * (s - 1), struct.pack("<9h", *l["matrix"]), "matrix slot %d (%s)" % (s, l["name"])))
        t3va = 0
        if l["t3"]:
            writes.append((cur, t3_bytes(l["t3"]), "T3 slot %d" % s)); t3va = va(cur); cur += 0x100
        if l.get("t2"):
            writes.append((cur, struct.pack("<256H", *l["t2"]), "T2 slot %d" % s)); t2va = va(cur); cur += 0x200
        else:
            st = l["t2_stock"]; o = int(st["epl8_va"], 16) - base
            if hashlib.sha256(p0[o:o + 512]).hexdigest() != st["sha256"]: die("stock T2 for %s not found" % l["name"])
            t2va = int(st["epl8_va"], 16)
        rows_[2 * s - 2:2 * s] = t3va, t2va
    writes.append((L["ROWS"], struct.pack("<36I", *rows_), "look table"))
    for off, nb, what in writes:
        if p0[off:off+len(nb)] != b"\xff" * len(nb): die("region for %s not blank at 0x%x" % (what, off))
        if not (L["CODE"] <= off and off + len(nb) <= L["END"]) and not any(r0 <= off and off + len(nb) <= r1 for r0, r1 in EXTRA_REGIONS):
            die("%s outside cave region" % what)
    for off, nb, what in tbl_writes:
        if p0[off:off+4] != bytes(4): die("unexpected stock bytes for %s" % what)
    writes += tbl_writes
    if plumbing:
        for x in plumbing["writes"]:
            o = x["off"]; old = bytes.fromhex(x["old"]); new = bytes.fromhex(x["new"])
            if p0[o:o + len(old)] != old: die("unexpected stock bytes for %s" % x["what"])
            writes.append((o, new, "PM: " + x["what"][:56]))
    # v7: look names (P1 strings, in place, all 34 languages)
    p1 = bytearray(parts[1][1]); name_writes = []
    if plumbing and "names" in plumbing:
        import epl8_plumbing as PL
        for l in looks:
            nm = l["name"]
            if not nm or nm != nm.strip() or any(not 0x20 <= ord(c) < 0x7f or c == "@" for c in nm):
                die("name %r: printable ASCII only, no '@', no leading/trailing spaces" % nm)
            if len(nm) > PL.NAME_MAX: die("name %r is longer than %d characters (slot %d)" % (nm, PL.NAME_MAX, l["slot"]))
        for o, old, new, what in PL.name_writes(parts[1][1], looks):
            if p1[o:o + len(old)] != old: die("unexpected stock text for %s" % what)
            name_writes.append((o, new, what))
    # v8: shared look icons (colour / B&W) in E-PL8 "NONE" placeholder images (data bytes only)
    if plumbing and "icons" in plumbing:
        for ic in plumbing["icons"]:
            o = ic["off"]; old = bytes.fromhex(ic["old"]); new = bytes.fromhex(ic["new"])
            if len(old) != len(new) or p1[o:o + len(old)] != old: die("unexpected stock image data for icon %d" % ic["id"])
            name_writes.append((o, new, "icon %s %s image %d %s" % (ic["kind"], ic["state"], ic["id"], ic.get("what", ""))))
    # v26: extra P1 strings from the caves file (e.g. a row label), written in place like the look names
    if cv.get("extra_strings"):
        sys.path.insert(0, LIB)
        import epl8_plumbing as EPP
        tabs = EPP._string_tables(bytes(parts[1][1]))
        for es in cv["extra_strings"]:
            sid, txt = es["id"], es["text"]
            if not txt or txt != txt.strip() or any(not 0x20 <= ord(c) < 0x7f or c == "@" for c in (re.sub("@A0[0-9A-F]{2}@", "", txt) if es.get("symbols") else txt)):
                die("extra string %r: printable ASCII only, no '@', no leading/trailing spaces" % txt)
            # pin the stock text: SHA-256 over the string's text in all 34 languages (UTF-16LE, NUL-separated)
            got = hashlib.sha256(b"\0\0".join((tabs[lang][sid][1] or "").encode("utf-16-le") for lang in range(1, 35))).hexdigest()
            if got != es.get("stock_sha256"): die("string %d is not the expected stock text (wrong id or firmware)" % sid)
            for lang in range(1, 35):
                o_, t = tabs[lang][sid]
                if o_ is None: die("extra string %d missing in language %d" % (sid, lang))
                old = t.encode("utf-16-le") + b"\0\0"
                new = txt.encode("utf-16-le")
                if len(new) + 2 > len(old): die("extra string %r does not fit string %d in language %d" % (txt, sid, lang))
                if p1[o_:o_ + len(old)] != old: die("unexpected stock text for string %d (language %d)" % (sid, lang))
                name_writes.append((o_, new + b"\0" * (len(old) - len(new)), "%s lang %d" % (es.get("what", "string %d" % sid), lang)))
    if name_writes:
        nspan = sorted((o, o + len(b)) for o, b, _ in name_writes)
        if any(s2 < e1 for (_, e1), (s2, _) in zip(nspan, nspan[1:])): die("P1 sites overlap")
        for o, nb, _ in name_writes: p1[o:o + len(nb)] = nb
        parts[1][1] = bytes(p1)
    for x in cv.get("extra_writes", []):
        o = x["va"] - base
        if "old_sha256" in x:                                                            # longer stock data is pinned by its hash: no copy of it in the caves file
            if hashlib.sha256(p0[o:o + len(bytes.fromhex(x["new"]))]).hexdigest() != x["old_sha256"]: die("unexpected stock data for %s" % x["what"])
        elif p0[o:o+len(bytes.fromhex(x["old"]))].hex() != x["old"]: die("unexpected stock bytes for %s" % x["what"])
        writes.append((o, bytes.fromhex(x["new"]), x["what"][:60]))
    for h in cv["hooks"]:
        o = h["file_off"]
        if p0[o:o+7].hex() != h["old"]: die("stock bytes at %s differ" % h["name"])
        writes.append((o, bytes.fromhex(h["new"]), "hook " + h["name"]))
    span = sorted((o, o + len(b), w) for o, b, w in writes)
    for (s1, e1, w1), (s2, e2, w2) in zip(span, span[1:]):
        if s2 < e1: die("overlap: %s / %s" % (w1, w2))
    for off, nb, _ in writes: p0[off:off+len(nb)] = nb
    parts[0][1] = bytes(p0)
    out = join(parts)
    chk_new, chk_old = split(out), split(data)
    if chk_new[2][1] != chk_old[2][1]: die("P2 changed unexpectedly")
    a1, b1 = chk_old[1][1], chk_new[1][1]
    allowed = bytearray(len(a1))
    for o, nb, _ in name_writes: allowed[o:o + len(nb)] = b"\1" * len(nb)
    if len(a1) != len(b1): die("P1 has another length")
    for k in range(0, len(a1), 4096):                        # only blocks that differ are looked at byte by byte
        x, y = a1[k:k + 4096], b1[k:k + 4096]
        if x != y and any(p != q and not ok for p, q, ok in zip(x, y, allowed[k:k + 4096])): die("P1 changed outside the name sites")
    print("Looks: " + ", ".join("%s on mode word %d" % (l["name"], l["base_mode_word"]) for l in looks))
    print("Changes (P0 file offset, VA, length, what):")
    total = 0
    for o, nb, w in sorted(writes):
        total += len(nb); print("  0x%07x  0x%08x  %5d  %s" % (o, va(o), len(nb), w))
    if name_writes:
        print("Names (P1): " + ", ".join("%r -> string %d (%d languages)" % (l["name"], plumbing["names"][str(l["slot"])]["string_id"], 34) for l in looks))
    if plumbing and "icons" in plumbing:
        print("Icons (P1): " + ", ".join("%s -> %s" % (l["name"], "B&W icon" if l.get("icon") == "mono" else "colour icon") for l in plumbing["looks"]))
    print("Total bytes written: %d in P0, %d in P1 (names, icons); P2 unchanged. Container checksums recomputed and re-verified."
          % (total, sum(len(nb) for _, nb, _ in name_writes)))
    sha = hashlib.sha256(out).hexdigest()
    keep = same_file(restore, a.stock)                       # built from the restore copy itself: it is already there
    write_checked(([] if keep else [(restore, data)]) + [(target, out)])
    print("Wrote and checked %s  SHA-256 %s" % (target, sha))
    print("%s %s  SHA-256 %s" % ("Kept" if keep else "Wrote and checked", restore, hashlib.sha256(data).hexdigest()))
    print("To flash: copy %s to the card root; camera off, hold OK, switch on; steady lamp = writing, rapid blink = done."
          % os.path.join(a.out, "DCOLYMP"))
    print("To go back: copy %s instead (untouched official v1.1)." % os.path.join(a.out, "RESTORE", "DCOLYMP"))
    if sha in RELEASED: print("This is the same file as release %s, which was tested on a camera. Keep the RESTORE card ready." % RELEASED[sha])
    else: print("This file is not a released build: NOT TESTED ON A CAMERA. Keep the RESTORE card ready.")

if __name__ == "__main__":
    main()
