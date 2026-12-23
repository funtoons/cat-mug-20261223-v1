#!/usr/bin/env python3
"""The Cat Clearly Did Not Knock Over That Mug.

Deterministic, offline, stdlib-only procedural illustration.
Writes a 1024x1024 PNG to /output/entry.png (or ./entry.png locally).
"""
import math
import os
import struct
import zlib

W = H = 1024
px = bytearray(W * H * 3)


def clamp(v):
    return 0 if v < 0 else 255 if v > 255 else int(v)


def blend(x, y, col, a):
    if a <= 0 or x < 0 or y < 0 or x >= W or y >= H:
        return
    if a > 1:
        a = 1.0
    i = (y * W + x) * 3
    ia = 1.0 - a
    px[i] = clamp(px[i] * ia + col[0] * a)
    px[i + 1] = clamp(px[i + 1] * ia + col[1] * a)
    px[i + 2] = clamp(px[i + 2] * ia + col[2] * a)


def lerp(c1, c2, t):
    return (c1[0] + (c2[0] - c1[0]) * t,
            c1[1] + (c2[1] - c1[1]) * t,
            c1[2] + (c2[2] - c1[2]) * t)


def shade(col, f):
    return (col[0] * f, col[1] * f, col[2] * f)


def ellipse(cx, cy, rx, ry, col, rot=0.0, soft=1.6, grad=None, a_max=1.0):
    """Filled ellipse; grad=(top_col,bottom_col) shades vertically."""
    if rot == 0.0 and a_max == 1.0 and soft <= 2.0:
        # fast scanline path: solid interior, blended rim
        y0, y1 = max(0, int(cy - ry)), min(H - 1, int(cy + ry))
        for y in range(y0, y1 + 1):
            v = (y - cy) / ry
            if abs(v) >= 1.0:
                continue
            half = rx * math.sqrt(1.0 - v * v)
            xa, xb = int(cx - half), int(cx + half)
            c = lerp(grad[0], grad[1], (v + 1) / 2) if grad else col
            if grad:  # light falls off toward the bottom
                c = shade(c, 1.0 - 0.05 * v)
            row = bytes((clamp(c[0]), clamp(c[1]), clamp(c[2])))
            lo, hi = max(0, xa + 1), min(W - 1, xb - 1)
            if hi >= lo:
                base = y * W * 3
                px[base + lo * 3:base + (hi + 1) * 3] = row * (hi - lo + 1)
            blend(xa, y, c, 0.55)
            blend(xb, y, c, 0.55)
        return
    ca, sa = math.cos(rot), math.sin(rot)
    ext = max(rx, ry) + 3
    x0, x1 = max(0, int(cx - ext)), min(W - 1, int(cx + ext))
    y0, y1 = max(0, int(cy - ext)), min(H - 1, int(cy + ext))
    for y in range(y0, y1 + 1):
        dy = y - cy
        for x in range(x0, x1 + 1):
            dx = x - cx
            u = (dx * ca + dy * sa) / rx
            v = (-dx * sa + dy * ca) / ry
            d = math.sqrt(u * u + v * v)
            if d < 1.02:
                a = min(1.0, max(0.0, (1.0 - d) * min(rx, ry) / soft + 0.5)) * a_max
                c = col
                if grad:
                    c = lerp(grad[0], grad[1], min(1.0, max(0.0, (v + 1) / 2)))
                light = 1.0 + 0.10 * (-u - v) / 2 if grad else 1.0
                blend(x, y, shade(c, light), a)


def ring(cx, cy, rx, ry, thick, col, rot=0.0, a_max=1.0):
    ca, sa = math.cos(rot), math.sin(rot)
    ext = max(rx, ry) + thick + 3
    x0, x1 = max(0, int(cx - ext)), min(W - 1, int(cx + ext))
    y0, y1 = max(0, int(cy - ext)), min(H - 1, int(cy + ext))
    for y in range(y0, y1 + 1):
        dy = y - cy
        for x in range(x0, x1 + 1):
            dx = x - cx
            u = (dx * ca + dy * sa) / rx
            v = (-dx * sa + dy * ca) / ry
            d = abs(math.sqrt(u * u + v * v) - 1.0) * min(rx, ry)
            a = min(1.0, max(0.0, (thick / 2 - d) / 1.6 + 0.5)) * a_max
            if a > 0:
                blend(x, y, col, a)


