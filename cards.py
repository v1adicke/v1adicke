"""Draws the profile cards as SVG in the manner of the x-ray lily in the header: thin bright outlines and film grain.

build.py gathers the numbers and calls every_card(). Letters come from assets/type.json and the flower
from assets/lily-*.webp. The scripts that made them are tools/type.py and tools/lily.py. Standard library only.
"""

import base64
import json
import random
import struct
import zlib
from datetime import datetime
from html import escape
from math import hypot
from pathlib import Path

LOGIN = "v1adicke"
TAGLINE = "data&chips"
UTC_OFFSET = 3  # commit hours and weekdays are shown in this timezone

SKILLS = [
    ("Languages", ["Python", "TypeScript", "C#", "SQL"]),
    ("Data", ["pandas", "NumPy", "SciPy", "scikit-learn", "PyTorch", "TensorFlow", "Jupyter"]),
    ("Tools", ["Docker", "Git", "Linux", "LaTeX", "Figma", "Telegram bots"]),
]

# Shortcuts under the header: label and the picture in assets/sign-*.webp. README.md links each one, so keep the two in step.
SHORTCUTS = [("FM27-Exporter", "ball"), ("fm27-tahoe-skin", "windows"), ("zhivchik", "bubble"),
             ("drehmal-ru", "block"), ("telegram", "plane")]

# What falls in the header, by month. Nothing falls in summer.
SEASONS = {12: "winter", 1: "winter", 2: "winter", 3: "spring", 4: "spring", 5: "spring",
           9: "autumn", 10: "autumn", 11: "autumn"}

LANGUAGE_LABEL = {"Jupyter Notebook": "Jupyter"}
WEEKDAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
# Name, first hour, headline when it is the busiest part of the day.
PERIODS = [("Night", 0, "Mostly codes at night"), ("Morning", 6, "Mostly codes in the morning"),
           ("Daytime", 12, "Mostly codes in the daytime"), ("Evening", 18, "Mostly codes in the evening")]

# "film" is what an x-ray goes through from no light to the most: the sheet itself, then these.
THEMES = {
    "dark": {
        "paper": "#131116", "sheet": "#1A161C", "ink": "#F3EDF0", "muted": "#A89CA3", "faint": "#2C262E",
        "rose": "#F2B5C8", "on_rose": "#1B1418", "film": ["#4A2D39", "#95596F", "#F2B5C8", "#FFEDF3"],
        "heat": ["#242026", "#573744", "#915B6F", "#CE8FA5", "#FFD6E2"], "empty": "#FFFFFF", "empty_opacity": 0.065,
        "grain": (255, (0, 0, 2, 5, 8)), "speck": (19, (0, 0, 10, 25, 45)), "fall": "#FFFFFF",
    },
    "light": {
        "paper": "#FCF6F8", "sheet": "#FBF0F4", "ink": "#2C1D25", "muted": "#766570", "faint": "#F0DCE4",
        "rose": "#AE3F67", "on_rose": "#FFF7FA", "film": ["#F0CBD7", "#D488A4", "#AE3F67", "#7A2347"],
        "heat": ["#F0E4E9", "#F3C8D6", "#E295B0", "#C2557C", "#8E2F55"], "empty": "#6B2944", "empty_opacity": 0.075,
        "grain": (110, (0, 0, 3, 7, 11)), "speck": (255, (0, 0, 10, 25, 45)), "fall": "#D9A5B7",
    },
}

# Icons are single lines on a 14 by 14 grid.
ICONS = {
    "heart": "M7 12.5L1.5 7V4L4 1.8L7 4.5L10 1.8L12.5 4V7z",
    "calendar": "M1.5 3h11v9.5h-11zM1.5 6.2h11M4.5 1v3.4M9.5 1v3.4",
    "bolt": "M8.5 1L3 8h4l-1.5 5L11 6H7z",
    "sun": "M7 4.2L9.8 7L7 9.8L4.2 7zM7 .6v2M7 11.4v2M.6 7h2M11.4 7h2M2.4 2.4l1.4 1.4M10.2 10.2l1.4 1.4M11.6 2.4l-1.4 1.4M3.8 10.2l-1.4 1.4",
    "flame": "M7.5 1L11.5 7V10L9 12.8H5L2.5 10V7L5 5.5zM7 12.5V9",
    "crown": "M1.5 11.8V3.5L4.5 6.5L7 2L9.5 6.5L12.5 3.5V11.8z",
    "cup": "M3.5 1.5h7V6L7 9L3.5 6zM3.5 3H1v2l2.5 1.5M10.5 3H13v2l-2.5 1.5M7 9v3.5M4 12.5h6",
    "bars": "M2.5 13V8M7 13V4.5M11.5 13V1",
    "commit": "M7 4L10 7L7 10L4 7zM7 .5V4M7 10v3.5",
    "plus": "M7 1.5v11M1.5 7h11",
    "minus": "M1.5 7h11",
    "merge": "M3.5 1v12M3.5 10L10.5 6V1",
    "star": "M7 1l1.8 4.2H13l-3.3 3L11 12.8L7 10L3 12.8l1.3-4.6L1 5.2h4.2z",
    "globe": "M7 1L11.5 3.5L13 7L11.5 10.5L7 13L2.5 10.5L1 7L2.5 3.5zM1 7h12M7 1L4.5 7L7 13L9.5 7z",
    "lock": "M2 6.5h10v6H2zM4.3 6.5v-3L6 1.2h2l1.7 2.3v3",
    "box": "M7 1L12 4v6L7 13L2 10V4zM2 4l5 2.7L12 4M7 6.7V13",
    "clock": "M4 1h6l3 3v6l-3 3H4l-3-3V4zM7 3.8v3.5l2.5 1.5",
}
FALLING = {"spring": "M0 0L4 -1L6 2L3 4z", "autumn": "M0 3L3 0L8 -1L6 3L2 5z"}  # snow is just squares

