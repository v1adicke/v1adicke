"""Draws assets/sign-*.webp, x-rays of the things the links under the header stand for.

They are made the way lily.py makes the flower: random points on thin surfaces are projected and counted.
One picture serves both themes as a mask, so it only holds how much light there is.

Run: uv run --with numpy --with pillow tools/signs.py
"""

import numpy as np
from lily import OUT, develop, smooth, turn
from PIL import Image

WIDTH, HEIGHT = 304, 184  # twice the size it is shown at
UNIT = 66                 # pixels in one unit of a thing, which is about two units tall
CELL = 8                  # the squares it falls apart into

rng = np.random.default_rng(27)


def patch(corner, side, other, count, weight=1.0, triangle=False):
    """Points on a parallelogram or on the triangle that is half of it."""
    u, v = rng.random((2, count))
    if triangle:
        u, v = np.where(u + v > 1, (1 - u, 1 - v), (u, v))
    corner, side, other = (np.array(value, float)[:, None] for value in (corner, side, other))
    return corner + side * u + other * v, np.broadcast_to(weight, count)


def wire(points, count, weight=1.0, thick=0.006, closed=False):
    """Points along a bent wire."""
    points = np.array(points, float)
    if closed:
        points = np.vstack([points, points[:1]])
    lengths = np.linalg.norm(np.diff(points, axis=0), axis=1)
    part = rng.choice(len(lengths), count, p=lengths / lengths.sum())
    along = rng.random(count)[:, None]
    line = points[part] * (1 - along) + points[part + 1] * along
    return (line + rng.normal(0, thick, (count, 3))).T, np.full(count, weight)


def rounded(width, height, radius, z=0.0):
    """The outline of a flat plate with rounded corners."""
    corners = ((1, 1, 0), (-1, 1, 1), (-1, -1, 2), (1, -1, 3))
    return [(x * (width - radius) + radius * np.cos(angle), y * (height - radius) + radius * np.sin(angle), z)
            for x, y, quarter in corners for angle in (quarter + np.linspace(0, 1, 8)) * np.pi / 2]


def edge_distance(x, y, outline):
    """How far points are from the outline, and whether they are inside it."""
    nearest, inside = np.full(x.size, np.inf), np.zeros(x.size, bool)
    for (ax, ay), (bx, by) in zip(outline, np.roll(outline, -1, 0)):
        along = np.clip(((x - ax) * (bx - ax) + (y - ay) * (by - ay)) / ((bx - ax) ** 2 + (by - ay) ** 2 + 1e-12), 0, 1)
        nearest = np.minimum(nearest, np.hypot(x - ax - along * (bx - ax), y - ay - along * (by - ay)))
        inside ^= ((ay > y) != (by > y)) & (x < (bx - ax) * (y - ay) / (by - ay + 1e-12) + ax)
    return nearest, inside


def balloon(outline, count, depth, weight=1.0):
    """A hollow body with this outline, blown up like a pillow."""
    outline = np.array(outline, float)[:, :2]
    (left, low), (right, high) = outline.min(0), outline.max(0)
    x, y = rng.uniform(left, right, count), rng.uniform(low, high, count)
    distance, inside = edge_distance(x, y, outline)
    x, y, rise = x[inside], y[inside], np.clip(distance[inside] / depth, 0.002, 1)
    z = depth * np.sqrt(1 - (1 - rise) ** 2) * rng.choice((-1, 1), x.size)
    return np.stack([x, y, z]), weight / np.sqrt(1 - (1 - rise) ** 2)


def ball():
    """A football. Its seams are an icosahedron with the corners cut off."""
    golden = (1 + 5 ** 0.5) / 2
    tops = np.array([(0, a, b * golden) for a in (1, -1) for b in (1, -1)])
    tops = np.vstack([tops, np.roll(tops, 1, 1), np.roll(tops, 2, 1)]) / np.hypot(1, golden)
    near = [(i, j) for i in range(12) for j in range(12) if i != j and tops[i] @ tops[j] > 0.4]

    def seam(a, b):
        steps = np.linspace(0, 1, 9)[:, None]
        line = a * (1 - steps) + b * steps
        return line / np.linalg.norm(line, axis=1, keepdims=True)

    shell = rng.normal(size=(3, 900_000))
    shell /= np.linalg.norm(shell, axis=0)
    dark = np.zeros(shell.shape[1], bool)
    parts = [wire(seam(tops[i] * 2 / 3 + tops[j] / 3, tops[i] / 3 + tops[j] * 2 / 3), 9_000, 1.5) for i, j in near if i < j]
    for top in range(12):
        corners = [tops[top] * 2 / 3 + tops[j] / 3 for i, j in near if i == top]
        inside = tops[top] @ shell > 0.8
        for a in range(5):
            for b in range(a):
                if np.linalg.norm(corners[a] - corners[b]) < 0.4:
                    parts.append(wire(seam(corners[a], corners[b]), 9_000, 1.5))
                    normal = np.cross(corners[a], corners[b])
                    inside &= (normal @ shell) * (normal @ tops[top]) > 0
        dark |= inside
    return [(shell, np.where(dark, 1.15, 0.34)), *parts], 0.35, 0.25