def capsule(x1, y1, x2, y2, r, col, soft=1.6, a_max=1.0, taper=1.0):
    """Thick line segment; taper scales radius at the far end."""
    ext = r + 3
    xa, xb = max(0, int(min(x1, x2) - ext)), min(W - 1, int(max(x1, x2) + ext))
    ya, yb = max(0, int(min(y1, y2) - ext)), min(H - 1, int(max(y1, y2) + ext))
    vx, vy = x2 - x1, y2 - y1
    vv = vx * vx + vy * vy or 1.0
    for y in range(ya, yb + 1):
        for x in range(xa, xb + 1):
            t = ((x - x1) * vx + (y - y1) * vy) / vv
            t = 0.0 if t < 0 else 1.0 if t > 1 else t
            dx = x - (x1 + vx * t)
            dy = y - (y1 + vy * t)
            rr = r * (1.0 + (taper - 1.0) * t)
            d2 = dx * dx + dy * dy
            if d2 > (rr + 2) * (rr + 2):
                continue
            d = math.sqrt(d2)
            a = min(1.0, max(0.0, (rr - d) / soft + 0.5)) * a_max
            if a > 0:
                blend(x, y, col, a)


def poly(pts, col, a_max=1.0):
    """Scanline polygon fill with 1px soft edge via supersampled rows."""
    ys = [p[1] for p in pts]
    y0, y1 = max(0, int(min(ys))), min(H - 1, int(max(ys)))
    n = len(pts)
    for y in range(y0, y1 + 1):
        xs = []
        for i in range(n):
            ax, ay = pts[i]
            bx, by = pts[(i + 1) % n]
            if (ay <= y < by) or (by <= y < ay):
                xs.append(ax + (y - ay) * (bx - ax) / (by - ay))
        xs.sort()
        for i in range(0, len(xs) - 1, 2):
            xa, xb = max(0, int(xs[i])), min(W - 1, int(xs[i + 1]))
            if xb < xa:
                continue
            if a_max == 1.0:
                base = y * W * 3
                row = bytes((clamp(col[0]), clamp(col[1]), clamp(col[2])))
                px[base + xa * 3:base + (xb + 1) * 3] = row * (xb - xa + 1)
            else:
                for x in range(xa, xb + 1):
                    blend(x, y, col, a_max)


def arc(cx, cy, r, a0, a1, thick, col, a_max=1.0, ry=None):
    steps = max(12, int(abs(a1 - a0) * r / 4))
    prev = None
    for i in range(steps + 1):
        a = a0 + (a1 - a0) * i / steps
        p = (cx + r * math.cos(a), cy + (ry or r) * math.sin(a))
        if prev:
            capsule(prev[0], prev[1], p[0], p[1], thick / 2, col, a_max=a_max)
        prev = p


