"""Decompress a Nintendo Switch NSO0 module (an ExeFS member such as main) into its three segments and list its strings.

    py -I nso_tools.py split IN --out-dir DIR
    py -I nso_tools.py strings IN --grep REGEX [--min N] [--limit N]
    py -I nso_tools.py find IN HEXBYTES [--limit N]

"split" writes text.bin, ro.bin, rodata.bin... as text.bin, ro.bin and data.bin; "strings" and "find" work on the decompressed module in memory
and report file offsets in it (the segments follow each other as the module's file header lays them out).
"""
import argparse
import os
import re
import struct
import sys

import lz4.block


def segments(d):
    """[(name, file offset, memory offset, decompressed size, bytes)] of an NSO0: .text, .rodata, .data.

    The module header as this game's modules have it (read off the bytes; it differs from the public description): u32 flags at +0xC (bits 0..2: the
    three segments are LZ4 blocks), then three 12-byte records {u32 file offset, u32 memory offset, u32 size} at +0x10, +0x20 and +0x30, and the
    three compressed sizes at +0x60 (each is also the next record's file offset less this one's). A block is its own slice: the first starts a byte
    after the 0x100-byte header.
    """
    if d[:4] != b"NSO0":
        raise SystemExit("not an NSO0 module (magic %r)" % d[:4])
    flags = struct.unpack_from("<I", d, 0xC)[0]
    recs = [struct.unpack_from("<III", d, 0x10 + 0x10 * i) for i in range(3)]
    out = []
    for i, name in enumerate(("text", "ro", "data")):
        fo, mo, size = recs[i]
        end = recs[i + 1][0] if i < 2 else len(d)
        if flags >> i & 1:
            seg = lz4.block.decompress(d[fo:end], uncompressed_size=size)
        else:
            seg = d[fo:fo + size]
        if len(seg) != size:
            raise SystemExit("segment %s: %d bytes, the header says %d" % (name, len(seg), size))
        out.append((name, fo, mo, size, seg))
    return out


def flat(d):
    """The decompressed module as the memory image: the segments at their memory offsets (page-aligned), the gaps zero; and the segments."""
    segs = segments(d)
    buf = bytearray(max(mo + len(s) for _, _, mo, _, s in segs))
    for _, _, mo, _, s in segs:
        buf[mo:mo + len(s)] = s
    return bytes(buf), segs


def cmd_split(d, args):
    os.makedirs(args.out_dir, exist_ok=True)
    for name, fo, mo, size, seg in segments(d):
        with open(os.path.join(args.out_dir, name + ".bin"), "wb") as f:
            f.write(seg)
        print("%-4s file offset 0x%x, memory offset 0x%08x, %d bytes -> %s.bin" % (name, fo, mo, size, name))
    print("hash-sized fields in the header (which one is the build id is not decided here):")
    for off, n in ((0x40, 16), (0xA0, 16), (0xA0, 32)):
        print("  +%03x, %2d bytes: %s" % (off, n, d[off:off + n].hex()))


def cmd_strings(d, args):
    flat_d, segs = flat(d)
    rx = re.compile(args.grep.encode("ascii"), re.I) if args.grep else None
    n = 0
    for m in re.finditer(rb"[\x20-\x7e]{%d,}" % args.min, flat_d):
        if rx and not rx.search(m.group()):
            continue
        where = next((name for name, _, mo, size, _ in segs if mo <= m.start() < mo + size), "gap")
        print("%08x  %-4s  |%s|" % (m.start(), where, m.group().decode("ascii")))
        n += 1
        if n >= args.limit:
            print("... stopped at the limit of %d" % args.limit)
            break
    print("%d strings" % n)


def cmd_find(d, args):
    flat_d, segs = flat(d)
    needle = bytes.fromhex(args.hex)
    pos, n = flat_d.find(needle), 0
    while pos != -1:
        name = next((name for name, _, mo, size, _ in segs if mo <= pos < mo + size), "gap")
        print("%08x  %s" % (pos, name))
        n += 1
        if n >= args.limit:
            break
        pos = flat_d.find(needle, pos + 1)
    print("%d places" % n)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("command", choices=["split", "strings", "find"])
    ap.add_argument("infile")
    ap.add_argument("rest", nargs="*")
    ap.add_argument("--out-dir", help="split")
    ap.add_argument("--grep", help="strings: only the strings matching this regular expression")
    ap.add_argument("--min", type=int, default=5, help="strings: the shortest string to report")
    ap.add_argument("--limit", type=int, default=400, help="the most lines to print")
    ap.add_argument("--hex", help="find: the bytes to look for, as hex")
    args = ap.parse_args()
    with open(args.infile, "rb") as f:
        d = f.read()
    if args.command == "split":
        cmd_split(d, args)
    elif args.command == "strings":
        cmd_strings(d, args)
    else:
        args.hex = args.rest[0]
        cmd_find(d, args)


if __name__ == "__main__":
    main()
