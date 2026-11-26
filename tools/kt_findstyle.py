"""Search the game archive for structure records shaped like the text style the begin-text routine reads.

The style record holds, as float32: +0x50 the widest the text may be, +0xF8 half the glyph size (glyph = 2 x it), +0x100 a second size.
A record with +0xF8 in [12, 40] whose +0x50 is in [100, 4000] and whose +0x100 is in [5, 80] is reported.

    py -I kt_findstyle.py --keys prod.keys --nsp "Game.nsp" [--base "Game-update.nsp"] [--size S]
"""
import argparse
import collections
import struct
import sys

sys.path.insert(0, __file__.rsplit("\\", 1)[0].rsplit("/", 1)[0])
import kt_link


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--keys", required=True)
    ap.add_argument("--nsp", required=True)
    ap.add_argument("--base")
    ap.add_argument("--size", type=float, help="only records whose +0xF8 is this value")
    ap.add_argument("--lo", type=int, default=0)
    ap.add_argument("--hi", type=int, default=10**9)
    args = ap.parse_args()
    link = kt_link.Link(args)
    f = lambda b, o: struct.unpack_from("<f", b, o)[0]
    pat = struct.pack("<f", args.size) if args.size else None
    found = collections.defaultdict(list)
    scanned = 0
    for i, (off, length, stored, comp) in enumerate(link.rows):
        if not stored or not (args.lo <= i <= args.hi) or length > 60_000_000:
            continue
        d, why = link.data(i)
        if d is None:
            continue
        scanned += 1
        pos = 0
        while True:
            pos = d.find(pat, pos) if pat else d.find(b"\x00\x00@A", pos)  # 0x41xx0000 with a zero low half: 8.0 .. 31.96875
            if pos < 0 or pos + 12 > len(d):
                break
            p = pos
            pos += 1
            v = f(d, p)
            if not (12.0 <= v <= 40.0) or p < 0xA8 or p + 12 > len(d):
                continue
            w, s2 = f(d, p - 0xA8), f(d, p + 8)
            if 100.0 <= w <= 4000.0 and 5.0 <= s2 <= 80.0:
                found[i].append((p, v, w, s2))
    print("searched %d entries; %d entries hold such a record" % (scanned, len(found)))
    for i in sorted(found):
        off, length, stored, comp = link.rows[i]
        print("   entry %5d (%9d bytes, %s): %d records; (offset, size/2, max width, second size): %s" % (
            i, length, "zlib" if comp else "plain", len(found[i]), " ".join("(0x%x,%g,%g,%g)" % r for r in found[i][:6])))


if __name__ == "__main__":
    main()
