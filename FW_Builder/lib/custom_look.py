# SPDX-License-Identifier: GPL-3.0-only
# Copyright (C) 2026 ClockworkIdiot
"""custom_look.py - from a LUT to the numbers of a look: the steps around the fitter (look_fitter.py) that every look goes through,
the 15 default looks (tools/fit_default_looks.py) as well as a user's own (epl8looks.py). Needs numpy. Names, slots and order: look_set.py."""
import copy
import hashlib
import os

import numpy as np

import look_fitter as LF, matrix_range

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PATCHES = os.path.join(ROOT, "looks", "measured", "epl8_patches.npz")
MODES = LF.COLOUR + ("Monotone",)
SWAPS = ((1, 0, 2), (0, 2, 1), (2, 1, 0), (1, 2, 0), (2, 0, 1))      # every order Channel Swap can make
MAX_FILE = 100 << 20
FAIR, POOR = 2.5, 5.0                # mean colour difference (dE2000) from which a match is called rough / poor
UNCHANGED = 256 * np.eye(3, dtype=int)                                # a look's matrix that leaves the camera's own as it is
NAME_FITS = 17                       # characters the cell of the Super Control Panel shows, roughly (seen on the camera with 20)
GREY_MEAN, GREY_MAX = 3.0, 6.5       # a picture with no more colour than this (Lab chroma) counts as black and white: B&W icon (as in epl8_mono.py)


def in_range(m):
    """the builder's limits for a look's matrix as it is"""
    return max(sum(abs(v) for v in m[i:i + 3]) for i in (0, 3, 6)) <= 768 and matrix_range.fits(m)


def in_range_swapped(m):
    """the same, with every Channel Swap, too. A look that fails only here still works: the builder takes the swaps that do not fit off its list"""
    return in_range(m) and all(matrix_range.fits([m[3 * r + p[i]] for r in range(3) for i in range(3)]) for p in SWAPS)


def fitter(p0, allowed=in_range):
    """p0: the decoded main program of the user's firmware"""
    f = LF.Fitter(bytes(p0), np.load(PATCHES), allowed)
    f.traced = {}                                            # for preview: worked out once, 2 to 5 s
    return f


def read_cube(path):
    with open(path, "rb") as f:
        data = f.read(MAX_FILE + 1)
    if len(data) > MAX_FILE:
        raise ValueError("the file is too large for a .cube file")
    if data[:2] in (b"\xff\xfe", b"\xfe\xff"):
        text = data.decode("utf-16", "replace")
    else:
        text = data.decode("utf-8-sig", "replace")                    # only a title or comment can hold anything but ASCII
    if "\0" in text:
        raise ValueError("this is not a text file")
    return LF.Cube(text)


def chroma(lab):
    return np.hypot(lab[:, 1], lab[:, 2])


def one_fit(f, lut, mode, blacks):
    """one job of Fits"""
    return f.fit(lut, (mode,), blacks)["fits"][mode]


