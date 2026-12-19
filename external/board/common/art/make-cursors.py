#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Generate the original "Pionix" Xcursor theme (pure Python, no dependencies).

Shapes are described with signed distance functions (SDF) in a 32x32 design
grid, rendered with 4x4 supersampling at 24, 32 and 48 px, and written in the
Xcursor file format. Usage:  make-cursors.py OUTPUT_THEME_DIR
"""
import math
import os
import struct
import sys

SIZES = (24, 32, 48)
DESIGN = 32.0
FILL = (255, 255, 255)
LINE = (17, 24, 39)        # outline (#111827)
ACCENT = (20, 184, 166)    # Pionix teal (#14B8A6)
RED = (220, 38, 38)


# ---------------------------------------------------------------- SDF helpers
def seg_dist(px, py, ax, ay, bx, by):
    dx, dy = bx - ax, by - ay
    l2 = dx * dx + dy * dy
    t = 0.0 if l2 == 0 else max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / l2))
    qx, qy = ax + t * dx - px, ay + t * dy - py
    return math.sqrt(qx * qx + qy * qy)


def poly(points):
    n = len(points)

    def f(x, y):
        d = min(seg_dist(x, y, *points[i], *points[(i + 1) % n]) for i in range(n))
        inside = False
        j = n - 1
        for i in range(n):
            xi, yi = points[i]
            xj, yj = points[j]
            if (yi > y) != (yj > y) and x < (xj - xi) * (y - yi) / (yj - yi) + xi:
                inside = not inside
            j = i
        return -d if inside else d
    return f


def capsule(ax, ay, bx, by, r):
    return lambda x, y: seg_dist(x, y, ax, ay, bx, by) - r


def circle(cx, cy, r):
    return lambda x, y: math.hypot(x - cx, y - cy) - r


def ring(cx, cy, r, w):
    return lambda x, y: abs(math.hypot(x - cx, y - cy) - r) - w


def union(*fs):
    return lambda x, y: min(f(x, y) for f in fs)


def subtract(a, b):
    return lambda x, y: max(a(x, y), -b(x, y))


def transform(f, cx, cy, angle_deg):
    a = math.radians(angle_deg)
    ca, sa = math.cos(a), math.sin(a)

    def g(x, y):
        dx, dy = x - cx, y - cy
        return f(cx + dx * ca + dy * sa, cy - dx * sa + dy * ca)
    return g


def arc(cx, cy, r, w, a0, a1):
    """Stroke of a circular arc from angle a0 to a1 (degrees, clockwise screen)."""
    def f(x, y):
        ang = math.degrees(math.atan2(y - cy, x - cx)) % 360
        lo, hi = a0 % 360, a1 % 360
        within = lo <= ang <= hi if lo <= hi else (ang >= lo or ang <= hi)
        if within:
            return abs(math.hypot(x - cx, y - cy) - r) - w
        e0 = (cx + r * math.cos(math.radians(a0)), cy + r * math.sin(math.radians(a0)))
        e1 = (cx + r * math.cos(math.radians(a1)), cy + r * math.sin(math.radians(a1)))
        return min(math.hypot(x - e0[0], y - e0[1]), math.hypot(x - e1[0], y - e1[1])) - w
    return f


# --------------------------------------------------------------- rendering
def render(layers, size, outline=1.35, shadow=True):
    """layers: list of (sdf, fill_rgb). Each layer gets a dark outline."""
    s = DESIGN / size
    sub = 4
    out = []
    for py in range(size):
        for px in range(size):
            acc = [0.0, 0.0, 0.0, 0.0]  # premultiplied
            for sy in range(sub):
                for sx in range(sub):
                    x = (px + (sx + 0.5) / sub) * s
                    y = (py + (sy + 0.5) / sub) * s
                    col = None
                    for f, rgb in reversed(layers):  # topmost first
                        d = f(x, y)
                        if d <= 0:
                            col = (LINE if d > -outline else rgb, 1.0)
                            break
                        if d <= outline:
                            col = (LINE, 1.0)
                            break
                    if col is None and shadow:
                        d = min(f(x - 1.2, y - 1.6) for f, _ in layers)
                        if d < 2.2:
                            a = 0.28 * (1.0 - max(0.0, d) / 2.2)
                            col = ((0, 0, 0), a)
                    if col:
                        (r, g, b), a = col
                        acc[0] += r * a
                        acc[1] += g * a
                        acc[2] += b * a
                        acc[3] += a
            n = sub * sub
            a = acc[3] / n
            out.append((int(round(acc[0] / n)), int(round(acc[1] / n)),
                        int(round(acc[2] / n)), int(round(a * 255))))
    return out


def xcursor(frames_by_size):
    """frames_by_size: {size: [(pixels, xhot, yhot, delay), ...]}"""
    chunks = []
    for size, frames in sorted(frames_by_size.items()):
        for pixels, xh, yh, delay in frames:
            data = b"".join(struct.pack("<I", (a << 24) | (r << 16) | (g << 8) | b)
                            for r, g, b, a in pixels)
            hdr = struct.pack("<IIIIIIIII", 36, 0xFFFD0002, size, 1, size, size, xh, yh, delay)
            chunks.append((size, hdr + data))
    ntoc = len(chunks)
    pos = 16 + ntoc * 12
    toc = b""
    body = b""
    for size, c in chunks:
        toc += struct.pack("<III", 0xFFFD0002, size, pos + len(body))
        body += c
    return b"Xcur" + struct.pack("<III", 16, 0x10000, ntoc) + toc + body


# --------------------------------------------------------------- shapes
ARROW = poly([(3, 2), (3, 24), (8.5, 19.2), (12.2, 27.2), (16, 25.6), (12.4, 17.8), (19.6, 17.6)])


def arrow_layers():
    return [(ARROW, FILL), (circle(6.6, 9.6, 0.01), ACCENT)]


def ibeam():
    return [(union(capsule(16, 6, 16, 26, 2.0), capsule(12, 5, 20, 5, 2.0),
                   capsule(12, 27, 20, 27, 2.0)), FILL)]


def hand():
    finger = capsule(13, 6, 13, 17, 2.6)
    f2 = capsule(17.6, 13, 17.6, 19, 2.4)
    f3 = capsule(21.6, 14, 21.6, 20, 2.3)
    f4 = capsule(25.2, 15.5, 25.2, 21, 2.1)
    palm = poly([(10.4, 16), (27.3, 17), (27.3, 23), (23.5, 29), (14, 29), (9, 22)])
    thumb = capsule(10, 17, 7, 21.5, 2.2)
    return [(union(finger, f2, f3, f4, palm, thumb), FILL)]


def double_arrow(angle):
    shaft = capsule(16, 8, 16, 24, 1.5)
    head1 = poly([(16, 2.5), (22, 9.5), (10, 9.5)])
    head2 = poly([(16, 29.5), (22, 22.5), (10, 22.5)])
    return [(transform(union(shaft, head1, head2), 16, 16, angle), FILL)]


def move():
    v = union(capsule(16, 8, 16, 24, 1.5), poly([(16, 2.5), (21, 8.5), (11, 8.5)]),
              poly([(16, 29.5), (21, 23.5), (11, 23.5)]))
    h = transform(v, 16, 16, 90)
    return [(union(v, h), FILL)]


def crosshair():
    return [(union(capsule(16, 3, 16, 12.5, 1.9), capsule(16, 19.5, 16, 29, 1.9),
                   capsule(3, 16, 12.5, 16, 1.9), capsule(19.5, 16, 29, 16, 1.9)), FILL),
            (circle(16, 16, 1.2), ACCENT)]


def not_allowed():
    o = ring(16, 16, 10, 2.2)
    bar = transform(capsule(16, 7, 16, 25, 2.2), 16, 16, 45)
    return [(circle(16, 16, 12.2), FILL), (union(o, bar), RED)]


def spinner(phase, cx=16.0, cy=16.0, r=9.0):
    return [(ring(cx, cy, r, 2.6), FILL),
            (arc(cx, cy, r, 1.5, phase, phase + 110), ACCENT)]


def progress(phase):
    return arrow_layers() + spinner(phase, 24.0, 24.5, 5.5)


def help_cursor():
    q = union(arc(24.5, 21.5, 3.2, 1.1, 180, 90), capsule(24.5, 24.7, 24.5, 26, 1.1))
    return arrow_layers() + [(circle(24.5, 24, 6.8), ACCENT), (q, FILL)]


def build(name, layers_fn, hot, frames=1, delay=70):
    out = {}
    for size in SIZES:
        k = size / DESIGN
        xh, yh = int(round(hot[0] * k)), int(round(hot[1] * k))
        fr = []
        for i in range(frames):
            layers = layers_fn(i * 360.0 / frames) if frames > 1 else layers_fn()
            fr.append((render(layers, size), xh, yh, delay if frames > 1 else 0))
        out[size] = fr
    return xcursor(out)


CURSORS = {
    "left_ptr": (arrow_layers, (3, 2), 1),
    "text": (ibeam, (16, 16), 1),
    "pointer": (hand, (13, 4), 1),
    "grab": (hand, (16, 16), 1),
    "move": (move, (16, 16), 1),
    "ns-resize": (lambda: double_arrow(0), (16, 16), 1),
    "ew-resize": (lambda: double_arrow(90), (16, 16), 1),
    "nwse-resize": (lambda: double_arrow(-45), (16, 16), 1),
    "nesw-resize": (lambda: double_arrow(45), (16, 16), 1),
    "crosshair": (crosshair, (16, 16), 1),
    "not-allowed": (not_allowed, (16, 16), 1),
    "wait": (spinner, (16, 16), 8),
    "progress": (progress, (3, 2), 8),
    "help": (help_cursor, (3, 2), 1),
}

ALIASES = {
    "left_ptr": ["default", "top_left_arrow", "arrow", "left-arrow", "context-menu", "copy", "alias"],
    "text": ["xterm", "ibeam", "vertical-text"],
    "pointer": ["hand1", "hand2", "pointing_hand", "e29285e634086352946a0e7090d73106"],
    "grab": ["openhand", "grabbing", "closedhand", "dnd-move", "dnd-none", "dnd-copy", "dnd-link"],
    "move": ["fleur", "all-scroll", "size_all", "4498f0e0c1937ffe01fd06f973665830"],
    "ns-resize": ["n-resize", "s-resize", "top_side", "bottom_side", "row-resize",
                  "sb_v_double_arrow", "v_double_arrow", "size_ver", "split_v",
                  "00008160000006810000408080010102"],
    "ew-resize": ["e-resize", "w-resize", "left_side", "right_side", "col-resize",
                  "sb_h_double_arrow", "h_double_arrow", "size_hor", "split_h",
                  "028006030e0e7ebffc7f7070c0600140"],
    "nwse-resize": ["nw-resize", "se-resize", "top_left_corner", "bottom_right_corner",
                    "bd_double_arrow", "size_fdiag", "c7088f0f3e6c8088236ef8e1e3e70000"],
    "nesw-resize": ["ne-resize", "sw-resize", "top_right_corner", "bottom_left_corner",
                    "fd_double_arrow", "size_bdiag", "fcf1c3c7cd4491d801f1e1c78f100000"],
    "crosshair": ["cross", "tcross", "cell", "color-picker"],
    "not-allowed": ["crossed_circle", "no-drop", "forbidden", "circle",
                    "03b6e0fcb3499374a867c041f52298f0"],
    "wait": ["watch"],
    "progress": ["left_ptr_watch", "half-busy", "08e8e1c95fe2fc01f976f1e063a24ccd",
                 "3ecb610c1bf2410f44200f48c40d3599"],
    "help": ["question_arrow", "whats_this", "left_ptr_help", "5c6cd98b3f3ebcb1f9c7f1c204630408",
             "d9ce0ab605698f320427677b8b4fe600"],
}


def main():
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    theme = sys.argv[1]
    cdir = os.path.join(theme, "cursors")
    os.makedirs(cdir, exist_ok=True)
    for name, (fn, hot, frames) in CURSORS.items():
        data = build(name, fn, hot, frames)
        with open(os.path.join(cdir, name), "wb") as fh:
            fh.write(data)
        for alias in ALIASES.get(name, []):
            p = os.path.join(cdir, alias)
            if os.path.lexists(p):
                os.remove(p)
            os.symlink(name, p)
        print("cursor", name, len(data), "bytes")
    with open(os.path.join(theme, "index.theme"), "w", encoding="utf-8") as fh:
        fh.write("[Icon Theme]\nName=Pionix\nComment=Pionix OS icons and cursors (original)\n"
                 "Inherits=Adwaita,hicolor\nDirectories=\n")


if __name__ == "__main__":
    main()
