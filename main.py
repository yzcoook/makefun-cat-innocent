#!/usr/bin/env python3
"""One Image: The Cat Is Innocent.

A flat, drawn-by-code picture: an orange tabby sits bolt upright with a
gold halo, eyes serenely closed and paws placed neatly together, the
picture of blameless calm.  The single giveaway is a trail of big cobalt
pawprints that runs in a guilty zigzag from a tipped-over paint can,
straight across the rug, and ends at the cat's own front paw -- which is
still dipped solid blue to mid-leg, like a sock.

Everything is plain geometry rasterised into a pixel buffer and encoded
as a PNG with only the Python standard library, so the program runs
anywhere Python 3 does and always writes exactly the same bytes:
1024 x 1024, well under the 1 MiB gate.
"""

import math
import os
import struct
import zlib

SIZE = 1024          # the gate wants a 1024 x 1024 image
SS = 3               # supersampling factor, downsampled for smooth edges
W = SIZE * SS
H = SIZE * SS

# Palette: warm room, orange cat, one loud cobalt clue.
WALL_TOP = (250, 238, 205)
WALL_BOT = (244, 219, 168)
FLOOR = (196, 141, 92)
FLOOR_LINE = (176, 122, 76)
BASEBOARD = (255, 250, 238)
RUG = (252, 244, 222)
RUG_EDGE = (214, 92, 74)
CAT = (242, 145, 52)
CAT_DARK = (214, 110, 32)
CAT_CREAM = (255, 236, 205)
CAT_PINK = (244, 140, 140)
INK = (66, 42, 28)
HALO = (250, 197, 48)
HALO_DARK = (232, 164, 24)
PAINT = (24, 92, 235)        # the cobalt giveaway
PAINT_DARK = (16, 66, 182)
PAINT_LIGHT = (92, 152, 255)
CAN = (226, 232, 238)
CAN_DARK = (158, 170, 184)
SHADOW = (0, 0, 0)


def mix(a, b, t):
    return tuple(round(a[i] + (b[i] - a[i]) * t) for i in range(3))


