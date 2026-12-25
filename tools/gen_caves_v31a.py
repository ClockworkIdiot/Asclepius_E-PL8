#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
# Copyright (C) 2026 ClockworkIdiot
"""v31a = release candidate: v29d + DLOG (diagnostic log to the card, doc 118) via dlog_install.install().

Adds the Custom Menu J. Utility "Diagnostic Log" row and page (Off / Basic / Verbose, default Off), the log writer
(C:\\EPL8LOG.DAT, written by the file task when there are new records), the instant level switch, and the release
log points: per-photo still marker and "applied" record (picture-mode word, look slot, Grain and Halation levels),
per-job marker at Verbose. Everything else is v29d byte for byte.
"""
import json, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import gen_caves_v27e as V      # noqa: E402
import dlog_install as DI       # noqa: E402

if __name__ == "__main__":
    cv = json.load(open(os.path.join(V.HERE, "patch", "caves_epl8_v29d.json")))
    p0 = V.stock_p0()
    ga = int(cv["film_grain"]["labels"]["GA"], 16)
    lab = DI.install(cv, p0, ga)
    cv["edits"] = cv["edits"] + ["v31a release candidate: DLOG (doc 118): Diagnostic Log row/page, log writer, release log points"]
    out = os.path.join(V.HERE, "dev", "caves", "caves_epl8_v31a.json")
    json.dump(cv, open(out, "w"), indent=1)
    print("wrote", out, " ".join("%s=%s" % (k, hex(v)) for k, v in lab.items()))