# ---------------------------------------------------------------- scene
def background():
    top, mid, low = (255, 226, 183), (252, 205, 158), (238, 176, 128)
    for y in range(H):
        t = y / H
        c = lerp(top, mid, t * 1.6) if t < 0.62 else lerp(mid, low, (t - 0.62) / 0.38)
        row = bytes((clamp(c[0]), clamp(c[1]), clamp(c[2]))) * W
        px[y * W * 3:(y + 1) * W * 3] = row
    # warm radial glow behind the cat, as soft stacked ellipses
    for r in range(560, 120, -55):
        ellipse(430, 430, r, r * 0.92, (255, 238, 204), soft=90, a_max=0.16)
    # window, upper left, with morning light
    poly([(58, 70), (330, 70), (330, 470), (58, 470)], (255, 244, 214))
    poly([(76, 88), (312, 88), (312, 452), (76, 452)], (190, 224, 232))
    ellipse(250, 160, 46, 46, (255, 236, 160))
    ellipse(150, 300, 95, 34, (226, 242, 240))
    ellipse(240, 350, 80, 28, (216, 238, 238))
    capsule(194, 84, 194, 456, 9, (146, 96, 62))
    capsule(72, 270, 316, 270, 9, (146, 96, 62))
    poly([(44, 56), (344, 56), (344, 84), (44, 84)], (164, 108, 68))
    poly([(44, 452), (344, 452), (344, 484), (44, 484)], (164, 108, 68))
    # light shaft across the room
    poly([(330, 120), (860, 700), (620, 760), (330, 470)], (255, 240, 200), 0.13)
    # picture frame, upper right: a little fish (suspiciously relevant)
    poly([(716, 84), (956, 84), (956, 300), (716, 300)], (150, 98, 64))
    poly([(734, 102), (938, 102), (938, 282), (734, 282)], (250, 238, 214))
    ellipse(820, 192, 72, 34, (96, 168, 178))
    poly([(884, 192), (926, 158), (926, 226)], (96, 168, 178))
    ellipse(786, 182, 7, 7, (40, 40, 48))
    arc(758, 196, 16, -0.9, 0.9, 5, (70, 130, 140))
    # wall dots / bunting for warmth
    for i, cx in enumerate(range(400, 1010, 86)):
        cy = 96 + 26 * math.sin(i * 1.1)
        ellipse(cx, cy, 11, 11, [(232, 120, 96), (96, 168, 178),
                                  (244, 184, 84), (150, 190, 120)][i % 4])


def table():
    # tabletop in gentle perspective, front edge near the bottom
    grain_x = [7 * math.sin(x * 0.011) + 5 * math.sin(x * 0.004) for x in range(W)]
    for y in range(700, H):
        t = (y - 700) / (H - 700)
        c = lerp((196, 132, 84), (150, 94, 56), t)
        wob = 4 * math.sin(y * 0.05)
        base = y * W * 3
        for x in range(W):
            grain = grain_x[x] + wob
            i = base + x * 3
            px[i] = clamp(c[0] + grain)
            px[i + 1] = clamp(c[1] + grain * 0.7)
            px[i + 2] = clamp(c[2] + grain * 0.45)
    capsule(0, 702, W, 702, 5, (226, 168, 112))
    for yy in (782, 872, 962):
        capsule(0, yy, W, yy + 10, 3, (128, 80, 48), a_max=0.55)
    # checkered cloth corner under the scene
    poly([(0, 700), (470, 700), (380, 1024), (0, 1024)], (248, 236, 216), 0.35)


COFFEE = (74, 42, 26)
COFFEE_L = (112, 70, 40)


def spill():
    # glossy irregular pool flowing from the mug toward the viewer
    blobs = [(700, 852, 210, 62), (800, 888, 190, 58), (620, 884, 130, 46),
             (880, 850, 120, 44), (740, 922, 170, 50), (560, 848, 80, 30),
             (930, 900, 90, 36), (660, 812, 110, 34)]
    for cx, cy, rx, ry in blobs:
        ellipse(cx, cy, rx, ry, COFFEE)
    for cx, cy, rx, ry in blobs:
        ellipse(cx - rx * 0.18, cy - ry * 0.30, rx * 0.62, ry * 0.45, COFFEE_L)
    # bright specular streaks
    capsule(610, 836, 760, 824, 7, (214, 164, 116), a_max=0.75)
    capsule(760, 884, 900, 872, 6, (214, 164, 116), a_max=0.65)
    capsule(640, 906, 740, 916, 5, (200, 148, 102), a_max=0.6)
    # splashes and droplets
    for cx, cy, r in [(512, 872, 13), (540, 822, 9), (958, 820, 11),
                      (982, 884, 8), (596, 946, 10), (858, 958, 12),
                      (492, 916, 8), (700, 786, 8), (770, 776, 6)]:
        ellipse(cx, cy, r, r * 0.62, COFFEE)
        ellipse(cx - r * 0.3, cy - r * 0.25, r * 0.35, r * 0.2, COFFEE_L)
    # a drip escaping over the table edge
    capsule(884, 930, 888, 1006, 9, COFFEE)
    ellipse(888, 1012, 12, 15, COFFEE)
    ellipse(884, 1006, 4, 6, COFFEE_L)


