#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
# Copyright (C) 2026 ClockworkIdiot
"""dlog.py: DLOG (diagnostic log to the card) building blocks for the caves generators (doc 118).

Diagnostic module: include it only in test builds (gen_caves_dlog2.py shows how). No release uses it.

RAM (never-loaded gap, uncached alias; camera-proven free by dlog1, doc 118 sec. 7):
  ST = 0xbda68000, 16 KiB = 48-byte header + CAP (2042) records of 8 bytes.
  +0  magic 'DLG2'            +4  u16 version 2, u16 capacity
  +8  write index (records)    +12 dropped (refused because the buffer was full)
  +16 level 0 Off / 1 Basic / 2 Verbose (copied from item 0x2e0 by the flush hook)
  +20 records already flushed  +24 sequence counter (seq of the last record)
  +28 u16 FILEFGND passes with unflushed records since the last flush, u16 failed fopens
  +32 file handle (scratch)    +36..+47 reserved (0)
  record at +48 + 8 i: {u16 tag, u16 seq, u32 value}. Tag bit 15 set = Verbose record.
The buffer stops when full (earliest records kept, the rest counted as dropped) and is cleared whenever the
level changes (so Off -> Basic starts a fresh log).

Record routines (PUTB = Basic, kept at level >= 1; PUTV = Verbose, kept at level 2):
  in: d0 = value, d1 = tag. `call PUTx,[],0` with (0,sp) free. Preserves all registers and PSW (flags).
  Interrupts are masked on the calling core while a slot is claimed. Another core logging at the same instant
  could take the same slot (rare; a repeated or missing seq shows it). Safe in any task, the image tasks included.
put() below emits a complete call site that saves d0/d1/a0 itself. `add imm8,sp` does not change PSW (dlog2
review, binutils ISA), so a put() site also keeps the flags; dlog2 still placed its sites where flags were dead.

Camera-proven with dlog2c (doc 118): Basic 10 stills -> 10 records; Verbose; Off writes nothing; level kept.
Flush fixes after the dlog2 review (fixes=True, the default; dlog2/2b/2c were built with fixes=False):
  the written record count is clamped to CAP, and a successful write also clears the failed-open count.
"""

ST = 0xbda68000
SIZE = 0x4000
HDR = 48
CAP = (SIZE - HDR) // 8
MAGIC = 0x32474c44          # 'DLG2'
VERSION = 2
LEVEL_SETTING, LEVEL_ELEMENT = 0x84f9, 4      # item 0x2e0 (spare WB-compensation element, doc 105)
GETTER = 0x7d9c6c18                           # get(d0 = setting, d1 = element, a0 = 0) -> d0; [d2,d3],12
FOPEN, FWRITE, FCLOSE = 0x7de81c85, 0x7de81d0b, 0x7de81c8e
SITE, SITE_OLD, BACK, GLOBAL = 0x7de7e06e, "00fc8154877860", 0x7de7e075, 0x60788754
PATH, MODE = b"C:\\EPL8LOG.DAT\0", b"wb\0"      # .DAT from dlog2e on (user, 2026-12-21)
PATH_V1 = b"C:\\EPL8LOG.BIN\0"                     # dlog1 .. dlog2d
FLUSH_GAP = 4            # flush on every 4th FILEFGND pass that finds new records
FAIL_CAP = 8             # stop trying after 8 failed fopens (until the level changes)


def put(a, tag, load_value=b""):
    """Emit a DLOG call site into Asm a. tag: u16 (bit 15 set = Verbose).
    load_value: bytes that put the value into d0. They run after add -16,sp with the caller's d0, d1, a0 saved at
    (4,sp), (8,sp), (12,sp) (read those from there; other registers directly). Empty = log the caller's d0.
    Restores d0, d1, a0 and sp; clobbers flags."""
    a.e(0xf8, 0xfe, 0xf0)                                  # add -16,sp
    a.e(0x42, 0x04); a.e(0x46, 0x08); a.e(0x43, 0x0c)       # mov d0,(4,sp) ; mov d1,(8,sp) ; mov a0,(12,sp)
    a.e(*load_value)
    a.imm(0xcd, tag & 0xffff)                              # mov tag,d1
    a.calll("PUTV" if tag & 0x8000 else "PUTB", 0x00, 0x00)  # call PUTx,[],0
    a.e(0x58, 0x04); a.e(0x59, 0x08); a.e(0x5c, 0x0c)       # mov (4,sp),d0 ; mov (8,sp),d1 ; mov (12,sp),a0
    a.e(0xf8, 0xfe, 0x10)                                  # add 16,sp


