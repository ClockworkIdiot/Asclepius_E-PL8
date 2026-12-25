#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
# Copyright (C) 2026 ClockworkIdiot
"""v33d = v33c + Myset keeps the look slot (doc 119).

Bug (S0 log, user 2026-12-21 15:28): recalling a Myset saved on a look restored the base picture mode (item 0x6f,
setting 38017) but not the look slot (item 0x316, setting 40249). The stored row {raw mode, slot} then matched no tblA
row, so the menu fell back to ART14 and the photo used the saved base with the current look's data.

Cause: a Myset save / recall moves the items of one list between the live per-item array (setting 35668) and the
working banks (35684), then copies 35684 to / from the Myset bank (34260): save 0x7dbeaad6 + 0x7dc0c14c, recall
0x7dc0c110 + 0x7dbea9f6. The list is picked by 0x7dbe3d48(Myset no.): 1..4 -> the Myset list 0x7dc9a89a (462 u16 item
ids), which has 0x6f but not 0x316.

Fix (plumbing step 13, flag myset_slot_fix): entry 414 of that list, spare item 0x2fe (element 12 of setting 0x9679,
WB compensation for a preset the E-PL8 lacks, no stock reader; doc 105), becomes 0x316. One u16 at 0x7dc9abd6; count,
pointers and every other entry unchanged (the plumbing cave had no room for a relocated 463-entry copy). 0x2fe is no
longer kept by a Myset; do not use it for anything that should be. Reset (lists 452 / 318) is not changed: the S0 logs showed Basic and Full Reset
change neither the picture mode nor the slot.

DLOG: no new code, so no new tag. The existing records show the result: 0x0301 (picture mode selected = the saved GUI
value after a recall) and 0x0010 (per photo: saved raw mode + saved slot).
"""
import json, os

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def main(out_name="caves_epl8_v33d.json", tag="v33d"):
    cv = json.load(open(os.path.join(HERE, "patch", "caves_epl8_v33c.json")))
    cv["myset_slot_fix"] = True
    cv["edits"] = cv["edits"] + ["%s: Myset save / recall keeps the look slot (Myset item list 0x7dc9a89a entry 414: "
                                 "spare 0x2fe -> look slot 0x316; plumbing step 13; doc 119)" % tag]
    out = os.path.join(HERE, "dev", "caves", out_name)
    json.dump(cv, open(out, "w"), indent=1)
    print("wrote", out)


if __name__ == "__main__":
    main()
