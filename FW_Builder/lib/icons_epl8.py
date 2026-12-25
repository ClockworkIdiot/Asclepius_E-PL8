# SPDX-License-Identifier: GPL-3.0-only
# Copyright (C) 2026 ClockworkIdiot
"""icons_epl8.py - the two look icons, drawn in the three sizes the camera uses: a painter's palette with COLOUR, a half-filled disc with B+W.

Not selected: white. Selected: shaded from top to bottom like the camera's own Picture Mode icons (stock pictures 546 to 553 use these colour
numbers in these rows), so a look shades like the entries beside it.
"""
import math

W, H = 44, 32
WHITE = 22
SHADES = ((11, 103), (14, 87), (16, 88), (20, 90), (24, 91), (30, 92), (35, 94), (39, 95), (48, 96))      # up to this row of 48: colour number
SIZES = {38: {"mark": 19, "top": 3, "text": 26}, 48: {"mark": 24, "top": 4, "text": 33}}     # 50 x 38 and 64 x 48, the lists
G = {                                                        # letters: 5 rows, strokes 2 pixels wide
 'A': [".##...", "##..##", "######", "##..##", "##..##"],
 'B': ["#####.", "##..##", "#####.", "##..##", "#####."],
 'C': [".####", "##...", "##...", "##...", ".####"],
 'L': ["##....", "##....", "##....", "##....", "######"],
 'M': ["##...##", "###.###", "##.#.##", "##...##", "##...##"],
 'N': ["##..##", "###.##", "######", "##.###", "##..##"],
 'O': [".####.", "##..##", "##..##", "##..##", ".####."],
 'R': ["#####.", "##..##", "#####.", "##.##.", "##..##"],
 'U': ["##..##", "##..##", "##..##", "##..##", ".####."],
 'W': ["##...##", "##...##", "##.#.##", "#######", ".##.##."],
 '&': [".##..", "#..#.", ".##.#", "#..#.", ".##.#"],
 '+': ["..##..", "..##..", "######", "..##..", "..##.."],
}


def _palette(x, y):
    """Painter's palette; the mark's height is 2, its centre 0, 0, y runs down"""
    if (x / 1.22) ** 2 + y * y > 1: return False
    if math.hypot(x - .62, y - .52) <= .30 or x > .62 and .30 < y < .74: return False
    return all(math.hypot(x - a, y - b) > .2 for a, b in ((-.68, .12), (-.38, -.45), (.2, -.6), (.72, -.25)))


def _palette_small(x, y):
    """One paint hole: the small picture has room for 545 bytes, and the word takes most of them"""
    return (x / 1.22) ** 2 + y * y <= 1 and math.hypot(x - .62, y - .55) > .34 and math.hypot(x + .3, y + .2) > .26


def _half_disc(pixel, ring):
    """Left half full, right half a ring `ring` pixels wide"""
    return lambda x, y: math.hypot(x, y) <= 1 + 1e-9 and (x < 0 or math.hypot(x, y) >= 1 - ring * pixel - 1e-9)


def _mark(px, w, middle, height, inside, samples):
    """`middle`: height of the mark's centre, counted in pixels from the top edge"""
    unit = 2 / height
    for y in range(int(middle - height / 2), math.ceil(middle + height / 2)):
        for x in range(w):
            hits = sum(inside((x + (i + .5) / samples - w / 2) * unit, (y + (j + .5) / samples - middle) * unit) for i in range(samples) for j in range(samples))
            if 2 * hits >= samples * samples: px[y * w + x] = 1


def _tall(g):
    """a letter of 7 rows from one of 5"""
    first = g[0] if g[0].count("#") > 2 else g[1]
    last = g[4] if g[4].count("#") > 2 else g[3]
    return [g[0], first, *g[1:4], last, g[4]]


def _word(px, w, top, text, tall):
    letters = [_tall(G[c]) if tall else G[c] for c in text]
    left = (w - sum(len(g[0]) + 1 for g in letters) + 1) // 2
    for g in letters:
        for y, row in enumerate(g):
            for x, dot in enumerate(row):
                if dot == "#": px[(top + y) * w + left + x] = 1
        left += len(g[0]) + 1


def _finish(px, w, h, kind):
    if kind == "U": return [WHITE if v else 0 for v in px]
    shade = [next(colour for end, colour in SHADES if y * 48 / h < end) for y in range(h)]
    return [shade[i // w] if v else 0 for i, v in enumerate(px)]


def design(kind, mono):
    """The 44 x 32 icon. kind: "U" not selected, "S" selected. -> list of colour numbers"""
    px = [0] * (W * H)
    if mono: _mark(px, W, 9, 13, _half_disc(2 / 13, 2), 1)
    else: _mark(px, W, 9.5, 11, _palette_small, 4)
    _word(px, W, 19, "B+W" if mono else "COLOUR", False)
    return _finish(px, W, H, kind)


def design_sized(kind, mono, w, h):
    """The larger icons, 50 x 38 and 64 x 48"""
    at, big = SIZES[h], h == 48
    px = [0] * (w * h); height = at["mark"]
    if mono: _mark(px, w, at["top"] + height / 2, height, _half_disc(2 / height, 3 if big else 2), 1)
    else: _mark(px, w, at["top"] + height / 2, height, _palette, 4)
    _word(px, w, at["text"], "B+W" if mono else "COLOUR", big)
    return _finish(px, w, h, kind)


if __name__ == "__main__":                                                # preview: python lib/icons_epl8.py out.png (needs Pillow)
    import sys
    from PIL import Image
    lime = {103: (210, 241, 108), 87: (204, 241, 85), 88: (199, 240, 65), 90: (193, 239, 42), 91: (186, 237, 18), 92: (167, 213, 7), 94: (173, 216, 28),
            95: (181, 219, 52), 96: (191, 224, 78), WHITE: (255, 255, 255), 0: (38, 42, 48)}
    sheet = Image.new("RGB", (6 * 330, 250), lime[0])
    for n, (mono, (w, h, kind)) in enumerate((m, s) for m in (False, True) for s in ((64, 48, "S"), (50, 38, "U"), (W, H, "U"))):
        px = design(kind, mono) if h == H else design_sized(kind, mono, w, h)
        im = Image.new("RGB", (w, h)); im.putdata([lime[v] for v in px]); sheet.paste(im.resize((5 * w, 5 * h), Image.NEAREST), (330 * n + 5, 5))
    sheet.save(sys.argv[1])
