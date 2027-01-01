#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
# Copyright (C) 2026 ClockworkIdiot
"""build_caves.py - builds patch/caves_epl8.json, the code list of the current version, from the sources in tools/.

Usage: EPL8_STOCK="<Olympus E-PL8 v1.1.BIN>" [EPL8_OBJDUMP=<mn10300-elf-objdump>] python tools/build_caves.py [--write] [--keep FOLDER]
  (nothing)   build in a temporary folder and compare with the repository ; exit code 0 only if both are byte-identical
  --write     put the result into patch/caves_epl8.json (and patch/caves_epl8_<version>.json)
  --full      also write the complete list, with the stock tables in it, to FILE (for the test tools ; never publish that file)
  --keep      leave the working folder with every step's file there (new or empty folder; the test tools for broken builds need it)
With EPL8_OBJDUMP the newer steps also check their machine code against the disassembler.

The steps work with the complete list. At the end every table of the stock firmware is replaced by its place in the user's own file
(lib/stock_parts.py), so that the repository's file holds no copy of it.

Each step reads the file of the one before and adds its feature:
"""
import argparse, json, os, shutil, subprocess, sys, tempfile
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
VERSION = "v0.2.11a"
STEPS = [
    ("start", "gen_caves_start", "", "firmware facts, look engine, Contrast on looks"),
    ("v24a", "gen_caves_v24a", "", "toning and colour filter strength"),
    ("v27e", "gen_caves_v27e", "", "film grain and its menu row (v29d is built on v24a and checked against this one)"),
    ("v29d", "gen_caves_v29d", "C.Bm.main('caves_epl8_v29d.json', 'v29d-rc')", "film grain and Pseudo-Halation (also uses v28a, v28b, v29a, v29c)"),
    ("v31a", "gen_caves_v31a", "script", "diagnostic log"),
    ("v31b", "gen_caves_v31b", "script", "log points in the older features"),
    ("v33c", "gen_caves_v33c", "", "Grain Type"),
    ("v33d", "gen_caves_v33d", "", "Myset keeps the look"),
    ("v34e", "gen_caves_v34e", "", "settings per look, stage 1"),
    ("v35u_base", "gen_caves_v35a", "m.main('caves_epl8_v35u_base.json', 'v35u', rchk_reload=True, ra_menu=False)", "settings pages per look"),
    ("v35u", "gen_caves_v35t_bootreset", "", "reset at power-on (build option)"),
    ("v35v", "gen_caves_v35v", "", "Grain Type greyed out while grain is Off"),
    ("v36d", "gen_caves_v36a", "", "settings per look, stage 3"),
    ("v37b", "gen_caves_v37b", "", "look name in EXIF and playback"),
    ("v38c", "gen_caves_v38c", "", "looks in RAW Data Edit"),
    ("v40b", "gen_caves_v39a", "m.main(out_name='caves_epl8_v40b.json', tag='v40b', hide=True, sep=True, sub=2)", "split toning, tone settings, Channel Swap"),
    ("v40c", "gen_caves_v40c", "", "lens correction with Grain / Halation"),
    ("v40d", "gen_caves_v40d", "", "noise stage with Grain / Halation"),
    ("v43a", "gen_caves_v43a", "", "H/S/L Wheel (also uses v41a)"),
    ("v44a", "gen_caves_v44a", "", "look engine linked, mode checks"),
    ("v0.2.02a", "gen_caves_v0_2_02", "", "look slot checked against the picture mode, shorter Verbose log"),
    ("v0.2.03g", "gen_caves_v0_2_03", "", "drive mode Silent"),
    ("v0.2.03h", "gen_caves_v0_2_03_reset", "", "page Reset/Myset: Reset Picture Modes"),
    ("v0.2.04c", "gen_caves_v0_2_04", "", "the look's settings on the Super Control Panel"),
    ("v0.2.05c", "gen_caves_v0_2_05", "", "Halation with a ring, Halation Colour, Fine grain new in every photo"),
    ("v0.2.06b", "gen_caves_v0_2_06", "", "Silent from 1/10 s to 5 s (assembles gen_caves_v0_2_03 again, with changes)"),
    ("v0.2.09a", "gen_caves_v0_2_08", "", "version on the Firmware screen, shorter Verbose log"),
    ("v0.2.10d", "gen_caves_v0_2_10", "", "Custom Menu E > ISO-Auto Min. Shutter"),
    ("v0.2.11a", "gen_caves_v0_2_11", "", "public version number on the Firmware screen"),
]
__doc__ += "".join("  %-10s %s\n" % (n, t) for n, _, _, t in STEPS)


