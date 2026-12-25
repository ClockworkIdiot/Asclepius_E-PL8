#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
# Copyright (C) 2026 ClockworkIdiot
"""mn103asm.py: a small text assembler for the MN103 / AM33 instructions our caves use (objdump syntax).

    a = TextAsm(va, symbols); a.text('''loop: mov (a0),d0 ...'''); code = a.done()

- One instruction per line; `;` or `#` starts a comment; `name:` defines a label; labels and symbols can be used wherever a number can,
  with + and - ("mov TAB+4,a0", "cmp MAGIC,d0"). `call name,[regs],n` and `jmp name` always use the 32-bit form.
- Conditional branches use the short form when it reaches, else the inverse branch over a 32-bit jmp (decided by iteration).
- Data: .byte, .half, .word (comma lists, numbers or symbols), .align n (nop filled, as code), .zero n, .asciz "text".
Every instruction is checked against objdump by the generators' round-trip test (roundtrip()), so an encoding error cannot
pass silently: the disassembly of the output must give the same instructions back.
"""
import re, struct, subprocess

D = {"d0": 0, "d1": 1, "d2": 2, "d3": 3}
A = {"a0": 0, "a1": 1, "a2": 2, "a3": 3}
REGBIT = {"d2": 0x80, "d3": 0x40, "a2": 0x20, "a3": 0x10}
BCC = {"blt": 0xc0, "bgt": 0xc1, "bge": 0xc2, "ble": 0xc3, "bcs": 0xc4, "bhi": 0xc5, "bcc": 0xc6, "bls": 0xc7, "beq": 0xc8, "bne": 0xc9, "bra": 0xca}
INV = {"blt": "bge", "bge": "blt", "bgt": "ble", "ble": "bgt", "bcs": "bcc", "bcc": "bcs", "bhi": "bls", "bls": "bhi", "beq": "bne", "bne": "beq"}
s8 = lambda v: -128 <= v <= 127
s16 = lambda v: -32768 <= v <= 32767
u32 = lambda v: struct.pack("<I", v & 0xffffffff)
u16 = lambda v: struct.pack("<H", v & 0xffff)