def emit_put_routines(a):
    for name, req in (("PUTB", 1), ("PUTV", 2)):
        a.L(name)
        a.e(0xf8, 0xfe, 0xec)                                  # add -20,sp   (return address at (20,sp))
        a.e(0x43, 0x04); a.e(0x47, 0x08); a.e(0x4a, 0x0c); a.e(0x4e, 0x10)   # mov a0/a1/d2/d3,(4/8/12/16,sp)
        a.e(0xf2, 0xe6)                                        # mov psw,d2
        a.e(0xfa, 0xfc, 0xff, 0xf7)                            # and 63487,psw   (IE off)
        a.imm(0xdc, ST)                                        # mov ST,a0
        a.e(0xf0, 0x04)                                        # mov (a0),a1
        a.imm(0xd9, MAGIC); a.br(0xc9, name + "_done")         # cmp MAGIC,a1 ; bne done
        a.e(0xf8, 0x24, 0x10)                                  # mov (16,a0),a1   level
        a.e(0xb5, req); a.br(0xc4, name + "_done")             # cmp req,a1 ; bcs done   (level < req)
        a.e(0xf8, 0x24, 0x08)                                  # mov (8,a0),a1   index
        a.imm(0xd9, CAP); a.br(0xc4, name + "_ok")             # cmp CAP,a1 ; bcs ok
        a.e(0xf8, 0x0c, 0x0c); a.e(0x2b, 0x01); a.e(0xf8, 0x1c, 0x0c)   # dropped += 1
        a.br(0xca, name + "_done")
        a.L(name + "_ok")
        a.e(0xf1, 0xd7)                                        # mov a1,d3
        a.e(0x57); a.e(0xef)                                   # asl2 d3 ; add d3,d3   (index * 8)
        a.e(0x2b, HDR)                                         # add 48,d3
        a.e(0xf1, 0xed)                                        # mov d3,a1
        a.e(0xf1, 0x71)                                        # add a0,a1   a1 = slot
        a.e(0xf8, 0x0c, 0x08); a.e(0x2b, 0x01); a.e(0xf8, 0x1c, 0x08)   # index += 1
        a.e(0xf8, 0x0c, 0x18); a.e(0x2b, 0x01); a.e(0xf8, 0x1c, 0x18)   # seq += 1   (d3 = seq)
        a.e(0xf0, 0x75)                                        # movhu d1,(a1)    tag
        a.e(0xf8, 0x7d, 0x02)                                  # movhu d3,(2,a1)  seq
        a.e(0xf8, 0x11, 0x04)                                  # mov d0,(4,a1)    value
        a.L(name + "_done")
        a.e(0xf2, 0xfb)                                        # mov d2,psw
        a.e(0x5c, 0x04); a.e(0x5d, 0x08); a.e(0x5a, 0x0c); a.e(0x5b, 0x10)   # restore a0, a1, d2, d3
        a.e(0xf8, 0xfe, 0x14)                                  # add 20,sp
        a.e(0xdf, 0x00, 0x00)                                  # ret [],0


