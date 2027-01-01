#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
# Copyright (C) 2026 ClockworkIdiot
"""gen_caves_v0_2_11.py - writes caves_epl8_v0.2.11a.json = v0.2.10d with the public version number on the Firmware screen. Text only, in its old place (behind block FIX).

SHOWN is the one place with the text: the build number for test builds, the public number for a public release (at most 32 characters ; not longer than the text it replaces).
Usage: normally through build_caves.py
"""
import json, os
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); B, TAG = 0x7d971020, "v0.2.11a"
SHOWN = "Asclepius v0.2"


def main(src="caves_epl8_v0.2.10d.json", out_name="caves_epl8_v0.2.11a.json", tag=TAG, shown=SHOWN):
    folder = os.path.join(HERE, "dev", "caves"); cv = json.load(open(os.path.join(folder, src))); fs, f = cv["firmware_screen"], cv["blocks"]["FIX"]; old = fs["text"]
    assert shown.isascii() and shown.isprintable() and "@" not in shown and 1 <= len(shown) <= min(32, len(old)), shown
    h = bytearray.fromhex(f["hex"]); o = int(fs["text_va"], 16) - B - f["file_off"]; assert bytes(h[o:o + len(old) + 1]) == old.encode() + b"\0"
    h[o:o + len(old)] = shown.encode().ljust(len(old), b"\0"); f["hex"] = h.hex(); fs["text"] = shown
    cv["edits"] = ["%s: Firmware screen shows \"%s\"" % (tag, shown)] + cv["edits"]
    json.dump(cv, open(os.path.join(folder, out_name), "w"), indent=1); print("%s: \"%s\"" % (out_name, shown))


if __name__ == "__main__":
    main()
