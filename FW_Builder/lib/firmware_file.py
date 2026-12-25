# SPDX-License-Identifier: GPL-3.0-only
# Copyright (C) 2026 ClockworkIdiot
"""Read and write an Olympus firmware file (E-PL8 v1.1). Written from the file format, checked against the stock file.

The file is a row of partitions. Each has a 32-byte head, the stored data and a 32-byte foot.
Head: bytes 0-1 "OE", 2-3 the model id, 12-15 the length of the data. Foot: the first 28 bytes of the head again, then a
check number that makes the sum of all 32-bit words of head, plain data and foot zero.
Stored data: every byte is inverted, and inside each group of 16 the bytes are in another order (GROUP). A rest of fewer than
16 bytes at the end is only inverted.
Licence: GPL-3.0-only.
"""
from array import array
import sys

FRAME = 32
GROUP = bytes.fromhex("0103000206040705" "0b0a09080d0e0c0f")       # plain byte i of a group is stored at place GROUP[i]
FLIP = bytes(range(255, -1, -1))


class FirmwareFileError(ValueError):
    pass


def _reorder(data, storing):
    whole = len(data) - len(data) % 16
    result = bytearray(data.translate(FLIP))
    flipped = bytes(result)
    for plain, stored in enumerate(GROUP):
        to, source = (stored, plain) if storing else (plain, stored)
        result[to:whole:16] = flipped[source:whole:16]
    return bytes(result)


def to_plain(stored): return _reorder(stored, False)
def to_stored(plain): return _reorder(plain, True)


def _words(data):
    w = array("I", data[:len(data) & ~3])
    if sys.byteorder == "big": w.byteswap()
    return sum(w)


def foot(head, plain):
    start = head[:FRAME - 4]
    return start + (-(_words(head) + _words(plain) + _words(start)) % 2**32).to_bytes(4, "little")


def read(data):
    """The partitions as a list of [head, plain data]; raises FirmwareFileError if anything does not fit."""
    found, rest = [], memoryview(data)
    while rest:
        head = bytes(rest[:FRAME])
        if not head.startswith(b"OE"): raise FirmwareFileError("no partition starts at 0x%x" % (len(data) - len(rest)))
        end = FRAME + int.from_bytes(head[12:16], "little")
        plain = to_plain(bytes(rest[FRAME:end]))
        if bytes(rest[end:end + FRAME]) != foot(head, plain): raise FirmwareFileError("checksum of partition %d is wrong" % len(found))
        found.append([head, plain]); rest = rest[end + FRAME:]
    return found


def write(partitions):
    return b"".join(piece for head, plain in partitions for piece in (head, to_stored(plain), foot(head, plain)))
