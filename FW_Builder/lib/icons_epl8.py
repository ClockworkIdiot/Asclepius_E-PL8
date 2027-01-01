# SPDX-License-Identifier: GPL-3.0-only
# Copyright (C) 2026 ClockworkIdiot
"""icons_epl8.py - our own icons. The drive mode Silent (silent()), and the two look icons, drawn in the three sizes the camera uses: a painter's palette with COLOUR, a half-filled disc with B+W.

Not selected: white. Selected: shaded from top to bottom like the camera's own Picture Mode icons (stock pictures 546 to 553 use these colour
numbers in these rows), so a look shades like the entries beside it.
"""
import math

W, H = 44, 32
WHITE = 22
WHITE_LIST, EDGE = 4, 16                                     # white and black as the camera's own drive icons in the lists use them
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


S_SHAPES = {                                                                                        # drawn by hand
 32: [".######.", "########", "##....##", "##......", "##......", "#######.", ".#######", "......##", "......##", "##....##", "########", ".######."],
 38: ["..######..", ".########.", "####..####", "###....###", "###.......", "####......", "########..", ".#########", "...#######", "......####", ".......###", "###....###",
      "####..####", ".########.", "..######.."],
 48: ["...########..", ".###########.", "#############", "#####...#####", "####.....####", "####.........", "#####........", "##########...", ".###########.", "..###########",
      "....#########", "........#####", ".........####", "####.....####", "#####...#####", "#############", ".###########.", "..########..."]}
SILENT_FRAMES = {32: (1, 5, 26, 21, 2), 134: (48, 2, 38, 28, 3), 38: (7, 6, 36, 26, 3), 48: (9, 8, 46, 33, 4)}                  # left, top, width, height, line


def silent(kind, w, h):
    """The drive mode "Silent": the frame of a single photo with a large S on it. 28 x 32, 134 x 32 (control panel cell), 50 x 38 and 64 x 48, as the camera's own.  kind "U": white with a dark edge (32: white only) ; "S": shaded, dark edge"""
    left, top, fw, fh, line = SILENT_FRAMES[134 if w == 134 else h]; shape = S_SHAPES[38 if w == 134 else h]
    sx, sy = left + (fw - len(shape[0])) // 2, top + (fh - len(shape)) // 2; px = [0] * (w * h)
    for y in range(top, top + fh):
        for x in range(left, left + fw):
            inside = left + line <= x < left + fw - line and top + line <= y < top + fh - line
            letter = 0 <= y - sy < len(shape) and 0 <= x - sx < len(shape[0]) and shape[y - sy][x - sx] == "#"
            if letter or not inside: px[y * w + x] = 1
    out = _finish(px, w, h, kind if h != 32 else "U")
    if h == 32: return out
    if kind == "U": out = [WHITE_LIST if v else 0 for v in out]
    for y in range(h):                                                      # a dark edge, so that it can be read over a bright picture
        for x in range(w):
            if not px[y * w + x] and any(px[b * w + a] for a in range(max(0, x - 1), min(w, x + 2)) for b in range(max(0, y - 1), min(h, y + 2))): out[y * w + x] = EDGE
    return out


# ---- names on the Super Control Panel (v0.2.04): drawn as lines, in the camera's own three greys ----
LABEL_W, LABEL_H = 88, 32
GREYS = ((.8, WHITE), (.45, 23), (.15, 24))                  # share of the pixel that is covered: colour number
CAP = 18                                                     # height of a capital letter, in pixels


def _arc(cx, cy, rx, ry, a, b, n=20):
    return [(cx + rx * math.cos(math.radians(a + (b - a) * k / n)), cy + ry * math.sin(math.radians(a + (b - a) * k / n))) for k in range(n + 1)]