def windows():
    """Three glass windows one behind the other."""
    parts = []
    for layer, z in enumerate((-0.62, 0.0, 0.62)):
        outline = rounded(1.02, 0.68, 0.16, z)
        x, y = rng.uniform(-1.02, 1.02, 300_000), rng.uniform(-0.68, 0.68, 300_000)
        _, inside = edge_distance(x, y, np.array(outline)[:, :2])
        parts += [(np.stack([x, y, np.full(x.size, z)])[:, inside], np.full(inside.sum(), 0.42)),
                  wire(outline, 110_000, 1.1, closed=True)]
    for dot in (-0.82, -0.68, -0.54):
        angle, far = rng.random(7_000) * 2 * np.pi, np.sqrt(rng.random(7_000)) * 0.05
        parts.append((np.stack([dot + far * np.cos(angle), 0.48 + far * np.sin(angle), np.full(7_000, z)]), np.full(7_000, 1.6)))
    parts.append(wire([(-0.38, 0.68, z), (-0.38, -0.68, z)], 30_000, 0.7))
    for row, end in enumerate((0.72, 0.42, 0.62, 0.2)):
        parts.append(wire([(-0.18, 0.34 - row * 0.24, z), (end, 0.34 - row * 0.24, z)], 16_000, 1.1, 0.012))
    return parts, -0.62, 0.36


def bubble():
    """A chat bubble with a pulse in it."""
    outline = [(x, y + 0.14) for x, y, _ in rounded(1.12, 0.74, 0.42)]
    tail = next(index for index, (x, y) in enumerate(outline) if x < -0.5 and y < -0.55)
    outline[tail + 1:tail + 1] = [(-0.62, -0.62), (-0.86, -1.0), (-0.24, -0.6)]
    pulse = [(-0.86, 0.12), (-0.46, 0.12), (-0.34, 0.28), (-0.2, 0.0), (-0.02, 0.62), (0.16, -0.34), (0.3, 0.24), (0.4, 0.12), (0.86, 0.12)]
    return [balloon(outline, 1_500_000, 0.42, 0.2), wire([(x, y, 0) for x, y in pulse], 260_000, 1.5, 0.012)], 0.42, 0.12


def block():
    """A block out of a game, eight by eight squares on each side."""
    parts = []
    for axis in range(3):
        for side in (-0.78, 0.78):
            corner, first, second = np.full(3, -0.78), np.zeros(3), np.zeros(3)
            corner[axis], first[axis - 1], second[axis - 2] = side, 1.56, 1.56
            points, _ = patch(corner, first, second, 260_000)
            cell = ((points + 0.78) / 0.195).astype(int)
            shade = rng.choice((0.22, 0.4, 0.62, 1.05), (8, 8), p=(0.3, 0.35, 0.25, 0.1))
            parts.append((points, shade[np.clip(cell[axis - 1], 0, 7), np.clip(cell[axis - 2], 0, 7)]))
            parts.append(wire([corner, corner + first, corner + first + second, corner + second], 70_000, 1.0, closed=True))
    return [(points * 0.92, weight) for points, weight in parts], 0.66, 0.5


def plane():
    """A paper plane."""
    nose, keel = np.array((0, 0, 1.5)), np.array((0, -0.5, -0.86))
    parts = []
    for side in (-1, 1):
        tip, fold = np.array((side * 1.0, 0.16, -1.0)), np.array((side * 0.17, 0.06, -0.8))
        parts += [patch(nose, tip - nose, fold - nose, 420_000, 0.5, True), patch(nose, fold - nose, keel - nose, 260_000, 0.55, True),
                  wire([nose, tip, fold], 90_000, 1.2, closed=True), wire([fold, keel, nose], 60_000, 1.1)]
    return [(points * 1.2, weight) for points, weight in parts], 1.0, 0.62, 0.98


def photograph(parts, yaw, pitch, roll=0.0):
    picture = np.zeros(WIDTH * HEIGHT)
    for (x, y, z), weight in parts:
        z, x = turn(z, x, yaw)
        y, z = turn(y, z, pitch)
        x, y = turn(x, y, roll)
        near = UNIT * 9 / (9 - z)
        column = np.floor(WIDTH / 2 + x * near + rng.random(x.size) - 0.5).astype(int)
        row = np.floor(HEIGHT / 2 - y * near + rng.random(x.size) - 0.5).astype(int)
        seen = (column >= 0) & (column < WIDTH) & (row >= 0) & (row < HEIGHT)
        picture += np.bincount(row[seen] * WIDTH + column[seen], weight[seen], WIDTH * HEIGHT)
    return picture.reshape(HEIGHT, WIDTH)


def shatter(picture):
    """The lower left side falls apart into a few squares, as the flower does."""
    broken = picture.copy()
    half = CELL // 2
    for y in range(0, HEIGHT, half):
        for x in range(0, WIDTH, half):
            part = picture[y:y + half, x:x + half]
            wear = smooth(0.42, 1.15, (WIDTH / 2 - x + (y - HEIGHT / 2) * 0.8) / 88)
            if part.mean() < 0.06 or rng.random() > wear:
                continue
            broken[y:y + half, x:x + half] = 0 if rng.random() < 0.4 else part.mean() * rng.uniform(0.8, 1.3)
            if rng.random() < 0.22:
                away = rng.exponential(2.2) + 1
                to_x, to_y = x - int(away * 1.6) * half, y + int(away * rng.random()) * half
                size = half if rng.random() < 0.75 else CELL
                if to_x >= 0 and to_y + size <= HEIGHT:
                    broken[to_y:to_y + size, to_x:to_x + size] = part.mean() * rng.uniform(0.5, 1.1)
    return np.clip(broken, 0, 1)


if __name__ == "__main__":
    for sign in (ball, windows, bubble, block, plane):
        light = photograph(*sign())
        light = shatter(develop(light, np.percentile(light[light > 0], 93), ((2, 0.16), (7, 0.10), (20, 0.05))))
        out = OUT / f"sign-{sign.__name__}.webp"
        Image.fromarray((light * 255 + 0.5).astype(np.uint8)).save(out, quality=88, method=6)
        print(f"Wrote {out.name}, {out.stat().st_size // 1024} KB")