class TextAsm:
    def __init__(s, va, sym=None, tight=False):          # tight (v40c on): short branches wherever they reach; False = as v39a / v40b were built
        s.va, s.sym, s.items, s.lab, s.tight = va, dict(sym or {}), [], {}, tight

    def text(s, src):
        for ln in src.splitlines():
            ln = re.split(r"\s*[;#]", ln, maxsplit=1)[0] if '"' not in ln else ln
            ln = ln.strip()
            while True:
                m = re.match(r"([A-Za-z_]\w*):\s*(.*)$", ln)
                if not m: break
                s.items.append(("label", m.group(1))); ln = m.group(2)
            if ln: s.items.append(("ins", ln))
        return s

    def num(s, t):
        t = t.strip(); tot = 0
        parts = re.findall(r"([+-]?)\s*([A-Za-z_]\w*|0x[0-9a-fA-F]+|\d+)", t)
        assert "".join(a + b for a, b in parts) == t.replace(" ", ""), t
        for sg, x in parts:
            v = int(x, 0) if x[0].isdigit() else s.lab[x] if x in s.lab else s.sym[x]
            tot += -v if sg == "-" else v
        return tot

    def isfixed(s, t):          # an operand whose size must not change between passes (labels are 32-bit)
        return any(x in s.lab or x in s.allab for x in re.findall(r"[A-Za-z_]\w*", t))

    def enc(s, ins, pc, long):
        mn, _, ops = ins.partition(" "); ops = ops.strip()
        if mn[0] == ".":
            if mn == ".align": return b"\xcb" * (-pc % s.num(ops))
            if mn == ".zero": return bytes(s.num(ops))
            if mn == ".asciz": return ops.strip()[1:-1].encode("ascii") + b"\0"
            v = [s.num(x) for x in ops.split(",")]
            return b"".join({".byte": lambda x: bytes([x & 0xff]), ".half": u16, ".word": u32}[mn](x) for x in v)
        o = [x.strip() for x in re.split(r",(?![^(\[]*[)\]])", ops)] if ops else []
        bad = lambda: (_ for _ in ()).throw(ValueError("cannot assemble: " + ins))
        if mn in BCC:
            d = s.num(o[0]) - pc
            if not long and s8(d): return bytes([BCC[mn], d & 0xff])
            if not long: return None
            if mn == "bra": return b"\xdc" + u32(d)
            return bytes([BCC[INV[mn]], 7]) + b"\xdc" + u32(d - 2)
        if mn == "nop": return b"\xcb"
        if mn == "jmp":
            m = re.fullmatch(r"\((a\d)\)", o[0])
            return bytes([0xf0, 0xf4 | A[m.group(1)]]) if m else b"\xdc" + u32(s.num(o[0]) - pc)
        if mn == "calls":
            m = re.fullmatch(r"\((a\d)\)", o[0]); return bytes([0xf0, 0xf0 | A[m.group(1)]])
        if mn in ("call", "ret", "retf"):
            rg = 0
            for r in o[-2].strip("[]").split(","):
                if r: rg |= REGBIT[r.strip()]
            n = s.num(o[-1]); assert 0 <= n < 256 and n % 4 == 0 and n >= 4 * bin(rg).count("1"), ins
            if mn == "call": return b"\xdd" + u32(s.num(o[0]) - pc) + bytes([rg, n])
            return bytes([0xdf if mn == "ret" else 0xde, rg, n])
        if mn == "clr": return bytes([D[o[0]] << 2])
        if mn == "inc": return bytes([(0x40 if o[0] in D else 0x41) | {**D, **A}[o[0]] << 2])
        if mn == "inc4": return bytes([0x50 | A[o[0]]])
        if mn == "not": return bytes([0xf2, 0x30 | D[o[0]]])
        if mn in ("extb", "extbu", "exth", "exthu"): return bytes([{"extb": 0x10, "extbu": 0x14, "exth": 0x18, "exthu": 0x1c}[mn] | D[o[0]]])
        if mn == "asl2": return bytes([0x54 | D[o[0]]])
        if mn in ("asl", "lsr", "asr"):
            k = {"asl": 0, "lsr": 4, "asr": 8}[mn]; n = D[o[1]]
            if o[0] in D: return bytes([0xf2, {"asl": 0x90, "lsr": 0xa0, "asr": 0xb0}[mn] | D[o[0]] << 2 | n])
            return bytes([0xf8, 0xc0 + k | n, s.num(o[0])])
        if mn in ("mul", "mulu"): return bytes([0xf2, {"mul": 0x40, "mulu": 0x50}[mn] | D[o[0]] << 2 | D[o[1]]])
        if mn in ("and", "or", "xor", "btst"):
            n = D[o[1]]
            if o[0] in D: return bytes([0xf2, {"and": 0, "or": 0x10, "xor": 0x20}[mn] | D[o[0]] << 2 | n])
            v = s.num(o[0]) & 0xffffffff; k = {"and": 0xe0, "or": 0xe4, "xor": 0xe8, "btst": 0xec}[mn] | n
            if v < 256 and mn != "xor": return bytes([0xf8, k, v])
            return bytes([0xfa, k]) + u16(v) if v < 65536 else bytes([0xfc, k]) + u32(v)
        if mn == "sub":
            if o[0] in D and o[1] in D: return bytes([0xf1, D[o[0]] << 2 | D[o[1]]])
            if o[0] in D and o[1] in A: return bytes([0xf1, 0x20 | D[o[0]] << 2 | A[o[1]]])
            bad()
        if mn == "add":
            x, y = o
            if x in D and y in D: return bytes([0xe0 | D[x] << 2 | D[y]])
            if x in A and y in D: return bytes([0xf1, 0x50 | A[x] << 2 | D[y]])
            if x in D and y in A: return bytes([0xf1, 0x60 | D[x] << 2 | A[y]])
            if x in A and y in A: return bytes([0xf1, 0x70 | A[x] << 2 | A[y]])
            v = s.num(x); fx = s.isfixed(x)
            if y == "sp": assert s8(v), ins; return bytes([0xf8, 0xfe, v & 0xff])
            r = D[y] if y in D else A[y]
            if s8(v) and not fx: return bytes([(0x28 if y in D else 0x20) | r, v & 0xff])
            k = (0xc0 if y in D else 0xd0) | r
            return bytes([0xfa, k]) + u16(v) if s16(v) and not fx else bytes([0xfc, k]) + u32(v)
        if mn == "cmp":
            x, y = o
            if x in D and y in D: assert x != y; return bytes([0xa0 | D[x] << 2 | D[y]])
            if x in A and y in A: assert x != y; return bytes([0xb0 | A[x] << 2 | A[y]])
            if x in D and y in A: return bytes([0xf1, 0xa0 | D[x] << 2 | A[y]])
            if x in A and y in D: return bytes([0xf1, 0x90 | A[x] << 2 | D[y]])
            v = s.num(x)
            if y in D:
                r = D[y]
                if s8(v): return bytes([0xa0 | r << 2 | r, v & 0xff])
                return bytes([0xfa, 0xc8 | r]) + u16(v) if s16(v) else bytes([0xfc, 0xc8 | r]) + u32(v)
            r = A[y]
            return bytes([0xb0 | r << 2 | r, v]) if 0 <= v < 256 else bytes([0xfc, 0xd8 | r]) + u32(v)
        if mn in ("mov", "movbu", "movhu"):
            x, y = o; R = {**D, **A}
            if x in R and y in R:
                if x in D and y in D: assert x != y, ins; return bytes([0x80 | D[x] << 2 | D[y]])
                if x in A and y in A: assert x != y, ins; return bytes([0x90 | A[x] << 2 | A[y]])
                return bytes([0xf1, 0xd0 | A[x] << 2 | D[y]]) if x in A else bytes([0xf1, 0xe0 | D[x] << 2 | A[y]])
            if x == "sp": return bytes([0x3c | A[y]])
            if x == "mdr": return bytes([0xf2, 0xe0 | D[y]])
            if y == "mdr": return bytes([0xf2, 0xf2 | D[x] << 2])
            ld = x[0] == "("; mem, r = (x, y) if ld else (y, x)
            if mem[0] == "(":
                m = re.fullmatch(r"\((?:(.+),)?\s*(a\d|sp)\)", mem)
                if m:
                    off = s.num(m.group(1)) if m.group(1) else 0; b = m.group(2)
                    if b == "sp":
                        assert 0 <= off < 256, ins
                        if mn == "mov": return bytes([(0x58 if r in D else 0x5c) | R[r] if ld else (0x42 if r in D else 0x43) | R[r] << 2, off])
                        k = {"movbu": 0xb8, "movhu": 0xbc}[mn] | D[r] if ld else {"movbu": 0x92, "movhu": 0x93}[mn] | D[r] << 2
                        return bytes([0xf8, k, off])
                    n = R[r] << 2 | A[b]
                    if mn == "mov":
                        if off == 0:
                            if r in D: return bytes([(0x70 if ld else 0x60) | n])
                            return bytes([0xf0, (0x00 if ld else 0x10) | n])
                        k = (0x00 if ld else 0x10) if r in D else (0x20 if ld else 0x30)
                    else:
                        k = {"movbu": 0x40, "movhu": 0x60}[mn] + (0 if ld else 0x10)
                        if off == 0: return bytes([0xf0, k | n])
                    if s8(off): return bytes([0xf8, k | n, off & 0xff])
                    assert s16(off), ins; return bytes([0xfa, k | n]) + u16(off)
                v = s.num(mem[1:-1])                                            # absolute, always 32 bits
                if mn == "mov":
                    k = (0xa4 if r in D else 0xa0) | R[r] if ld else (0x81 if r in D else 0x80) | R[r] << 2
                else:
                    k = {"movbu": 0xa8, "movhu": 0xac}[mn] | D[r] if ld else {"movbu": 0x82, "movhu": 0x83}[mn] | D[r] << 2
                return bytes([0xfc, k]) + u32(v)
            v = s.num(x); fx = s.isfixed(x)
            if y in D:
                r = D[y]
                if s8(v) and not fx: return bytes([0x80 | r << 2 | r, v & 0xff])
                return bytes([0x2c | r]) + u16(v) if s16(v) and not fx else bytes([0xfc, 0xcc | r]) + u32(v)
            r = A[y]
            if 0 <= v < 256 and not fx: return bytes([0x90 | r << 2 | r, v])
            return bytes([0x24 | r]) + u16(v) if 0 <= v < 65536 and not fx else bytes([0xfc, 0xdc | r]) + u32(v)
        bad()

    def done(s):
        s.allab = {x for k, x in s.items if k == "label"}
        assert len(s.allab) == sum(k == "label" for k, _ in s.items), "duplicate label"
        assert not s.allab & set(s.sym), s.allab & set(s.sym)
        s.lab = {x: s.va for x in s.allab}; longs = set()
        for rnd in range(60):
            pc, lab, out, chg = s.va, {}, [], False
            for i, (k, x) in enumerate(s.items):
                if k == "label": lab[x] = pc; continue
                b = s.enc(x, pc, i in longs)
                if b is None and s.tight and rnd < 4: chg = True; b = b"\0\0"      # labels not settled yet: assume it will reach
                if b is None: longs.add(i); chg = True; b = s.enc(x, pc, True)
                out.append((pc, x, b)); pc += len(b)
            if lab == s.lab and not chg: break
            s.lab = lab
        else: raise ValueError("no fixed point")
        s.out = out
        return b"".join(b for _, _, b in out)

    def addr(s, n): return s.lab[n]