ASSETS = Path(__file__).resolve().parent / "assets"
TYPE = json.loads((ASSETS / "type.json").read_text(encoding="utf-8"))
KERNING = {style: {first + second: int(shift) for first, shifts in TYPE[style]["kerning"].items()
                   for shift, seconds in shifts.items() for second in seconds} for style in TYPE}
STILL = "@media (prefers-reduced-motion:reduce){*{animation:none!important}}"
EDGE = 4       # empty pixels around a sheet, so that neighbours on the page do not touch
PADDING = 24   # from the side of a sheet to what is in it
FINE = 2       # pixels of an x-ray per pixel of the card


def short(number):
    if number >= 1_000_000:
        return f"{number / 1_000_000:.1f}M"
    if number >= 10_000:
        return f"{number / 1000:.1f}k"
    return f"{number:,}"


def share(part, whole):
    percent = 100 * part / whole if whole else 0
    if 0 < percent < 0.1:
        return "<0.1%"
    return f"{percent:.0f}%" if percent >= 10 or percent == 0 else f"{percent:.1f}%"


def measure(string, size=13, style="text"):
    glyphs, pairs = TYPE[style]["glyphs"], KERNING[style]
    width = sum(glyphs[char][0] for char in string) + sum(pairs.get(a + b, 0) for a, b in zip(string, string[1:]))
    return width * size / 1000


def fit(string, width, size=13, style="text"):
    """Cuts a string that is wider than this many pixels and marks the cut."""
    if measure(string, size, style) <= width:
        return string
    while string and measure(string.rstrip() + "…", size, style) > width:
        string = string[:-1]
    return string.rstrip() + "…"


def mix(colour, other, amount):
    """Blends two #RRGGBB colours."""
    first, second = ([int(value[index:index + 2], 16) for index in (1, 3, 5)] for value in (colour, other))
    return "#" + "".join(f"{round(a + (b - a) * amount):02X}" for a, b in zip(first, second))


def png(width, height, depth, kind, rows, extra=()):
    """A PNG as a data URI. Rows are packed bytes, extra lists the chunks between the header and the picture."""
    def chunk(name, content):
        return struct.pack(">I", len(content)) + name + content + struct.pack(">I", zlib.crc32(name + content))

    header = struct.pack(">IIBBBBB", width, height, depth, kind, 0, 0, 0)
    picture = zlib.compress(b"".join(b"\0" + row for row in rows), 9)
    chunks = [(b"IHDR", header), *extra, (b"IDAT", picture), (b"IEND", b"")]
    return data_uri("png", b"\x89PNG\r\n\x1a\n" + b"".join(chunk(name, content) for name, content in chunks))


def data_uri(kind, content):
    return f"data:image/{kind};base64,{base64.b64encode(content).decode()}"


def grain(shade, opacities, side=128):
    """A square of film grain: one shade of grey in a few opacities out of 255."""
    rng = random.Random(3)
    return png(side, side, 8, 4, [bytes(value for _ in range(side) for value in (shade, rng.choice(opacities)))
                                  for _ in range(side)])


def depth(x, y, width, height, radius):
    """How deep a point is inside a rectangle with rounded corners. Outside it is negative."""
    x, y = min(x, width - x), min(y, height - y)
    return radius - hypot(radius - x, radius - y) if x < radius and y < radius else min(x, y)