class Canvas:
    """A tiny RGB rasteriser: spans, ellipses, polygons, thick lines."""

    def __init__(self):
        self.px = bytearray(W * H * 3)

    def span(self, y, x0, x1, colour):
        if y < 0 or y >= H:
            return
        x0 = max(0, int(x0))
        x1 = min(W - 1, int(x1))
        if x1 < x0:
            return
        start = (y * W + x0) * 3
        self.px[start:start + (x1 - x0 + 1) * 3] = bytes(colour) * (x1 - x0 + 1)

    def span_alpha(self, y, x0, x1, colour, alpha):
        if y < 0 or y >= H:
            return
        x0 = max(0, int(x0))
        x1 = min(W - 1, int(x1))
        if x1 < x0:
            return
        keep = 1.0 - alpha
        px = self.px
        i = (y * W + x0) * 3
        for _ in range(x0, x1 + 1):
            px[i] = int(px[i] * keep + colour[0] * alpha)
            px[i + 1] = int(px[i + 1] * keep + colour[1] * alpha)
            px[i + 2] = int(px[i + 2] * keep + colour[2] * alpha)
            i += 3

    def rect(self, x, y, w, h, colour):
        for yy in range(int(y * SS), int((y + h) * SS)):
            self.span(yy, x * SS, (x + w) * SS - 1, colour)

    def ellipse(self, cx, cy, rx, ry, colour, alpha=1.0):
        for yy in range(int((cy - ry) * SS), int((cy + ry) * SS) + 1):
            t = ((yy / SS) - cy) / ry
            if abs(t) > 1:
                continue
            half = rx * math.sqrt(1 - t * t)
            if alpha >= 1.0:
                self.span(yy, (cx - half) * SS, (cx + half) * SS, colour)
            else:
                self.span_alpha(yy, (cx - half) * SS, (cx + half) * SS,
                                colour, alpha)

    def rot_ellipse(self, cx, cy, rx, ry, deg, colour, alpha=1.0):
        """Ellipse rotated by deg degrees (for toes, ears, the halo)."""
        a = math.radians(deg)
        ca, sa = math.cos(a), math.sin(a)
        bound = math.hypot(rx, ry) + 2
        for yy in range(int((cy - bound) * SS), int((cy + bound) * SS) + 1):
            dy = yy / SS - cy
            # Solve |(x', y')| ellipse equation for x at this y.
            # x' = dx*ca + dy*sa ; y' = -dx*sa + dy*ca
            A = (ca / rx) ** 2 + (sa / ry) ** 2
            B = 2 * dy * ca * sa * (1 / rx ** 2 - 1 / ry ** 2)
            C = (dy * sa / rx) ** 2 + (dy * ca / ry) ** 2 - 1
            disc = B * B - 4 * A * C
            if disc < 0:
                continue
            root = math.sqrt(disc)
            x0 = cx + (-B - root) / (2 * A)
            x1 = cx + (-B + root) / (2 * A)
            if alpha >= 1.0:
                self.span(yy, x0 * SS, x1 * SS, colour)
            else:
                self.span_alpha(yy, x0 * SS, x1 * SS, colour, alpha)

    def polygon(self, points, colour):
        ys = [p[1] for p in points]
        for yy in range(int(min(ys) * SS), int(max(ys) * SS) + 1):
            y = yy / SS
            nodes = []
            for i in range(len(points)):
                x0, y0 = points[i]
                x1, y1 = points[(i + 1) % len(points)]
                if (y0 <= y < y1) or (y1 <= y < y0):
                    nodes.append(x0 + (y - y0) * (x1 - x0) / (y1 - y0))
            nodes.sort()
            for i in range(0, len(nodes) - 1, 2):
                self.span(yy, nodes[i] * SS, nodes[i + 1] * SS, colour)

    def line(self, x0, y0, x1, y1, width, colour):
        steps = max(2, int(math.hypot(x1 - x0, y1 - y0) * SS))
        r = width / 2
        for i in range(steps + 1):
            t = i / steps
            self.ellipse(x0 + (x1 - x0) * t, y0 + (y1 - y0) * t,
                         r, r, colour)

    def arc(self, cx, cy, rx, ry, start_deg, end_deg, width, colour):
        steps = max(8, int(abs(end_deg - start_deg) * 2))
        prev = None
        for i in range(steps + 1):
            a = math.radians(start_deg + (end_deg - start_deg) * i / steps)
            p = (cx + rx * math.cos(a), cy + ry * math.sin(a))
            if prev is not None:
                self.line(prev[0], prev[1], p[0], p[1], width, colour)
            prev = p


def pawprint(c, cx, cy, scale, deg, colour=PAINT):
    """One unmistakable pawprint: a pad and four toes, rotated as a set."""
    a = math.radians(deg)
    ca, sa = math.cos(a), math.sin(a)

    def place(dx, dy):
        return (cx + (dx * ca - dy * sa) * scale,
                cy + (dx * sa + dy * ca) * scale)

    px, py = place(0, 14)
    c.rot_ellipse(px, py, 30 * scale, 24 * scale, deg, colour)
    for dx, dy, tilt in ((-38, -16, -28), (-14, -30, -9),
                         (14, -30, 9), (38, -16, 28)):
        tx, ty = place(dx, dy)
        c.rot_ellipse(tx, ty, 12.5 * scale, 17 * scale, deg + tilt, colour)