def roundtrip(a, objdump):
    """Disassemble the output and compare instruction by instruction (addresses, lengths and operands) with the source."""
    import tempfile, os
    code = b"".join(b for _, _, b in a.out)
    f = tempfile.NamedTemporaryFile(delete=False); f.write(code); f.close()
    n = 0
    regs = lambda t: [r.strip() for r in re.findall(r"\b[da]\d\b|\bsp\b|\bmdr\b", t)]
    try:
        spans = []                                                       # runs of instructions (no data)
        for pc, x, b in a.out:
            if x[0] == ".":
                if b: spans.append(None)
                continue
            if spans and spans[-1]: spans[-1].append((pc, x, b))
            else: spans.append([(pc, x, b)])
        for sp in spans:
            if not sp: continue
            t = subprocess.run([objdump, "-D", "-b", "binary", "-m", "am33-2", "-w", "--adjust-vma=0x%x" % a.va, "--start-address=0x%x" % sp[0][0],
                                "--stop-address=0x%x" % (sp[-1][0] + len(sp[-1][2])), f.name], capture_output=True, text=True).stdout
            dis = {}
            for l in t.splitlines():
                m = re.match(r"\s*([0-9a-f]+):\t([0-9a-f ]+?)\s*\t(.*)$", l)
                if m: dis[int(m.group(1), 16)] = " ".join(m.group(3).split())
            for pc, x, b in sp:
                mn, _, ops = x.partition(" ")
                if mn in BCC:
                    tgt = a.num(ops)
                    if len(b) == 2: want = "%s 0x%x" % (mn, tgt)
                    elif mn == "bra": want = "jmp 0x%x" % tgt
                    else:
                        want = "%s 0x%x" % (INV[mn], pc + 7)
                        assert dis[pc + 2] == "jmp 0x%x" % tgt, (x, dis[pc + 2])
                    assert dis[pc] == want, (hex(pc), x, dis[pc]); n += 1; continue
                got = dis[pc]
                def norm(t):
                    m_, _, o_ = t.partition(" ")
                    out = []
                    for w in re.split(r"([,()\[\]])", o_.replace(" ", "")):
                        if w and w not in ",()[]" and not re.fullmatch(r"[da]\d|sp|mdr", w): w = str((int(w, 0) if re.fullmatch(r"-?(0x)?[0-9a-f]+", w) and not re.search("[g-wyz]", w) else a.num(w)) & 0xffffffff)
                        out.append(w)
                    j = "".join(out)
                    return m_ + " " + re.sub(r"\(0,", "(", j)
                g, w = norm(got), norm(x)
                if mn == "ret" or mn == "retf" or mn == "call": pass
                assert g == w, (hex(pc), x, got, g, w); n += 1
    finally: os.unlink(f.name)
    return n
