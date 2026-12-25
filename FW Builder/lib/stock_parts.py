# SPDX-License-Identifier: GPL-3.0-only
# Copyright (C) 2026 ClockworkIdiot
"""Keeps copies of the camera's own data out of the caves file.

Some of our blocks hold menu tables of the stock firmware that had to move to make room for more rows. In patch/caves_epl8.json such
a piece is only named, [offset, length] in the stock main program (P0), and the builder takes it from the user's own file.
A piece of data is written as {"parts": ["<hex of our own bytes>" or [offset, length], ...], "sha256": <of the whole>}.

pack() is used by tools/build_caves.py, expand() by the builder.
Licence: GPL-3.0-only.
"""
import hashlib

SHORTEST = 12          # bytes; anything shorter is a value or an instruction, not a table


class PartsError(ValueError):
    pass


def expand(value, stock):
    """The same structure with every {"parts", "sha256"} replaced by its hex string."""
    if isinstance(value, list): return [expand(v, stock) for v in value]
    if not isinstance(value, dict): return value
    if set(value) != {"parts", "sha256"}: return {k: expand(v, stock) for k, v in value.items()}
    data = b"".join(bytes.fromhex(p) if isinstance(p, str) else stock[p[0]:p[0] + p[1]] for p in value["parts"])
    if hashlib.sha256(data).hexdigest() != value["sha256"]: raise PartsError("a table taken from the stock firmware is not as expected")
    return data.hex()


def _plain(piece):
    return len(set(piece)) < 4                # filler such as 00 00 00 or ff ff ff


class Packer:
    def __init__(self, stock, datas):
        """datas: every bytes object that will be packed ; the stock program is read once for all of them"""
        n = SHORTEST; self.stock = stock; self.places = {}
        for d in datas:
            for i in range(len(d) - n + 1):
                if not _plain(d[i:i + n]): self.places[d[i:i + n]] = []
        places = self.places
        for i in range(len(stock) - n + 1):
            if stock[i:i + n] in places: places[stock[i:i + n]].append(i)

    def _longest(self, data, i):
        best = (0, 0)
        for at in self.places.get(data[i:i + SHORTEST], ()):
            n = SHORTEST
            while i + n < len(data) and at + n < len(self.stock) and data[i + n] == self.stock[at + n]: n += 1
            if n > best[0]: best = (n, at)
        return best

    def pack(self, data):
        """-> the data as {"parts", "sha256"}, or its plain hex if nothing in it is stock"""
        parts, own, i = [], bytearray(), 0
        while i < len(data):
            n, at = self._longest(data, i)
            if n:
                if own: parts.append(own.hex()); own = bytearray()
                parts.append([at, n]); i += n
            else:
                own.append(data[i]); i += 1
        if own: parts.append(own.hex())
        if all(isinstance(p, str) for p in parts): return data.hex()
        return {"parts": parts, "sha256": hashlib.sha256(data).hexdigest()}


def pack(caves, stock):
    """The caves list for the repository: no stock table in the blocks, the page table and the longer in-place changes."""
    b = bytes.fromhex
    spots = [(x, "hex") for x in caves["blocks"].values()] + [(x, "new") for x in caves["extra_writes"]] + [(caves["look_pages"], "view_table")]
    packer = Packer(stock, [b(d[k]) for d, k in spots])
    for d, k in spots: d[k] = packer.pack(b(d[k]))
    for x in caves["extra_writes"]:
        if len(x.get("old", "")) >= 2 * 20: x["old_sha256"] = hashlib.sha256(b(x.pop("old"))).hexdigest()
    return caves
