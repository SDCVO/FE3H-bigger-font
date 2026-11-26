"""Koei Tecmo G1T textures, version 0600, as Fire Emblem: Three Houses has them (the game's glyph sheets among them).

    py -I kt_g1t.py info FILE.g1t
    py -I kt_g1t.py decode FILE.g1t --out IMAGE.png [--index N]
    py -I kt_g1t.py cells IMAGE.png [--cell WxH] [--cols N] [--head N]

The layout is the one the open-source G1Tool editor reads ("GT1G" + "0600"): u32 file size, u32 where the offset table is, u32 texture count,
two u32, a u32 per texture, then the offset table (relative to its own address); a texture header is u8 mip count in its high nibble,
u8 format (0x5B = DXT5, 0x59 = DXT1, 0x1 / 0x2 = RGBA8), u16 dimensions (log2 width in its low nibble, log2 height in its high nibble),
u32 flags (0x10 in the top byte: 12 more bytes), then the blocks, 16 bytes per 4x4 pixels for the block-compressed formats.
"cells" measures how much of each grid cell the picture uses (the glyph sheets keep one character per cell).
"""
import argparse
import os
import struct
import sys

import numpy as np
from PIL import Image

FORMATS = {0x1: "RGBA8 (BGRA order)", 0x2: "RGBA8", 0x6: "DXT1", 0x59: "DXT1", 0x8: "DXT5", 0x5B: "DXT5"}


def parse(d):
    """{file size, textures: [{format, width, height, mips, flags, data offset, data size}]} of a G1T 0600 file.

    After the 0x1C-byte header come u32[count] flags and u32[count] offsets (each from the offset table's own address); a texture header is
    u8 mip count in its high nibble, u8 format, u16 dimensions (log2 width in its low nibble, log2 height in its high nibble), u32 flags
    (0x10 in the top byte: 12 more bytes follow), then the blocks.
    """
    if d[:4] != b"GT1G" or d[4:8] not in (b"0600", b"0610", b"0620"):
        raise SystemExit("not a GT1G 0600 texture file (magic %r%r)" % (d[:4], d[4:8]))
    fsize, table, count = struct.unpack_from("<III", d, 8)
    out = {"size": fsize, "textures": []}
    offsets = struct.unpack_from("<%dI" % count, d, 0x1C + 4 * count)
    for off in offsets:
        p = table + off
        mips, fmt, dim, flags = struct.unpack_from("<BBHI", d, p)
        w, h = 1 << (dim & 0xF), 1 << (dim >> 4)
        if (flags >> 24) == 0x10:
            p += 12
        p += 8
        bpp = 4 if fmt in (0x1, 0x2) else 1 if fmt in (0x8, 0x5B) else 0.5
        out["textures"].append({"format": fmt, "width": w, "height": h, "mips": mips >> 4, "flags": flags, "data": p,
                                "data size": int(w * h * bpp)})
    return out


