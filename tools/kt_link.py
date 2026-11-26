"""Fire Emblem: Three Houses' LINKDATA archive: DATA0.bin (the index) and DATA1.bin (the data), both in the RomFS.

An index entry is {u64 offset, u64 length, u64 stored length, u64 compressed} (32 bytes) and carries no name. A compressed entry is Koei Tecmo's chunked zlib,
as documented in peanuts-native (docs/agents/01-extract.md "Compressed RomFS content", dm/gfx/tools/shader_split.py `kt_gz`). nx_extract.py opens the NSP.

    py -I kt_link.py --keys prod.keys --nsp "Game.nsp" scan [--out table.tsv]
    py -I kt_link.py --keys prod.keys --nsp "Game.nsp" get INDEX [--out FILE] [--head N]
    py -I kt_link.py --keys prod.keys --nsp "Game.nsp" grep [--head-only N] PATTERN [PATTERN ...]

"scan" classifies every entry by the first bytes of its content; "get" writes one entry decompressed (and prints its first bytes);
"grep" searches the content of every entry for the regular expressions (bytes patterns, case-insensitive ASCII).
"""
import argparse
import collections
import os
import re
import struct
import sys
import zlib

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))  # -I leaves the script's folder out of the path
import nx_extract  # noqa: E402

CHUNK = 8 << 20


def kt_gz(d):
    """Koei Tecmo's chunked zlib -> the inflated data, or None when d is not in that form."""
    if len(d) < 16:
        return None
    cs, n, tot = struct.unpack_from("<III", d)
    if cs < 0x10000 or cs & (cs - 1) or not n or n != (tot + cs - 1) // cs or 12 + 4 * n > len(d):
        return None
    sizes = struct.unpack_from("<%dI" % n, d, 12)
    o, out = (12 + 4 * n + 0x7F) & ~0x7F, []
    for i, s in enumerate(sizes):
        if o + s > len(d):
            return None
        if s == min(cs, tot - i * cs):
            out.append(d[o:o + s])  # a short last chunk, or one that does not compress
        else:
            ln = struct.unpack_from("<I", d, o)[0]
            try:
                out.append(zlib.decompress(d[o + 4:o + 4 + ln]))
            except zlib.error:
                return None
        o = (o + s + 0x7F) & ~0x7F
    return b"".join(out)


