# SPDX-License-Identifier: GPL-3.0-only
# Copyright (C) 2026 ClockworkIdiot
"""Look fitter for the E-PL8 mod: turns a LUT (.cube) into the numbers of a look (matrix, T3, T2). Needs only numpy.

Target:  the LUT applied to the camera's own Natural picture.
Base:    every stock mode is fitted and ranked. result["recommended"] is the proposal, result["fits"][mode] holds each finished look,
         so a user can pick another base without a new fit. Neutral LUTs are fitted on Monotone (colour bases stay available).
Model:   look_model.py. Known differences between model and camera, measured on the stock modes (patches.npz), are taken into
         account by the share CARRY (project doc 156).
"""
import numpy as np

import look_model as O

COLOUR = ("Natural", "Vivid", "Portrait", "Muted")
WORD = {m: w for w, m in O.BASE_MODE.items()}
CARRY = .3
MARGIN = dict(Natural=0., Vivid=.05, Portrait=.05, Muted=.20)      # how much better than Natural a base has to be
WEIGHT = dict(grey=3., same=0., near=1., natural=1., skin=3., cube=.1, strong=.1, holdout=0., corner=0.)
BLACK_REDUCED, BLACK_TAPER = 40, 3                                  # "Reduced" blacks: first T3 point at most 40 of 1023 (doc 66)
NEUTRAL = 1.0                                                       # a LUT whose largest output chroma (Lab) is below this is black and white
KNOTS = np.array([0, .02, .05, .09, .14, .2, .27, .35, .44, .53, .62, .71, .8, .88, .95, 1.])
XYZ = np.array([[.4124564, .3575761, .1804375], [.2126729, .7151522, .0721750], [.0193339, .1191920, .9503041]])


# ---- LUT and colour difference ----
class CubeError(ValueError):
    pass


def numbers(words):
    if len(words) != 3:
        raise ValueError
    return [float(v) for v in words]


class Cube:
    """a 3D .cube file (red fastest), trilinear"""

    def __init__(self, text):
        self.size, rows, lo, hi = 0, [], [0.] * 3, [1.] * 3
        for k, line in enumerate(text.splitlines(), 1):
            w = line.split("#")[0].split()
            if not w or w[0].upper() == "TITLE":
                continue
            key = w[0].upper()
            try:
                if key == "LUT_1D_SIZE":
                    raise CubeError("it holds a 1D LUT. A .cube file with only a 3D LUT is needed")
                if "VIDEO_RANGE" in key:
                    raise CubeError("this LUT is for video levels (%s). Export it for full range" % key)
                if key == "LUT_3D_SIZE":
                    if self.size:
                        raise CubeError("LUT_3D_SIZE appears twice")
                    self.size = int(w[1])
                    if not 2 <= self.size <= 256:
                        raise CubeError("LUT_3D_SIZE must be from 2 to 256")
                elif key == "DOMAIN_MIN":
                    lo = numbers(w[1:])
                elif key == "DOMAIN_MAX":
                    hi = numbers(w[1:])
                elif key == "LUT_3D_INPUT_RANGE":
                    lo, hi = [float(w[1])] * 3, [float(w[2])] * 3
                elif key[0].isalpha() and key not in ("NAN", "INF", "INFINITY"):
                    continue                                                # a keyword of some program: nothing we need
                else:
                    rows.append(numbers(w))
            except CubeError:
                raise
            except (ValueError, IndexError):
                raise CubeError("line %d cannot be read: %r" % (k, line.strip()[:60])) from None
        n = self.size
        if not n:
            raise CubeError("not a 3D .cube file (no LUT_3D_SIZE)")
        if len(rows) != n ** 3:
            raise CubeError("not a complete 3D .cube file: %d lines of colours instead of %d" % (len(rows), n ** 3))
        self.table, self.lo, self.hi = np.array(rows).reshape(n, n, n, 3), np.array(lo), np.array(hi)
        if not all(np.isfinite(a).all() for a in (self.table, self.lo, self.hi)):
            raise CubeError("not a valid .cube file: it holds values that are not numbers")
        if (self.hi <= self.lo).any():
            raise CubeError("DOMAIN_MAX must be above DOMAIN_MIN")
        if np.abs(self.table).max() > 4:
            raise CubeError("the colours must run from 0 to 1, but this file goes up to %g" % np.abs(self.table).max())

    def __call__(self, rgb):
        n = self.size
        p = np.clip((rgb - self.lo) / (self.hi - self.lo), 0, 1) * (n - 1)
        i = np.minimum(p.astype(int), n - 2)
        f, out = p - i, 0.
        for corner in np.ndindex(2, 2, 2):
            r, g, b = (i + corner).T
            out = out + np.prod(np.where(corner, f, 1 - f), 1)[:, None] * self.table[b, g, r]
        return np.clip(out, 0, 1)