def draw_room(c):
    # Wall with a gentle vertical gradient, then floor and baseboard.
    for y in range(0, 712):
        c.rect(0, y, SIZE, 1, mix(WALL_TOP, WALL_BOT, y / 712))
    c.rect(0, 712, SIZE, SIZE - 712, FLOOR)
    for i, y in enumerate(range(752, SIZE, 58)):
        c.rect(0, y, SIZE, 4, FLOOR_LINE)
    c.rect(0, 692, SIZE, 22, BASEBOARD)
    # A framed fish portrait, hanging just slightly crooked.  Nobody
    # knows how it got that way.  Certainly not the cat.
    def rot_rect(cx, cy, w, h, deg):
        a = math.radians(deg)
        ca, sa = math.cos(a), math.sin(a)
        return [(cx + dx * ca - dy * sa, cy + dx * sa + dy * ca)
                for dx, dy in ((-w / 2, -h / 2), (w / 2, -h / 2),
                               (w / 2, h / 2), (-w / 2, h / 2))]
    c.polygon(rot_rect(222, 306, 300, 236, -6), (146, 96, 58))
    c.polygon(rot_rect(222, 306, 264, 200, -6), (224, 242, 240))
    # The fish, drawn in the frame's tilted frame of reference.
    a = math.radians(-6)
    ca, sa = math.cos(a), math.sin(a)
    def fp(dx, dy):
        return (222 + dx * ca - dy * sa, 306 + dx * sa + dy * ca)
    fx, fy = fp(-8, 0)
    c.rot_ellipse(fx, fy, 74, 40, -6, (64, 164, 178))
    c.polygon([fp(58, 0), fp(108, -42), fp(108, 42)], (64, 164, 178))
    ex, ey = fp(-48, -12)
    c.ellipse(ex, ey, 8, 8, (255, 255, 255))
    c.ellipse(ex, ey, 4, 4, INK)
    for dx, dy, r in ((-84, -52, 10), (-62, -72, 7), (36, 58, 8)):
        bx, by = fp(dx, dy)
        c.ellipse(bx, by, r, r, (168, 214, 224))
    # A pale oval rug: the stage the evidence is printed on.
    c.ellipse(560, 884, 478, 128, RUG_EDGE)
    c.ellipse(560, 884, 452, 110, RUG)
    c.ellipse(560, 884, 398, 88, mix(RUG, RUG_EDGE, 0.16))
    c.ellipse(560, 884, 380, 80, RUG)


def draw_paint_can(c):
    """The tipped-over can, mouth toward the rug, still spilling."""
    # Soft shadow, then the spill puddle the trail starts from.
    c.ellipse(168, 886, 150, 30, SHADOW, alpha=0.18)
    for cx, cy, rx, ry in ((238, 862, 96, 30), (300, 884, 82, 26),
                            (196, 888, 70, 22), (330, 856, 44, 16)):
        c.ellipse(cx, cy, rx, ry, PAINT)
    c.ellipse(262, 856, 52, 13, PAINT_LIGHT)
    # Can body lying on its side: a slanted cylinder.
    c.polygon([(58, 742), (196, 700), (238, 836), (100, 878)], CAN)
    c.polygon([(58, 742), (196, 700), (212, 756), (74, 798)], CAN_DARK)
    # Blue label band across the body.
    c.polygon([(92, 854), (222, 814), (238, 836), (100, 878)], PAINT_DARK)
    c.polygon([(74, 798), (212, 756), (222, 790), (84, 832)], PAINT)
    # Open mouth: dark rim, paint surface inside, dripping over the lip.
    c.rot_ellipse(216, 768, 34, 72, 17, CAN_DARK)
    c.rot_ellipse(216, 768, 26, 62, 17, PAINT_DARK)
    c.rot_ellipse(212, 762, 19, 50, 17, PAINT)
    c.rot_ellipse(206, 742, 8, 22, 17, PAINT_LIGHT)
    c.polygon([(228, 822), (248, 820), (240, 872)], PAINT)
    # The lid, flung aside, paint-side up.
    c.ellipse(96, 936, 62, 20, CAN_DARK)
    c.ellipse(96, 932, 54, 16, CAN)
    c.ellipse(90, 930, 38, 11, PAINT)