class Fits:
    """A LUT fitted on the base modes that make sense for it. result(mode) also fits any other mode when it is asked for.

    blacks: "reduced": a base whose first tone point is above 40 of 1023 is fitted again with that point held at 40 (live view
    noise in dim light, project docs 65 and 66). "full": left as the LUT wants them.
    What to fit is decided in first() and more(): they hand out jobs [(mode, blacks)] and get the results back. Here the jobs are done
    at once, one after the other. With now=False somebody else does them (lib/gui_engine.py: several workers at the same time)."""

    def __init__(self, f, lut, blacks="reduced", bases=None, now=True):
        self.f, self.lut, self.blacks, self.fits = f, lut, blacks, {}
        target, usual = f.target(lut), f.weight >= 1
        self.chroma = float(chroma(target[usual]).max())
        # black and white only if strong colours come out grey, too (a LUT may keep a single colour)
        self.neutral = self.chroma < LF.NEUTRAL and float(chroma(LF.lab(lut(grid()))).max()) < 2 * LF.NEUTRAL
        self.bases = tuple(bases or (("Monotone",) if self.neutral else LF.COLOUR))
        if now:
            self.run(self.first())

    def first(self):
        """the jobs for the bases that make sense, then the order and the proposal"""
        self.keep((yield [(m, "full") for m in self.bases]))
        self.full = dict(self.fits)
        if self.blacks == "reduced":
            if self.lifted(self.ranked()[0]):
                self.keep((yield [(m, "reduced") for m in self.bases]))
            again = [(m, "reduced") for m in self.bases if self.to_reduce(m)]
            if again:
                self.keep((yield again))
        self.order = self.ranked()
        self.recommended = self.order[0]

    def more(self, mode):
        """the jobs for one more base"""
        if mode not in self.fits:
            self.keep((yield [(mode, "full")]))
            self.full[mode] = self.fits[mode]
            if self.to_reduce(mode):
                self.keep((yield [(mode, "reduced")]))

    def run(self, steps):
        try:
            jobs = next(steps)
            while True:
                jobs = steps.send([(m, b, one_fit(self.f, self.lut, m, b)) for m, b in jobs])
        except StopIteration:
            pass

    def ranked(self):
        return sorted(self.fits, key=lambda m: self.fits[m]["score"]["rank"] + LF.MARGIN.get(m, 0))

    def keep(self, results):
        for mode, blacks, v in results:
            self.fits[mode] = dict(v, blacks=blacks)

    def lifted(self, mode):
        return self.fits[mode]["lifted_blacks"] > LF.BLACK_REDUCED

    def to_reduce(self, mode):
        return self.blacks == "reduced" and self.fits[mode]["blacks"] == "full" and self.lifted(mode)

    def with_full_blacks(self):
        """the same LUT with blacks="full", from the fits that are there already"""
        r = copy.copy(self)
        r.blacks, r.fits, r.full = "full", dict(self.full), dict(self.full)
        r.order = [m for m in r.ranked() if m in self.bases]
        r.recommended = r.order[0]
        return r

    def result(self, mode):
        self.run(self.more(mode))
        return self.fits[mode]

    def is_grey(self, mode):
        """does the finished look come out black and white (B&W icon)?"""
        if mode == "Monotone":
            return True
        c = chroma(self.f.predict(self.result(mode)["look"])[self.f.weight >= 1])
        return float(c.mean()) <= GREY_MEAN and float(c.max()) <= GREY_MAX

    def lifts_black(self):
        return float(LF.lab(self.lut(np.zeros((1, 3))))[0, 0]) > 1

    def looks_like_log(self):
        """A LUT for flat LOG footage makes an ordinary picture far too contrasty: black and white points close in from both ends"""
        g = np.linspace(0, 1, 101)
        L = LF.lab(self.lut(np.stack([g] * 3, -1)))[:, 0]
        low, high = L[0] + .08 * (L[-1] - L[0]), L[0] + .95 * (L[-1] - L[0])
        return bool(L[-1] - L[0] > 50 and L[9] <= low and L[70] >= high)


def notes(r, mode, name=""):
    """What a user should know about the look made from r (a Fits) on this base mode: [(code, text)]. A tool may add how to change it"""
    r.result(mode)
    v, out = r.fits[mode], []

    def note(code, text):
        out.append((code, text))
    off = v["score"]["holdout"]
    if r.looks_like_log():
        note("log", "This LUT has a very strong contrast. If it was made for LOG footage, it is not suitable: look at a photo before you keep it.")
    if mode == "Monotone" and not r.neutral:
        note("colours lost", "The colours and/or tint of this LUT will be lost. You can add toning and colour filters in-camera.")
    elif off >= POOR:
        note("poor", "Poor match: the look will be clearly different from the LUT.")
    elif off >= FAIR:
        note("rough", "Rough match: the look will differ visibly from the LUT.")
    if mode == "Monotone" and r.neutral and r.chroma > .2:
        note("faint tint", "This LUT has a tint that is too faint to notice. It was made fully black and white. You can add toning and colour filters on the camera.")
    if not r.neutral and r.chroma < 15 and mode != "Monotone":
        note("tint", "The LUT is nearly grey but keeps some colour or a tint. It stays on a colour base, because Monotone would drop it. The camera's "
             "filters and toning do not work with it.")
    if r.neutral and mode != "Monotone":
        note("grey on colour", "A black-and-white LUT on a colour base: a slight tint is possible, and the camera's filters and toning do not work with it.")
    if v["blacks"] == "reduced" and r.lifts_black():
        note("blacks reduced", "Lifted blacks are reduced, to keep live view clean in very dim light.")
    elif r.lifted(mode):
        note("blacks lifted", "Lifted blacks: live view can be noisy in very dim light.")
    if len(name) > NAME_FITS:
        note("long name", "Names of more than about %d characters are cut off at both ends on the Super Control Panel. This does no harm." % NAME_FITS)
    if v["matrix_limited"]:
        note("weakened", "The colours of this LUT are too strong for the camera's colour stage. They were weakened to fit.")
    return out


