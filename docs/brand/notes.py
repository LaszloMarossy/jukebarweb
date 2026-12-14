"""JukeBar edition notes (user-approved 2026-12-14): Personal = single note, Venue = double note,
both dark red #8b1414, drawn over the grapefruit wheel. Geometry is in the 1024 icon space
(skin r=451 at 512,512); path(kind, cx, cy, r) maps it onto any grapefruit with skin radius r.
Ellipses become 64-point polygons so Android vector drawables can use the same path data."""
import math

COLOR = "#8b1414"

def _affine(sx, sy, tx, ty, ox, oy):
    # translate(tx ty) scale(sx sy) translate(-ox -oy)
    return lambda x, y: (tx + sx * (x - ox), ty + sy * (y - oy))

# (outer transform, shapes) in the 1024 space — copied from the approved SVGs.
NOTES = {
    "single": (_affine(1.5, 1.6, 512, 512, 517, 512), [
        ("ellipse", 485, 575, 50, 37, -22),
        ("rect", 510, 420, 26, 160),
        ("bezier", [(520, 420), [(530, 468), (608, 478), (592, 556)], [(584, 516), (560, 506), (536, 500)]]),
    ]),
    "double": (_affine(1.6, 1.6, 496, 512, 513, 518), [
        ("ellipse", 450, 587, 46, 34, -22),
        ("ellipse", 572, 565, 46, 34, -22),
        ("rect", 472, 448, 24, 140),
        ("rect", 594, 426, 24, 140),
        ("poly", [(472, 450), (618, 424), (618, 466), (472, 492)]),
    ]),
}

def path(kind, cx=512, cy=512, r=451):
    outer, shapes = NOTES[kind]
    k = r / 451.0
    def P(x, y):
        X, Y = outer(x, y)
        return (cx + (X - 512) * k, cy + (Y - 512) * k)
    f = lambda p: f"{p[0]:.2f},{p[1]:.2f}"
    out = []
    for s in shapes:
        if s[0] == "ellipse":
            _, ex, ey, rx, ry, rot = s
            a = math.radians(rot)
            pts = []
            for i in range(64):
                t = 2 * math.pi * i / 64
                x, y = rx * math.cos(t), ry * math.sin(t)
                pts.append(P(ex + x * math.cos(a) - y * math.sin(a), ey + x * math.sin(a) + y * math.cos(a)))
            out.append("M" + " L".join(f(p) for p in pts) + " Z")
        elif s[0] == "rect":
            _, x, y, w, h = s
            out.append("M" + " L".join(f(P(*p)) for p in [(x, y), (x + w, y), (x + w, y + h), (x, y + h)]) + " Z")
        elif s[0] == "poly":
            out.append("M" + " L".join(f(P(*p)) for p in s[1]) + " Z")
        elif s[0] == "bezier":
            start, c1, c2 = s[1]
            out.append("M" + f(P(*start)) + " C" + " ".join(f(P(*p)) for p in c1)
                       + " C" + " ".join(f(P(*p)) for p in c2) + " Z")
    return " ".join(out)

if __name__ == "__main__":
    import sys
    print(path(sys.argv[1], *map(float, sys.argv[2:])))
