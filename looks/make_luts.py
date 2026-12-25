#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only (the script; the looks: CC BY-NC-SA 4.0)
# Copyright (C) 2026 ClockworkIdiot
"""Original LUT generator for the PEN E-PL8 mod. Own work: script GPL-3.0-only, the looks CC BY-NC-SA 4.0.

Every look is a handful of hand-chosen parameters pushed through a small, standard
colour pipeline written from scratch. No third-party LUT, preset or film data is read
or embedded here. The numbers in LOOKS are design choices (see the "why" notes).

Pipeline per input colour (all values 0..1, display-referred):
  0. optional exposure shift (exposure_ev, in stops, linear light)
  1. channel mixer (3x3)     - colour balance, or the "filter" of a black-and-white look
  2. tone curve per channel  - logistic S-curve around a pivot, black lift, white ceiling
  3. saturation + vibrance   - around Rec.709 luma; optional hue-targeted saturation (hue_sat)
  4. split tone              - tint shadows and highlights separately
Usage: make_luts.py OUTDIR [--size 17]
"""
import argparse, json, os
import numpy as np

LUMA = np.array([0.2126, 0.7152, 0.0722])


def grid(n):
    """Lattice with red varying fastest, as the .cube format wants."""
    v = np.linspace(0.0, 1.0, n)
    b, g, r = np.meshgrid(v, v, v, indexing="ij")
    return np.stack([r.ravel(), g.ravel(), b.ravel()], axis=1)


def s_curve(x, contrast, pivot):
    """Logistic S-curve renormalised so 0->0 and 1->1. contrast 0 = identity."""
    if abs(contrast) < 1e-6:
        return x
    k = contrast
    f = lambda t: 1.0 / (1.0 + np.exp(-k * (t - pivot)))
    lo, hi = f(0.0), f(1.0)
    return (f(x) - lo) / (hi - lo)


def shoulder(x, amount):
    """Gently compress highlights. amount 0 = none; 0.3 = soft roll-off from about 0.7."""
    if amount <= 0:
        return x
    knee = 0.7
    over = np.clip(x - knee, 0, None)
    return np.where(x > knee, knee + over * (1.0 - amount * (over / (1 - knee))), x)


def render(p, rgb):
    ev = p.get("exposure_ev", 0.0)  # exposure shift in stops, applied in linear light (gamma 2.2) before everything else
    if ev:
        rgb = np.clip(rgb, 0.0, 1.0) ** 2.2 * (2.0 ** ev)
        rgb = np.clip(rgb, 0.0, 1.0) ** (1.0 / 2.2)
    c = rgb @ np.array(p["mix"]).T
    c = np.clip(c, 0.0, 1.0)
    c = s_curve(c, p["contrast"], p["pivot"])
    c = shoulder(c, p.get("shoulder", 0.0)) / shoulder(np.array(1.0), p.get("shoulder", 0.0))  # renormalised: white stays white
    gam = np.array(p.get("gamma_rgb", [1.0, 1.0, 1.0]))
    c = np.clip(c, 0, 1) ** gam
    lift = np.array(p.get("lift_rgb", [p["black"]] * 3))
    ceil = np.array(p.get("ceil_rgb", [p["white"]] * 3))
    c = lift + (ceil - lift) * c
    L = (c @ LUMA)[:, None]
    chroma = c - L
    mag = np.linalg.norm(chroma, axis=1, keepdims=True)
    sat = p["sat"] + p.get("vibrance", 0.0) * (1.0 - np.clip(mag * 2.5, 0, 1))
    c = L + chroma * sat
    if p.get("hue_sat"):
        L = (c @ LUMA)[:, None]
        ch = c - L
        hue = np.degrees(np.arctan2(np.sqrt(3.0) * (c[:, 1] - c[:, 2]), 2 * c[:, 0] - c[:, 1] - c[:, 2])) % 360.0
        gain = np.ones(len(c))
        for centre, width, g in p["hue_sat"]:
            d = np.abs((hue - centre + 180.0) % 360.0 - 180.0)
            gain += g * np.exp(-(d / width) ** 2)
        c = L + ch * np.clip(gain, 0.0, 3.0)[:, None]
    sh = (1.0 - L) ** 2
    hi = L ** 2
    c = c + sh * np.array(p.get("shadow_tint", [0, 0, 0])) + hi * np.array(p.get("high_tint", [0, 0, 0]))
    return np.clip(c, 0.0, 1.0)


