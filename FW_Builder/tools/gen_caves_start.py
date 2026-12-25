#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
# Copyright (C) 2026 ClockworkIdiot
"""gen_caves_start.py - writes caves_epl8_start.json, the first step of the build chain (tools/build_caves.py): facts about the camera's firmware, the
look engine (block ENG) and Contrast on looks (block C). Every later step adds its feature to this file. ENG is linked with the later blocks
in the last step (gen_caves_v44a.py).
"""
import json, os, sys
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, os.path.join(HERE, "tools"))
import look_engine as E
from asm_c import VA as C_VA, contrast

FIRMWARE = {"firmware": "E-PL8 v1.1",
            "stock_file_sha256": "923aab3d8e761c3b4a3108bcc6059b10ff6a9055a0630e0aea8a4707c59daeeb", "model_id": 0x1260,
            "stock_p0_sha256": "14c68eba790445f4b33692a80eafd10b1265eb6633c1e180b6089c8c225fedbd", "base": E.B}
END = 0x46fe0                                                                      # end of the blank run 0x3eff0..0x46fe0 the looks and tables lie in
HOOKS = (("hook1_T2T3", 0x7dde8d00, "cd47f7f01cf1ec"), ("hook2_matrix", 0x7dde527d, "cdc8feb00c5c60"))      # stock's calls the engine replaces


def main(out_name="caves_epl8_start.json"):
    a, code = E.engine(); L = a.addr
    cv = dict(FIRMWARE, layout={"CODE": E.CODE, "MATS": E.MATS, "ROWS": E.ROWS, "DATA": E.DATA, "END": END})
    cv["blocks"] = {"ENG": {"file_off": E.CODE, "hex": code.hex()}, "C": {"file_off": C_VA - E.B, "hex": contrast(L("PLAIN"), L("READY")).hex()}}
    cv["hooks"] = [{"name": n, "va": va, "file_off": va - E.B, "old": old, "new": ""} for n, va, old in HOOKS]
    cv.update(edits=[], licence="GPL-3.0-only", tblA={"va": 0x7dca41d0, "stride": 64, "rows": 23, "descriptor_va": 0x7dcab888}, selection="plumbing",
              extra_writes=[], plumbing="runtime", scp_mono_fix=True, scp_caption_fix=True, wb_caption_fix=True)
    cv["engine_labels"] = {k: hex(L(k)) for k in ("LOOKC", "LOOKM", "TINTED", "READY", "LOOKT2", "SWAPPED", "NOSWAP")}      # for the blocks that call the engine
    json.dump(cv, open(os.path.join(HERE, "dev", "caves", out_name), "w"), indent=1)
    print("%s: ENG %d bytes, C %d bytes" % (out_name, len(code), len(cv["blocks"]["C"]["hex"]) // 2))


if __name__ == "__main__":
    main()