def entry(r, mode, slot, name, file_name, data):
    """the look as it stands in a look set. data: the bytes of the .cube file"""
    v = r.result(mode)
    return dict(slot=slot, name=name, **v["look"], icon="mono" if r.is_grey(mode) else "colour",
                source=dict(type="cube", name=file_name, licence="licence of the LUT", sha256=hashlib.sha256(data).hexdigest(), blacks=v["blacks"], match=v["score"]["holdout"]))


def develop(f, v, look, camera=None):
    """values behind the camera matrix on Natural -> the picture with the look, RGB 0..1. camera: another camera matrix than that of the measured photo, and the
    look's numbers as the image processor reads them: shows what a look that is too strong does there (matrix_range.breaks)"""
    if camera is None:
        tag, own = LF.composed(look["matrix"], f.camera), LF.composed(UNCHANGED, f.camera)
    else:
        tag, own = (np.array(matrix_range.in_the_processor(m, camera)).reshape(3, 3) for m in (look["matrix"], UNCHANGED.ravel().tolist()))
    return f.model.develop(v @ (tag @ np.linalg.inv(own)).T, LF.O.BASE_MODE[look["base_mode_word"]], look["t3"], look["t2"])


def weakened(look):
    """a look whose colours are too strong for the camera, brought back just inside its range"""
    m, calm = np.array(look["matrix"], float).reshape(3, 3), np.tile(LF.O.W, (3, 1)) * 256 if look["base_mode_word"] == 5 else UNCHANGED.astype(float)
    new = m
    while not in_range(np.round(new).astype(int).ravel().tolist()):
        new = calm + (new - calm) * .97
    return dict(look, matrix=np.round(new).astype(int).ravel().tolist())


SPOILT = (("white", 25, 15, "Your changes may cause highlights to clip - bright tones are coming out plain white"), ("black", 25, 15, "Your changes may cause shadows to clip and darker tones may come out plain black"),
          ("steps", 2.6, .5, "Very steep contrast: skies and other smooth areas can show bands, and noise gets stronger"),
          ("full", .25, .2, "Many colours reach the camera's internal limit and will lose fine detail"))      # from which value on, and how much above the look without tweaks


def spoilt(f, look, before, without=dict):
    """What tweaks have spoilt, compared with the look before them: [(code, text, the tweaks at fault)]. Limits set by trying (1 Jan 2027): one control at its
    end rarely gives a warning, several together do. without() -> {tweak: the look without this one}. At fault: whatever takes back at least a fifth of the
    damage when it is left out, and always the one that takes back most"""
    if not hasattr(f, "greys"):
        g = np.repeat(np.arange(256)[:, None] / 255., 3, 1)
        s = f.stock["Natural"]
        f.greys, f.colours = trace(f, g)[0], f.v[((s > 6 / 255) & (s < 249 / 255)).all(1) & (f.weight >= 1)]

    def measure(l):
        y, c = develop(f, f.greys, l) @ LF.O.W * 255, develop(f, f.colours, l) * 255
        return (y[4:252] >= 252).sum(), (y[4:252] <= 3).sum(), (y[8:] - y[:-8]).max() / 8, ((c < 1) | (c > 254)).any(1).mean()
    now, then = measure(look), measure(before)
    found = [(i, *s) for i, s in enumerate(SPOILT) if now[i] >= s[1] and now[i] >= then[i] + s[2]]
    less = {k: measure(l) for k, l in without().items()} if found else {}
    out = []
    for i, code, _, _, text in found:
        back = {k: float((now[i] - m[i]) / (now[i] - then[i])) for k, m in less.items()}
        most = max(back.values(), default=0)
        out.append((code, text, [k for k, b in back.items() if b > 0 and (b >= .2 or b == most)]))
    return out


