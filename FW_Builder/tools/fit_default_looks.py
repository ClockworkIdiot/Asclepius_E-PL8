#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
# Copyright (C) 2026 ClockworkIdiot
"""fit_default_looks.py - DEV-TIME. Fit the project's own LUTs (looks/luts) with the own fitter and write patch/looks_default.json.

    python tools/fit_default_looks.py "Olympus E-PL8 v1.1.BIN" [output.json]

Replaces tools/build_default_looks.py (om10mi-mods' fit code and model). Slots, names, icons and default toning stay as they are in
patch/looks_default.json. Needs numpy. Target: the LUT on the camera's Natural picture; base mode: the best one for each look.
A look whose blacks are lifted above 40 of 1023 is fitted again with "reduced" blacks (project doc 66).
"""
import json, os, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "lib"))
import custom_look as CL, firmware_file                               # noqa: E402

LICENCE = "Own original looks (looks/make_luts.py), CC BY-NC-SA 4.0, fitted with the project's own fitter and camera measurements. No third-party look data."
in_range = CL.in_range_swapped                                       # the default looks must work with every Channel Swap


def fitter(stock):
    with open(stock, "rb") as f:
        return CL.fitter(firmware_file.read(f.read())[0][1], in_range)


def main():
    if len(sys.argv) not in (2, 3):
        sys.exit(__doc__)
    path = os.path.join(ROOT, "patch", "looks_default.json")
    with open(path, encoding="utf-8") as f:
        looks = json.load(f)["looks"]
    f = fitter(sys.argv[1])
    for l in looks:
        r = CL.Fits(f, CL.read_cube(os.path.join(ROOT, "looks", "luts", l["source"]["name"])))
        best = r.fits[r.recommended]
        if (best["look"]["base_mode_word"] == 5) != (l["icon"] == "mono"):
            sys.exit("%s: black-and-white icon and base mode do not go together" % l["name"])
        l.update(best["look"])
        l["source"]["blacks"] = best["blacks"]
        print("%-14s %-9s blacks %-8s %s%s" % (l["name"], r.recommended, best["blacks"], best["score"], "  MATRIX LIMITED" if best["matrix_limited"] else ""))
    with open(sys.argv[2] if len(sys.argv) == 3 else path, "w", encoding="utf-8") as o:
        json.dump(dict(licence=LICENCE, looks=looks), o, indent=1)


if __name__ == "__main__":
    main()
