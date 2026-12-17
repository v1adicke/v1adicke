"""Draws assets/lily-dark.webp and assets/lily-light.webp, the x-ray spider lily behind the header.

Every petal and stamen is a sheet in space. Millions of random points on them are projected onto the
picture and counted, so the plant gets bright where it is thick or seen edge-on, as on an x-ray.
Then the left half breaks into squares that drift down to the contribution calendar.

Run: uv run --with numpy --with pillow tools/lily.py
"""

from pathlib import Path

import numpy as np
from PIL import Image

OUT = Path(__file__).resolve().parent.parent / "assets"
WIDTH, HEIGHT = 1080, 892  # twice the size it is shown at
UNIT = 208                 # pixels in one unit of the plant, a petal is about 1.5 long
BASE = (612, 420)          # where the petals meet the stem
POINTS = 60_000_000
CELL = 14                  # the squares, half a calendar square with its gap

rng = np.random.default_rng(20261217)


def noise(x, y):
    """A fixed random number between 0 and 1 for a pair of whole numbers."""
    value = (np.asarray(x, np.uint32) * np.uint32(374761393) + np.asarray(y, np.uint32) * np.uint32(668265263))
    value = (value ^ (value >> np.uint32(13))) * np.uint32(1274126177)
    return ((value ^ (value >> np.uint32(16))) & np.uint32(0xFFFFFF)) / 16777216


def smooth(start, end, value):
    value = np.clip((value - start) / (end - start), 0, 1)
    return value * value * (3 - 2 * value)


def arc(u, length, start, end, bend):
    """A curve in the xy plane that begins at one heading and ends at another."""
    x = y = 0
    for step in range(14):
        angle = start + (end - start) * (u * (step + 0.5) / 14) ** bend
        x, y = x + np.sin(angle) * u * length / 14, y + np.cos(angle) * u * length / 14
    return x, y


def turn(a, b, angle):
    return a * np.cos(angle) - b * np.sin(angle), a * np.sin(angle) + b * np.cos(angle)


def place(flower, x, y, z):
    """Tilts a small flower outwards and sets it in its place in the umbel. Number 6 is the middle one."""
    tilt = np.where(flower == 6, 0.12, 1.02 + 0.12 * noise(flower, 40))
    x, y = turn(x, y + 0.22, -tilt)
    z, x = turn(z, x, flower * 1.0472 + 0.35)
    return np.stack([x, y, z])


def petal(flower, part, u, t):
    x, y = arc(u, 1.42 + 0.22 * noise(flower, part), 0.30, 3.05 + 0.7 * noise(flower + 9, part), 1.75)
    width = 0.092 * np.sin(np.pi * np.clip(u * 0.94 + 0.05, 0, 1)) ** 0.7 * (1 + 0.16 * np.sin(u * 46 + part * 2))
    z, x = turn(t * width, x - t * t * width * 0.55, part * 1.0472 + noise(flower, 3) * 0.5)
    return place(flower, x, y + 0.012 * np.sin(u * 38 + t * 3 + part), z)


def stamen(flower, part, u, t):
    x, y = arc(u, 1.72 + 0.22 * noise(flower + 3, part), 0.62 + 0.15 * noise(flower, part + 20),
               -0.75 - 0.35 * noise(flower + 5, part), 1.1)
    tip = np.where(u > 0.968, 0.020 * np.sqrt(np.clip(1 - ((u - 0.984) / 0.016) ** 2, 0, 1)), 0)
    z, x = turn(t * (0.0046 + tip), x, part * 0.8976 + 0.4 + noise(flower, 7))
    return place(flower, x, y, z)


def splat(points, weight):
    """Counts the points in the pixels they fall on."""
    x, y, z = points
    y, z = turn(y, z, -0.16)
    near = 7 / (7 - z)
    column = np.floor(BASE[0] + x * UNIT * near + rng.random(x.size) - 0.5).astype(int)
    row = np.floor(BASE[1] - y * UNIT * near + rng.random(x.size) - 0.5).astype(int)
    seen = (column >= 0) & (column < WIDTH) & (row >= 0) & (row < HEIGHT)
    return np.bincount(row[seen] * WIDTH + column[seen], np.broadcast_to(weight, x.shape)[seen],
                       WIDTH * HEIGHT).reshape(HEIGHT, WIDTH)