def decode_bc3(data, w, h):
    """DXT5 blocks -> an (h, w, 4) RGBA array of uint8."""
    bw, bh = (w + 3) // 4, (h + 3) // 4
    b = np.frombuffer(data[:bw * bh * 16], dtype=np.uint8).reshape(bh, bw, 16).astype(np.int64)
    a0, a1 = b[..., 0], b[..., 1]
    bits = b[..., 2] | b[..., 3] << 8 | b[..., 4] << 16 | b[..., 5] << 24 | b[..., 6] << 32 | b[..., 7] << 40
    idx = np.stack([(bits >> (3 * p)) & 7 for p in range(16)], axis=-1)
    pal = np.zeros(b.shape[:2] + (8,), dtype=np.int64)
    pal[..., 0], pal[..., 1] = a0, a1
    for k in range(2, 8):  # eight alpha values when a0 > a1, six (then 0 and 255) otherwise
        pal[..., k] = np.where(a0 > a1, ((8 - k) * a0 + (k - 1) * a1) // 7, ((6 - k) * a0 + (k - 2) * a1) // 5 if k <= 5 else 0)
    pal[..., 7] = np.where(a0 > a1, (a0 + 6 * a1) // 7, 255)
    alpha = np.take_along_axis(pal, idx, axis=-1)

    c0, c1 = b[..., 8] | b[..., 9] << 8, b[..., 10] | b[..., 11] << 8
    cbits = b[..., 12] | b[..., 13] << 8 | b[..., 14] << 16 | b[..., 15] << 24
    cidx = np.stack([(cbits >> (2 * p)) & 3 for p in range(16)], axis=-1)

    def rgb(c):
        r, g, bb = (c >> 11) & 31, (c >> 5) & 63, c & 31
        return np.stack([r << 3 | r >> 2, g << 2 | g >> 4, bb << 3 | bb >> 2], axis=-1)

    p0, p1 = rgb(c0), rgb(c1)
    cpal = np.zeros(b.shape[:2] + (4, 3), dtype=np.int64)
    cpal[..., 0, :], cpal[..., 1, :] = p0, p1
    four = (c0 > c1)[..., None]
    cpal[..., 2, :] = np.where(four, (2 * p0 + p1) // 3, (p0 + p1) // 2)
    cpal[..., 3, :] = np.where(four, (p0 + 2 * p1) // 3, 0)
    color = np.take_along_axis(cpal, cidx[..., None], axis=-2)

    out = np.empty((bh, bw, 16, 4), dtype=np.uint8)
    out[..., :3] = color
    out[..., 3] = alpha
    return out.reshape(bh, bw, 4, 4, 4).transpose(0, 2, 1, 3, 4).reshape(bh * 4, bw * 4, 4)[:h, :w]


def decode(tex, d):
    data = d[tex["data"]:tex["data"] + tex["data size"]]
    if tex["format"] in (0x8, 0x5B):
        return decode_bc3(data, tex["width"], tex["height"])
    if tex["format"] in (0x1, 0x2):
        a = np.frombuffer(data, dtype=np.uint8).reshape(tex["height"], tex["width"], 4)
        return a[..., [2, 1, 0, 3]] if tex["format"] == 0x1 else a
    raise SystemExit("format 0x%x is not decoded here (only DXT5 and RGBA8)" % tex["format"])


def cmd_info(path):
    d = open(path, "rb").read()
    g = parse(d)
    print("%s: %d bytes (the header says %d), %d texture(s)" % (os.path.basename(path), len(d), g["size"], len(g["textures"])))
    for i, t in enumerate(g["textures"]):
        print("   %d: %dx%d %s, %d mip(s), flags 0x%08x, data at 0x%x, %d bytes" % (
            i, t["width"], t["height"], FORMATS.get(t["format"], "0x%x" % t["format"]), t["mips"], t["flags"], t["data"], t["data size"]))


def cmd_cells(path, args):
    a = np.asarray(Image.open(path).convert("RGBA"))[..., 3]
    cw, ch = (int(x) for x in args.cell.lower().split("x"))
    rows, cols = a.shape[0] // ch, a.shape[1] // cw
    used = []
    for n in range(rows * cols):
        r, c = divmod(n, args.cols or cols)
        if r >= rows or c >= cols:
            break
        cell = a[r * ch:(r + 1) * ch, c * cw:(c + 1) * cw]
        ys, xs = np.nonzero(cell > 8)
        if len(ys):
            used.append((n, xs.min(), ys.min(), xs.max() + 1, ys.max() + 1))
    print("grid %d x %d cells of %dx%d in a %dx%d picture; %d cells hold something" % (cols, rows, cw, ch, a.shape[1], a.shape[0], len(used)))
    x0, y0, x1, y1 = (np.array([u[k] for u in used]) for k in range(1, 5))
    print("ink box in the cell: x %d..%d, y %d..%d (over all used cells)" % (x0.min(), x1.max() - 1, y0.min(), y1.max() - 1))
    print("ink width: min %d, median %d, max %d; ink height: min %d, median %d, max %d" % (
        (x1 - x0).min(), int(np.median(x1 - x0)), (x1 - x0).max(), (y1 - y0).min(), int(np.median(y1 - y0)), (y1 - y0).max()))
    for n, xa, ya, xb, yb in used[:args.head]:
        r, c = divmod(n, args.cols or cols)
        print("   cell %3d (%d,%d): ink x %2d..%2d  y %2d..%2d  (%d x %d)" % (n, c, r, xa, xb - 1, ya, yb - 1, xb - xa, yb - ya))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("command", choices=["info", "decode", "cells"])
    ap.add_argument("path")
    ap.add_argument("--out")
    ap.add_argument("--index", type=int, default=0, help="decode: which texture")
    ap.add_argument("--cell", default="48x52", help="cells: the cell size")
    ap.add_argument("--cols", type=int, default=0, help="cells: cells per row (0: as many as fit)")
    ap.add_argument("--head", type=int, default=40, help="cells: how many cells to list")
    args = ap.parse_args()
    if args.command == "info":
        cmd_info(args.path)
    elif args.command == "decode":
        d = open(args.path, "rb").read()
        tex = parse(d)["textures"][args.index]
        Image.fromarray(decode(tex, d)).save(args.out)
        print("%dx%d written to %s" % (tex["width"], tex["height"], args.out))
    else:
        cmd_cells(args.path, args)


if __name__ == "__main__":
    main()
