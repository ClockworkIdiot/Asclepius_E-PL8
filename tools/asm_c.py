#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
# Copyright (C) 2026 ClockworkIdiot
"""Block C: in-camera Contrast on looks (project doc 78). Hand-assembled, checked with objdump and by emulation.
Entered from the look engine (look_engine.py, TINTED) with (4,sp) = L, the look's T2 ; (8,sp) = free ; a3 = ctx12 ; d3 = ctx.
Leaves to BAIL (nothing done, stack as on entry) or EXIT (the finished curve is in the job's buffer and the pointer on it).
Applies: T2'[i] = L[C0^-1(Cc[i])] (linear interpolation), Cc / C0 = stock ROM curve of the base mode at the current
contrast / at contrast 0 (replica of the selector's contrast tail 0x7dde81b0..82ae, cross-checked against the real
selector 0x7dde7e1f on the live object, read only). Written into the stock buffer ctx12+4660 only; (4656)=buffer;
post (tone control) 0x7ddbb83b only when stock's gate 0x7ddbb4f0((948,obj)) is true. No global state, no live writes."""
import struct

VA = 0x7d9b7c20


def contrast(BAIL, EXIT, VA0=VA):
    """-> machine code of block C at VA0"""
    SEL, EA9FD, POSTT, POST = 0x7dde7e1f, 0x7ddea9fd, 0x7ddbb4f0, 0x7ddbb83b
    OFFTAB = 0x7df2b434
    DEF0, C4C = 0x7df1dc24, 0x7df24c2e
    DT = [0x7df25a2e, 0x7df25c2e, 0x7df2502e, 0, 0x7df24e2e, 0x7df25e2e]     # contrast index -3..2 (0: ea9fd ? 4c2e : DEFAULT)
    PT = [0x7df2602e, 0x7df2622e, 0x7df2642e, 0x7df2662e, 0x7df2682e]       # Portrait -2..2
    FR = 28                                    # frame: (0) callee ret slot, (4) flag, (8) Cc, (12) C0/off, (16) ctx, (20) J, (24) CNT
    L_, DESC_ = FR + 4, FR + 8                 # X's (4,sp)/(8,sp)
    code = bytearray(); labels = {}; fix = []
    def e(*b): code.extend(b)
    def here(): return VA0 + len(code)
    def lab(n): assert n not in labels, n; labels[n] = here()
    def br8(op, n): fix.append(("8", len(code), n, here())); e(op, 0)
    def jmp16(n): fix.append(("16", len(code), n, here())); e(0xcc, 0, 0)
    def jmp32(t): a = here(); e(0xdc, *struct.pack("<i", t - a))
    def call32(t, regs, imm): a = here(); e(0xdd, *struct.pack("<i", t - a), regs, imm)
    def call16l(n, regs, imm): fix.append(("16", len(code), n, here())); e(0xcd, 0, 0, regs, imm)
    def mova(r, v): e(0xfc, 0xdc + r, *struct.pack("<I", v))
    def cmpd32(r, v): e(0xfc, 0xc8 + r, *struct.pack("<I", v))
    BEQ, BNE, BGT, BGE, BLE, BLT, BCS, BHI, BCC, BLS, BRA = 0xc8, 0xc9, 0xc1, 0xc2, 0xc3, 0xc0, 0xc4, 0xc5, 0xc6, 0xc7, 0xca

    # ---------------- entry ----------------
    e(0xf8, 0xfe, 0x100 - FR)                  # add -28,sp
    e(0xf1, 0xee)                              # mov d3,a2
    e(0xf8, 0x2a, 0x04)                        # mov (4,a2),a2          a2 = obj
    e(0xfa, 0x02, 0xbc, 0x03); e(0xa0, 0x00); br8(BNE, "bail0")      # (956,obj) != 0 -> stock uses its own curve
    e(0xf8, 0x42, 0x08); e(0xa0, 0x00); br8(BNE, "bail0")            # movbu (8,a2),d0   mode word byte 8 == 0
    e(0xf8, 0x42, 0x09); e(0xa0, 0x00); br8(BNE, "bail0")            # movbu (9,a2),d0   byte 9 == 0
    e(0xf8, 0x66, 0x0a)                                             # movhu (10,a2),d1  d1 = mode (1..5)
    e(0x84); e(0x28, 0xff); e(0xa0, 0x04); br8(BHI, "bail0")         # mov d1,d0 ; add -1,d0 ; cmp 4,d0 ; bhi (mov Dm,Dn = 0x80|m<<2|n)
    e(0xfa, 0x62, 0x28, 0x04); e(0xfa, 0xc8, 0x01, 0x01); br8(BEQ, "bail0")   # (1064) == 257
    e(0xf8, 0x62, 0x0c); cmpd32(0, 0xf00d); br8(BEQ, "bail0"); cmpd32(0, 0xf012); br8(BEQ, "bail0")   # (12)
    br8(BRA, "g1")
    lab("bail0")
    e(0xf8, 0xfe, FR); jmp32(BAIL)                                  # add 28,sp ; -> v17 path
    lab("g1")
    e(0xfa, 0x42, 0x24, 0x04); e(0x28, 0xff); e(0xa0, 0x02); br8(BLS, "bail")   # (1060) in 1..3
    e(0xfa, 0x42, 0x23, 0x04); e(0x28, 0xff); e(0xa0, 0x01); br8(BHI, "g5")     # (1059) in 1..2 ?
    e(0xf8, 0x62, 0x0c)                                             # movhu (12,a2),d0
    for v in (0xa000, 0xa400, 0xa800, 0xa900): cmpd32(0, v); br8(BEQ, "bail")
    lab("g5")
    e(0xfa, 0x42, 0x18, 0x04); e(0x10)                              # movbu (1048,a2),d0 ; extb d0   gradation
    e(0xa0, 0x01); br8(BEQ, "bail"); e(0xa0, 0xff); br8(BEQ, "bail"); e(0xa0, 0x02); br8(BEQ, "bail")
    e(0xfa, 0x4a, 0x17, 0x04); e(0x12)                              # movbu (1047,a2),d2 ; extb d2    contrast c
    e(0xaa, 0x00); br8(BNE, "cont")
    lab("bail")
    e(0xf8, 0xfe, FR); jmp32(BAIL)                                  # add 28,sp ; -> v17 path
    lab("cont")
    mova(0, OFFTAB); e(0x84); e(0x28, 0xff)                         # a0 = table ; mov d1,d0 ; add -1,d0  (idx = mode-1)
    e(0xf4, 0x00); e(0x10)                                          # movbu (d0,a0),d0 ; extb d0    off
    e(0x42, 0x0c)                                                   # mov d0,(12,sp)   off
    e(0xe8)                                                         # add d2,d0        s = off + c
    call16l("rep", 0x00, 0x04); e(0x43, 0x08)                       # Cc_rep -> (8,sp)
    e(0x58, 0x0c)                                                   # mov (12,sp),d0   off
    call16l("rep", 0x00, 0x04); e(0x43, 0x0c)                       # C0 -> (12,sp)
    e(0x58, 0x08); e(0xf1, 0x90); br8(BEQ, "bail")                  # Cc == C0 -> nothing to do
    # cross-check against the real selector (read only): flag must stay 0 and the result must equal Cc_rep
    e(0x00); e(0xf8, 0x92, 0x04)                                    # clr d0 ; movbu d0,(4,sp)
    e(0x98); e(0x3d); e(0x21, 0x04)                                 # mov a2,a0 ; mov sp,a1 ; add 4,a1
    call32(SEL, 0xf0, 0x18)                                         # a0 = selector(obj, &flag)
    e(0xf8, 0xb8, 0x04); e(0xa0, 0x00); br8(BNE, "bail")            # movbu (4,sp),d0
    e(0x58, 0x08); e(0xf1, 0x90); br8(BNE, "bail")                  # mov (8,sp),d0 ; cmp a0,d0
    # ---------------- T2' into the stock buffer ----------------
    e(0x4e, 0x10)                                                   # mov d3,(16,sp)   ctx
    e(0x00); e(0x42, 0x14)                                          # J = 0
    e(0x2c, 0x00, 0x01); e(0x42, 0x18)                              # CNT = 256
    e(0x5c, L_)                                                     # mov (32,sp),a0   L
    e(0x5d, 0x0c)                                                   # mov (12,sp),a1   C0
    e(0x5e, 0x08)                                                   # mov (8,sp),a2    Cc
    e(0xf1, 0xef); e(0xf8, 0x2f, 0x0c); e(0xfa, 0xd3, 0x34, 0x12)    # a3 = (12,ctx) + 4660
    lab("loop")
    e(0xf0, 0x62)                                                   # movhu (a2),d0    v = Cc[i]
    e(0xf0, 0x69); e(0xa8); br8(BHI, "notlow")                      # movhu (a1),d2 ; cmp d2,d0 ; bhi
    e(0xf0, 0x68); br8(BRA, "store")                                # movhu (a0),d2    L[0]
    lab("notlow")
    e(0xfa, 0x69, 0xfe, 0x01); e(0xa8); br8(BCS, "mid")             # movhu (510,a1),d2 ; v < C0[255] ?
    e(0xfa, 0x68, 0xfe, 0x01); br8(BRA, "store")                    # movhu (510,a0),d2  L[255]
    lab("mid")
    e(0x59, 0x14)                                                   # mov (20,sp),d1   j*2
    e(0xf4, 0xa5); e(0xa8); br8(BCC, "fwd"); e(0x04)                # movhu (d1,a1),d2 ; v >= C0[j] ? else j = 0
    lab("fwd")
    e(0x29, 0x02); e(0xf4, 0xa5); e(0xa8); br8(BCC, "fwd")          # add 2,d1 ; movhu (d1,a1),d2 ; while v >= C0[j+1]
    e(0x29, 0xfe); e(0x46, 0x14)                                    # add -2,d1 ; mov d1,(20,sp)
    e(0xf4, 0xb5); e(0xf1, 0x0c); e(0xf1, 0x0e)                     # movhu (d1,a1),d3 ; sub d3,d0 (num) ; sub d3,d2 (den)
    e(0xf4, 0xb4)                                                   # movhu (d1,a0),d3   L[j]
    e(0x29, 0x02); e(0xf4, 0x94); e(0xf1, 0x0d)                     # add 2,d1 ; movhu (d1,a0),d1 ; sub d3,d1  (Ld)
    e(0xf2, 0x51); e(0xf2, 0x79); e(0xed)                           # mulu d0,d1 ; divu d2,d1 ; add d3,d1
    e(0x86)                                                         # mov d1,d2
    lab("store")
    e(0xf0, 0x7b); e(0x22, 0x02); e(0x23, 0x02)                     # movhu d2,(a3) ; add 2,a2 ; add 2,a3
    e(0x58, 0x18); e(0x28, 0xff); e(0x42, 0x18); br8(BNE, "loop")  # CNT--
    # ---------------- tail: post (tone control) as stock gates it, then point (4656) at the buffer ----------------
    e(0x5b, 0x10)                                                   # mov (16,sp),d3   ctx
    e(0xf1, 0xec); e(0xf8, 0x20, 0x04); e(0xfa, 0x20, 0xb4, 0x03)    # a0 = (948,(4,ctx))
    call32(POSTT, 0x00, 0x00)
    e(0x14); e(0xa0, 0x00); br8(BEQ, "nopost")
    e(0xf1, 0xec); e(0xf8, 0x20, 0x0c); e(0xfa, 0xd0, 0x34, 0x12)    # a0 = (12,ctx) + 4660
    e(0x95, 0x3c); e(0xf1, 0x6d)                                    # mov 60,a1 ; add d3,a1
    call32(POST, 0xf0, 0x10)
    lab("nopost")
    e(0xf1, 0xec); e(0xf8, 0x2c, 0x0c)                              # a3 = (12,ctx)
    e(0x9d); e(0xfa, 0xd1, 0x34, 0x12); e(0xfa, 0x37, 0x30, 0x12)    # a1 = a3 + 4660 ; mov a1,(4656,a3)
    e(0xf8, 0xfe, FR); jmp32(EXIT)                                  # add 28,sp ; -> 0x7d9b0496 (stock 5592 reset, ret)
    # ---------------- rep: d0 = index s, d1 = mode, a2 = obj -> a0 = curve; clobbers d0, a0 ----------------
    lab("rep")
    e(0xa5, 0x04); br8(BNE, "rdef")
    e(0xa0, 0xfe); br8(BGE, "rp1"); e(0x80, 0xfe)
    lab("rp1"); e(0xa0, 0x02); br8(BLE, "rp2"); e(0x80, 0x02)
    lab("rp2"); e(0x28, 0x02); e(0x54); fix.append(("abs", len(code) + 2, "PT", 0)); mova(0, 0); e(0xf3, 0x80); e(0xdf, 0x00, 0x04)
    lab("rdef")
    e(0xa0, 0xfd); br8(BGE, "rd1"); e(0x80, 0xfd)
    lab("rd1"); e(0xa0, 0x02); br8(BLE, "rd2"); e(0x80, 0x02)
    lab("rd2"); e(0xa0, 0x00); br8(BNE, "rd3")
    e(0x98); call32(EA9FD, 0x00, 0x00)                              # mov a2,a0 ; ea9fd(obj)
    mova(0, DEF0); e(0xa0, 0x00); br8(BEQ, "rret"); mova(0, C4C)
    lab("rret"); e(0xdf, 0x00, 0x04)
    lab("rd3"); e(0x28, 0x03); e(0x54); fix.append(("abs", len(code) + 2, "DT", 0)); mova(0, 0); e(0xf3, 0x80); e(0xdf, 0x00, 0x04)
    while len(code) % 4: e(0xff)
    lab("DT"); code.extend(struct.pack("<6I", *DT))
    lab("PT"); code.extend(struct.pack("<5I", *PT))
    for kind, at, n, va in fix:
        t = labels[n]
        if kind == "8":
            d = t - va; assert -128 <= d < 128, (n, d); code[at + 1] = d & 0xff
        elif kind == "16":
            d = t - va; assert -32768 <= d < 32768; code[at + 1:at + 3] = struct.pack("<h", d)
        else:
            code[at:at + 4] = struct.pack("<I", t)
    return bytes(code)