def draw_trail(c):
    """The guilty zigzag: five prints from the puddle to the blue paw."""
    prints = [
        (374, 826, 0.88, 62),
        (436, 944, 1.04, 88),
        (532, 884, 0.98, 56),
        (618, 954, 1.04, 78),
    ]
    for cx, cy, scale, deg in prints:
        pawprint(c, cx, cy, scale, deg)


def draw_cat(c):
    cx = 712  # the defendant, centre-right, taking up most of the frame

    # Ground shadow and the tail, curled primly around the right side.
    c.ellipse(cx + 6, 902, 238, 42, SHADOW, alpha=0.16)
    c.arc(cx + 150, 812, 128, 84, -38, 168, 52, CAT)
    c.arc(cx + 150, 812, 128, 84, 118, 140, 54, CAT_DARK)
    c.arc(cx + 150, 812, 128, 84, 152, 168, 54, CAT_CREAM)

    # Sitting body: a wide pear, haunches out, chest up.
    c.ellipse(cx, 692, 196, 222, CAT)
    c.ellipse(cx - 152, 806, 96, 104, CAT)      # left haunch
    c.ellipse(cx + 152, 806, 96, 104, CAT)      # right haunch
    c.ellipse(cx, 716, 118, 178, CAT_CREAM)     # cream chest bib
    # Body stripes on the haunches.
    for side in (-1, 1):
        for i, dy in enumerate((-38, 6, 50)):
            c.arc(cx + side * 168, 800 + dy, 58, 40,
                  200 if side < 0 else -20, 320 if side < 0 else 80,
                  13, CAT_DARK)

    # Front legs placed neatly together, paws side by side.
    for side in (-1, 1):
        c.rot_ellipse(cx + side * 52, 786, 40, 118, side * 3, CAT)
    c.ellipse(cx + 52, 894, 52, 30, CAT)        # right paw: still orange
    # Left paw, where the trail ends: dipped solid cobalt to mid-leg,
    # like a sock it is pretending not to be wearing.
    c.rot_ellipse(cx - 52, 858, 40, 50, -3, PAINT)
    c.ellipse(cx - 52, 894, 52, 30, PAINT)
    c.ellipse(cx - 66, 884, 22, 9, PAINT_LIGHT)
    for dx in (-18, 0, 18):     # toe lines, so the blue blob reads as a paw
        c.line(cx - 52 + dx, 880, cx - 52 + dx, 904, 5, PAINT_DARK)
    # Toe lines on the clean paw.
    for dx in (-18, 0, 18):
        c.line(cx + 52 + dx, 878, cx + 52 + dx, 902, 5, CAT_DARK)

    # Ears, up and attentive, as if butter wouldn't melt.
    for side in (-1, 1):
        c.polygon([(cx + side * 138, 356), (cx + side * 178, 196),
                   (cx + side * 52, 268)], CAT)
        c.polygon([(cx + side * 126, 330), (cx + side * 152, 238),
                   (cx + side * 76, 282)], CAT_PINK)

    # Head: big, round, chin high.
    c.ellipse(cx, 392, 186, 164, CAT)
    c.ellipse(cx - 128, 452, 62, 54, CAT)       # cheek fluff
    c.ellipse(cx + 128, 452, 62, 54, CAT)
    c.ellipse(cx, 468, 96, 72, CAT_CREAM)       # muzzle
    # Forehead tabby stripes.
    for dx, h in ((-56, 44), (0, 56), (56, 44)):
        c.line(cx + dx, 252, cx + dx, 252 + h, 15, CAT_DARK)
    # Cheek stripes.
    for side in (-1, 1):
        c.line(cx + side * 150, 420, cx + side * 108, 432, 11, CAT_DARK)
        c.line(cx + side * 148, 462, cx + side * 110, 466, 11, CAT_DARK)

    # The innocent face: eyes closed in serene arcs, tiny smug mouth.
    c.arc(cx - 78, 398, 40, 30, 15, 165, 11, INK)
    c.arc(cx + 78, 398, 40, 30, 15, 165, 11, INK)
    c.arc(cx - 78, 356, 34, 20, 200, 320, 8, CAT_DARK)   # raised brows
    c.arc(cx + 78, 356, 34, 20, 220, 340, 8, CAT_DARK)
    c.polygon([(cx - 17, 452), (cx + 17, 452), (cx, 472)], CAT_PINK)
    c.arc(cx - 22, 470, 24, 20, 10, 150, 8, INK)         # cat mouth, left
    c.arc(cx + 22, 470, 24, 20, 30, 170, 8, INK)         # cat mouth, right
    c.ellipse(cx - 116, 470, 30, 17, CAT_PINK)           # blush
    c.ellipse(cx + 116, 470, 30, 17, CAT_PINK)
    # Whiskers, perfectly tidy.
    for side in (-1, 1):
        for dy, tilt in ((-16, -14), (4, 0), (24, 14)):
            c.line(cx + side * 62, 458 + dy,
                   cx + side * 196, 458 + dy + tilt, 6, INK)

    # The halo: slightly tilted, floating, doing a lot of heavy lifting.
    c.rot_ellipse(cx, 168, 118, 34, -7, HALO_DARK)
    c.rot_ellipse(cx, 162, 118, 34, -7, HALO)
    c.rot_ellipse(cx, 162, 88, 20, -7, WALL_TOP)
    # Sparkles around it.
    for sx, sy, s in ((cx - 176, 150, 20), (cx + 182, 196, 16),
                      (cx + 150, 104, 13), (cx - 148, 232, 12)):
        c.polygon([(sx, sy - s), (sx + s * 0.28, sy - s * 0.28),
                   (sx + s, sy), (sx + s * 0.28, sy + s * 0.28),
                   (sx, sy + s), (sx - s * 0.28, sy + s * 0.28),
                   (sx - s, sy), (sx - s * 0.28, sy - s * 0.28)], HALO)


