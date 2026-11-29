"""How far the dialogue lines of the English text reach at a font size. No text is printed.

    py -I line_reach.py [--size N ...] [--shift PX] [--file extract/core/entry_1.bin]

The dialogue does not wrap by itself (the generic size routine main+0x389a10 clears the text object's word-wrap flag
at main+0x389bbc and the lines carry their own breaks), so a line is as wide as its glyphs: bigger text makes long
lines reach further right, towards the frame of the portrait at x ≈ 1333 (1080p game px; x ≈ 1399 on the third row,
where the frame has turned away). This reads the English strings of the script data, estimates the width of every
line from the glyph widths of the Latin sheet and reports, per font size, how many lines would touch the frame or
pass the end of the box's light area (x = 1558).

Width model: a line is `INK_SCALE * sum(ink widths) + GAP * (characters - 1)` px at the original size (42 px cells),
with the ink width of each glyph measured in the sheet `extract/font/entry_72.png` (order: `entry_77.bin`). The two
constants were fitted to six dialogue lines measured in screenshots of the game (316..648 px wide); leaving each line
out of the fit, the model predicted it within 6 px. Text starts at x = 387. The counts are estimates for pages that
show a portrait; whether a page does is not in the text.

`extract/core/entry_1.bin` is archive entry 1 (scrdata.bin), a type-0x0C file: NUL-terminated UTF-8 strings with line
breaks inside, every string twice. Get it with
    py -I tools/kt_link.py --keys prod.keys --nsp "Game.nsp" get 1 --out extract/core/entry_1.bin
"""
import argparse
import os
import struct

import numpy as np
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
CW, CH, PER, Y0, THRESH = 48, 52, 85, 156, 40   # the small glyph set: rows 3..8, 85 cells per row from y = 156
INK_SCALE, GAP = 0.7219, 3.81                  # px at 42 px cells, fitted to measured lines
ORIGINAL, LATIN_FACTOR = 40, 1.05
LEFT = 387.0                                   # ink of the first glyph
FRAME = (1333.0, 1333.0, 1399.0)               # left edge of the portrait frame on text rows 1, 2, 3
BOX_END = 1558.0                               # right end of the box's light area
DEFAULTS = (ORIGINAL, 44, 46, 48, 50, 52, 54, 56, 58)


def glyph_widths():
    alpha = np.asarray(Image.open(os.path.join(ROOT, "extract", "font", "entry_72.png")).convert("RGBA"))[:, :, 3].astype(np.int32)
    tab = np.frombuffer(open(os.path.join(ROOT, "extract", "font", "entry_77.bin"), "rb").read(), dtype="<u4")
    widths = {}
    for idx in range(min(358, len(tab))):
        cp = int(tab[idx])
        if cp == 0 or cp > 0x10FFFF or 0xD800 <= cp < 0xE000:
            continue
        r, c = divmod(idx, PER)
        cell = alpha[Y0 + r * CH:Y0 + (r + 1) * CH, c * CW:(c + 1) * CW]
        cols = np.flatnonzero((cell > THRESH).any(axis=0))
        widths[chr(cp)] = int(cols[-1]) + 1 - int(cols[0]) if len(cols) else 0
    return widths


def printable(ch):
    return ch in "\n \t" or ch.isalpha() or ch.isdigit() or ord(ch) >= 0x80 or ch in "'\".,!?:;()-_/&+*%=<>[]{}#@~^|$\\\\"


def strings_in(d, lo, hi):
    """the UTF-8 text strings between lo and hi (each is stored twice in a row; the second copy is skipped)"""
    out, pos, prev = [], lo, None
    while True:
        end = d.find(b"\x00", pos)
        if end < 0 or end > hi:
            break
        raw, pos = d[pos:end], end + 1
        if len(raw) < 4:
            continue
        try:
            s = raw.decode("utf-8")
        except UnicodeDecodeError:
            continue
        if not all(printable(ch) for ch in s):
            continue
        letters = sum(ch.isalpha() for ch in s)
        if letters < 2 or letters + s.count(" ") < 0.85 * len(s) or s == prev:
            continue
        prev = s
        out.append(s)
    return out


