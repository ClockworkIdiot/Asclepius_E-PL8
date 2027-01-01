# SPDX-License-Identifier: GPL-3.0-only
# Copyright (C) 2026 ClockworkIdiot
"""Own colour model of the E-PL8 (v2, 31 Dec 2026): white-balanced RAW -> JPEG colour, for the five stock picture modes and for looks.
Stages: camera matrix > six colours > gamma > (look: T3) > saturation > weak colours fade in the dark > 12 colour windows
> luma curve (look: T2) > grey and tint for Monotone.
All tables are read from the user's own firmware v1.1 main program (P0, decoded); only addresses and measured constants are here.
Constants fitted on PB020001.ORF developed in the camera at ISO 200: stock modes and 16 looks (project docs 153 to 156). The method and the
reading of the window tables follow the published notes of EPM2Mod (Christopher Fu, MIT); all numbers were measured here on the E-PL8."""
import numpy as np

BASE = 0x7d971020
GAMMA = 0x7df1e024
LUMA = dict(Natural=0x7df24c2e, Vivid=0x7df24c2e, Muted=0x7df2502e, Portrait=0x7df2642e, Monotone=0x7df24c2e)
WINDOWS = dict(Natural=0x7df32a34, Vivid=0x7df32a34, Portrait=0x7df32a34, Muted=0x7df341dc)
SIX = dict(Vivid=(0x7df32208, 0x7df32214), Natural=(0x7df321d8, 0x7df321e4), Muted=(0x7df32238, 0x7df32244),      # saturation, hue; loaded by 0x7dde619a
           Portrait=(0x7df32268, 0x7df32274), Monotone=(0x7df321d8, 0x7df321e4))                                # table order R G B Y C M
SATURATION = dict(Natural=1.0604, Vivid=1.1604, Muted=1.0567, Portrait=1.0453, Monotone=1.0604)
BASE_MODE = {1: "Vivid", 2: "Natural", 3: "Muted", 4: "Portrait", 5: "Monotone"}      # "base_mode_word" of a look
TINT = dict(sepia=(-11, 13))                                                        # Cb, Cr of 255; only sepia is checked
GAIN, OFFSET, CLAMP, RANGE = 4053.5425, -0.5726, 0.4764, 1.0000
CHROMA_UNIT, HUE_UNIT, SAT_UNIT, LIGHT_UNIT, CR = 1.0243, 0.9836, 0.9550, 0.8968, 1.0047
# what one unit (256) of the six colours' saturation and hue does to R, G, B ; hue ring R Y G C B M
MORE = np.array([[2.0943, 0.0185, -0.0166], [0.1634, 0.2498, -1.314], [-0.373, 1.2869, -0.089], [-0.8275, 0.7115, 0.7021], [-0.026, 0.021, 2.0148], [1.3788, -0.0124, 1.2251]])
TURN = np.array([[0.8525, -1.2423, 2.3278], [2.004, -1.2739, 0.4595], [1.2017, -0.5415, -2.0963], [-0.7428, 0.9058, -2.728], [-2.0621, 1.4941, -0.4293], [-1.5003, 0.1831, 1.9226]])
# gamma: small correction (of 1023) by the logarithm of the input ; fading of weak colours by brightness, up to a colourfulness of about FADE_C (of 255)
GAMMA_AT = np.log2(np.array([3, 6, 12, 25, 50, 90, 150, 240, 400, 700, 1300, 2400, 4200.]))
GAMMA_ADD = np.array([-2.48, -5.57, -4.36, -4.46, -5.71, -4.77, -4.22, -3.18, -0.84, 0.03, 2.4, 3.83, 1.19])
FADE_AT = np.array([0, 20, 45, 80, 130, 200, 320, 600, 1023]) / 1023
FADE = np.array([0.2461, 0.3845, 0.5334, 0.6232, 0.7883, 1.0036, 0.9842, 1.0473, 0.9407])
FADE_C = 19.56
W = np.array([.299, .587, .114])
X = np.arange(256) / 255


