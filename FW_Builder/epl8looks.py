#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
# Copyright (C) 2026 ClockworkIdiot
"""epl8looks.py - put your own LUTs (.cube) into a look set for the Olympus PEN E-PL8, firmware v1.1 ONLY. Needs numpy.

  python epl8looks.py add "Olympus E-PL8 v1.1.BIN" my-looks.json my.cube --name "My Look"
  python epl8looks.py list my-looks.json
  python epl8mods.py "Olympus E-PL8 v1.1.BIN" out --looks my-looks.json

add   Fits one LUT and writes it into the look set. A look set that does not exist yet starts with the 15 default looks, and
      three slots are free. With --slot a look can be replaced. Run it again for the next LUT.
      Slots are numbered as in the camera's Picture Mode menu. Black-and-white looks stand together before the colour looks,
      so the looks behind a new one move on by one.
      The LUT is applied to the camera's own Natural picture. The look is fitted on each base mode and the best one is
      proposed; you can take another.
list  Shows the looks of a look set, in the order of the camera's menu.

The LUT must be made for ordinary pictures (sRGB / Rec.709), not for LOG footage. The licence of a LUT also applies to the look
and the firmware file made from it.
"""
import argparse, hashlib, json, os, sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(HERE, "lib")]
import epl8mods as E   # noqa: E402
import epl8_plumbing as PL   # noqa: E402
import look_set as LS   # noqa: E402

DEFAULT = os.path.join(HERE, "patch", "looks_default.json")
CAVES = os.path.join(HERE, "patch", "caves_epl8.json")
MODES = ("Natural", "Vivid", "Portrait", "Muted", "Monotone")
HINTS = {"blacks reduced": " --blacks full keeps more of the fade.", "blacks lifted": " --blacks reduced avoids most of it."}


def place(look_set, slot):
    """number in the file -> place in the camera's menu, from 1"""
    return [l["slot"] for l in LS.menu(look_set)].index(slot) + 1


def check_name(name, others, look_set):
    try:
        LS.check_name(name, others)
    except LS.LookSetError as e:
        more = {"no name": ". Give one with --name", "name used": ". Replace it with --slot %s, or give another name with --name" % (e.slot and place(look_set, e.slot))}
        E.die(str(e) + more.get(e.code, ""))


def ask_base(best):
    """a question at the keyboard; no answer possible (a script): the proposal"""
    if not (sys.stdin and sys.stdin.isatty()):
        return best
    names = {m.lower(): m for m in MODES}
    while True:
        try:
            t = input("Base mode [Enter = %s, or type %s]: " % (best, " / ".join(m for m in MODES if m != best))).strip().lower()
        except EOFError:
            print()
            return best
        if not t:
            return best
        hits = [m for n, m in names.items() if n.startswith(t)]
        if len(hits) == 1:
            return hits[0]
        print("Not clear: %r" % t)


def row(mode, v, mark=""):
    s = v["score"]
    return "  %-9s %8.2f %8.2f %8.2f %8.2f   %-8s %s" % (mode, s["holdout"], s["skin"], s["grey"], s["strong"], v["blacks"], mark)


