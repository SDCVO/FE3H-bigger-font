"""Dialogue box analysis for Fire Emblem: Three Houses screenshots (any resolution, 16:9, 1920x1080 layout).

    py -I dialogue_box.py [--sheet OUT.png] IMAGE [IMAGE ...]

For each screenshot: where the light text area of the dialogue box ends, the ink rows of every text line in it (in 1080p
game pixels), the line pitch, and how much room is left under the last line. Negative room = text runs past the light area.
With --sheet, also writes one image with the dialogue boxes of all the screenshots stacked, cropped and half size."""
import argparse, os, sys
import numpy as np
from PIL import Image, ImageDraw

Image.MAX_IMAGE_PIXELS = None


def analyse(path):
    im = Image.open(path).convert("RGB")
    s = im.size[0] / 1920.0
    arr = np.asarray(im).astype(np.int32)
    lum = (arr[:, :, 0] * 299 + arr[:, :, 1] * 587 + arr[:, :, 2] * 114) // 1000
    g = lambda x: int(round(x * s))
    # the light area of the box: rows whose median brightness over x 420..1180 is high, between y 790 and 1000
    band = lum[g(790):g(1000), g(420):g(1180)]
    med = np.median(band, axis=1)
    light = med > 175
    on = np.flatnonzero(light)
    if len(on) == 0:
        return im, None
    top, bottom = 790 + on[0] / s, 790 + on[-1] / s  # last light row
    bg = float(np.median(band[on]))
    x0, x1 = 383, 1238  # text columns: right of the left ornament, left of the page icon
    area = lum[g(top):g(min(bottom + 40, 1080)), g(x0):g(x1)]
    dark = area < bg - 80
    rows = dark.sum(axis=1)
    onr = rows > 1
    runs, i = [], 0
    while i < len(onr):
        if onr[i]:
            j = i
            # allow 2 screenshot rows of gap inside a line
            while j + 1 < len(onr) and (onr[j + 1] or (j + 2 < len(onr) and onr[j + 2])):
                j += 1
            runs.append((i, j))
            i = j + 1
        else:
            i += 1
    lines = [(top + a / s, top + b / s) for a, b in runs]
    cols = np.flatnonzero(dark.any(axis=0))
    xspan = (x0 + cols[0] / s, x0 + cols[-1] / s) if len(cols) else (0, 0)
    return im, {"s": s, "top": top, "bottom": bottom, "lines": lines, "xspan": xspan, "bg": bg}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("images", nargs="+")
    ap.add_argument("--sheet")
    a = ap.parse_args()
    crops = []
    for path in a.images:
        im, r = analyse(path)
        name = "%s/%s" % (os.path.basename(os.path.dirname(path)), os.path.basename(path))
        if r is None:
            print("%-40s no light dialogue area found" % name)
            continue
        lines = r["lines"]
        pitch = ["%.1f" % (lines[k + 1][0] - lines[k][0]) for k in range(len(lines) - 1)]
        last = lines[-1] if lines else (0, 0)
        print("%-40s light area y %.0f..%.0f | text x %.0f..%.0f | %d line(s): %s | pitch %s | last line ends %.1f px %s the light area" % (
            name, r["top"], r["bottom"], r["xspan"][0], r["xspan"][1], len(lines),
            " ".join("%.0f-%.0f(h%.0f)" % (a0, b0, b0 - a0 + 1) for a0, b0 in lines), ",".join(pitch) or "-",
            abs(r["bottom"] - last[1]), "above" if last[1] <= r["bottom"] else "BELOW"))
        if a.sheet:
            s = r["s"]
            crops.append((name, im.crop((int(60 * s), int(740 * s), int(1560 * s), int(1050 * s)))))
    if a.sheet and crops:
        w, h = 1350, 195
        sheet = Image.new("RGB", (w, (h + 16) * len(crops)), (30, 30, 30))
        d = ImageDraw.Draw(sheet)
        for k, (name, c) in enumerate(crops):
            sheet.paste(c.resize((w, h), Image.LANCZOS), (0, (h + 16) * k + 16))
            d.text((4, (h + 16) * k + 2), name, fill=(255, 255, 0))
        sheet.save(a.sheet)
        print("sheet written:", a.sheet)


if __name__ == "__main__":
    main()