LETTERS = {                                                  # width and lines ; height 1, y runs down
 "G": (.78, [_arc(.40, .5, .40, .5, -42, -325) + [(.78, .54), (.44, .54)]]),
 "H": (.72, [[(0, 0), (0, 1)], [(.72, 0), (.72, 1)], [(0, .48), (.72, .48)]]),
 "S": (.66, [_arc(.33, .25, .31, .25, -25, -270, 24) + _arc(.33, .75, .33, .25, -90, 160, 24)]),
 "L": (.56, [[(0, 0), (0, 1), (.56, 1)]]),
 "O": (.80, [_arc(.40, .5, .40, .5, 0, 360, 32)]),
 "F": (.54, [[(.54, 0), (0, 0), (0, 1)], [(0, .48), (.46, .48)]]),
 "R": (.66, [[(0, 1), (0, 0), (.36, 0)] + _arc(.36, .27, .27, .27, -90, 90, 14) + [(0, .54)], [(.36, .54), (.66, 1)]]),
 "B": (.66, [[(.34, .47), (0, .47), (0, 0), (.34, 0)] + _arc(.34, .235, .25, .235, -90, 90, 14) + _arc(.36, .735, .30, .265, -90, 90, 14) + [(0, 1), (0, .47)]]),
 "-": (.36, [[(0, .55), (.36, .55)]]),
 "/": (.42, [[(.42, -.02), (0, 1.1)]]),
 "&": (.82, [[(.82, 1), (.19, .33)] + _arc(.36, .20, .20, .20, 145, 395, 20) + [(.16, .57)] + _arc(.32, .74, .30, .26, -140, -330, 20) + [(.76, .50)]]),
}


def panel_label(text, w=LABEL_W, h=LABEL_H, line=2.1, gap=.24, samples=6):
    """A short name, centred. -> list of colour numbers"""
    size = CAP - line; total = sum(LETTERS[c][0] for c in text) * size + gap * CAP * (len(text) - 1)
    x0, y0 = (w - total) / 2, (h - size) / 2; parts = []
    for c in text:
        width, lines = LETTERS[c]
        for l in lines: parts += [(x0 + ax * size, y0 + ay * size, x0 + bx * size, y0 + by * size) for (ax, ay), (bx, by) in zip(l, l[1:])]
        x0 += width * size + gap * CAP
    def inside(x, y):
        for ax, ay, bx, by in parts:
            dx, dy = bx - ax, by - ay; t = max(0, min(1, ((x - ax) * dx + (y - ay) * dy) / (dx * dx + dy * dy or 1)))
            if (x - ax - t * dx) ** 2 + (y - ay - t * dy) ** 2 <= line * line / 4: return True
        return False
    out = []
    for y in range(h):
        for x in range(w):
            near = any(min(a, c) - 2 < x + .5 < max(a, c) + 2 and min(b, d) - 2 < y + .5 < max(b, d) + 2 for a, b, c, d in parts)
            share = sum(inside(x + (i + .5) / samples, y + (j + .5) / samples) for i in range(samples) for j in range(samples)) / samples ** 2 if near else 0
            out.append(next((colour for limit, colour in GREYS if share >= limit), 0))
    return out


def _near(parts, x, y):
    """distance of a point from the nearest of some straight lines"""
    best = 1e9
    for ax, ay, bx, by in parts:
        dx, dy = bx - ax, by - ay; t = max(0, min(1, ((x - ax) * dx + (y - ay) * dy) / (dx * dx + dy * dy or 1)))
        best = min(best, (x - ax - t * dx) ** 2 + (y - ay - t * dy) ** 2)
    return best ** .5


def tray_name(text, chosen):
    """A value in a tray, in the manner of the camera's own: white with a black edge, or larger and green. -> (colour numbers, width, height)"""
    w, h, cap, line, edge, ink = (64, 48, 19, 3.6, 2.0, 94) if chosen else (50, 38, 14, 2.5, 1.5, 4)
    gap = .20 * cap; size = cap - line; total = sum(LETTERS[c][0] for c in text) * size + (gap + line) * (len(text) - 1); x0, y0 = (w - total) / 2, (h - size) / 2; parts = []
    for c in text:
        width, lines = LETTERS[c]
        for l in lines: parts += [(x0 + ax * size, y0 + ay * size, x0 + bx * size, y0 + by * size) for (ax, ay), (bx, by) in zip(l, l[1:])]
        x0 += width * size + gap + line
    out = []
    for y in range(h):
        for x in range(w): d = _near(parts, x + .5, y + .5) - line / 2; out.append(ink if d <= 0 else 16 if d <= edge else 0)
    return out, w, h