def lab(rgb):
    c = np.clip(rgb, 0, 1)
    t = np.where(c <= .04045, c / 12.92, ((c + .055) / 1.055) ** 2.4) @ XYZ.T / (.95047, 1., 1.08883)
    f = np.where(t > 216 / 24389, np.cbrt(t), (24389 / 27 * t + 16) / 116)
    return np.stack([116 * f[:, 1] - 16, 500 * (f[:, 0] - f[:, 1]), 200 * (f[:, 1] - f[:, 2])], -1)


def de2000(p, q):
    (L1, a1, b1), (L2, a2, b2) = p.T, q.T
    c7 = ((np.hypot(a1, b1) + np.hypot(a2, b2)) / 2) ** 7
    g = 1.5 - .5 * np.sqrt(c7 / (c7 + 25. ** 7))
    C1, C2 = np.hypot(g * a1, b1), np.hypot(g * a2, b2)
    h1, h2 = np.arctan2(b1, g * a1), np.arctan2(b2, g * a2)
    dh = (h2 - h1 + np.pi) % (2 * np.pi) - np.pi
    dh = np.where(C1 * C2 == 0, 0, dh)
    h = np.where(C1 * C2 == 0, h1 + h2, h1 + dh / 2) % (2 * np.pi)
    L, C = (L1 + L2) / 2, (C1 + C2) / 2
    d = np.radians
    T = 1 - .17 * np.cos(h - d(30)) + .24 * np.cos(2 * h) + .32 * np.cos(3 * h + d(6)) - .2 * np.cos(4 * h - d(63))
    sl, sc, sh = 1 + .015 * (L - 50) ** 2 / np.sqrt(20 + (L - 50) ** 2), 1 + .045 * C, 1 + .015 * C * T
    turn = 2 * np.sqrt(C ** 7 / (C ** 7 + 25. ** 7)) * np.sin(d(60) * np.exp(-((np.degrees(h) - 275) / 25) ** 2))
    x, y, z = (L2 - L1) / sl, (C2 - C1) / sc, 2 * np.sqrt(C1 * C2) * np.sin(dh / 2) / sh
    return np.sqrt(np.maximum(x * x + y * y + z * z - turn * y * z, 0))


# ---- the camera's matrix rule and its limit ----
def composed(look, camera):
    """look x camera as the firmware does it (stock clean-up of 0x7dde5145), times 2 = the ColorMatrix tag"""
    m = (np.asarray(look).reshape(3, 3) @ np.asarray(camera)) >> 8
    (_, b, c), (d, _, f), (g, h, _) = m.tolist()
    b -= b & 1
    h -= h & 1
    if (d + f) & 1:
        d -= d & 1
        f -= f & 1
    return 2 * np.array([[128 - b - c, b, c], [d, 128 - d - f, f], [g, h, 128 - g - h]])


def spline(x, t):
    """matrix that gives a natural cubic spline through values at the points x, evaluated at t"""
    n, h = len(x), np.diff(x)
    a, r = np.eye(n), np.zeros((n, n))
    for i in range(1, n - 1):
        a[i, i - 1:i + 2] = h[i - 1], 2 * (h[i - 1] + h[i]), h[i]
        r[i, i - 1:i + 2] = 6 / h[i - 1], -6 / h[i - 1] - 6 / h[i], 6 / h[i]
    second, eye = np.linalg.solve(a, r), np.eye(n)
    i = np.clip(np.searchsorted(x, t, "right") - 1, 0, n - 2)
    u, v, w = (t - x[i])[:, None], (x[i + 1] - t)[:, None], h[i][:, None]
    return (v * eye[i] + u * eye[i + 1]) / w + (v ** 3 / w - v * w) * second[i] / 6 + (u ** 3 / w - u * w) * second[i + 1] / 6