def draw_scene(c):
    draw_room(c)
    draw_paint_can(c)
    draw_cat(c)
    draw_trail(c)   # foreground prints, in front of the defendant


def downsample(px):
    """Box-downsample the supersampled buffer to SIZE x SIZE rows."""
    rows = []
    stride = W * 3
    for y in range(SIZE):
        top = (y * SS) * stride
        row = bytearray(SIZE * 3)
        for x in range(SIZE):
            acc = [0, 0, 0]
            base = top + x * SS * 3
            for dy in range(SS):
                i = base + dy * stride
                for dx in range(SS):
                    j = i + dx * 3
                    acc[0] += px[j]
                    acc[1] += px[j + 1]
                    acc[2] += px[j + 2]
            o = x * 3
            n = SS * SS
            row[o] = (acc[0] + n // 2) // n
            row[o + 1] = (acc[1] + n // 2) // n
            row[o + 2] = (acc[2] + n // 2) // n
        rows.append(bytes(row))
    return rows


def png_bytes(rows):
    def chunk(kind, data):
        return (struct.pack(">I", len(data)) + kind + data
                + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF))

    raw = b"".join(b"\x00" + row for row in rows)
    ihdr = struct.pack(">IIBBBBB", SIZE, SIZE, 8, 2, 0, 0, 0)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr)
            + chunk(b"IDAT", zlib.compress(raw, 9)) + chunk(b"IEND", b""))


def main():
    # This bounty hands the program no input files; the picture is fixed.
    _input_dir = os.environ.get("MAKEFUN_INPUT_DIR", "/input")
    out_dir = os.environ.get("MAKEFUN_OUTPUT_DIR", "/output")
    os.makedirs(out_dir, exist_ok=True)
    canvas = Canvas()
    draw_scene(canvas)
    data = png_bytes(downsample(canvas.px))
    path = os.path.join(out_dir, "entry.png")
    with open(path, "wb") as fh:
        fh.write(data)
    os.chmod(path, 0o644)


if __name__ == "__main__":
    main()