class Model:
    def __init__(self, p0):
        self.p0 = p0
        self.gamma = self.words(GAMMA, 256)
        self.luma = {m: self.words(a, 256) for m, a in LUMA.items()}
        self.windows = {m: self.read_windows(a) for m, a in WINDOWS.items()}
        self.six = {}
        for m, (sat, hue) in SIX.items():
            sat, hue = (self.words(a, 6, "<i2")[[0, 3, 1, 4, 2, 5]] / 256 for a in (sat, hue))
            self.six[m] = sat[:, None] * MORE + hue[:, None] * TURN

    def words(self, va, n, kind="<u2"):
        return np.frombuffer(self.p0, kind, n, va - BASE).astype(float)

    def read_windows(self, va):
        """12 records of 28 bytes, two groups of five curve arrays (6 records x 16 points), enable mask at +3024"""
        at, groups = va + 336, []
        for _ in range(2):
            g = []
            for kind, size in (("<u4", 4), ("<u4", 4), ("<u2", 2), ("<u2", 2), ("<u2", 2)):
                g.append(np.frombuffer(self.p0, kind, 96, at - BASE).reshape(6, 16).astype(np.int64))
                at += 96 * size
            groups.append(g)
        mask, out = int(self.words(va + 3024, 1, "<u4")[0]), []
        for i in range(12):
            if mask >> i & 1:
                a, b, c4, c5, c6 = (t[i % 6] for t in groups[i // 6])
                curves = [a & 65535, a >> 16, b & 65535, b >> 16, c4, c5, c6]
                out.append((self.words(va + 28 * i, 6), self.words(va + 28 * i + 12, 3, "<i2"),
                            [(c >> 8, ((c & 255) + 128) % 256 - 128) for c in curves]))
        return out

    def window_stage(self, Y, cb, cr, records):
        angle, radius = np.arctan2(cr, cb), np.hypot(cb, cr)
        hue, chroma, luma = angle / (2 * np.pi) * 32768 % 32768, radius * 1023 * CHROMA_UNIT, np.clip(Y, 0, 1) * 1023
        dh, ds, dl = np.zeros((3, len(Y)))
        for (h0, hw, c0, cw, y0, yw), (H, S, V), curves in records:
            a, b = (hue - h0) % 32768 / hw * 16, (chroma - c0) / cw * 16
            inside = (a < 16) & (b >= 0) & (b < 16)
            if yw:
                c = (luma - y0) / yw * 16
                inside &= (c >= 0) & (c < 16)
            k = np.flatnonzero(inside)                           # the curves only for the colours in this window: most of the fitter's time
            if not len(k):
                continue

            def place(t):
                t = np.clip(t[k], 0, 15.999)
                i = t.astype(int)
                return i, t - i

            def at(j, t):
                return (curves[j][0][t[0]] + curves[j][1][t[0]] * t[1]) / 64
            a, b = place(a), place(b)
            by_luma = at(5, place(c)) if yw else 1.
            dh[k] += H * at(1, a) * at(4, b) * by_luma
            ds[k] += S * at(0, a) * at(3, b) * by_luma
            dl[k] += V * at(6, a) * at(2, b) * by_luma
        angle = angle + dh * HUE_UNIT * 2 * np.pi / 32768
        radius = np.maximum(radius + (radius > 0) * ds * SAT_UNIT / 1023, 0)
        return Y + dl * LIGHT_UNIT / 1023, radius * np.cos(angle), radius * np.sin(angle)

    # develop() in three steps, so that the fitter can keep the ones that did not change
    def tones(self, v, mode):
        """six colours and gamma. v: (n, 3) values behind the camera matrix"""
        order, i, move = np.argsort(-v, 1, kind="stable"), np.arange(len(v)), self.six[mode]
        high, mid, low = (v[i, order[:, j]] for j in range(3))
        v = v + (high - mid)[:, None] * move[2 * order[:, 0]] + (mid - low)[:, None] * move[(2 * order[:, 2] + 3) % 6]
        a = np.abs(v)
        return np.interp(a / GAIN, X, self.gamma) + np.interp(np.log2(np.maximum(a, 1)), GAMMA_AT, GAMMA_ADD) * np.minimum(a / 3, 1), v < 0

    def colours(self, tones, mode, t3=None, tint=None):
        """T3, then everything up to the luma curve: brightness and the two colour differences"""
        y, negative = tones
        if t3 is not None:
            y = np.stack([np.interp(y[:, c], np.arange(9) * 128., t3[c]) for c in range(3)], -1)
        y = np.where(negative, -y, y) / 1023                    # negative values keep their sign
        Y = y @ W
        if mode == "Monotone":
            tb, tr = TINT[tint] if tint else (0, 0)
            return Y, np.full(len(Y), tb / 255), np.full(len(Y), tr / 255)
        cb = np.clip((y[:, 2] - Y) * .564 * SATURATION[mode], -CLAMP, CLAMP)
        cr = np.clip((y[:, 0] - Y) * .713 * SATURATION[mode] * CR, -CLAMP, CLAMP)
        keep = 1 - (1 - np.interp(np.clip(Y, 0, 1), FADE_AT, FADE)) * np.exp(-(np.hypot(cb, cr) * 255 / FADE_C) ** 2)
        return self.window_stage(Y, cb * keep, cr * keep, self.windows[mode])

    def picture(self, colours, mode, t2=None):
        """luma curve, then RGB 0..1"""
        Y, cb, cr = colours
        Y = np.interp(np.clip(Y, 0, 1), X, self.luma[mode] if t2 is None else t2) / 1023 * RANGE
        r, b = Y + cr / .713, Y + cb / .564
        return np.clip(np.stack([r, (Y - .299 * r - .114 * b) / .587, b], -1), 0, 1)

    def develop(self, v, mode, t3=None, t2=None, tint=None):
        """v: (n, 3) values behind the camera matrix; t3: 3 x 9 points, t2: 256 points, both of 1023. Returns (n, 3) RGB, 0..1"""
        return self.picture(self.colours(self.tones(v, mode), mode, t3, tint), mode, t2)

    def render(self, raw, wb, matrix, mode=None, look=None, tint=None):
        """raw: (n, 3) values above black; wb: 3 gains; matrix: the ColorMatrix tag / 256 (with a look: the composed one).
        look: an entry of looks_default.json. Returns (n, 3) RGB, 0..1"""
        v = ((raw - OFFSET) * wb) @ np.asarray(matrix).T
        if look:
            return self.develop(v, BASE_MODE[look["base_mode_word"]], look["t3"], look["t2"], tint)
        return self.develop(v, mode, tint=tint)