def build(folder, log=print):
    """run every step in `folder` ; -> path of the last file"""
    for d in ("tools", "lib"): shutil.copytree(os.path.join(ROOT, d), os.path.join(folder, d), ignore=shutil.ignore_patterns("__pycache__"))
    shutil.copy(os.path.join(ROOT, "epl8mods.py"), folder)
    os.makedirs(os.path.join(folder, "patch")); os.makedirs(os.path.join(folder, "dev", "caves"))
    for name, module, how, what in STEPS:
        path = os.path.join(folder, "dev", "caves", "caves_epl8_%s.json" % name)
        cmd = [os.path.join("tools", module + ".py")] if how == "script" else ["-c", "import sys; sys.path.insert(0, 'tools'); import %s as m; %s" % (module, how.replace("C.Bm", "m.C.Bm") or "m.main()")]
        r = subprocess.run([sys.executable, *cmd], cwd=folder, capture_output=True, text=True, env=dict(os.environ, PYTHONDONTWRITEBYTECODE="1"))
        if r.returncode or not os.path.exists(path): sys.exit("step %s failed:\n%s" % (name, (r.stdout + r.stderr)[-2000:]))
        shutil.copy(path, os.path.join(folder, "patch"))                               # some steps read their input there
        log("%-10s %s" % (name, what))
    return path


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--write", action="store_true"); ap.add_argument("--keep", metavar="FOLDER"); ap.add_argument("--full", metavar="FILE"); a = ap.parse_args()
    if not os.path.exists(os.environ.get("EPL8_STOCK", "")): ap.error("set EPL8_STOCK to the official E-PL8 v1.1 firmware file")
    os.environ["EPL8_STOCK"] = os.path.abspath(os.environ["EPL8_STOCK"])
    if a.keep and os.path.isdir(a.keep) and os.listdir(a.keep): ap.error("%s is not empty" % a.keep)
    folder = os.path.abspath(a.keep) if a.keep else tempfile.mkdtemp()
    try:
        os.makedirs(folder, exist_ok=True); full = open(build(folder), "rb").read()
    finally:
        if not a.keep: shutil.rmtree(folder, ignore_errors=True)
    if a.full: open(a.full, "wb").write(full)
    sys.path.insert(0, os.path.join(ROOT, "lib")); import firmware_file, stock_parts
    stock = firmware_file.read(open(os.environ["EPL8_STOCK"], "rb").read())[0][1]
    packed = stock_parts.pack(json.loads(full), stock)
    if stock_parts.expand(packed, stock)["blocks"] != json.loads(full)["blocks"]: sys.exit("the packed list does not give the blocks back")
    new = json.dumps(packed, indent=1).encode()
    targets = [os.path.join(ROOT, "patch", n) for n in ("caves_epl8.json", "caves_epl8_%s.json" % VERSION)]
    if a.write:
        for t in targets: open(t, "wb").write(new)
    same = open(targets[0], "rb").read() == new
    print("patch/caves_epl8.json: %s" % ("written" if a.write else "identical" if same else "DIFFERENT")); return 0 if same else 1


if __name__ == "__main__":
    sys.exit(main())
