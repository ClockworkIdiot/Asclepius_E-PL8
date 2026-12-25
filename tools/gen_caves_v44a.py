#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
# Copyright (C) 2026 ClockworkIdiot
"""gen_caves_v44a.py - writes caves_epl8_v44a.json = v43a with the look engine linked: the last step of the build chain (tools/build_caves.py).

The engine (look_engine.py) is in the caves file from the first step on. Its links into blocks TG and DLOG are known only now, so it is assembled again;
no address inside it changes. This step also sets the two hooks and hands the builder the places of the mode checks.
Usage: EPL8_OBJDUMP=<objdump> python tools/gen_caves_v44a.py (normally through build_caves.py)
"""
import json, os, struct, sys
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, os.path.join(HERE, "tools"))
import look_engine as E
from mn103asm import roundtrip
B = E.B


def main(src="caves_epl8_v43a.json", out_name="caves_epl8_v44a.json", tag="v44a", objdump=os.environ.get("EPL8_OBJDUMP")):
    cv = json.load(open(os.path.join(HERE, "dev", "caves", src))); bl, dl = cv["blocks"], cv["dlog"]; tg = cv["tone_group"]["labels"]
    a, code = E.engine(PUTV=int(dl["labels"]["PUTV"], 16), CONTR=B + bl["C"]["file_off"], **{k: int(tg[k], 16) for k in ("TSITE", "LC", "ZH")}); L = a.addr
    first = bl.pop("ENG"); assert len(first["hex"]) == 2 * len(code) and all(L(k) == int(v, 16) for k, v in cv.pop("engine_labels").items())
    assert not set(E.TAGS) & set(dl["tags"])
    if objdump: print("round trip: %d instructions" % roundtrip(a, objdump))
    bl["ENG"] = {"file_off": E.CODE, "hex": code.hex()}
    for h, name, regs, frame in ((cv["hooks"][0], "TONE", 0xf0, 28), (cv["hooks"][1], "MATRIX", 0xb0, 48)):
        h["new"] = (b"\xdd" + struct.pack("<i", L(name) - h["va"]) + bytes([regs, frame])).hex()
    cv["mode_checks"] = {"MODEA": hex(L("MODEA")), "MODEB": hex(L("MODEB")), "map_file_off": L("BASEOF") - B}
    cv["look_engine"] = {"doc": "141, 142", "labels": {k: hex(L(k)) for k in ("LOOKC", "LOOKM", "TONE", "MATRIX", "MUL", "MODEA", "MODEB", "BASEOF")}, "ram": {"SEEN": hex(E.SEEN)}}
    dl["tags"].update(E.TAGS)
    cv["edits"] = ["%s: own look engine, mode checks and picture-mode gates (docs 141, 142); Contrast = block C (doc 78)" % tag] + cv["edits"]
    json.dump(cv, open(os.path.join(HERE, "dev", "caves", out_name), "w"), indent=1)
    print("%s: engine %d of %d bytes ; free: file 0x%x..0x3f868 (%d) and 0x46200..0x4633f (319)" % (out_name, len(code), E.MATS - E.CODE, E.FREE, 0x3f868 - E.FREE))


if __name__ == "__main__":
    main()