DOT_X, DOT_Y, DOT_R = 98, 11, 3.4                            # the dot in a cell of 120 x 46


def _dot(x, y):
    d = ((x + .5 - DOT_X) ** 2 + (y + .5 - DOT_Y) ** 2) ** .5
    return 94 if d <= DOT_R else 16 if d <= DOT_R + 1.3 else None


def panel_dot(at):
    """The green dot, "something is set here", in the piece x, y, w, h of a cell"""
    x0, y0, w, h = at; return [_dot(x + x0, y + y0) or 0 for y in range(h) for x in range(w)]


def panel_swap(dot=False, w=LABEL_W, h=LABEL_H, line=1.7, samples=5):
    """Channel Swap: two outlined arrows, one above the other, pointing apart ; the lower one is the upper one turned by half a turn"""
    cx, cy = w / 2, h / 2; up = [(-17, -10.5), (3, -10.5), (3, -14.5), (16, -7), (3, .5), (3, -3.5), (-17, -3.5)]; parts = []
    for turn in (1, -1):
        q = [(cx + turn * x, cy + turn * y) for x, y in up]; parts += [(*a, *b) for a, b in zip(q, q[1:] + q[:1])]
    out = []
    for y in range(h):
        for x in range(w):
            share = sum(_near(parts, x + (i + .5) / samples, y + (j + .5) / samples) <= line / 2 for i in range(samples) for j in range(samples)) / samples ** 2 if _near(parts, x + .5, y + .5) < 3 else 0
            v = next((colour for limit, colour in GREYS if share >= limit), 0); d = _dot(x + 16, y + 7) if dot else None; out.append(v if d is None else d)      # the picture stands 16, 7 in its cell
    return out


def panel_wheel(grey=False, size=32, outer=15.2, inner=6.6, gap=.55):
    """The H/S/L Wheel as a small picture: twelve colours, red on the right, in the wheel's own order ; grey: for a cell that cannot be used. -> list of colour numbers"""
    import math
    colours = (0x77, 0x0d, 0x01, 0x02, 0x08, 0x78, 0x79, 0x7a, 0x7b, 0x7c, 0x7d, 0x7e); out = []
    for y in range(size):
        for x in range(size):
            dx, dy = x + .5 - size / 2, size / 2 - y - .5; rad = math.hypot(dx, dy); turn = math.degrees(math.atan2(dy, dx)) % 360; k = int((turn + 15) // 30) % 12
            edge = min((turn + 15) % 30, 30 - (turn + 15) % 30); far = rad * math.sin(math.radians(edge))
            if not inner - 1 <= rad <= outer + .6: out.append(0)
            elif grey: out.append(0 if not inner <= rad <= outer or far < gap else 23)
            else: out.append(16 if not inner <= rad <= outer - .4 or far < gap else colours[k])
    return out


def panel_background(px, w=240, h=138):
    """The camera's own background of the lower right part of the panel (one row of two small cells, one large cell), made into two rows of small cells and
    a large cell of half the height. Every pixel is the camera's own, but for one row of each small cell: there two almost equal greys take turns, which needs
    more bytes than this picture has twice ; that row gets one of the two."""
    small, half, cell = 46, 23, w // 2
    if len(px) != w * h: raise ValueError("size")
    rows = [list(px[y * w:(y + 1) * w]) for y in range(h)]
    for r in rows[:small]:
        for left in (0, cell):
            inside = r[left + 2:left + cell - 2]
            if sum(a != b for a, b in zip(inside, inside[1:])) > cell // 2: r[left + 2:left + cell - 2] = [max(set(inside), key=inside.count)] * len(inside)
    return [v for r in rows[:small] * 2 + rows[small:small + half] + rows[h - half:] for v in r]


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