def add(a):
    if E.same_file(a.looks, DEFAULT) or os.path.abspath(a.looks) == os.path.abspath(DEFAULT):
        E.die("%s holds the default looks. Give your look set another name" % a.looks)
    for other, what in ((a.stock, "firmware file"), (a.lut, "LUT")):
        if E.same_file(a.looks, other):
            E.die("the look set would replace your %s. Give the look set another name" % what)
    if not a.looks.lower().endswith(".json"):
        E.die("the name of the look set must end in .json: %s" % a.looks)
    if a.lut.lower().endswith(".xmp"):
        E.die(".xmp files are not supported: most hold slider settings, not a LUT. A 3D .cube file is needed")
    try:
        import custom_look as CL
    except ImportError as e:
        if (e.name or "").split(".")[0] != "numpy":
            raise
        E.die("this tool needs numpy. Install it with:  python -m pip install numpy")

    fresh = not os.path.lexists(a.looks)
    ls = E.read_json(DEFAULT if fresh else a.looks, "look set")
    E.check_look_set(ls)
    looks = ls["looks"]
    try:
        used = LS.by_slot(looks)
    except LS.LookSetError as e:
        E.die(str(e))
    shown = LS.menu(ls)
    slot = shown[a.slot - 1]["slot"] if a.slot and a.slot <= len(shown) else next(iter(LS.free_slots(looks)), None)
    if slot is None:
        E.die("all 18 slots are taken. Choose the look to replace with --slot (see: epl8looks.py list %s)" % a.looks)

    data = E.read_file(a.stock, "firmware file")
    if hashlib.sha256(data).hexdigest() != E.read_json(CAVES, "caves file")["stock_file_sha256"]:
        E.die("not the analysed E-PL8 v1.1 firmware file (SHA-256 mismatch)")
    parts = E.split(data)
    name = LS.name_from_file(a.lut) if a.name is None else a.name
    check_name(name, [l for l in looks if l["slot"] != slot], ls)

    raw = E.read_file(a.lut, "LUT")
    try:
        lut = CL.read_cube(a.lut)
    except ValueError as e:
        E.die("LUT %s: %s" % (a.lut, e))

    print("Fitting %s (this can take half a minute) ..." % os.path.basename(a.lut), flush=True)
    r = CL.Fits(CL.fitter(parts[0][1]), lut, a.blacks)
    print("\nExpected colour difference from the LUT (dE2000, mean; about 1 is just visible):\n  %-9s %8s %8s %8s %8s   %s" % ("Base mode", "Colours", "Skin", "Greys", "Strong", "Blacks"))
    for m in r.order:
        print(row(m, r.fits[m], "<- proposed" if m == r.recommended else ""))
    print("Photos come out a little further off than these figures, by about 0.2 on the looks measured so far.\n"
          "Strong = very strong colours, such as lamps and paint. A look cannot follow a LUT closely there.")
    if r.neutral:
        print("The LUT is black and white. On Monotone the camera's colour filters and toning work with it.")
    print()
    mode = next(m for m in MODES if m.lower() == a.base) if a.base else ask_base(r.recommended)
    if mode not in r.fits:
        print("Fitting on %s ..." % mode, flush=True)
        r.result(mode)
        print(row(mode, r.fits[mode]))

    notes = CL.notes(r, mode, name)
    out = LS.put(ls, CL.entry(r, mode, slot, name, os.path.basename(a.lut), raw), ls if fresh else E.read_json(DEFAULT, "look set"))
    E.check_look_set(out)
    E.write_checked([(os.path.abspath(a.looks), json.dumps(out, indent=1).encode())])

    for code, t in notes:
        print("NOTE: " + t + HINTS.get(code, ""))
    old = used.get(slot)
    print("Slot %d: %s on %s%s" % (place(out, slot), name, mode, " (was: %s)" % old["name"] if old else ""))
    print("%s %s, %d looks. To build:\n  python epl8mods.py \"%s\" out --looks \"%s\"" % ("Wrote new look set" if fresh else "Updated", a.looks, len(out["looks"]), a.stock, a.looks))


def show(a):
    ls = E.read_json(a.looks, "look set")
    E.check_look_set(ls)
    for n, l in enumerate(LS.menu(ls), 1):
        source = l.get("source")
        print("%2d  %-20s  %-8s  %-6s  %s" % (n, l["name"], LS.BASES[l["base_mode_word"]], "B&W" if LS.is_mono(l) else "colour",
                                              source.get("name", "") if isinstance(source, dict) else ""))
    print("Free slots: %s" % (len(LS.free_slots(ls["looks"])) or "none"))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="do", required=True, metavar="add | list")
    p = sub.add_parser("add", help="fit a LUT and put it into a look set")
    p.add_argument("stock", help="your official firmware file")
    p.add_argument("looks", help="the look set (.json); made if it does not exist")
    p.add_argument("lut", help="the LUT, a 3D .cube file")
    p.add_argument("--name", help="the look's name on the camera (default: from the file name). %d characters at most" % PL.NAME_MAX)
    p.add_argument("--slot", type=int, choices=range(1, 19), metavar="1-18", help="replace the look in this slot, numbered as in the camera's menu (see list). Default, and for a free slot: add the look")
    p.add_argument("--base", type=str.lower, choices=[m.lower() for m in MODES], help="base mode (default: the best one, with a question if you are at the keyboard)")
    p.add_argument("--blacks", choices=("reduced", "full"), default="reduced", help="lifted blacks: reduced (default; less noise in live view in dim light) or full")
    p.set_defaults(run=add)
    p = sub.add_parser("list", help="show the looks of a look set")
    p.add_argument("looks")
    p.set_defaults(run=show)
    a = ap.parse_args()
    a.run(a)


if __name__ == "__main__":
    for stream in (sys.stdout, sys.stderr):                  # a file name in another script must not stop the tool
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(errors="replace")
    try:
        main()
    except KeyboardInterrupt:
        sys.exit("\nStopped.")