def paw_print(cx, cy, s, rot, col=COFFEE, a=0.9):
    ca, sa = math.cos(rot), math.sin(rot)

    def place(dx, dy, rx, ry):
        ellipse(cx + dx * ca - dy * sa, cy + dx * sa + dy * ca,
                rx, ry, col, rot=rot)
    place(0, 8 * s, 17 * s, 13 * s)
    for dx, dy in [(-20, -8), (-7, -15), (7, -15), (20, -8)]:
        place(dx * s, dy * s, 7 * s, 9 * s)


def mug():
    # knocked on its side, mouth toward the cat, handle up-right
    # soft shadow
    ellipse(782, 862, 210, 40, (96, 58, 34))
    teal, teal_d, cream = (42, 150, 158), (26, 110, 122), (250, 240, 220)
    # handle loop sticking up beyond the body, unmistakably a mug
    ring(884, 648, 58, 72, 34, teal_d, rot=0.45)
    ring(884, 648, 58, 72, 21, teal, rot=0.45)
    ring(884, 648, 58, 72, 8, (120, 205, 210), rot=0.45)
    # body: tapered capsule lying down, tilted
    capsule(676, 770, 884, 724, 104, teal_d)
    capsule(676, 762, 884, 716, 98, teal)
    # flat base ring at the far end
    ellipse(892, 720, 34, 96, teal_d, rot=0.22)
    ellipse(886, 720, 26, 88, (32, 128, 140), rot=0.22)
    # cream dots along the body
    for t in (0.30, 0.52, 0.74):
        cx, cy = 676 + 208 * t, 762 - 46 * t
        ellipse(cx, cy - 34, 13, 13, cream)
        ellipse(cx, cy + 34, 13, 13, cream)
    # glossy highlight along the top
    capsule(706, 702, 848, 668, 13, (190, 236, 238), a_max=0.75)
    # mouth: rim ellipse, dark coffee still inside, dripping out
    ellipse(668, 764, 58, 102, cream, rot=0.22)
    ellipse(668, 764, 46, 88, teal_d, rot=0.22)
    ellipse(664, 770, 38, 76, COFFEE, rot=0.22)
    ellipse(652, 724, 16, 30, COFFEE_L, rot=0.22)
    capsule(646, 838, 636, 884, 10, COFFEE)
    ellipse(636, 892, 11, 13, COFFEE)
    capsule(690, 846, 692, 880, 7, COFFEE)
    # wavy steam wisps rising from the spill (it was fresh!)
    for sx, sy, ph in [(660, 668, 0.0), (756, 648, 2.1), (848, 628, 4.2)]:
        prev = None
        for i in range(25):
            t = i / 24
            p = (sx + 20 * math.sin(ph + t * 5.2), sy - 118 * t)
            if prev:
                capsule(prev[0], prev[1], p[0], p[1], 6.5 - 2.5 * t,
                        (255, 250, 240), a_max=0.42 * (1 - t * 0.55))
            prev = p


FUR = (244, 156, 72)
FUR_D = (214, 116, 48)
FUR_L = (252, 190, 116)
CREAM = (255, 240, 218)
INK = (58, 38, 30)


