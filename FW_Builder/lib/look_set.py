# SPDX-License-Identifier: GPL-3.0-only
# Copyright (C) 2026 ClockworkIdiot
"""look_set.py - the rules of a look set: names, slots, menu order, putting a look in. Used by every tool that makes look sets
(epl8looks.py, the web builder), so that they do and say the same. Prints nothing, needs no numpy. The fit is in custom_look.py."""
import os

import epl8_plumbing as PL

SLOTS = range(1, 19)
BASES = {1: "Vivid", 2: "Natural", 3: "Muted", 4: "Portrait", 5: "Monotone"}
STOCK_FIRST = ["Vivid", "Natural", "Muted", "Portrait"]      # the camera's modes in front of the looks
LICENCE = "Default looks: CC BY-NC-SA 4.0. Looks from other LUTs: the licence of the LUT."


class LookSetError(ValueError):
    """code: which rule was broken, for a tool that adds what to do about it. slot: "slot" in the file of the look in the way ("name used")"""

    def __init__(self, code, text, slot=None):
        super().__init__(text)
        self.code, self.slot = code, slot


def is_mono(l):
    return (l.get("icon") or ("mono" if l["base_mode_word"] == 5 else "colour")) == "mono"


def by_slot(looks):
    used = {l["slot"]: l for l in looks}
    if len(used) != len(looks):
        raise LookSetError("slot twice", "look set: a slot is used twice")
    return used


def free_slots(looks):
    return sorted(set(SLOTS) - {l["slot"] for l in looks})


def menu(look_set):
    """the looks as they stand in the camera's Picture Mode menu. Their place there, from 1, is the "slot" that tools show and take.
    The number "slot" in the file is another one: the camera ties a look's saved settings to it, so it stays when looks change places"""
    looks = {l["slot"]: l for l in look_set["looks"]}
    first = [s for s in look_set.get("order") or [] if not isinstance(s, str) and s in looks]
    return [looks[s] for s in first + sorted(set(looks) - set(first))]


def menu_order(looks):
    """black-and-white looks together, before the colour looks; None if the slots are in that order already"""
    slots = sorted(l["slot"] for l in looks)
    mono = {l["slot"]: is_mono(l) for l in looks}
    want = sorted(slots, key=lambda s: (not mono[s], s))
    return None if want == slots else STOCK_FIRST + want


def new_order(old, before, looks, slot):
    """the menu order after a look was put into slot. An order somebody wrote by hand is kept and only gets the new look"""
    if old is None or old == menu_order(before):
        return menu_order(looks)
    if slot in old:
        return old
    mono = {l["slot"] for l in looks if is_mono(l) and l["slot"] != slot}
    ints = [i for i, v in enumerate(old) if not isinstance(v, str)]
    at = [i for i in ints if old[i] in mono] if any(l["slot"] == slot and is_mono(l) for l in looks) else []
    at = (at or ints or [len(old) - 1])[-1] + 1
    return old[:at] + [slot] + old[at:]


def name_from_file(path, longest=PL.NAME_MAX):
    t = os.path.splitext(os.path.basename(path))[0]
    t = "".join(c if 0x20 < ord(c) < 0x7f and c != "@" else " " for c in t.replace("_", " "))
    return " ".join(t.split())[:longest].strip()


def check_name(name, others):
    """others: the looks in the other slots"""
    if not name:
        raise LookSetError("no name", "the look needs a name")
    if name != name.strip() or any(not 0x20 <= ord(c) < 0x7f or c == "@" for c in name):
        raise LookSetError("signs", "name %r: use plain letters, digits and signs (no accents, no @), without a space at the ends" % name)
    if len(name) > PL.NAME_MAX:
        raise LookSetError("too long", "name %r has %d characters. %d at most" % (name, len(name), PL.NAME_MAX))
    for l in others:
        if l["name"].lower() == name.lower():
            raise LookSetError("name used", "there is a look with the name %r already" % l["name"], l["slot"])


def what_it_is(look):
    """a look without its name and slot: to recognise a stock look"""
    return {k: v for k, v in look.items() if k not in ("slot", "name")}


def licence(line, looks, stock):
    """the licence line of a look set with these looks. stock: the set of the default looks. Its own line says that there is nothing else in the set, so it
    stays only as long as that is true. A line that somebody wrote is kept"""
    if line is None or (line == stock["licence"] and any(what_it_is(l) not in [what_it_is(s) for s in stock["looks"]] for l in looks)):
        return LICENCE
    return line


def put(look_set, look, stock):
    """a new look set with the look in its slot; a look that was there is replaced. The one given stays as it is. stock: as in licence()"""
    before, slot = look_set["looks"], look["slot"]
    after = sorted([l for l in before if l["slot"] != slot] + [look], key=lambda l: l["slot"])
    order = new_order(look_set.get("order"), before, after, slot)
    out = dict(look_set, licence=licence(look_set.get("licence"), after, stock), looks=after)
    out.pop("order", None)
    if order:
        out["order"] = order
    return out