def preview(f, lut, look=None, n=25, camera=None):
    """A table for showing a look on an ordinary sRGB photo taken on Natural: n x n x n x 3 bytes, red slowest. Without a look: the LUT itself.
    Each colour is traced back to the sensor values that give it on Natural, and those are developed with the look. Colours Natural cannot show
    get the LUT's colour and what the camera makes differently at the nearest colour it can. f is needed only with a look; lut may be missing (None)
    then: a look from a look set, whose LUT is not at hand."""
    g = grid(n)
    lut = lut or (lambda rgb: rgb)
    out = LF.lab(lut(g))
    if look:
        v, natural = traced(f, n)
        out = out + LF.lab(develop(f, v, look, camera)) - LF.lab(lut(natural))
        if look["base_mode_word"] == 5:
            out[:, 1:] = 0
    return np.round(srgb(out) * 255).astype(np.uint8)


def traced(f, n):
    """trace() of the whole table, kept"""
    if n not in f.traced:
        f.traced[n] = trace(f, grid(n))
    return f.traced[n]


def trace(f, rgb, steps=40, hold=3e-3):
    """the values behind the camera matrix that give these colours on Natural, and the colours they really give. Damped Newton steps.
    Very strong colours have a channel at 0 or 255, and then many values give the same colour. So the search starts from a smooth estimate and is held to it
    a little (hold): where the colour decides, that changes nothing that can be seen; where it does not, neighbours get neighbouring values. Without it, rings
    came up round red and green lamps."""
    scale, power = LF.O.GAIN, 2.2                            # steps about as large as they look
    def values(u): return np.sign(u) * np.abs(u) ** power * scale
    def natural(u): return f.model.develop(values(u), "Natural")
    def terms(x):
        r, g, b = x.T
        return np.stack([np.ones_like(r), r, g, b, r * r, g * g, b * b, r * g, g * b, r * b], -1)
    known = f.stock["Natural"]
    inside = ((known > 2 / 255) & (known < 253 / 255)).all(1)
    a = terms(known[inside])
    about = terms(rgb) @ np.linalg.solve(a.T @ a + 1e-3 * np.eye(10), a.T @ (np.sign(f.v) * np.abs(f.v / scale) ** (1 / power))[inside])
    def cost(u): return ((natural(u) - rgb) ** 2).sum(1) + hold * ((u - about) ** 2).sum(1)
    u, damp = about.copy(), np.full(len(rgb), 1e-3)
    err = cost(u)
    for _ in range(steps):
        miss = natural(u) - rgb
        slope = np.stack([(natural(u + h) - natural(u - h)) / 2e-3 for h in np.eye(3) * 1e-3], -1)
        a = np.einsum("nki,nkj->nij", slope, slope) + (damp + hold)[:, None, None] * np.eye(3)
        step = np.linalg.solve(a, (np.einsum("nki,nk->ni", slope, miss) + hold * (u - about))[..., None])[..., 0]
        new = np.clip(u - np.clip(step, -.1, .1), -1, 1.6)
        e = cost(new)
        ok = e < err
        u[ok], err[ok] = new[ok], e[ok]
        damp = np.where(ok, np.maximum(damp * .3, 1e-9), np.minimum(damp * 5, 1e3))
    return values(u), natural(u)


def srgb(lab):
    y = (lab[:, 0] + 16) / 116
    t = np.stack([y + lab[:, 1] / 500, y, y - lab[:, 2] / 200], -1)
    x = np.where(t ** 3 > 216 / 24389, t ** 3, (116 * t - 16) * 27 / 24389) * (.95047, 1, 1.08883)
    c = np.clip(x @ np.linalg.inv(LF.XYZ).T, 0, 1)
    return np.clip(np.where(c <= .0031308, 12.92 * c, 1.055 * c ** (1 / 2.4) - .055), 0, 1)


def grid(n=9):
    a = np.linspace(0, 1, n)
    return np.stack(np.meshgrid(a, a, a, indexing="ij"), -1).reshape(-1, 3)