def load(path):
    """the English strings of the script data: (block offset, strings, [(row, width at the original size)])"""
    d = open(path, "rb").read()
    kind, n = struct.unpack_from("<II", d, 0)
    if kind not in (1, 0x0C):
        raise SystemExit("%s is not a text file (type %d)" % (path, kind))
    offsets = sorted(set(o for o in struct.unpack_from("<%dI" % n, d, 8) if 0 < o < len(d)))
    strings = None
    for k, lo in enumerate(offsets):
        hi = offsets[k + 1] if k + 1 < len(offsets) else len(d)
        ss = strings_in(d, lo, hi)
        letters = [ch for s in ss for ch in s if ch.isalpha()]
        if len(ss) >= 1000 and letters and sum(ord(ch) < 128 for ch in letters) >= 0.99 * len(letters):
            strings = ss
            break
    if strings is None:
        raise SystemExit("no English block found in %s" % path)
    widths = glyph_widths()
    alnum = [w for ch, w in widths.items() if ch.isalnum()]
    typical = sum(alnum) / max(1, len(alnum))
    lines = []
    for s in strings:
        for row, x in enumerate(s.split("\n")):
            chars = [ch for ch in x.strip()]
            if chars:
                lines.append((row, INK_SCALE * sum(widths.get(ch, typical) for ch in chars if ch != " ") + GAP * (len(chars) - 1)))
    return lo, strings, lines


def reach(lines, size, left=LEFT):
    """how far the lines reach at a font size, with the text starting at x = `left`: 387 in the original game, 327 with
    the 60 px of the mod's --shift"""
    f = size * LATIN_FACTOR / (ORIGINAL * LATIN_FACTOR)
    over = [left + w * f - FRAME[min(row, 2)] for row, w in lines]   # how far past the frame on the line's own row
    touch = [o for o in over if o > 0]
    return {"size": size, "percent": (f - 1) * 100, "total": len(lines), "touch": len(touch),
            "over40": sum(1 for o in touch if o > 40), "over100": sum(1 for o in touch if o > 100),
            "out": sum(1 for row, w in lines if left + w * f > BOX_END),
            "longest": left + max(w for row, w in lines) * f}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--size", type=int, action="append", help="integer font size (40 is the original); repeatable")
    ap.add_argument("--shift", type=float, default=0.0, help="count with the dialogue's text starting this many px further left, as the mod's --shift does")
    ap.add_argument("--file", default=os.path.join(ROOT, "extract", "core", "entry_1.bin"))
    a = ap.parse_args()
    lo, ss, lines = load(a.file)
    left = LEFT - a.shift
    print("English text: %d strings, %d lines, from main+0x%x of %s" % (len(ss), len(lines), lo, os.path.relpath(a.file, ROOT)))
    print("%d lines sit on row 4 or lower (below the box at every size, the original game included)." % sum(1 for row, w in lines if row >= 3))
    print("at the original size the longest line is %.0f px and ends at x = %.0f" % (max(w for row, w in lines), left + max(w for row, w in lines)))
    print("room before the portrait frame: %.0f px on text rows 1-2, %.0f px on row 3; %.0f px to the end of the light area (x = %.0f)%s" % (
        FRAME[0] - left, FRAME[2] - left, BOX_END - left, BOX_END, "" if not a.shift else "; the text starts %g px further left" % a.shift))
    for size in a.size or DEFAULTS:
        r = reach(lines, size, left)
        print("size %d (%+.1f %%): %4d lines (%4.1f %%) reach the frame, %4d by more than 40 px, %4d by more than 100 px; "
              "%3d pass the end of the box; the longest line ends at x = %.0f" % (
                  size, r["percent"], r["touch"], 100.0 * r["touch"] / r["total"], r["over40"], r["over100"], r["out"], r["longest"]))


if __name__ == "__main__":
    main()