def plant():
    """Two layers, how much light the petals with the stem and the stamens give."""
    soft, hot = np.zeros((HEIGHT, WIDTH)), np.zeros((HEIGHT, WIDTH))
    batch = 1_000_000
    for _ in range(POINTS // batch):
        count = int(batch * 0.62)
        flower, part = rng.integers(0, 7, count), rng.integers(0, 6, count)
        u, t = rng.random(count), rng.random(count) * 2 - 1
        points = petal(flower, part, u, t)
        normal = np.cross(petal(flower, part, u + 0.004, t) - points, petal(flower, part, u, t + 0.02) - points, axis=0)
        facing = np.abs(normal[2]) / (np.linalg.norm(normal, axis=0) + 1e-12)
        veins = 0.55 + 0.75 * np.abs(np.sin(t * 9.5)) ** 6 + 0.5 * smooth(0.12, 0, np.abs(t))
        soft += splat(points, (0.30 + 0.9 / (0.14 + facing)) * 0.55 * veins)

        count = int(batch * 0.28)
        hot += splat(stamen(rng.integers(0, 7, count), rng.integers(0, 7, count), rng.random(count),
                            rng.random(count) * 2 - 1), 1.5)

        count = int(batch * 0.10)
        u, t = rng.random(count), rng.random(count) * 2 - 1
        stalk = np.stack([0.34 * u * u - 0.05 * np.sin(u * 3) + t * 0.027, -u * u * 0.2 - u * 3.4, 0 * u])
        soft += splat(stalk, 0.9 / (0.25 + np.sqrt(1 - t * t * 0.98)))
    return soft, hot


def blur(layer, radius):
    """Three box averages one after another, which is close to a Gaussian."""
    for axis in (0, 1) * 3:
        sums = np.cumsum(np.pad(layer, [(radius + 1, radius) if side == axis else (0, 0) for side in (0, 1)]), axis)
        size = layer.shape[axis]
        layer = (np.take(sums, range(2 * radius + 1, size + 2 * radius + 1), axis)
                 - np.take(sums, range(size), axis)) / (2 * radius + 1)
    return layer


def develop(layer, level, glows=((5, 0.15), (26, 0.085), (80, 0.05))):
    """Exposure, glow and a soft shoulder, from counted light to 0..1."""
    layer = 0.85 * layer / level
    glow = layer * 1.06 + sum(amount * blur(layer, radius) for radius, amount in glows)
    glow = np.clip(glow / (1 + glow * 0.40), 0, 1) ** (1 / 2.15)
    return np.clip(glow * (0.62 + 0.38 * smooth(0, 0.55, glow)) * 1.04 - 0.012, 0, 1)


def shatter(picture):
    """The side that faces the calendar falls apart into squares."""
    broken = picture.copy()

    def copy(x, y, from_x, from_y, size, strength):
        source = picture[max(from_y, 0):from_y + size, max(from_x, 0):from_x + size]
        if source.size and x >= 0 and y >= 0:
            broken[y:y + size, x:x + size] = np.clip(source.mean((0, 1)) * strength, 0, 1)

    def light(x, y, size):
        part = picture[max(y, 0):y + size, max(x, 0):x + size, 1]
        return part.mean() if part.size else 0

    half = CELL // 2
    for y in range(0, HEIGHT - CELL, CELL):
        for x in range(0, BASE[0], CELL):
            wear = smooth(-16, -250, x - BASE[0]) * smooth(672, 554, y)
            if rng.random() > wear * 0.85 or light(x, y, CELL) < 0.02:
                continue
            chance = rng.random()
            if chance < 0.20 * wear:
                copy(x, y, x, y, CELL, 0)
            elif chance < 0.55:
                for dx, dy in ((0, 0), (half, 0), (0, half), (half, half)):
                    copy(x + dx, y + dy, x + dx, y + dy, half, 0.9 + 0.7 * rng.random())
            else:
                copy(x, y, x, y, CELL, 0.9 + 0.7 * rng.random())
    for _ in range(1500):
        size = int(rng.choice([CELL, half, CELL * 2], p=[0.50, 0.38, 0.12]))
        from_x = int((BASE[0] - 54 - rng.random() * 330) // CELL * CELL)
        from_y = int((BASE[1] + (rng.random() - 0.55) * 550) // CELL * CELL)
        if light(from_x, from_y, size) < 0.16:
            continue
        away = -np.log(rng.random() + 1e-4)
        shift = int(away * 92 // CELL * CELL + CELL)
        fall = int(away * 90 * rng.random() // CELL * CELL)
        copy(from_x - shift, from_y + fall, from_x, from_y, size,
             (0.6 + 0.8 * rng.random()) * np.exp(-shift / 320) + 0.05)
    return broken


def save(light, name, paper, middle, full):
    """Maps 0..1 onto colours from the paper through a middle one to the brightest."""
    paper, middle, full = (np.array([int(value[index:index + 2], 16) for index in (1, 3, 5)], float)
                           for value in (paper, middle, full))
    light = light[..., None]
    colours = np.where(light < 0.5, paper + (middle - paper) * light * 2, middle + (full - middle) * (light * 2 - 1))
    # The squares fade out towards the text on the left.
    edge = smooth(30, 300, np.arange(WIDTH))[None, :, None]
    Image.fromarray((paper + (colours - paper) * edge + 0.5).astype(np.uint8)).save(OUT / name, quality=84, method=6)
    print(f"Wrote {name}, {(OUT / name).stat().st_size // 1024} KB")


if __name__ == "__main__":
    soft, hot = plant()
    together = soft + hot
    level = np.percentile(together[together > 0], 94)
    # Petals are rose, stamens nearly white: the second channel carries how much of the light is theirs.
    picture = shatter(np.stack([develop(together, level), develop(soft * 0.5 + hot * 0.85, level)], axis=-1))
    light = np.clip(picture[..., 0] * 0.45 + picture[..., 1] * 0.62, 0, 1)
    save(light, "lily-dark.webp", "#131116", "#B5768C", "#FFEDF3")
    save(light, "lily-light.webp", "#FCF6F8", "#DB93AD", "#8E2F55")