def grey(r, g, b):
    s = r + g + b
    return [[r / s, g / s, b / s]] * 3


# --- the ten looks -----------------------------------------------------------------------
LOOKS = {
    "punch_mono": dict(
        why="High contrast, old press-film feel: mild red filter, deep blacks, crisp but rolled-off highlights.",
        mix=grey(0.50, 0.40, 0.10), contrast=7.0, pivot=0.48, shoulder=0.10, black=0.0, white=1.0, sat=1.0),
    "sierra_mono": dict(
        why="Full-range landscape B&W: dark red-filter sky, true black and clean white, open shadow texture, luminous highlights.",
        mix=grey(0.62, 0.34, 0.04), contrast=5.0, pivot=0.46, shoulder=0.10, gamma_rgb=[0.94, 0.94, 0.94],
        black=0.0, white=1.0, sat=1.0),
    "ortho_mono": dict(
        why="High contrast, early blue-green-sensitive film: reds render dark, blue sky pale, foliage light and textured, hard tonality, soft roll-off.",
        mix=grey(0.05, 0.50, 0.45), contrast=6.9, pivot=0.50, shoulder=0.18, black=0.0, white=1.0, sat=1.0),
    "classic_mono": dict(
        why="Medium contrast, classic panchromatic documentary film: balanced mix, firm midtones, gentle shoulder.",
        mix=grey(0.30, 0.55, 0.15), contrast=3.8, pivot=0.50, shoulder=0.18, black=0.004, white=0.995, sat=1.0),
    "faded_mono": dict(
        why="Medium contrast with lifted blacks: aged-print matte shadows (lift kept at 0.038, under the 0.04 limit from camera tests).",
        mix=grey(0.32, 0.54, 0.14), contrast=3.3, pivot=0.52, shoulder=0.24, black=0.038, white=0.96, sat=1.0),
    # Tintype and Daguerreotype are neutral grey for now (2026-12-11): colour is added in camera with the Monotone
    # toning. The lift and ceiling are the mean of the former warm / cool values, so the tonal scale is unchanged.
    "tintype": dict(
        why="Tintype: wet-plate on blackened iron. Blue-green sensitive (reds go black), milky low-range tonality, veiled highlights that never reach paper white. Neutral grey; toned in camera.",
        mix=grey(0.04, 0.32, 0.64), contrast=3.8, pivot=0.50, shoulder=0.30, gamma_rgb=[1.06, 1.06, 1.06],
        black=0.0, white=1.0, sat=1.0, lift_rgb=[0.023, 0.023, 0.023], ceil_rgb=[0.912, 0.912, 0.912],
        shadow_tint=[0.0, 0.0, 0.0], high_tint=[0.0, 0.0, 0.0]),
    "daguerreotype": dict(
        why="Daguerreotype: silvered-plate look. Almost blue-only sensitivity, delicate smooth tonal scale, silver midtones and highlights. Neutral grey; toned in camera.",
        mix=grey(0.0, 0.25, 0.75), contrast=2.9, pivot=0.50, shoulder=0.20, gamma_rgb=[0.97, 0.97, 0.97],
        black=0.0, white=1.0, sat=1.0, lift_rgb=[0.010, 0.010, 0.010], ceil_rgb=[0.977, 0.977, 0.977],
        shadow_tint=[0.0, 0.0, 0.0], high_tint=[0.0, 0.0, 0.0]),
    "cool_slide": dict(
        why="Poppy, well saturated transparency feel: firm contrast, balanced colour (yellows and oranges held back, greens, blues and reds lifted), cool shadows. Strong but not extreme.",
        mix=[[1.015, -0.012, -0.003], [-0.012, 1.025, -0.012], [-0.005, -0.005, 1.012]],
        contrast=4.4, pivot=0.47, shoulder=0.08, black=0.0, white=1.0, sat=1.18, vibrance=0.06,
        hue_sat=[[40, 30, -0.20], [125, 35, 0.10], [235, 30, -0.10], [350, 25, 0.06]], shadow_tint=[-0.008, 0.0, 0.014]),
    "warm_chrome": dict(
        why="Earthy, muted colour with warm midtones and a harder curve, like a worn travel photo.",
        mix=[[1.04, 0.0, -0.04], [0.0, 1.0, 0.0], [-0.03, 0.0, 1.03]],
        contrast=4.2, pivot=0.50, shoulder=0.18, black=0.01, white=0.985, sat=0.80, gamma_rgb=[0.97, 1.0, 1.04],
        shadow_tint=[0.010, 0.004, -0.010], high_tint=[0.030, 0.014, -0.030]),
    "neon_night": dict(
        why="Neon-lit street pop: deep blacks with blue-violet shadows, hot magenta/cyan/orange lights pushed hard, bright lights kept bright.",
        mix=[[1.02, 0.0, -0.02], [-0.02, 1.02, 0.0], [-0.02, 0.0, 1.02]],
        contrast=5.4, pivot=0.40, shoulder=0.06, black=0.0, white=1.0, sat=1.42,
        hue_sat=[[300, 35, 0.35], [190, 35, 0.30], [28, 25, 0.20], [330, 25, 0.20]],
        shadow_tint=[0.012, -0.010, 0.040], high_tint=[0.010, 0.0, 0.010]),
    "instant_photo": dict(
        why="Old instant-print feel, a touch crisper: soft milky shadows, gently warm cream highlights, faintly cool fade, half a stop under.",
        mix=[[1.0, 0.03, -0.03], [0.0, 0.98, 0.02], [0.02, 0.03, 0.95]], exposure_ev=-0.5,
        contrast=2.9, pivot=0.52, shoulder=0.18, black=0.0, white=0.97, sat=0.84,
        lift_rgb=[0.024, 0.028, 0.044], ceil_rgb=[0.985, 0.97, 0.93],
        shadow_tint=[-0.004, 0.010, 0.016], high_tint=[0.034, 0.024, -0.014]),
    "expired_film": dict(
        why="Heavily expired colour negative: flat, drained colour, strong magenta fog in the shadows, orange highlights, crushed blue mids, heavy channel bleed, half a stop under.",
        mix=[[1.0, 0.07, -0.07], [0.05, 0.92, 0.03], [0.0, 0.08, 0.92]], exposure_ev=-0.5,
        contrast=2.0, pivot=0.50, shoulder=0.20, black=0.0, white=0.975, sat=0.62, gamma_rgb=[0.92, 1.0, 1.18],
        lift_rgb=[0.050, 0.036, 0.046], ceil_rgb=[0.99, 0.955, 0.88],
        shadow_tint=[0.032, -0.020, 0.020], high_tint=[0.065, 0.026, -0.065]),
    "soft_portrait": dict(
        why="Low-contrast pastel colour that is kind to skin: reduced saturation, warm highlights.",
        mix=[[1.02, 0.03, -0.05], [0.0, 1.0, 0.0], [0.0, 0.02, 0.98]],
        contrast=1.9, pivot=0.52, shoulder=0.22, black=0.02, white=0.985, sat=0.88, vibrance=0.06,
        high_tint=[0.018, 0.008, -0.010]),
    "cross_process": dict(
        why="Cross-processed slide: teal-cyan shadows, yellow-green highlights, hard curve, strong saturation, per-channel contrast mismatch.",
        mix=[[1.02, 0.0, -0.02], [0.0, 1.0, 0.0], [-0.02, 0.04, 0.98]],
        contrast=5.4, pivot=0.46, shoulder=0.06, black=0.0, white=1.0, sat=1.26, vibrance=0.06,
        gamma_rgb=[1.16, 0.92, 1.08],
        shadow_tint=[-0.030, 0.014, 0.032], high_tint=[0.018, 0.046, -0.048]),
    "golden_hour": dict(
        why="Warm, glowing late-light colour: orange-cream highlights (no green drift), gently cooled shadows, soft contrast.",
        mix=[[1.09, 0.0, -0.09], [0.0, 0.99, -0.05], [-0.05, -0.02, 0.99]],
        contrast=3.0, pivot=0.50, shoulder=0.18, black=0.008, white=0.99, sat=1.10, vibrance=0.10,
        shadow_tint=[-0.008, 0.0, 0.014], high_tint=[0.054, 0.014, -0.050]),
}

