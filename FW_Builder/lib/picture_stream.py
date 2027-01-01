# SPDX-License-Identifier: GPL-3.0-only
# Copyright (C) 2026 ClockworkIdiot
"""picture_stream.py - packs and unpacks the camera's 256-colour pictures (menu icons), any size.

A stream is a 4-byte head and then tokens of 10 bits: six of them, lowest bits first, in each little-endian 64-bit word (its top 4 bits
are unused; zero bytes at the end of the last word are left out). Head: height - 1 (12 bits), width - 1 (12 bits), and a last byte 3 for this kind.
Token: colour number in the upper 8 bits, run length - 1 (1 to 4 pixels) in the lower 2. A run does not go on into the next row.
The camera expects the stream to fill the length named in the picture's header, so pack() cuts runs into shorter ones until it does.
"""
KIND = 3
LONGEST_RUN = 4
PER_WORD = 6


class PictureError(ValueError):
    pass


def _runs(pixels, width):
    runs = []
    for at, colour in enumerate(pixels):
        if at % width and runs[-1][0] == colour and runs[-1][1] < LONGEST_RUN: runs[-1][1] += 1
        else: runs.append([colour, 1])
    return runs


def _length(tokens):
    words, rest = divmod(tokens, PER_WORD)
    return 4 + 8 * words + (10 * rest + 7) // 8


def _tokens_in(size):
    """how many whole tokens fit in a stream of `size` bytes"""
    words, rest = divmod(size - 4, 8)
    return PER_WORD * words + min(rest * 8 // 10, PER_WORD)


def _lengthen(runs, extra):
    """The same picture in `extra` more tokens: single pixels are cut off the front of the first runs."""
    for colour, run in runs:
        cut = min(extra, run - 1)
        extra -= cut
        yield from [(colour, 1)] * cut
        yield colour, run - cut


def needs(pixels, width):
    """bytes of the shortest stream"""
    return _length(len(_runs(pixels, width)))


def pack(pixels, width, height, room):
    """-> (exactly `room` bytes, bytes used by the stream). What cannot be filled with tokens stays zero at the end."""
    if len(pixels) != width * height: raise PictureError("%d pixels for a %d x %d picture" % (len(pixels), width, height))
    runs = _runs(pixels, width)
    if _length(len(runs)) > room: raise PictureError("a %d x %d picture needs %d bytes, there is room for %d" % (width, height, _length(len(runs)), room))
    tokens = min(_tokens_in(room), len(pixels))
    words = [0] * (tokens // PER_WORD + 1)
    for k, (colour, run) in enumerate(_lengthen(runs, tokens - len(runs))):
        words[k // PER_WORD] |= (colour << 2 | run - 1) << 10 * (k % PER_WORD)
    used = _length(tokens)
    head = (height - 1 | width - 1 << 12 | KIND << 24).to_bytes(4, "little")
    body = b"".join(word.to_bytes(8, "little") for word in words)[:used - 4]
    return (head + body).ljust(room, b"\0"), used


def unpack(stream):
    """-> (pixels, width, height)"""
    head = int.from_bytes(stream[:4], "little")
    if len(stream) < 4 or head >> 24 != KIND: raise PictureError("not a 256-colour picture stream")
    height, width = (head & 0xfff) + 1, (head >> 12 & 0xfff) + 1
    pixels = []
    for k in range(_tokens_in(len(stream))):
        if len(pixels) >= width * height: break
        at = 4 + 8 * (k // PER_WORD)
        token = int.from_bytes(stream[at:at + 8], "little") >> 10 * (k % PER_WORD) & 0x3ff
        pixels += [token >> 2] * ((token & 3) + 1)
    if len(pixels) != width * height: raise PictureError("the stream does not hold %d x %d pixels" % (width, height))
    return pixels, width, height