# ---- the fitter ----
class Fitter:
    def __init__(self, p0, patches, allowed=None):
        """p0: the user's decoded main program. patches: patches.npz. allowed(matrix of 9) -> bool: the builder's range check"""
        self.model, self.allowed = O.Model(p0), allowed or (lambda look: True)
        d = {k: patches[k] for k in ("raw", "wb", "camera", "kind", *O.LUMA)}
        self.kind, self.camera = d["kind"], d["camera"]
        self.u = (d["raw"] - O.OFFSET) * d["wb"]                    # white-balanced sensor values
        self.stock = {m: d[m] / 255. for m in O.LUMA}
        tag = composed(np.eye(3, dtype=int) * 256, self.camera) / 256
        self.v = self.u @ tag.T
        self.carry = {}
        for m in O.LUMA:
            seen = self.stock[m]
            clipped = (seen <= 2 / 255) | (seen >= 253 / 255)
            miss = lab(seen) - lab(self.model.render(d["raw"], d["wb"], tag, m))
            self.carry[m] = CARRY * np.where(clipped.any(1)[:, None], 0, miss)
        self.raw, self.wb = d["raw"], d["wb"]
        self.weight = np.array([WEIGHT[k] for k in self.kind])
        self.used = np.flatnonzero(self.weight)
        self.basis = spline(KNOTS, O.X)
        self.tick = None                                            # called after every step of a fit, for a progress bar

    # -- model with loose numbers: matrix 6, T3 27, T2 16
    def forward(self, q, mode, rows, kept):
        """kept: the steps of the last call. Most calls change one number only, so the steps in front of it need not be worked out again"""
        if not np.array_equal(kept.get("matrix"), q[:6]):
            kept.update(matrix=q[:6].copy(), t3=None, tones=self.model.tones(self.v[rows] @ self.matrix(q).T, mode))
        if not np.array_equal(kept["t3"], q[6:33]):
            kept.update(t3=q[6:33].copy(), colours=self.model.colours(kept["tones"], mode, q[6:33].reshape(3, 9) * 1023))
        return self.model.picture(kept["colours"], mode, self.basis @ q[33:] * 1023)

    @staticmethod
    def matrix(q):
        return np.array([[1 - q[0] - q[1], q[0], q[1]], [q[2], 1 - q[2] - q[3], q[3]], [q[4], q[5], 1 - q[4] - q[5]]])

    def solve(self, target, mode, blacks="full", steps=25):
        rows = self.used
        goal, w, carry = target[rows], np.sqrt(self.weight[rows]), self.carry[mode][rows]
        C = np.hypot(goal[:, 1], goal[:, 2])
        hue = np.where(C[:, None] > 1e-6, goal[:, 1:] / np.maximum(C, 1e-6)[:, None], (1., 0.))
        sl = 1 + .015 * (goal[:, 0] - 50) ** 2 / np.sqrt(20 + (goal[:, 0] - 50) ** 2)
        line = np.linspace(0, 1023 / 1024, 9)
        start = np.concatenate([np.zeros(6), np.tile(line, 3), np.interp(KNOTS, O.X, self.model.luma[mode] / 1023)])
        mono = mode == "Monotone"
        free = np.arange(len(start)) if not mono else np.r_[0, 1, 33:len(start)]
        kept = {}

        def spread(q):
            if mono:                                                # three equal rows
                q = q.copy()
                q[2], q[3], q[4], q[5] = 1 - q[0] - q[1], q[1], 1 - q[0] - q[1], q[0]
            return q

        def misfit(q):
            q = spread(q)
            e = lab(self.forward(q, mode, rows, kept)) + carry - goal
            along, across = (e[:, 1:] * hue).sum(1), e[:, 2] * hue[:, 0] - e[:, 1] * hue[:, 1]
            e = np.stack([e[:, 0] / sl, along / (1 + .045 * C), across / (1 + .015 * C)], -1)
            size = np.sqrt((e ** 2).sum(1))
            soft = (1 + (size / 3) ** 2) ** -.25                    # large misses count less than their square
            t3, t2 = q[6:33].reshape(3, 9), q[33:]
            slope = np.diff(t2) / np.diff(KNOTS)
            curve = self.basis @ t2
            tidy = [q[:6] * .5, (t3.mean(0) - line) * 60, np.diff(t3, 2).ravel() * 40, np.diff(slope) * .8,
                    np.minimum(np.diff(t3) - .002, 0).ravel() * 1000, np.minimum(np.diff(curve), 0) * 3000,
                    np.minimum(t3, 0).ravel() * 500, np.maximum(t3 - 1, 0).ravel() * 500]
            if blacks == "reduced":                              # the fit makes up for it with the other points and T2
                tidy.append(np.maximum(t3[:, 0] - (BLACK_REDUCED - 2) / 1023, 0) * 2000)
            return np.concatenate([(e * (w * soft)[:, None]).ravel(), *tidy])

        q, lam = start, 1e-2
        r = misfit(q)
        for _ in range(steps):
            J = np.stack([(misfit(q + np.eye(1, len(q), j)[0] * 1e-4) - r) / 1e-4 for j in free], 1)
            A, g, cost, better = J.T @ J, J.T @ r, r @ r, False
            for _ in range(8):
                step = np.zeros(len(q))
                step[free] = -np.linalg.solve(A + lam * np.diag(np.diag(A) + 1e-6), g)
                r2 = misfit(q + step)
                if r2 @ r2 < cost:
                    better, q, lam = True, q + step, lam * .3
                    break
                lam *= 5
            if not better:
                break
            gain, r = cost - r2 @ r2, r2
            if self.tick:
                self.tick()
            if gain < 2e-4 * cost:
                break
        return spread(q)

    def finish(self, q, mode, blacks):
        """whole numbers as the firmware stores them"""
        m = self.matrix(q)
        matrix, limited = np.round(m * 256).astype(int), False
        calm = np.tile(O.W, (3, 1)) if mode == "Monotone" else np.eye(3)      # Monotone keeps three equal rows
        while not self.allowed(matrix.ravel().tolist()):            # too strong for the colour stage: move towards a calm matrix
            m, limited = calm + (m - calm) * .97, True
            matrix = np.round(m * 256).astype(int)
        t3 = np.maximum.accumulate(np.clip(np.round(q[6:33].reshape(3, 9) * 1023), 0, 1023).astype(int), 1)
        lifted = int(t3[:, 0].max())
        if blacks == "reduced":
            fade = np.maximum(0, 1 - np.arange(9) / BLACK_TAPER)
            t3 = np.maximum.accumulate(t3 - np.round(np.maximum(t3[:, :1] - BLACK_REDUCED, 0) * fade).astype(int), 1)
        t2 = np.maximum.accumulate(np.clip(np.round(self.basis @ q[33:] * 1023), 0, 1023).astype(int))
        return dict(base_mode_word=WORD[mode], matrix=matrix.ravel().tolist(), t3=t3.tolist(), t2=t2.tolist()), lifted, limited

    def predict(self, look):
        """Lab of every patch as the camera should show it"""
        mode = O.BASE_MODE[look["base_mode_word"]]
        tag = composed(look["matrix"], self.camera) / 256
        return lab(self.model.render(self.raw, self.wb, tag, look=look)) + self.carry[mode]

    def score(self, seen, target):
        d = de2000(target, seen)
        s = {k: round(float(d[self.kind == k].mean()), 2) for k in ("grey", "near", "holdout", "skin", "strong")}
        s["rank"] = round(.6 * s["holdout"] + .2 * s["skin"] + .2 * s["grey"], 3)
        return s

    def target(self, lut):
        return lab(lut(self.stock["Natural"]))

    def fit(self, lut, bases=None, blacks="full"):
        """lut: Cube. bases: modes to fit (default: all that make sense). Returns every fit, ranked, and the recommended base"""
        target = self.target(lut)
        usual = self.weight >= 1
        neutral = float(np.hypot(target[usual, 1], target[usual, 2]).max()) < NEUTRAL
        bases = tuple(bases or (("Monotone",) if neutral else COLOUR))
        fits = {}
        for mode in bases:
            look, lifted, limited = self.finish(self.solve(target, mode, blacks), mode, blacks)
            fits[mode] = dict(look=look, score=self.score(self.predict(look), target), lifted_blacks=lifted, matrix_limited=limited)
        order = sorted(fits, key=lambda m: fits[m]["score"]["rank"] + MARGIN.get(m, 0))
        return dict(neutral=neutral, blacks=blacks, recommended=order[0], order=order, fits=fits)
