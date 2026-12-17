"""Builds assets/type.json: the letters of the cards as SVG outlines.

Outlines look the same in every browser and need no font inside the pictures. There are three styles:
"text" and "bold" are Inter, "display" is Inter drawn for large sizes, for the name and the big number.
Inter is under the SIL Open Font License (assets/LICENSE-Inter.txt).

Run: uv run --with fonttools --with uharfbuzz tools/type.py InterVariable.ttf
"""

import io
import json
import sys
from pathlib import Path

import uharfbuzz as hb
from fontTools.pens.recordingPen import DecomposingRecordingPen
from fontTools.ttLib import TTFont
from fontTools.varLib.instancer import instantiateVariableFont

OUT = Path(__file__).resolve().parent.parent / "assets" / "type.json"
EM = 1000  # outlines are stored in thousandths of the font size

LATIN = "".join(map(chr, range(0x20, 0x7F)))
CYRILLIC = "".join(map(chr, range(0x410, 0x450))) + "ЁёІіЇїЄєҐґЎў"
ACCENTED = "".join(map(chr, [*range(0xA1, 0xAD), *range(0xAE, 0x180)]))
MARKS = "‘’“”„–—…•−№€₽"
# Style: weight, optical size, letters.
STYLES = {"text": (600, 14, LATIN + CYRILLIC + ACCENTED + MARKS),
          "bold": (800, 20, LATIN + CYRILLIC + ACCENTED + MARKS),
          "display": (780, 32, "abcdefghijklmnopqrstuvwxyz0123456789,.-_")}

def outline(recording, scale, dx=0, dy=0):
    """SVG path data, relative and in whole units, from the moves of a fontTools pen. The y axis is turned down."""
    parts, at = [], (0, 0)

    def to(point):
        return round((point[0] + dx) * scale), round((dy - point[1]) * scale)

    def step(command, *points):
        nonlocal at
        numbers = [value - start for point in points for value, start in zip(point, at)]
        parts.append(command + "".join((" " if index and value >= 0 else "") + str(value)
                                       for index, value in enumerate(numbers)))
        at = points[-1]

    first = (0, 0)
    for operation, points in recording:
        if operation == "qCurveTo" and points[-1] is None:  # a contour of curves only starts between two controls
            begin = tuple((a + b) / 2 for a, b in zip(points[-2], points[0]))
            first = at = to(begin)
            parts.append(f"M{first[0]} {first[1]}")
            points = (*points[:-1], begin)
        if operation == "moveTo":
            first = to(points[0])
            parts.append(f"M{first[0]} {first[1]}")
            at = first
        elif operation == "lineTo":
            if to(points[0]) != at:
                step("l", to(points[0]))
        elif operation == "qCurveTo":
            controls = list(points[:-1])
            for index, control in enumerate(controls):
                last = index == len(controls) - 1
                end = points[-1] if last else tuple((a + b) / 2 for a, b in zip(control, controls[index + 1]))
                step("q", to(control), to(end))
        elif operation == "curveTo":
            step("c", *map(to, points))
        else:
            parts.append("z")
            at = first
    return "".join(parts)


def style(path, weight, size, letters):
    font = instantiateVariableFont(TTFont(path), {"wght": weight, "opsz": size})
    scale = EM / font["head"].unitsPerEm
    names, shapes, widths = font.getBestCmap(), font.getGlyphSet(), font["hmtx"]
    glyphs = {}
    for letter in dict.fromkeys(letters):
        if ord(letter) not in names:
            continue
        pen = DecomposingRecordingPen(shapes)
        shapes[names[ord(letter)]].draw(pen)
        glyphs[letter] = [round(widths[names[ord(letter)]][0] * scale), outline(pen.value, scale)]

    # Pairs that sit closer or further than their widths say, such as "To", as HarfBuzz sets them.
    data = io.BytesIO()
    font.save(data)
    shaper = hb.Font(hb.Face(data.getvalue()))
    kerning = {}
    for alphabet in (LATIN[1:], CYRILLIC):
        alphabet = [letter for letter in alphabet if letter in glyphs]
        for first in alphabet:
            for second in alphabet:
                buffer = hb.Buffer()
                buffer.add_str(first + second)
                buffer.guess_segment_properties()
                hb.shape(shaper, buffer, {"kern": True, "calt": False, "liga": False})
                shift = round(buffer.glyph_positions[0].x_advance * scale) - glyphs[first][0]
                if abs(shift) >= 8:
                    kerning.setdefault(first, {}).setdefault(str(shift), []).append(second)
    return {"glyphs": glyphs, "kerning": {first: {shift: "".join(seconds) for shift, seconds in pairs.items()}
                                          for first, pairs in kerning.items()}}


if __name__ == "__main__":
    result = {name: style(sys.argv[1], *settings) for name, settings in STYLES.items()}
    OUT.write_text(json.dumps(result, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8")
    print(f"Wrote {OUT.name}, {OUT.stat().st_size // 1024} KB")
