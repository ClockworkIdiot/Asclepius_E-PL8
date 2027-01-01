# SPDX-License-Identifier: GPL-3.0-only
# Copyright (C) 2026 ClockworkIdiot
"""gui_texts.py - reads the camera's menu texts from the resource partition (P1) of the user's own E-PL8 v1.1 firmware.

P1 starts with a directory of 16-byte entries {load address, length, 0, 0}; from 0x7e0 on the sections follow without gaps, in the same order.
Section 0 holds pictures, sections 1 to 34 the texts, one section per language. All languages are loaded to the same place, TEXT_BASE.
Inside a language section lie the texts (UTF-16LE, ended by a zero) and one table with a pointer to each text, in the order of the text
numbers. The table's position differs per language, so it is found as the longest row of pointers into the section.
"""
import struct
from itertools import accumulate

LANGUAGES = 34
TEXT_BASE = 0xbfd0a000
FIRST_SECTION = 0x7e0


class TextError(ValueError):
    pass


def _section(p1, number):
    lengths = [struct.unpack_from("<I", p1, 16 * k + 4)[0] for k in range(number + 1)]
    *_, start, end = accumulate(lengths, initial=FIRST_SECTION)
    if end > len(p1): raise TextError("language section %d lies outside the partition" % number)
    return start, end


def _pointer_table(words):
    """(index of the first word, number of words) of the longest row of pointers into the section"""
    best, first = (0, 0), None
    low, high = TEXT_BASE, TEXT_BASE + 4 * len(words)
    for k, word in enumerate((*words, 0)):
        if low <= word < high:
            if first is None: first = k
        elif first is not None:
            best, first = max(best, (k - first, first)), None
    return best[1], best[0]


def _text_at(p1, at, end):
    stop = at
    while p1[stop:stop + 2] != b"\0\0":
        stop += 2
        if stop >= end: raise TextError("text at 0x%x has no end" % at)
    return p1[at:stop].decode("utf-16-le", "surrogatepass")


def text_table(p1, language):
    """Where a language (1 to 34; 8 = English) keeps its texts, by text number: (file offset of its pointer in P1, file offset of the text)"""
    if not 1 <= language <= LANGUAGES: raise TextError("language %r" % (language,))
    start, end = _section(p1, language)
    words = struct.unpack_from("<%dI" % ((end - start) // 4), p1, start)
    first, count = _pointer_table(words)
    if count < 1000: raise TextError("no text table in language section %d" % language)
    return [(start + 4 * k, start + words[k] - TEXT_BASE) for k in range(first, first + count)]


def texts(p1, language):
    """All texts of a language as a list by text number: (file offset in P1, text)"""
    end = _section(p1, language)[1]
    return [(at, _text_at(p1, at, end)) for _, at in text_table(p1, language)]