def cat():
    cx = 392
    # shadow
    ellipse(cx + 10, 918, 250, 44, (110, 70, 42), soft=26, a_max=0.45)
    # tail curled around the front, striped, tip flicking up innocently
    arc(cx - 6, 856, 218, math.pi * 0.98, math.pi * 1.92, 62, FUR_D, ry=86)
    arc(cx - 6, 852, 218, math.pi * 0.98, math.pi * 1.92, 50, FUR, ry=86)
    for a in (1.12, 1.34, 1.56, 1.78):
        x = cx - 6 + 218 * math.cos(a * math.pi)
        y = 852 + 86 * math.sin(a * math.pi)
        capsule(x, y - 20, x + 6, y + 20, 9, FUR_D)
    # haunches
    ellipse(cx - 138, 806, 108, 128, FUR, grad=(FUR_L, FUR_D))
    ellipse(cx + 138, 806, 108, 128, FUR, grad=(FUR_L, FUR_D))
    # body, sitting upright and very composed
    ellipse(cx, 688, 176, 232, FUR, grad=(FUR_L, FUR))
    ellipse(cx, 742, 116, 168, CREAM, grad=((255, 248, 232), (250, 226, 196)))
    # body stripes on the flanks
    for sx, sy, ex, ey in [(-168, 640, -118, 656), (-176, 706, -124, 716),
                           (168, 640, 118, 656), (176, 706, 124, 716)]:
        capsule(cx + sx, sy, cx + ex, ey, 11, FUR_D, a_max=0.85)
    # front legs pressed neatly together (nothing to hide)
    capsule(cx - 52, 742, cx - 58, 896, 40, FUR)
    capsule(cx + 52, 742, cx + 58, 896, 40, FUR)
    capsule(cx - 52, 742, cx - 58, 896, 40, FUR_L, a_max=0.35)
    # paws side by side; the right one is, coincidentally, coffee-stained
    ellipse(cx - 62, 908, 52, 30, CREAM)
    ellipse(cx + 62, 908, 52, 30, CREAM)
    for dx in (-80, -62, -44, 44, 62, 80):
        capsule(cx + dx, 892, cx + dx, 914, 4, (214, 180, 150))
    ellipse(cx + 74, 900, 26, 16, COFFEE_L)
    ellipse(cx + 56, 916, 14, 9, COFFEE)
    # hind feet peeking out
    ellipse(cx - 196, 902, 62, 30, FUR)
    ellipse(cx + 196, 902, 62, 30, FUR)
    for dx in (-214, -196, -178, 178, 196, 214):
        capsule(cx + dx, 888, cx + dx, 908, 4, FUR_D)
    # tail wrapped neatly around the front, tip resting by the stained paw
    arc(cx, 848, 232, math.pi * 0.16, math.pi * 0.86, 46, FUR_D, ry=104)
    arc(cx, 848, 232, math.pi * 0.16, math.pi * 0.86, 36, FUR, ry=104)
    for a in (0.30, 0.45, 0.60, 0.74):
        x = cx + 232 * math.cos(a * math.pi)
        y = 848 + 104 * math.sin(a * math.pi)
        capsule(x - 4, y - 17, x + 4, y + 17, 8, FUR_D)
    ellipse(cx + 222, 884, 30, 22, FUR_L, rot=0.5)

    # ---- head ----
    hy = 392
    # ears, alert and blameless
    for s in (-1, 1):
        poly([(cx + s * 62, hy - 118), (cx + s * 168, hy - 238),
              (cx + s * 196, hy - 66)], FUR_D)
        poly([(cx + s * 76, hy - 116), (cx + s * 158, hy - 214),
              (cx + s * 178, hy - 78)], FUR)
        poly([(cx + s * 104, hy - 122), (cx + s * 150, hy - 192),
              (cx + s * 162, hy - 104)], (250, 176, 168))
    ellipse(cx, hy, 196, 172, FUR, grad=(FUR_L, FUR))
    # cheek fluff
    ellipse(cx - 168, hy + 66, 62, 74, FUR)
    ellipse(cx + 168, hy + 66, 62, 74, FUR)
    ellipse(cx, hy, 188, 164, FUR, grad=(FUR_L, FUR))
    # forehead tabby stripes
    for dx, ln in [(-72, 52), (-36, 66), (0, 72), (36, 66), (72, 52)]:
        capsule(cx + dx, hy - 158, cx + dx * 0.92, hy - 158 + ln, 10, FUR_D, a_max=0.9)
    # muzzle
    ellipse(cx, hy + 88, 104, 72, CREAM)
    ellipse(cx - 56, hy + 70, 52, 44, CREAM)
    ellipse(cx + 56, hy + 70, 52, 44, CREAM)
    # blush
    ellipse(cx - 128, hy + 62, 34, 20, (250, 164, 140))
    ellipse(cx + 128, hy + 62, 34, 20, (250, 164, 140))

    # ---- the innocent face: huge wide eyes glancing AWAY from the mug ----
    for s in (-1, 1):
        ex = cx + s * 82
        ellipse(ex, hy - 16, 52, 62, (255, 255, 252))          # sclera
        ring(ex, hy - 16, 52, 62, 7, INK)                       # outline
        # iris + pupil pushed up-left, away from the crime scene
        ellipse(ex - 17, hy - 34, 34, 42, (64, 168, 120))
        ellipse(ex - 17, hy - 34, 34, 42, (64, 168, 120), grad=((120, 214, 160), (36, 128, 92)))
        ellipse(ex - 19, hy - 36, 17, 27, (26, 22, 26))         # dilated pupil
        ellipse(ex - 29, hy - 54, 10, 13, (255, 255, 255))      # catchlight
        ellipse(ex - 6, hy - 16, 5, 6, (255, 255, 255))
        # raised innocent brows
        arc(ex, hy - 84, 44, math.pi * 1.18, math.pi * 1.82, 9, FUR_D, ry=30)
    # nose + tiny unbothered mouth
    poly([(cx - 20, hy + 52), (cx + 20, hy + 52), (cx, hy + 76)], (238, 118, 128))
    capsule(cx - 14, hy + 57, cx + 2, hy + 57, 5, (252, 170, 176))
    capsule(cx, hy + 76, cx, hy + 90, 5, INK)
    arc(cx - 20, hy + 88, 21, math.pi * 0.08, math.pi * 0.92, 6, INK, ry=15)
    arc(cx + 20, hy + 88, 21, math.pi * 0.08, math.pi * 0.92, 6, INK, ry=15)
    # one coffee droplet on the whisker pad (evidence)
    ellipse(cx + 96, hy + 84, 9, 12, COFFEE)
    ellipse(cx + 93, hy + 79, 3, 4, COFFEE_L)
    # whiskers, perfectly relaxed
    for s in (-1, 1):
        for dy, tilt in [(-14, -26), (2, -4), (18, 20)]:
            capsule(cx + s * 84, hy + 66 + dy, cx + s * 238, hy + 66 + dy + tilt,
                    3.4, (255, 250, 238), a_max=0.95)
    # a small, extremely innocent halo
    ring(cx, hy - 252, 86, 24, 13, (250, 204, 92), rot=-0.06)
    ring(cx, hy - 252, 86, 24, 6, (255, 230, 150), rot=-0.06)
    for sx, sy in [(cx - 128, hy - 286), (cx + 140, hy - 262), (cx + 104, hy - 318)]:
        capsule(sx - 14, sy, sx + 14, sy, 5, (255, 224, 140))
        capsule(sx, sy - 14, sx, sy + 14, 5, (255, 224, 140))


def evidence():
    # coffee paw-print trail on the table, spill straight to the cat
    paw_print(668, 982, 1.0, -1.25)
    paw_print(592, 998, 0.94, -1.05)


def write_png(path):
    raw = bytearray()
    stride = W * 3
    for y in range(H):
        raw.append(0)
        raw += px[y * stride:(y + 1) * stride]
    def chunk(tag, data):
        c = struct.pack(">I", len(data)) + tag + data
        return c + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)
    png = (b"\x89PNG\r\n\x1a\n"
           + chunk(b"IHDR", struct.pack(">IIBBBBB", W, H, 8, 2, 0, 0, 0))
           + chunk(b"IDAT", zlib.compress(bytes(raw), 9))
           + chunk(b"IEND", b""))
    with open(path, "wb") as f:
        f.write(png)
    return len(png)


def main():
    background()
    table()
    spill()
    mug()
    cat()
    evidence()
    out = "/output/entry.png" if os.path.isdir("/output") else "entry.png"
    n = write_png(out)
    print(out, n)


if __name__ == "__main__":
    main()
