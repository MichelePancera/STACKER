"""Generate the product mark's path: one row of tiles making an arch, a bridge.

Prints the `d` attribute for the white path in MK.brandMark (src/core.js).
The arch is a half ellipse standing on a flat ground line; each tile is the
band between the outer and inner ellipse over an equal slice of the angle,
with a small gap between tiles.

    python tools/brand_mark.py
"""
import math

CENTER_X, GROUND_Y = 13.0, 18.8     # the arch's middle, and the ground its feet stand on (viewBox 0 0 26 26)
OUTER = (10.4, 11.6)                # outer edge: half-width, height
INNER = (6.9, 8.1)                  # inner edge (the opening under the bridge)
TILES = 7
GAP = 0.07                          # gap between tiles, in radians
STEPS = 6                           # points per tile edge, so the curve stays smooth


def point(radii, t):
    """A point on the ellipse with these radii, at angle t (0 = right foot, pi = left foot)."""
    half_width, height = radii
    return CENTER_X + half_width * math.cos(t), GROUND_Y - height * math.sin(t)


def tile(start, end):
    """One tile as a closed path: along the outer edge, then back along the inner edge."""
    outer = [point(OUTER, start + (end - start) * i / STEPS) for i in range(STEPS + 1)]
    inner = [point(INNER, end - (end - start) * i / STEPS) for i in range(STEPS + 1)]
    pts = outer + inner
    return "M" + " L".join(f"{x:.2f} {y:.2f}" for x, y in pts) + "Z"


def main():
    slice_ = math.pi / TILES
    paths = []
    for k in range(TILES):
        # The feet sit flat on the ground: no gap below the first and last tile.
        start = k * slice_ + (GAP / 2 if k > 0 else 0)
        end = (k + 1) * slice_ - (GAP / 2 if k < TILES - 1 else 0)
        paths.append(tile(start, end))
    print("".join(paths))


if __name__ == "__main__":
    main()