class Film:
    """An x-ray picture. Shapes add light to it, and where they thin out the grains get rarer, not paler."""

    def __init__(self, width, height, seed):
        self.width, self.height = width * FINE, height * FINE
        self.light = [0.0] * (self.width * self.height)
        self.rng = random.Random(seed)
        self.clumps = {}  # grains stick together in small squares, like the petals of the big flower

    def survives(self, column, row, chance):
        if chance >= 1:
            return True
        clump = self.clumps.setdefault((column // 6, row // 6), self.rng.random())
        return chance > 0 and 0.62 * self.rng.random() + 0.38 * clump < chance

    def expose(self, column, row, light):
        if 0 <= column < self.width and 0 <= row < self.height:
            self.light[row * self.width + column] += light

    def box(self, x, y, width, height, light, rim=0.0, chance=None, radius=0.0):
        """A rectangle with a bright outline. chance tells how many grains are left at a point of it."""
        left, top, wide, high = (round(value * FINE) for value in (x, y, width, height))
        for row in range(high):
            for column in range(wide):
                across, down = (column + 0.5) / FINE, (row + 0.5) / FINE
                deep = depth(across, down, width, height, radius)
                left_over = chance(across, down) if chance else 1
                if radius and deep < 1:  # corners are rubbed off, not cut
                    left_over = min(left_over, 0.45 + deep * 0.6)
                if self.survives(left + column, top + row, left_over):
                    self.expose(left + column, top + row, light + (rim if deep < 1.2 else 0))

    def curve(self, a, b, c, light):
        """A thin line from a to c, bent towards b."""
        steps = int(2 * FINE * (hypot(b[0] - a[0], b[1] - a[1]) + hypot(c[0] - b[0], c[1] - b[1]))) + 1
        for step in range(steps + 1):
            k = step / steps
            x, y = (FINE * ((1 - k) ** 2 * a[axis] + 2 * k * (1 - k) * b[axis] + k * k * c[axis]) for axis in (0, 1))
            column, row = int(x), int(y)
            for dx, dy, part in ((0, 0, (1 - x % 1) * (1 - y % 1)), (1, 0, x % 1 * (1 - y % 1)),
                                 (0, 1, (1 - x % 1) * (y % 1)), (1, 1, x % 1 * (y % 1))):
                self.expose(column + dx, row + dy, light * part * 0.6)

    def develop(self, base, shades, contrast=0.3):
        """The picture as a PNG of 15 shades that start with base. Unexposed film is transparent."""
        stops = [base, *shades]
        palette = []
        for index in range(15):
            place = index / 14 * (len(stops) - 1)
            step = min(int(place), len(stops) - 2)
            palette.append(mix(stops[step], stops[step + 1], place - step))
        noise = [self.rng.random() for _ in range((self.width // FINE + 1) * (self.height // FINE + 1))]
        rows = []
        for row in range(self.height):
            shades_of_row = []
            for column in range(self.width):
                light = self.light[row * self.width + column]
                if light:
                    speck = 0.7 * noise[row // FINE * (self.width // FINE) + column // FINE] + 0.3 * self.rng.random()
                    light *= 1 - contrast + 2 * contrast * speck
                    shades_of_row.append(1 + min(14, int(light * 14 + 0.5)))
                else:
                    shades_of_row.append(0)
            rows.append(bytes(high << 4 | low for high, low in zip(shades_of_row[::2], shades_of_row[1::2])))
        colours = b"\0\0\0" + b"".join(bytes.fromhex(colour[1:]) for colour in palette)
        return png(self.width, self.height, 4, 3, rows, [(b"PLTE", colours), (b"tRNS", b"\0")])


def squares(places, side):
    """SVG path data of equal squares whose top left corners are given."""
    return "".join(f"M{x:g} {y:g}h{side:g}v{side:g}h-{side:g}z" for x, y in places)


class Canvas:
    def __init__(self, theme, width, height, title):
        self.t = THEMES[theme]
        self.width, self.height, self.title = width, height, title
        self.body, self.defs, self.style = [], {}, ""

    def add(self, markup):
        self.body.append(markup)

    def begin(self, attributes=""):
        self.add(f"<g{attributes}>")

    def end(self):
        self.add("</g>")

    def rect(self, x, y, width, height, fill, extra=""):
        self.add(f'<rect x="{x:g}" y="{y:g}" width="{width:g}" height="{height:g}" fill="{fill}"{extra}/>')

    def path(self, data, fill, extra=""):
        self.add(f'<path d="{data}" fill="{fill}"{extra}/>')

    def icon(self, name, x, y, colour, scale=1.0):
        self.path(ICONS[name], "none", f' stroke="{colour}" stroke-width="{1.4 / scale:.2f}" '
                                       f'transform="translate({x:g} {y:g}) scale({scale:g})"')

    def film(self, film, x, y, contrast=0.3):
        self.image(film.develop(self.t["sheet"], self.t["film"], contrast), x, y, film.width // FINE, film.height // FINE)

    def tile(self, name):
        """A fill with the film grain of the theme, "grain" for sheets or "speck" for bright things."""
        self.defs[name] = (f'<pattern id="{name}" width="128" height="128" patternUnits="userSpaceOnUse"><image width="128" '
                           f'height="128" image-rendering="pixelated" href="{grain(*self.t[name])}"/></pattern>')
        return f"url(#{name})"

    def grainy(self, name, light, size=1000.0, contrast=0.16):
        """A fill of evenly exposed film. Letters need the size they are set in, since they are drawn scaled."""
        film = Film(64, 64, name)
        film.box(0, 0, 64, 64, light)
        self.defs[name] = (f'<pattern id="{name}" width="64" height="64" patternUnits="userSpaceOnUse" '
                           f'patternTransform="scale({1000 / size:.4g})"><image width="64" height="64" '
                           f'href="{film.develop(self.t["sheet"], self.t["film"], contrast)}"/></pattern>')
        return f"url(#{name})"

    def text(self, string, x, y, fill, size=13, style="text", anchor="start"):
        """Text on the baseline y. Returns how wide it is."""
        width = measure(string, size, style)
        x -= {"start": 0, "middle": width / 2, "end": width}[anchor]
        glyphs, pairs, uses, cursor = TYPE[style]["glyphs"], KERNING[style], [], 0
        for char, after in zip(string, string[1:] + " "):
            advance, outline = glyphs[char]
            if outline:
                name = f"{style[0]}{ord(char):x}"
                self.defs[name] = f'<path id="{name}" d="{outline}"/>'
                uses.append(f'<use href="#{name}" x="{cursor}"/>')
            cursor += advance + pairs.get(char + after, 0)
        self.add(f'<g transform="translate({x:.2f} {y:g}) scale({size / 1000:.6g})" fill="{fill}">{"".join(uses)}</g>')
        return width

    def image(self, source, x, y, width, height, extra=""):
        self.add(f'<image x="{x:g}" y="{y:g}" width="{width:g}" height="{height:g}" href="{source}"{extra}/>')

    def render(self):
        style = f"<style>{self.style}{STILL}</style>\n" if self.style else ""
        return (
            f'<svg xmlns="http://www.w3.org/2000/svg" width="{self.width}" height="{self.height}" '
            f'viewBox="0 0 {self.width} {self.height}" role="img" aria-label="{escape(self.title)}">\n'
            f"<title>{escape(self.title)}</title>\n{style}"
            f"<defs>{''.join(self.defs.values())}</defs>\n" + "\n".join(self.body) + "\n</svg>\n"
        )


def worn(width, height, colour, corner, seed):
    """The bare sheet as a picture: slightly rounded, rough along the edges, and one corner may wear away."""
    wide, high, rng = width * FINE, height * FINE, random.Random(seed)
    clumps = [[rng.random() for _ in range(wide // 5 + 1)] for _ in range(high // 5 + 1)]
    rows = []
    for row in range(high):
        y = (row + 0.5) / FINE
        rim = min(y, height - y)
        # Only the edges need a look at each pixel.
        reach = wide if rim < 4 else 2 * FINE * (80 if corner and (height - y if "bottom" in corner else y) < 96 else 8)
        line = bytearray(b"\1" * wide)
        for column in (*range(min(reach, wide // 2)), *range(max(wide - reach, wide // 2), wide)):
            x = (column + 0.5) / FINE
            left_over = 0.3 + 0.42 * depth(x, y, width, height, 11)
            if corner:
                a, b = width - x if "right" in corner else x, height - y if "bottom" in corner else y
                left_over = min(left_over, a / 155 + b / 94 + a * b / 260 - 0.1)
            if left_over < 1:
                line[column] = left_over > 0.6 * rng.random() + 0.4 * clumps[row // 5][column // 5]
        rows.append(int("".join(map(str, line)).ljust(-(-wide // 8) * 8, "0"), 2).to_bytes(-(-wide // 8), "big"))
    return png(wide, high, 1, 3, rows, [(b"PLTE", b"\0\0\0" + bytes.fromhex(colour[1:])), (b"tRNS", b"\0")])


def sheet(theme, width, height, title, heading="", note="", corner="", colour="sheet", under=None):
    """A sheet of film with a heading. under draws what belongs to the sheet itself, below the grain."""
    canvas = Canvas(theme, width, height, title)
    t, seed = canvas.t, title.split(",")[0]
    wide, high = width - 2 * EDGE, height - 2 * EDGE
    canvas.defs["bare"] = (f'<image id="bare" x="{EDGE}" y="{EDGE}" width="{wide}" height="{high}" '
                           f'href="{worn(wide, high, t[colour], corner, seed)}"/>')
    canvas.defs["sheet"] = '<mask id="sheet" style="mask-type:alpha"><use href="#bare"/></mask>'
    canvas.add('<use href="#bare"/>')
    canvas.begin(' mask="url(#sheet)"')
    if under:
        under(canvas)
    canvas.rect(EDGE, EDGE, wide, high, canvas.tile("grain"))
    canvas.end()
    if corner:  # a few grains light up where the sheet wears away
        across, down = 160, 96
        film = Film(across, down, seed)
        for _ in range(30):
            along, deep = film.rng.random() ** 1.6 * 130, film.rng.random() ** 2 * 10
            x, y = (along, deep) if film.rng.random() < 0.6 else (deep, along * 0.65)
            side = film.rng.choice((1, 1, 1.5, 2, 3))
            film.box(across - side - x if "right" in corner else x, down - side - y if "bottom" in corner else y,
                     side, side, film.rng.uniform(0.3, 0.8))
        canvas.film(film, width - EDGE - across if "right" in corner else EDGE,
                    height - EDGE - down if "bottom" in corner else EDGE)
    if heading:
        canvas.text(heading, EDGE + PADDING, 40, t["ink"], 16, "bold")
    if note:
        canvas.text(note, width - EDGE - PADDING, 40, t["muted"], 12.5, anchor="end")
    return canvas


def months(canvas, weeks, left, y, colour):
    """Names the week under which each month starts."""
    month = None
    for index, week in enumerate(weeks):
        first = datetime.fromisoformat(week["contributionDays"][0]["date"])
        if first.month != month and index < len(weeks) - 2:
            if month is not None or first.day <= 7:
                canvas.text(first.strftime("%b"), left + index * 14, y, colour, 11.5)
            month = first.month


def falling(canvas, season, width, height):
    """Snow, petals or leaves coming down in two layers. Without motion they hang where they are."""
    colour = canvas.t["fall"] if season == "winter" else canvas.t["rose"]
    canvas.style += (f".fall{{animation:fall infinite}}@keyframes fall{{from{{transform:translateY(-{height}px)}}"
                     "to{transform:translateY(0)}}")
    rng = random.Random(7)  # seeded, so that a rebuild does not reshuffle the picture
    for seconds, opacity, side in ((26, 0.35, 1.5), (17, 0.7, 2)):
        spots = [(rng.uniform(16, width - 16), rng.uniform(0, height)) for _ in range(22 if season == "winter" else 7)]
        turns = [rng.randrange(360) for _ in spots] * 2
        spots += [(x, y + height) for x, y in spots]  # these come in from above as the others leave
        # The whole layer moves at once, a dozen times a second: cheaper than a timer for each flake.
        canvas.begin(f' class="fall" fill="{colour}" fill-opacity="{opacity}" '
                     f'style="animation-duration:{seconds}s;animation-timing-function:steps({seconds * 12})"')
        if season == "winter":
            canvas.add(f'<path d="{squares(((round(x, 1), round(y, 1)) for x, y in spots), side)}"/>')
        else:
            for (x, y), angle in zip(spots, turns):
                canvas.add(f'<path d="{FALLING[season]}" transform="translate({x:.0f} {y:.0f}) rotate({angle}) '
                           f'scale({side * 0.6:g})"/>')
        canvas.end()


def hero(theme, stats, season=None):
    t = THEMES[theme]
    weeks, total = stats["weeks"], f"{stats['total']:,}"
    width, height = 824, 440
    left = (width - (len(weeks) * 14 - 2)) // 2
    right = left + len(weeks) * 14 - 2
    flower = 600  # where the stem stands

    # The card puts itself together on load: the name letter by letter, then the rest, then the calendar,
    # which spreads out from the flower.
    start, beat = 0.3, 0.09
    typed = start + beat * (len(LOGIN) - 1)

    # A part stays hidden until its moment. Its animation is already running when the picture loads and
    # ends at that moment: inside an image, browsers skip a short animation that starts late.
    def at(moment):
        return f' class="pop" style="animation-delay:{moment - 4:.2f}s"'

    flower_picture = data_uri("webp", (ASSETS / f"lily-{theme}.webp").read_bytes())
    canvas = sheet(theme, width, height, f"{LOGIN}. {TAGLINE}. {total} contributions in the last 12 months.", colour="paper",
                   under=lambda canvas: canvas.image(flower_picture, 294, EDGE - 12, 540, 446))
    canvas.defs["frame"] = (f'<clipPath id="frame"><path d="M{EDGE} {EDGE}h{width - 2 * EDGE}v{height - 2 * EDGE}'
                            f'h-{width - 2 * EDGE}z"/></clipPath>')
    canvas.begin(' clip-path="url(#frame)"')
    if season:
        falling(canvas, season, width, height)
    # Squares keep coming loose from the flower and sink towards the calendar, all on the same beat to save work.
    rng = random.Random(12)
    for _ in range(14):
        side = rng.choice((2, 3.5, 3.5, 7))
        canvas.rect(413 + 7 * rng.randrange(20), 118 + 7 * rng.randrange(18), side, side, rng.choice(t["film"][1:3]),
                    f' class="loose" opacity="0" style="animation-delay:-{rng.randrange(12)}s"')
    canvas.end()

    x, stops, size = left, [], 70
    name = canvas.grainy("name", 0.76, size)
    for letter, after in zip(LOGIN, LOGIN[1:] + " "):
        canvas.begin(at(start + beat * len(stops)))
        canvas.text(letter, x, 106, name, size, "display")
        canvas.end()
        x += (TYPE["display"]["glyphs"][letter][0] + KERNING["display"].get(letter + after, 0)) * size / 1000
        stops.append(x)

    # The cursor follows the typing, then stays at the end and blinks.
    end = round(x) + 6
    frames = [(0, left - end)] + [(100 * (start + beat * index) / typed, stop + 6 - end) for index, stop in enumerate(stops)]
    keyframes = "".join(f"{moment:.1f}%{{transform:translateX({offset:.0f}px)}}" for moment, offset in frames)
    canvas.style += (
        ".pop{animation:pop 4s steps(1) both}@keyframes pop{from{opacity:0}to{opacity:1}}"
        f".type{{animation:type {typed:.2f}s steps(1) both}}@keyframes type{{{keyframes}}}"
        f".blink{{animation:blink 1.1s steps(1) {typed:.2f}s infinite}}@keyframes blink{{50%{{opacity:0}}}}"
        ".loose{animation:loose 12s steps(36) infinite}@keyframes loose{0%{opacity:.8;transform:translate(0,0)}"
        "100%{opacity:0;transform:translate(-168px,119px)}}"
    )
    canvas.begin(' class="type"')
    canvas.rect(end, 54, 4, 54, t["ink"], ' class="blink"')
    canvas.end()

    canvas.begin(at(typed + 0.2))
    canvas.text(TAGLINE, left, 138, t["muted"], 17)
    canvas.end()
    canvas.begin(at(typed + 0.4))
    number = canvas.text(total, left, 208, canvas.grainy("total", 1.0, 54), 54, "display")
    canvas.text("contributions in the last 12 months:", left + number + 12, 188, t["ink"], 13)
    canvas.text("commits, pull requests and issues", left + number + 12, 207, t["muted"], 13)
    canvas.end()

    # The contribution calendar, one column per week.
    levels = ["NONE", "FIRST_QUARTILE", "SECOND_QUARTILE", "THIRD_QUARTILE", "FOURTH_QUARTILE"]
    speck = canvas.tile("speck")
    for index, week in enumerate(weeks):
        x, busy = left + index * 14, []
        canvas.begin(at(typed + 0.5 + abs(x - flower) * 0.0022))
        for day in week["contributionDays"]:
            row = (datetime.fromisoformat(day["date"]).weekday() + 1) % 7  # Sunday on top, as on GitHub
            level = levels.index(day["contributionLevel"])
            if level:
                canvas.rect(x, 298 + row * 14, 12, 12, t["heat"][level])
                busy.append((x, 298 + row * 14))
            else:  # the stem shines through an empty day
                canvas.rect(x, 298 + row * 14, 12, 12, t["empty"], f' fill-opacity="{t["empty_opacity"]}"')
        if busy:
            canvas.path(squares(busy, 12), speck)
        canvas.end()

    canvas.begin(at(typed + 1.8))
    months(canvas, weeks, left, 287, mix(t["muted"], t["ink"], 0.6))
    canvas.text("One square is one day", left, 417, t["muted"], 11.5)
    x = right - canvas.text("more", right, 417, t["muted"], 11.5, anchor="end") - 6
    for colour in reversed(t["heat"]):
        x -= 14
        canvas.rect(x + 1, 407, 12, 12, colour)
    canvas.text("less", x - 6, 417, t["muted"], 11.5, anchor="end")
    canvas.end()
    return canvas.render()


def shortcut(theme, label, sign):
    """A small sheet with an x-ray of what the link stands for. README.md makes it a link."""
    canvas = sheet(theme, 160, 126, label)
    # The picture only says how much light there is. The filter turns that into the colours of the film.
    colours = [bytes.fromhex(colour[1:]) for colour in canvas.t["film"]]
    tables = "".join(f'<feFunc{channel} type="table" tableValues="{" ".join(f"{colour[index] / 255:.3f}" for colour in colours)}"/>'
                     for index, channel in enumerate("RGB"))
    canvas.defs["develop"] = (
        '<filter id="develop" x="0" y="0" width="1" height="1" color-interpolation-filters="sRGB">'
        '<feColorMatrix values="1 0 0 0 0 1 0 0 0 0 1 0 0 0 0 1 0 0 0 0"/><feComponentTransfer>'
        f'{tables}<feFuncA type="table" tableValues="0 .8 1"/></feComponentTransfer></filter>')
    picture = data_uri("webp", (ASSETS / f"sign-{sign}.webp").read_bytes())
    canvas.image(picture, 4, 5, 152, 92, ' filter="url(#develop)"')
    canvas.text(label, 80, 111, canvas.t["ink"], 13, "bold", "middle")
    return canvas.render()


def skills(theme):
    t = THEMES[theme]
    first, last, pitch = EDGE + PADDING + 96, 824 - EDGE - PADDING, 40
    chips, x, row = [], first, 0
    for group, (_, labels) in enumerate(SKILLS):
        for label in labels:
            width = round(measure(label, 13.5, "bold")) + 28
            if x + width > last:
                x, row = first, row + 1
            chips.append((label, group, row, x, width))
            x += width + 8
        x, row = first, row + 1

    title = "Skills. " + ". ".join(f"{name}: {', '.join(labels)}" for name, labels in SKILLS) + "."
    canvas = sheet(theme, 824, 2 * EDGE + row * pitch + 34, title, corner="right bottom")
    film = Film(last - first, row * pitch, "skills")
    looks = [(0.74, 0.1, t["on_rose"]), (0.2, 0.3, t["ink"]), (0.05, 0.24, t["ink"])]  # light, rim, letters
    for _, group, line, x, width in chips:
        film.box(x - first, line * pitch, width, 30, *looks[group][:2], radius=6)
    canvas.film(film, first, EDGE + 22, 0.1)
    named = set()
    for label, group, line, x, _ in chips:
        y = EDGE + 42 + line * pitch
        if group not in named:
            named.add(group)
            canvas.text(SKILLS[group][0], EDGE + PADDING, y, t["ink"], 14, "bold")
        canvas.text(label, x + 14, y, looks[group][2], 13.5, "bold")
    return canvas.render()


ROWS = 8        # every list card is this many lines tall, so that neighbours line up
PITCH = 28
LIST = 296      # its height


def lines(canvas, rows, left, right, top, pitch):
    """Label and value lines joined by a dotted leader. Rows are (icon, label, value), the icon may be None."""
    t = canvas.t
    for index, (icon, label, value) in enumerate(rows):
        y = top + index * pitch
        if icon:
            canvas.icon(icon, left, y - 12, t["rose"])
        start = left + (26 if icon else 0)
        start += canvas.text(label, start, y, t["ink"])
        end = right - canvas.text(value, right, y, t["ink"], 13.5, "bold", "end")
        dots = [(x, y - 3) for x in range(-(-int(start + 10) // 6) * 6, int(end - 8), 6)]
        canvas.path(squares(dots, 1), t["muted"], ' fill-opacity=".45"')


def rows_card(theme, heading, note, rows, corner):
    title = f"{heading}, {note}: " + ", ".join(f"{label} {value}" for _, label, value in rows)
    canvas = sheet(theme, 410, LIST, title, heading, note, corner)
    lines(canvas, rows, EDGE + PADDING, 410 - EDGE - PADDING, 73, PITCH)
    return canvas.render()


def activity_card(theme, stats):
    average = stats["total"] / stats["active_days"] if stats["active_days"] else 0
    busiest = f"{stats['best_day']} on {stats['best_date']}" if stats["best_day"] else "0"
    return rows_card(theme, "Activity", "last 12 months", [
        ("heart", "Contributions", f"{stats['total']:,}"),
        ("calendar", "In the last 30 days", f"{stats['last_30']:,}"),
        ("bolt", "In the last 7 days", f"{stats['last_7']:,}"),
        ("sun", "Active days", f"{stats['active_days']} of {stats['days']}"),
        ("flame", "Days in a row now", str(stats["current_streak"])),
        ("crown", "Most days in a row", str(stats["longest_streak"])),
        ("cup", "Most in one day", busiest),
        ("bars", "Average per active day", f"{average:.1f}"),
    ], "left bottom")


def totals_card(theme, stats):
    return rows_card(theme, "Totals", "all time", [
        ("commit", "Commits", f"{stats['commits']:,}"),
        ("plus", "Lines of code added", f"+{short(stats['added'])}"),
        ("minus", "Lines of code removed", f"−{short(stats['removed'])}"),
        ("merge", "Pull requests opened", f"{stats['pull_requests']:,}"),
        ("star", "Stars on my repos", f"{stats['stars']:,}"),
        ("globe", "Public repos", str(stats["public_repos"])),
        ("lock", "Private repos", str(stats["private_repos"])) if stats["private"]
        else ("box", "Size of all repos", f"{stats['storage'] / 1024:.0f} MB"),
        ("clock", "On GitHub since", stats["since"]),
    ], "right bottom")


def bars_card(theme, heading, note, rows, start, corner):
    """A card of name, bar and value lines. A bar is as long as its value and wears away towards its end."""
    title = f"{heading}, {note}: " + ", ".join(f"{label} {value}" for label, _, value in rows)
    canvas = sheet(theme, 410, LIST, title, heading, note, corner)
    t, left, right = canvas.t, EDGE + PADDING, 410 - EDGE - PADDING
    room = right - 56 - start
    film = Film(room, 8 * PITCH, heading)
    peak = max((size for _, size, _ in rows), default=0) or 1
    for index, (label, size, value) in enumerate(rows):
        y = 73 + index * PITCH
        canvas.text(fit(label, start - left - 12), left, y, t["ink"])
        canvas.text(value, right, y, t["ink"], 13.5, "bold", "end")
        canvas.rect(start, y - 10, room, 10, t["faint"], ' rx="2.5"')
        long = max(2, round(room * size / peak))
        film.box(0, index * PITCH, long, 10, 0.5, 0.35, lambda x, _, long=long: 0.12 + (long - x) / (long * 0.3 + 1),
                 radius=2.5)
    canvas.film(film, start, 63)
    return canvas.render()


def languages_card(theme, stats):
    sizes = stats["languages"]
    everything = sum(sizes.values())
    top = sorted(sizes, key=lambda name: sizes[name], reverse=True)[:ROWS]
    rows = [(LANGUAGE_LABEL.get(name) or name, sizes[name], share(sizes[name], everything)) for name in top]
    return bars_card(theme, "Languages", "share of code", rows, 124, "left top")


def repos_card(theme, stats):
    rows = [(name, count, f"{count:,}") for name, count in stats["repos"][:ROWS]]
    return bars_card(theme, "Top repos", "my commits", rows, 176, "right bottom")


def columns(canvas, values, left, bottom, width, pitch, tall, chosen):
    """A column chart on film. The chosen columns are exposed for longer."""
    film = Film(round(pitch * (len(values) - 1) + width), tall, "columns")
    peak = max(values) or 1
    for index, value in enumerate(values):
        x = round(index * pitch)
        canvas.rect(left + x, bottom - tall, width, tall, canvas.t["faint"], ' rx="3"')
        if value:
            high = max(2, round(tall * value / peak))
            light, rim = (0.55, 0.35) if chosen(index) else (0.22, 0.25)
            film.box(x, tall - high, width, high, light, rim, lambda _, y, high=high: 0.35 + y / (high * 0.25 + 1),
                     radius=min(3, high / 2))
    canvas.film(film, left, bottom - tall)


def hours_card(theme, stats):
    by_hour = stats["by_hour"]
    everything = sum(by_hour)
    totals = [sum(by_hour[start:start + 6]) for _, start, _ in PERIODS]
    busiest = max(range(4), key=lambda index: totals[index])
    summary = ", ".join(f"{name} {share(total, everything)}" for (name, *_), total in zip(PERIODS, totals))
    canvas = sheet(theme, 410, LIST, f"Commits by hour, UTC+{UTC_OFFSET}: {summary}", "Commits by hour",
                   f"UTC+{UTC_OFFSET}", "left bottom")
    t, left, right = canvas.t, EDGE + PADDING, 410 - EDGE - PADDING
    canvas.text(PERIODS[busiest][2], left, 62, t["muted"])
    columns(canvas, by_hour, left, 158, 11, 15, 78, lambda hour: hour // 6 == busiest)
    for hour in (0, 6, 12, 18):
        canvas.text(f"{hour:02d}:00", left + hour * 15, 175, t["muted"], 11.5)
    lines(canvas, [(None, f"{name}, {start:02d}:00–{start + 6:02d}:00", share(total, everything))
                   for (name, start, _), total in zip(PERIODS, totals)], left, right, 201, 22)
    return canvas.render()


def week_card(theme, stats):
    by_weekday = stats["by_weekday"]
    everything = sum(by_weekday)
    busiest = max(range(7), key=lambda day: by_weekday[day])
    summary = ", ".join(f"{name} {count}" for name, count in zip(WEEKDAYS, by_weekday))
    canvas = sheet(theme, 410, LIST, f"Commits by weekday: {summary}", "Commits by weekday", "", "right top")
    t, left, right = canvas.t, EDGE + PADDING, 410 - EDGE - PADDING
    canvas.text(f"Most productive on {WEEKDAYS[busiest]}", left, 62, t["muted"])
    columns(canvas, by_weekday, left, 182, 36, 53, 84, lambda day: day == busiest)
    for day, count in enumerate(by_weekday):
        x, chosen = left + 18 + day * 53, day == busiest
        canvas.text(short(count), x, 91, t["rose"] if chosen else t["ink"], 12.5, "bold", "middle")
        canvas.text(WEEKDAYS[day][:3], x, 199, t["ink"] if chosen else t["muted"], 12, anchor="middle")
    weekend = by_weekday[5] + by_weekday[6]
    lines(canvas, [(None, "Weekdays, Mon–Fri", share(everything - weekend, everything)),
                   (None, "Weekends, Sat–Sun", share(weekend, everything)),
                   (None, "Commits counted", f"{everything:,}")], left, right, 223, 22)
    return canvas.render()


def lily(film, x, ground, rng):
    """A spider lily the size of a thumbnail, with the same petals and stamens as the big one."""
    top, size, bend = ground - rng.randrange(16, 27), rng.uniform(5, 6.5), rng.uniform(-2, 2)
    film.curve((x, ground), (x, ground - 8), (x + bend, top), 0.45)
    x += bend
    for side in (-1, 1):
        for out, down in ((1.0, 0.1), (0.75, 0.55)):  # petals go up, over and curl down
            film.curve((x, top), (x + side * size * out * 0.8, top - size * 1.1), (x + side * size * out, top + size * down), 0.4)
        for out, up in ((0.3, 2.1), (1.0, 1.8), (1.6, 1.2)):  # stamens reach higher and end in a dot
            tip = x + side * size * out, top - size * up
            film.curve((x, top), (x + side * size * out * 0.9, top - size * up * 0.3), tip, 0.4)
            film.box(tip[0] - 0.5, tip[1] - 0.5, 1, 1, 0.5)


def city_card(theme, stats):
    """A skyline: one building per week, as tall as the week was busy, with a lit window per active day."""
    weeks = stats["weeks"]
    totals = [sum(day["contributionCount"] for day in week["contributionDays"]) for week in weeks]
    active = [sum(1 for day in week["contributionDays"] if day["contributionCount"]) for week in weeks]
    peak = max(totals, default=0)
    busiest = totals.index(peak) if peak else None
    quiet_left = busiest is None or busiest >= len(weeks) / 2  # the half without the tallest building
    long = max(len(weeks) * 14 - 2, 2)
    ground, left, storey, sky = 226, (824 - long) // 2, 8, 50  # sky is where the film begins

    canvas = sheet(theme, 824, 284, f"A skyline with one building per week of the last 12 months. "
                   f"The busiest week had {peak:,} contributions.", "Contribution city", "last 12 months", "left top")
    t, film, rng = canvas.t, Film(long, ground + 5 - sky, "city"), random.Random(11)
    canvas.style = (".twinkle{animation:twinkle 4s steps(1) infinite}@keyframes twinkle{60%{opacity:.15}}"
                    ".flick{animation:flick 6s steps(1) infinite}@keyframes flick{90%{opacity:.15}95%{opacity:1}}")
    for _ in range(60):
        moving = f' class="twinkle" style="animation-delay:-{rng.randrange(8) / 2:g}s"' if rng.random() < 0.4 else ""
        side = rng.choice((1, 1, 1.5, 2))
        canvas.rect(round(rng.uniform(22, 800), 1), round(rng.uniform(58, 160), 1), side, side, t["muted"],
                    f' opacity="{rng.uniform(0.35, 0.8):.2f}"{moving}')

    # The moon is brighter at its rim, as hollow things are on an x-ray, and drifts away in grains on one side.
    radius, centre, height = 33, (90 if quiet_left else 600), 112 - sky
    craters = [(-12, -9, 9), (6, 9, 7), (-9, 15, 5), (3, -18, 5), (13, -5, 4)]
    for row in range(-radius * FINE, radius * FINE + 1):
        for column in range(-radius * FINE, radius * FINE + 1):
            x, y = column / FINE, row / FINE
            far = hypot(x, y) / radius
            if far > 1 or not film.survives(centre * FINE + column, height * FINE + row, 1.15 - (x + y * 0.3 + 3) / 34):
                continue
            rings = sum(0.16 for dx, dy, size in craters if abs(hypot(x - dx, y - dy) - size) < 0.8)
            film.expose(centre * FINE + column, height * FINE + row, 0.34 + 0.45 * far ** 5 + rings)
    for _ in range(420):
        away = rng.expovariate(1 / 24)
        side = rng.choice((0.5, 0.5, 1, 1, 1.5)) if rng.random() < 0.94 else 3
        film.box(centre + 8 + away + rng.uniform(-6, 6), height + rng.gauss(0, 15) + away * 0.3, side, side, rng.uniform(0.25, 0.7))

    lit, label = [], None
    for index, count in enumerate(totals):
        x = index * 14
        if not count:
            if rng.random() < 0.45:  # nothing was built this week, so something grew
                lily(film, x + 6, ground - sky, rng)
            continue
        # Two windows to a storey, and enough storeys for every active day.
        high = storey * max(-(-active[index] // 2), 1 + round(15 * (count / peak) ** 0.5))
        top, chosen = ground - sky - high, index == busiest
        light, rim = (0.5, 0.35) if chosen else (0.17, 0.3)
        worn = min(14, high / 2)
        film.box(x, top, 12, high, light, rim, lambda dx, dy, worn=worn, lean=rng.uniform(-0.04, 0.04):
                 0.25 + dy / worn + lean * (dx - 6))
        for level in range(1, high // storey):  # floors show through the walls
            film.box(x + 1, top + level * storey, 10, 0.5, 0.14)
        for _ in range(round(high / 5)):  # what came off the roof
            away = rng.expovariate(1 / 7)
            film.box(x + rng.uniform(0, 11) - away * 0.4, top - away, *[rng.choice((0.5, 1, 1, 1.5))] * 2, rng.uniform(0.25, 0.7))
        windows = [(x + 2.5 + column * 4, top + 2.5 + level * storey) for level in range(high // storey) for column in range(2)]
        lit += rng.sample(windows, active[index])
        if chosen:
            label = left + x, top + sky
    film.box(0, ground - sky, long, 4, 0.3, 0.12, lambda x, _: min(x, long - x) / 70)
    canvas.film(film, left, sky)
    for x, y in lit:  # a few windows flicker
        flicker = f' class="flick" style="animation-delay:-{rng.randrange(12) / 2:g}s"' if rng.random() < 0.12 else ""
        canvas.rect(left + x, sky + y, 3, 4, t["film"][3], flicker)
    if label:
        x, y = label
        canvas.rect(x + 5.5, y - 18, 1, 19, t["ink"])
        canvas.path(f"M{x + 6.5} {y - 18}h9l-3 3l3 3h-9z", t["rose"])
        away = -1 if quiet_left else 1
        canvas.text(f"busiest week: {peak:,}", x + (-2 if away < 0 else 22), y - 10, t["rose"], 13, "bold",
                    "end" if away < 0 else "start")

    months(canvas, weeks, left, ground + 22, t["muted"])
    canvas.text("One building is one week, lit windows are active days", left, ground + 43, t["muted"], 12)
    return canvas.render()


def every_card(theme, stats, season=None):
    """All the cards by file name."""
    cards = {
        "hero": hero(theme, stats, season),
        "skills": skills(theme),
        "languages": languages_card(theme, stats),
        "repos": repos_card(theme, stats),
        "activity": activity_card(theme, stats),
        "totals": totals_card(theme, stats),
        "hours": hours_card(theme, stats),
        "week": week_card(theme, stats),
        "city": city_card(theme, stats),
    }
    cards.update({f"icon-{label.lower()}": shortcut(theme, label, sign) for label, sign in SHORTCUTS})
    return cards