def emit_flush_hook(a, path_va, mode_va, fixes=True):
    """FLUSH: jmp target of the FILEFGND loop-head hook. Uses d0, d1, a0, a1 only.
    fixes=False reproduces the camera-tested dlog2 / dlog2b / dlog2c code byte for byte."""
    a.L("FLUSH")
    a.e(0x00); a.imm(0x81, GLOBAL)                             # replayed: clr d0 ; mov d0,(0x60788754)
    a.imm(0xdc, ST)
    a.e(0x70); a.imm(0xc8, MAGIC); a.br(0xc8, "f_init_ok")     # mov (a0),d0 ; cmp MAGIC,d0 ; beq
    a.e(0x04)                                                  # clr d1
    for o in range(4, HDR, 4):
        a.e(0xf8, 0x14, o)                                     # mov d1,(o,a0)   header zeroed, level 0
    a.imm(0xcc, VERSION | CAP << 16); a.e(0xf8, 0x10, 0x04)    # version / capacity
    a.imm(0xcc, MAGIC); a.e(0x60)                              # magic last
    a.L("f_init_ok")
    a.imm(0xcc, LEVEL_SETTING); a.e(0x85, LEVEL_ELEMENT); a.e(0x90, 0x00)   # d0 = setting, d1 = element, a0 = 0
    a.call(GETTER, 0xc0, 12)                                   # call get,[d2,d3],12 -> d0
    a.e(0xa0, 0x03); a.br(0xc4, "f_lvok"); a.e(0x00)           # cmp 3,d0 ; bcs ok ; clr d0   (0..2 only)
    a.L("f_lvok")
    a.imm(0xdc, ST)
    a.e(0xf8, 0x04, 0x10); a.e(0xa1); a.br(0xc8, "f_same")     # mov (16,a0),d1 ; cmp d0,d1 ; beq same
    a.e(0x04)                                                  # level changed: clear index, dropped, flushed,
    for o in (8, 12, 20, 24, 28):                              #   seq, passes / fails
        a.e(0xf8, 0x14, o)
    a.e(0xf8, 0x10, 0x10)                                      # mov d0,(16,a0)   level last
    a.L("f_same")
    x = "f_x" if fixes else "f_out"                            # early exits (f_x: a near jmp BACK, fixes only)
    a.e(0xa0, 0x00); a.br(0xc8, x)                             # Off: nothing
    a.e(0xf8, 0x00, 0x08); a.e(0xf8, 0x04, 0x14); a.e(0xa1); a.br(0xc8, x)     # index == flushed: out
    a.e(0xf8, 0x64, 0x1e); a.e(0xa5, FAIL_CAP); a.br(0xc6, x)                   # movhu (30,a0),d1 ; >= cap: out
    a.e(0xf8, 0x64, 0x1c); a.e(0x29, 0x01); a.e(0xf8, 0x74, 0x1c)               # passes += 1
    a.e(0xa5, FLUSH_GAP); a.br(0xc4, x)                        # passes < gap: out
    if fixes:
        a.br(0xca, "f_go"); a.L("f_x"); a.jmp(BACK); a.L("f_go")
    a.imm(0xdc, path_va); a.imm(0xdd, mode_va)                 # mov PATH,a0 ; mov MODE,a1
    a.call(FOPEN, 0x00, 4)                                     # -> a0 = handle or 0
    a.e(0xf1, 0xd0); a.e(0xa0, 0x00); a.br(0xc9, "f_open")     # mov a0,d0 ; cmp 0,d0 ; bne open
    a.imm(0xdc, ST); a.e(0xf8, 0x64, 0x1e); a.e(0x29, 0x01); a.e(0xf8, 0x74, 0x1e)   # fails += 1
    a.br(0xca, "f_out")
    a.L("f_open")
    a.e(0xf1, 0xe1)                                            # mov d0,a1   handle
    a.imm(0xdc, ST)
    a.e(0xf8, 0x34, 0x20)                                      # mov a1,(32,a0)   keep the handle
    a.e(0xf8, 0x04, 0x08)                                      # mov (8,a0),d1   n = index snapshot
    if fixes:                                                  # n := min(n, CAP)   (cross-core overshoot)
        a.imm(0xc9, CAP + 1); a.br(0xc4, "f_ncap")             # cmp CAP+1,d1 ; bcs ok
        a.imm(0xcd, CAP)                                       # mov CAP,d1
        a.L("f_ncap")
    a.e(0xf8, 0x14, 0x14)                                      # flushed := n
    a.e(0x55); a.e(0xe5); a.e(0x29, HDR)                       # bytes = 48 + 8 n   (asl2 ; add d1,d1 ; add 48)
    a.e(0x80, 0x01)                                            # mov 1,d0   (size 1, count = bytes)
    a.call(FWRITE, 0xf0, 24)                                   # fwrite(ST, 1, bytes, handle)
    a.imm(0xdc, ST); a.e(0xf8, 0x20, 0x20)                     # mov ST,a0 ; mov (32,a0),a0
    a.call(FCLOSE, 0xb0, 16)                                   # fclose(handle)
    if fixes:
        a.imm(0xdc, ST); a.e(0x04); a.e(0xf8, 0x14, 0x1c)      # passes := 0 and failed opens := 0
    else:
        a.imm(0xdc, ST); a.e(0x04); a.e(0xf8, 0x74, 0x1c)      # passes := 0
    a.L("f_out")
    a.jmp(BACK)