class Link:
    def __init__(self, args):
        ncas = nx_extract.open_nsp(args)
        self.nca = next(n for n in ncas if n.find(0) is not None)
        self.sec = self.nca.find(0)
        files = {p: (size, off) for p, size, off in self.nca.romfs(self.sec)}
        self.size, self.foff = files["DATA1.bin"]
        idx_size, idx_off = files["DATA0.bin"]
        idx = self.nca.sec_read(self.sec, idx_off, idx_size)
        self.rows = [struct.unpack_from("<QQQQ", idx, i * 32) for i in range(len(idx) // 32)]

    def read(self, pos, n):
        """Stored bytes of DATA1.bin at [pos, pos + n)."""
        return self.nca.sec_read(self.sec, self.foff + pos, n)

    def head(self, i, nbytes):
        """The first nbytes of entry i's content (its first chunk inflated when it is compressed)."""
        off, length, stored, comp = self.rows[i]
        if not comp:
            return self.read(off, min(stored, nbytes))
        cs, n, tot = struct.unpack("<III", self.read(off, 12))
        s0 = struct.unpack_from("<I", self.read(off + 12, 4 * n))[0]
        first = self.read(off + ((12 + 4 * n + 0x7F) & ~0x7F), s0)
        if s0 == min(cs, tot):
            return first[:nbytes]
        return zlib.decompress(first[4:4 + struct.unpack_from("<I", first)[0]])[:nbytes]

    def data(self, i):
        """The entry's content; (None, why) when it cannot be had."""
        off, length, stored, comp = self.rows[i]
        if not stored:
            return None, "empty slot"
        if not comp:
            if stored != length:
                return None, "plain entry: stored %d, the index says %d" % (stored, length)
            return self.read(off, stored), None
        z = kt_gz(self.read(off, stored))
        if z is None or len(z) != length:
            return None, "compressed entry does not decode (inflated %s, the index says %d)" % (len(z) if z is not None else "not", length)
        return z, None


def magic(b):
    """A short label for a file's first bytes."""
    if len(b) > 8 and b[4:8] in (b"FNTF", b"FFNT"):
        return "BFFNT"
    head = b[:4]
    if head == b"\x00\x01\x00\x00" or head in (b"true", b"OTTO", b"ttcf", b"wOFF"):
        return "FONT"
    if all(0x20 <= c < 0x7F for c in head) and head.strip():
        return head.decode("ascii")
    return head.hex()


def cmd_scan(link, args):
    kinds = collections.defaultdict(lambda: [0, 0])
    lines = []
    for i, (off, length, stored, comp) in enumerate(link.rows):
        if not stored:
            continue
        d = link.head(i, 64)
        m = magic(d)
        kinds[m][0] += 1
        kinds[m][1] += length
        lines.append("%d\t%d\t%d\t%d\t%d\t%s\t%s" % (i, off, length, stored, comp, m, d[:24].hex()))
    print("%d kinds; count, total length (MiB), kind" % len(kinds))
    for m, (cnt, total) in sorted(kinds.items(), key=lambda kv: -kv[1][1]):
        print("%7d %10.1f  %s" % (cnt, total / 2**20, m))
    if args.out:
        with open(args.out, "w", encoding="utf-8") as fo:
            fo.write("index\toffset\tlength\tstored\tcompressed\tkind\tfirst24\n" + "\n".join(lines) + "\n")
        print("%d entries written to %s" % (len(lines), args.out))


def cmd_get(link, args):
    d, why = link.data(args.index)
    if d is None:
        raise SystemExit("entry %d: %s" % (args.index, why))
    off, length, stored, comp = link.rows[args.index]
    print("entry %d: offset %d, length %d, stored %d, %s, kind %s" % (args.index, off, length, stored, "chunked zlib" if comp else "plain", magic(d)))
    if args.out:
        os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
        with open(args.out, "wb") as fo:
            fo.write(d)
        print("written to %s" % args.out)
    head = d[:args.head]
    for p in range(0, len(head) - 15, 16):
        row = head[p:p + 16]
        print("%06x  %s  |%s|" % (p, row.hex(" "), "".join(chr(c) if 32 <= c < 127 else "." for c in row)))


def cmd_grep(link, args):
    """Every pattern as ASCII bytes (and, with --utf16, as UTF-16LE): how often each entry's content holds it."""
    needles = []
    for p in args.patterns:
        b = p.encode("ascii")
        needles.append((p, b))
        if args.utf16:
            needles.append((p + " [utf16]", b.decode("ascii").encode("utf-16-le")))
    hits, bad, total = {}, 0, 0
    for i, (off, length, stored, comp) in enumerate(link.rows):
        if not stored:
            continue
        total += 1
        if args.head_only:
            d = link.head(i, args.head_only)
        else:
            d, why = link.data(i)
            if d is None:
                print("entry %d: %s" % (i, why))
                bad += 1
                continue
        found = [(name, d.count(b)) for name, b in needles]
        found = [kv for kv in found if kv[1]]
        if found:
            hits[i] = found
    print("searched %d entries for %d needles; %d entries match, %d undecodable" % (total, len(needles), len(hits), bad))
    for i in sorted(hits):
        off, length, stored, comp = link.rows[i]
        print("entry %5d (kind %-9s length %10d, stored %10d, %s): %s" % (
            i, magic(link.head(i, 64)), length, stored, "zlib" if comp else "plain", ", ".join("%s x%d" % kv for kv in hits[i])))
    return hits


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--keys", required=True, help="prod.keys")
    ap.add_argument("--nsp", required=True, help="the .nsp to read")
    ap.add_argument("command", choices=["scan", "get", "grep"])
    ap.add_argument("rest", nargs="*", help="get: the entry index; grep: the patterns")
    ap.add_argument("--out", help="scan: a tsv table; get: the output file")
    ap.add_argument("--head", type=int, default=256, help="get: how many bytes to print")
    ap.add_argument("--head-only", type=int, help="grep: search only the first N bytes of each entry")
    ap.add_argument("--utf16", action="store_true", help="grep: also look for each pattern as UTF-16LE")
    args = ap.parse_args()
    link = Link(args)
    if args.command == "scan":
        cmd_scan(link, args)
    elif args.command == "get":
        args.index = int(args.rest[0])
        cmd_get(link, args)
    else:
        if not args.rest:
            raise SystemExit("grep needs at least one pattern")
        args.patterns = args.rest
        cmd_grep(link, args)


if __name__ == "__main__":
    main()