# --- candidate looks, not part of the pack until chosen (make_luts.py OUTDIR --set options) ----
OPTIONS = {
    "ambrotype": dict(
        why="Ambrotype: collodion positive on glass. Softer than a tintype, warm cream highlights, deep warm-brown shadows, gentle roll-off.",
        mix=grey(0.08, 0.40, 0.52), contrast=3.4, pivot=0.52, shoulder=0.20, gamma_rgb=[1.04, 1.04, 1.04],
        black=0.012, white=0.97, sat=1.0, shadow_tint=[0.022, 0.010, -0.020], high_tint=[0.030, 0.022, -0.020]),
}

DISPLAY = {
    "punch_mono": "Punch Mono", "sierra_mono": "Sierra", "ortho_mono": "Ortho Mono",
    "classic_mono": "Classic Mono", "faded_mono": "Faded Mono",
    "cool_slide": "Cool Slide", "warm_chrome": "Warm Chrome", "soft_portrait": "Soft Portrait",
    "cross_process": "Cross Process", "golden_hour": "Golden Hour",
    "tintype": "Tintype", "daguerreotype": "Daguerreotype", "ambrotype": "Ambrotype",
    "neon_night": "Neon Night", "instant_photo": "Instant", "expired_film": "Expired",
}


def write_cube(path, title, why, lut, n):
    with open(path, "w", newline="\n") as f:
        f.write("# Original look generated from parameters (make_luts.py). Own work, CC BY-NC-SA 4.0.\n")
        f.write("# %s\n" % why)
        f.write('TITLE "%s"\nLUT_3D_SIZE %d\nDOMAIN_MIN 0.0 0.0 0.0\nDOMAIN_MAX 1.0 1.0 1.0\n\n' % (title, n))
        for r, g, b in lut:
            f.write("%.6f %.6f %.6f\n" % (r, g, b))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("outdir")
    ap.add_argument("--size", type=int, default=17)
    ap.add_argument("--set", choices=["pack", "options"], default="pack")
    a = ap.parse_args()
    os.makedirs(a.outdir, exist_ok=True)
    rgb = grid(a.size)
    manifest = {}
    looks = LOOKS if a.set == "pack" else OPTIONS
    for key, p in looks.items():
        lut = render(p, rgb)
        write_cube(os.path.join(a.outdir, key + ".cube"), DISPLAY[key], p["why"], lut, a.size)
        manifest[key] = {k: v for k, v in p.items()}
        manifest[key]["name"] = DISPLAY[key]
    json.dump(manifest, open(os.path.join(a.outdir, "looks_parameters.json"), "w"), indent=1)
    print("wrote %d looks, size %d, to %s" % (len(looks), a.size, a.outdir))


if __name__ == "__main__":
    main()
