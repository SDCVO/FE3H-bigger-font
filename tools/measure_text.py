"""Measure text in a game screenshot: for each named box (given in 1920x1080 game pixels) the bounding box of the dark
(text) pixels, in game pixels, so that two screenshots can be compared.
   py -I measure_text.py IMAGE [--scale S] [--out DIR]
The screenshot is 16:9; S = screenshot pixels per game pixel (default: width / 1920)."""
import argparse, os, struct, sys
import numpy as np
from PIL import Image

Image.MAX_IMAGE_PIXELS = None
# name, x0, y0, x1, y1 in 1920x1080 game pixels
BOXES = {
    "dialogue line": (380, 826, 940, 884),
    "name plate": (360, 762, 405, 792),
    "ZL Log": (1466, 1030, 1518, 1056),
    "X Auto-Advance": (1680, 1030, 1822, 1056),
}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("image", nargs="+")
    ap.add_argument("--scale", type=float)
    ap.add_argument("--out", help="also write 1:1 crops of the boxes here")
    a = ap.parse_args()
    for path in a.image:
        im = Image.open(path).convert("RGB")
        s = a.scale or im.size[0] / 1920.0
        arr = np.asarray(im).astype(np.int32)
        lum = (arr[:, :, 0] * 299 + arr[:, :, 1] * 587 + arr[:, :, 2] * 114) // 1000
        print("%s: %dx%d, %.3f screenshot pixels per game pixel" % (os.path.basename(path)[:40], im.size[0], im.size[1], s))
        for name, (x0, y0, x1, y1) in BOXES.items():
            X0, Y0, X1, Y1 = int(x0 * s), int(y0 * s), int(x1 * s), int(y1 * s)
            box = lum[Y0:Y1, X0:X1]
            bg = np.median(box)
            dark = (box < bg - 80) if bg > 128 else (box > bg + 80)  # dark text on a light box, or light text on a dark one
            ys = np.flatnonzero(dark.any(axis=1))
            xs = np.flatnonzero(dark.any(axis=0))
            if len(ys) == 0:
                print("   %-16s no dark text found (background %d)" % (name, bg))
                continue
            rows = dark.sum(axis=1)
            # text rows: runs of rows that have more than 2 dark pixels
            on = rows > 1
            runs = []
            i = 0
            while i < len(on):
                if on[i]:
                    j = i
                    while j + 1 < len(on) and on[j + 1]:
                        j += 1
                    runs.append((i, j))
                    i = j + 1
                else:
                    i += 1
            print("   %-16s text box x %.1f..%.1f (w %.1f)  y %.1f..%.1f (h %.1f) game px; ink rows %s; dark px %d" % (
                name, x0 + xs[0] / s, x0 + xs[-1] / s, (xs[-1] - xs[0] + 1) / s,
                y0 + ys[0] / s, y0 + ys[-1] / s, (ys[-1] - ys[0] + 1) / s,
                " ".join("%.1f-%.1f" % (y0 + r[0] / s, y0 + r[1] / s) for r in runs), int(dark.sum())))
            if a.out:
                os.makedirs(a.out, exist_ok=True)
                tag = os.path.basename(path).split("_")[0]
                im.crop((X0, Y0, X1, Y1)).save(os.path.join(a.out, "%s_%s.png" % (tag, name.replace(" ", "_"))))


if __name__ == "__main__":
    main()
